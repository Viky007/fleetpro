from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.core.cache import cached_call
from app.core.database import get_read_db
from app.models.base import to_decimal
from app.models.booking import Trip, TripPayment
from app.models.driver import Driver
from app.models.finance import BusinessExpense, DriverSalaryRecord
from app.models.system import Notification
from app.models.user import User
from app.models.vehicle import Vehicle
from app.services.pnl_service import (
    compute_monthly_series,
    compute_pnl_summary,
    resolve_date_range,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("")
def get_dashboard(
    period: str = Query(default="this_month"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    s_d, e_d = resolve_date_range(period, start_date, end_date)
    cache_key = f"dashboard:{period}:{s_d.isoformat()}:{e_d.isoformat()}"

    def _build() -> dict:
        pnl = compute_pnl_summary(db, s_d, e_d)
        monthly_series = compute_monthly_series(db, e_d.year)

        all_vehicles = db.scalars(select(Vehicle)).all()
        total_vehicles = len(all_vehicles)
        available_vehicles = sum(1 for v in all_vehicles if v.status == "Available")
        running_vehicles = sum(1 for v in all_vehicles if v.status == "Running")
        maintenance_vehicles = sum(1 for v in all_vehicles if v.status == "Under Maintenance")

        active_drivers = db.scalars(select(Driver).where(Driver.status == "Active")).all()
        total_drivers = len(active_drivers)

        pending_trips_all = db.scalars(
            select(Trip)
            .where(Trip.remaining_balance > Decimal("0.00"), Trip.status != "Cancelled")
            .order_by(Trip.id.desc())
        ).all()
        pending_customer_payments = sum(
            (to_decimal(t.remaining_balance) for t in pending_trips_all),
            Decimal("0.00"),
        )

        pending_salaries_all = db.scalars(
            select(DriverSalaryRecord)
            .where(DriverSalaryRecord.pending_amount > Decimal("0.00"))
            .order_by(DriverSalaryRecord.id.desc())
        ).all()
        pending_driver_salaries = sum(
            (to_decimal(s.pending_amount) for s in pending_salaries_all),
            Decimal("0.00"),
        )

        recent_trips = db.scalars(select(Trip).order_by(Trip.id.desc()).limit(6)).all()
        recent_payments = db.scalars(
            select(TripPayment)
            .order_by(TripPayment.payment_date.desc(), TripPayment.id.desc())
            .limit(6)
        ).all()
        recent_expenses = db.scalars(
            select(BusinessExpense)
            .order_by(BusinessExpense.expense_date.desc(), BusinessExpense.id.desc())
            .limit(6)
        ).all()

        today = date.today()
        horizon = today + timedelta(days=30)
        active_vehicles = [v for v in all_vehicles if v.status not in ("Inactive", "Sold")]

        upcoming_services = []
        expiring_documents = []
        for v in active_vehicles:
            if v.next_service_date and v.next_service_date <= horizon:
                upcoming_services.append(
                    {
                        "vehicle_id": v.id,
                        "registration_number": v.registration_number,
                        "vehicle_name": v.vehicle_name,
                        "next_service_date": v.next_service_date,
                        "next_service_km": v.next_service_km,
                        "current_odometer": v.current_odometer,
                    }
                )
            elif v.next_service_km and (v.next_service_km - v.current_odometer) <= 500:
                upcoming_services.append(
                    {
                        "vehicle_id": v.id,
                        "registration_number": v.registration_number,
                        "vehicle_name": v.vehicle_name,
                        "next_service_date": v.next_service_date,
                        "next_service_km": v.next_service_km,
                        "current_odometer": v.current_odometer,
                    }
                )

            for doc_name, exp_d in [
                ("Insurance", v.insurance_expiry),
                ("FC", v.fc_expiry),
                ("Permit", v.permit_expiry),
                ("PUC", v.puc_expiry),
            ]:
                if exp_d and exp_d <= horizon:
                    expiring_documents.append(
                        {
                            "entity_type": "vehicle",
                            "entity_id": v.id,
                            "label": f"{v.registration_number} - {doc_name}",
                            "expiry_date": exp_d,
                            "days_left": (exp_d - today).days,
                        }
                    )

        for d in active_drivers:
            if d.licence_expiry_date <= horizon:
                expiring_documents.append(
                    {
                        "entity_type": "driver",
                        "entity_id": d.id,
                        "label": f"{d.full_name} - Driving Licence",
                        "expiry_date": d.licence_expiry_date,
                        "days_left": (d.licence_expiry_date - today).days,
                    }
                )

        expiring_documents.sort(key=lambda x: x["expiry_date"])

        unread_count = (
            db.scalar(
                select(func.count(Notification.id)).where(
                    Notification.is_read.is_(False),
                    Notification.is_dismissed.is_(False),
                )
            )
            or 0
        )

        return {
            "date_range": {
                "start_date": s_d.isoformat(),
                "end_date": e_d.isoformat(),
                "period": period,
            },
            "kpis": {
                "total_vehicles": total_vehicles,
                "available_vehicles": available_vehicles,
                "running_vehicles": running_vehicles,
                "vehicles_under_maintenance": maintenance_vehicles,
                "total_drivers": total_drivers,
                "total_trips": pnl["completed_trips_count"],
                "total_revenue": pnl["total_revenue"],
                "total_expenses": pnl["total_operating_expenses"],
                "net_profit": pnl["operating_profit"],
                "pending_customer_payments": float(pending_customer_payments),
                "pending_driver_salaries": float(pending_driver_salaries),
            },
            "charts": {
                "monthly_series": monthly_series,
                "vehicle_comparison": pnl["vehicle_breakdown"],
            },
            "recent_trips": [
                {
                    "id": t.id,
                    "trip_code": t.trip_code,
                    "customer_name": t.customer.name if t.customer else "-",
                    "vehicle": t.vehicle.registration_number if t.vehicle else "-",
                    "driver": t.driver.full_name if t.driver else "-",
                    "route": f"{t.booking.pickup_location} -> {t.booking.destination}" if t.booking else "-",
                    "actual_trip_amount": float(t.actual_trip_amount),
                    "status": t.status,
                    "completed_at": t.completed_at,
                }
                for t in recent_trips
            ],
            "recent_payments": [
                {
                    "id": p.id,
                    "payment_code": p.payment_code,
                    "customer_name": p.customer.name if p.customer else "-",
                    "amount": float(p.amount),
                    "payment_method": p.payment_method,
                    "payment_date": p.payment_date,
                    "is_advance": p.is_advance,
                }
                for p in recent_payments
            ],
            "recent_expenses": [
                {
                    "id": e.id,
                    "expense_code": e.expense_code,
                    "category": e.category,
                    "description": e.description,
                    "amount": float(e.amount),
                    "expense_date": e.expense_date,
                }
                for e in recent_expenses
            ],
            "upcoming_services": upcoming_services,
            "expiring_documents": expiring_documents,
            "pending_customer_payments_list": [
                {
                    "trip_id": t.id,
                    "trip_code": t.trip_code,
                    "customer_name": t.customer.name if t.customer else "-",
                    "remaining_balance": float(t.remaining_balance),
                    "payment_status": t.payment_status,
                }
                for t in pending_trips_all[:6]
            ],
            "pending_driver_salaries_list": [
                {
                    "salary_id": s.id,
                    "salary_code": s.salary_code,
                    "driver_name": s.driver.full_name if s.driver else "-",
                    "salary_month": s.salary_month,
                    "pending_amount": float(s.pending_amount),
                }
                for s in pending_salaries_all[:6]
            ],
            "unread_notifications_count": unread_count,
        }

    return cached_call(cache_key, _build, ttl=20.0)
