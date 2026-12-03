from datetime import date, timedelta
from decimal import Decimal
from typing import List, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.booking import Trip
from app.models.driver import Driver
from app.models.finance import DriverSalaryRecord
from app.models.system import AppSetting, Notification
from app.models.vehicle import Vehicle, VehicleFinance


def get_reminder_config(db: Session) -> Tuple[List[int], int]:
    days_setting = db.scalar(select(AppSetting).where(AppSetting.key == "reminder_days"))
    km_setting = db.scalar(select(AppSetting).where(AppSetting.key == "service_km_threshold"))

    days = [30, 15, 7]
    if days_setting and days_setting.value:
        parsed = [int(x.strip()) for x in days_setting.value.split(",") if x.strip().isdigit()]
        if parsed:
            days = sorted(set(parsed), reverse=True)

    km_threshold = 500
    if km_setting and km_setting.value and km_setting.value.strip().isdigit():
        km_threshold = int(km_setting.value.strip())

    return days, km_threshold


def _upsert_notification(
    db: Session,
    *,
    alert_key: str,
    category: str,
    severity: str,
    title: str,
    message: str,
    entity_type: str,
    entity_id: int,
    due_date: date | None,
) -> Notification:
    existing = db.scalar(select(Notification).where(Notification.alert_key == alert_key))
    if existing:
        existing.category = category
        existing.severity = severity
        existing.title = title
        existing.message = message
        existing.entity_type = entity_type
        existing.entity_id = entity_id
        existing.due_date = due_date
        return existing

    item = Notification(
        alert_key=alert_key,
        category=category,
        severity=severity,
        title=title,
        message=message,
        entity_type=entity_type,
        entity_id=entity_id,
        due_date=due_date,
        is_read=False,
        is_dismissed=False,
    )
    db.add(item)
    return item


def _classify_expiry(days_left: int, thresholds: List[int]) -> str | None:
    max_window = max(thresholds) if thresholds else 30
    if days_left < 0:
        return "danger"
    if days_left <= min(thresholds) if thresholds else days_left <= 7:
        return "danger"
    if days_left <= max_window:
        return "warning"
    return None


def sync_notifications(db: Session) -> List[Notification]:
    today = date.today()
    thresholds, km_threshold = get_reminder_config(db)
    active_keys: set[str] = set()

    vehicles = db.scalars(
        select(Vehicle).where(Vehicle.status.notin_(["Inactive", "Sold"]))
    ).all()

    for v in vehicles:
        doc_fields = [
            ("insurance", "Insurance Expiry", v.insurance_expiry),
            ("fc", "FC Expiry", v.fc_expiry),
            ("permit", "Permit Expiry", v.permit_expiry),
            ("puc", "PUC Expiry", v.puc_expiry),
            ("service_date", "Upcoming Service Date", v.next_service_date),
        ]
        for key_part, label, exp_date in doc_fields:
            if not exp_date:
                continue
            days_left = (exp_date - today).days
            severity = _classify_expiry(days_left, thresholds)
            if severity:
                alert_key = f"vehicle:{v.id}:{key_part}"
                active_keys.add(alert_key)
                if days_left < 0:
                    msg = f"{v.vehicle_name} ({v.registration_number}) {label} expired {abs(days_left)} day(s) ago on {exp_date.isoformat()}."
                elif days_left == 0:
                    msg = f"{v.vehicle_name} ({v.registration_number}) {label} is due today ({exp_date.isoformat()})."
                else:
                    msg = f"{v.vehicle_name} ({v.registration_number}) {label} in {days_left} day(s) on {exp_date.isoformat()}."
                _upsert_notification(
                    db,
                    alert_key=alert_key,
                    category="Vehicle Document" if key_part != "service_date" else "Vehicle Service",
                    severity=severity,
                    title=f"{label}: {v.registration_number}",
                    message=msg,
                    entity_type="vehicle",
                    entity_id=v.id,
                    due_date=exp_date,
                )

        if v.next_service_km is not None:
            km_left = v.next_service_km - v.current_odometer
            if km_left <= km_threshold:
                alert_key = f"vehicle:{v.id}:service_km"
                active_keys.add(alert_key)
                severity = "danger" if km_left <= 0 else "warning"
                msg = (
                    f"{v.vehicle_name} ({v.registration_number}) is overdue for service by {abs(km_left)} km (Odometer: {v.current_odometer} km)."
                    if km_left <= 0
                    else f"{v.vehicle_name} ({v.registration_number}) needs service in {km_left} km (Target: {v.next_service_km} km)."
                )
                _upsert_notification(
                    db,
                    alert_key=alert_key,
                    category="Vehicle Service",
                    severity=severity,
                    title=f"Service KM Alert: {v.registration_number}",
                    message=msg,
                    entity_type="vehicle",
                    entity_id=v.id,
                    due_date=today,
                )

    finances = db.scalars(select(VehicleFinance).where(VehicleFinance.has_loan.is_(True))).all()
    for vf in finances:
        if vf.emi_due_day and vf.emi_amount > Decimal("0.00"):
            day = min(vf.emi_due_day, 28)
            candidate = date(today.year, today.month, day)
            if candidate < today:
                next_month = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
                candidate = date(next_month.year, next_month.month, day)
            days_left = (candidate - today).days
            if days_left <= 7:
                v = db.get(Vehicle, vf.vehicle_id)
                if v and v.status not in ("Inactive", "Sold"):
                    alert_key = f"emi:{v.id}:{candidate.isoformat()}"
                    active_keys.add(alert_key)
                    _upsert_notification(
                        db,
                        alert_key=alert_key,
                        category="Upcoming EMI",
                        severity="danger" if days_left <= 2 else "warning",
                        title=f"Upcoming EMI: {v.registration_number}",
                        message=f"Loan EMI of ₹{vf.emi_amount:,.2f} for {v.registration_number} is due on {candidate.isoformat()}.",
                        entity_type="vehicle",
                        entity_id=v.id,
                        due_date=candidate,
                    )

    drivers = db.scalars(select(Driver).where(Driver.status == "Active")).all()
    for d in drivers:
        days_left = (d.licence_expiry_date - today).days
        severity = _classify_expiry(days_left, thresholds)
        if severity:
            alert_key = f"driver:{d.id}:licence"
            active_keys.add(alert_key)
            msg = (
                f"Driver {d.full_name} ({d.driver_code}) driving licence expired {abs(days_left)} day(s) ago."
                if days_left < 0
                else f"Driver {d.full_name} ({d.driver_code}) driving licence expires in {days_left} day(s) on {d.licence_expiry_date.isoformat()}."
            )
            _upsert_notification(
                db,
                alert_key=alert_key,
                category="Driver Licence",
                severity=severity,
                title=f"Licence Expiry: {d.full_name}",
                message=msg,
                entity_type="driver",
                entity_id=d.id,
                due_date=d.licence_expiry_date,
            )

        if not d.id_proof_path and not d.documents:
            alert_key = f"driver:{d.id}:missing_id"
            active_keys.add(alert_key)
            _upsert_notification(
                db,
                alert_key=alert_key,
                category="Driver Document",
                severity="warning",
                title=f"Missing ID Proof: {d.full_name}",
                message=f"Driver {d.full_name} ({d.driver_code}) has no uploaded ID proof document.",
                entity_type="driver",
                entity_id=d.id,
                due_date=None,
            )

    pending_trips = db.scalars(
        select(Trip).where(Trip.remaining_balance > Decimal("0.00"), Trip.status == "Completed")
    ).all()
    for t in pending_trips:
        alert_key = f"trip:{t.id}:payment_pending"
        active_keys.add(alert_key)
        cust_name = t.customer.name if t.customer else f"Customer #{t.customer_id}"
        _upsert_notification(
            db,
            alert_key=alert_key,
            category="Payment Pending",
            severity="warning",
            title=f"Customer Payment Pending: {t.trip_code}",
            message=f"{cust_name} owes ₹{t.remaining_balance:,.2f} for trip {t.trip_code}.",
            entity_type="trip",
            entity_id=t.id,
            due_date=t.completed_at.date() if t.completed_at else today,
        )

    pending_salaries = db.scalars(
        select(DriverSalaryRecord).where(DriverSalaryRecord.pending_amount > Decimal("0.00"))
    ).all()
    for s in pending_salaries:
        alert_key = f"salary:{s.id}:pending"
        active_keys.add(alert_key)
        drv_name = s.driver.full_name if s.driver else f"Driver #{s.driver_id}"
        _upsert_notification(
            db,
            alert_key=alert_key,
            category="Salary Pending",
            severity="info",
            title=f"Salary Pending: {drv_name} ({s.salary_month})",
            message=f"Pending salary of ₹{s.pending_amount:,.2f} for {drv_name} ({s.salary_month}).",
            entity_type="salary",
            entity_id=s.id,
            due_date=today,
        )

    # Remove stale alerts that have been resolved
    existing_alerts = db.scalars(select(Notification)).all()
    for alert in existing_alerts:
        if alert.alert_key not in active_keys:
            db.delete(alert)

    db.commit()
    return db.scalars(
        select(Notification)
        .where(Notification.is_dismissed.is_(False))
        .order_by(Notification.is_read.asc(), Notification.due_date.asc(), Notification.id.desc())
    ).all()
