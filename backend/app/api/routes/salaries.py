from calendar import monthrange
from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.core.cache import cached_call
from app.core.database import get_db, get_read_db
from app.models.base import to_decimal
from app.models.booking import Trip
from app.models.driver import Driver
from app.models.finance import DriverAdvance, DriverSalaryPayment, DriverSalaryRecord
from app.models.system import AppSetting
from app.models.user import User
from app.schemas.finance import DriverAdvanceIn, SalaryCalculateIn, SalaryPaymentIn
from app.services.audit_service import log_audit
from app.services.code_generator import generate_code
from app.services.pdf_service import generate_salary_receipt_pdf

router = APIRouter(prefix="/salaries", tags=["Driver Salaries"])


def _count_driver_completed_trips(db: Session, driver_id: int, salary_month: str) -> int:
    year, month = map(int, salary_month.split("-"))
    _, last_day = monthrange(year, month)
    start_dt = datetime.combine(date(year, month, 1), time.min, tzinfo=timezone.utc)
    end_dt = datetime.combine(date(year, month, last_day), time.max, tzinfo=timezone.utc)

    trips = db.scalars(
        select(Trip).where(Trip.driver_id == driver_id, Trip.status == "Completed")
    ).all()
    count = 0
    for t in trips:
        if t.completed_at:
            dt = t.completed_at.replace(tzinfo=timezone.utc) if t.completed_at.tzinfo is None else t.completed_at.astimezone(timezone.utc)
            if start_dt <= dt <= end_dt:
                count += 1
    return count


def _serialize_salary(sr: DriverSalaryRecord) -> dict:
    return {
        "id": sr.id,
        "salary_code": sr.salary_code,
        "driver_id": sr.driver_id,
        "driver_name": sr.driver.full_name if sr.driver else "-",
        "driver_code": sr.driver.driver_code if sr.driver else "-",
        "salary_month": sr.salary_month,
        "salary_type": sr.salary_type,
        "base_salary": float(sr.base_salary),
        "working_days": sr.working_days,
        "daily_rate": float(sr.daily_rate),
        "eligible_trips": sr.eligible_trips,
        "trip_rate": float(sr.trip_rate),
        "trip_allowance": float(sr.trip_allowance),
        "allowances": float(sr.allowances),
        "bonus": float(sr.bonus),
        "deductions": float(sr.deductions),
        "advance_adjustment": float(sr.advance_adjustment),
        "gross_earned": float(sr.gross_earned),
        "net_payable": float(sr.net_payable),
        "paid_amount": float(sr.paid_amount),
        "pending_amount": float(sr.pending_amount),
        "payment_status": sr.payment_status,
        "notes": sr.notes,
        "payments": [
            {
                "id": p.id,
                "payment_code": p.payment_code,
                "amount": float(p.amount),
                "payment_date": p.payment_date,
                "payment_method": p.payment_method,
                "transaction_reference": p.transaction_reference,
                "notes": p.notes,
            }
            for p in sr.payments
        ],
    }


@router.get("")
def list_salaries(
    salary_month: Optional[str] = Query(default=None),
    driver_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    key = f"salaries:list:{salary_month or ''}:{driver_id or ''}"

    def _build():
        stmt = select(DriverSalaryRecord).order_by(
            DriverSalaryRecord.salary_month.desc(), DriverSalaryRecord.id.desc()
        )
        if salary_month:
            stmt = stmt.where(DriverSalaryRecord.salary_month == salary_month)
        if driver_id:
            stmt = stmt.where(DriverSalaryRecord.driver_id == driver_id)
        records = db.scalars(stmt).all()

        adv_stmt = select(DriverAdvance).order_by(DriverAdvance.advance_date.desc(), DriverAdvance.id.desc())
        if driver_id:
            adv_stmt = adv_stmt.where(DriverAdvance.driver_id == driver_id)
        advances = db.scalars(adv_stmt).all()

        return {
            "salary_records": [_serialize_salary(r) for r in records],
            "advances": [
                {
                    "id": a.id,
                    "advance_code": a.advance_code,
                    "driver_id": a.driver_id,
                    "driver_name": a.driver.full_name if a.driver else "-",
                    "advance_date": a.advance_date,
                    "amount": float(a.amount),
                    "adjusted_amount": float(a.adjusted_amount),
                    "remaining_amount": float(a.remaining_amount),
                    "payment_method": a.payment_method,
                    "transaction_reference": a.transaction_reference,
                    "notes": a.notes,
                }
                for a in advances
            ],
        }

    return cached_call(key, _build, ttl=25.0)


@router.post("/calculate", status_code=status.HTTP_201_CREATED)
def calculate_or_generate_salary(
    payload: SalaryCalculateIn,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    driver = db.get(Driver, payload.driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")

    existing = db.scalar(
        select(DriverSalaryRecord).where(
            DriverSalaryRecord.driver_id == driver.id,
            DriverSalaryRecord.salary_month == payload.salary_month,
        )
    )
    if existing and existing.paid_amount > Decimal("0.00"):
        raise HTTPException(
            status_code=409,
            detail=f"Salary for {driver.full_name} ({payload.salary_month}) already has payments recorded. Create an adjustment or pay the remaining balance.",
        )

    method = payload.salary_type or driver.salary_type
    base_salary = to_decimal(payload.base_salary if payload.base_salary is not None else driver.base_salary)
    daily_rate = to_decimal(payload.daily_rate if payload.daily_rate is not None else driver.daily_rate)
    trip_rate = to_decimal(payload.trip_rate if payload.trip_rate is not None else driver.per_trip_rate)
    eligible_trips = (
        payload.eligible_trips
        if payload.eligible_trips is not None
        else _count_driver_completed_trips(db, driver.id, payload.salary_month)
    )

    allowances = to_decimal(payload.allowances)
    bonus = to_decimal(payload.bonus)
    deductions = to_decimal(payload.deductions)
    trip_allowance = to_decimal(payload.trip_allowance)

    if method == "Monthly":
        gross_earned = base_salary + allowances + bonus - deductions
        working_days = 0
    elif method == "Daily":
        working_days = payload.working_days
        gross_earned = (Decimal(working_days) * daily_rate) + allowances + bonus - deductions
    elif method == "Per Trip":
        working_days = 0
        gross_earned = (Decimal(eligible_trips) * trip_rate) + allowances + bonus - deductions
    elif method == "Hybrid":
        working_days = 0
        if trip_allowance == Decimal("0.00") and eligible_trips > 0 and trip_rate > Decimal("0.00"):
            trip_allowance = Decimal(eligible_trips) * trip_rate
        gross_earned = base_salary + trip_allowance + allowances + bonus - deductions
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported salary type '{method}'")

    gross_earned = max(gross_earned.quantize(Decimal("0.01")), Decimal("0.00"))

    # Handle advance deduction
    open_advances = db.scalars(
        select(DriverAdvance)
        .where(DriverAdvance.driver_id == driver.id, DriverAdvance.remaining_amount > Decimal("0.00"))
        .order_by(DriverAdvance.advance_date.asc(), DriverAdvance.id.asc())
    ).all()

    if payload.advance_adjustment is not None:
        adv_adj = min(to_decimal(payload.advance_adjustment), gross_earned)
    elif payload.auto_adjust_advances:
        total_open = sum((to_decimal(a.remaining_amount) for a in open_advances), Decimal("0.00"))
        adv_adj = min(total_open, gross_earned)
    else:
        adv_adj = Decimal("0.00")

    # Apply advance deduction against open advances FIFO (only on fresh generation)
    to_deduct = adv_adj
    if not existing and to_deduct > Decimal("0.00"):
        for adv in open_advances:
            if to_deduct <= Decimal("0.00"):
                break
            take = min(to_decimal(adv.remaining_amount), to_deduct)
            adv.adjusted_amount = to_decimal(adv.adjusted_amount) + take
            adv.remaining_amount = to_decimal(adv.remaining_amount) - take
            to_deduct -= take

    net_payable = max((gross_earned - adv_adj).quantize(Decimal("0.01")), Decimal("0.00"))

    if existing:
        sr = existing
    else:
        sr = DriverSalaryRecord(
            salary_code=generate_code(db, DriverSalaryRecord, "salary_code", "SAL"),
            driver_id=driver.id,
            salary_month=payload.salary_month,
        )
        db.add(sr)

    sr.salary_type = method
    sr.base_salary = base_salary
    sr.working_days = working_days
    sr.daily_rate = daily_rate
    sr.eligible_trips = eligible_trips
    sr.trip_rate = trip_rate
    sr.trip_allowance = trip_allowance
    sr.allowances = allowances
    sr.bonus = bonus
    sr.deductions = deductions
    sr.advance_adjustment = adv_adj
    sr.gross_earned = gross_earned
    sr.net_payable = net_payable
    sr.paid_amount = Decimal("0.00")
    sr.pending_amount = net_payable
    sr.payment_status = "Paid" if net_payable == Decimal("0.00") else "Unpaid"
    sr.notes = payload.notes

    db.flush()
    log_audit(
        db,
        user_id=owner.id,
        action="CALCULATE_SALARY",
        entity_type="driver_salary",
        entity_id=sr.id,
        summary=f"Generated {method} salary {sr.salary_code} for {driver.full_name} ({sr.salary_month}): Net INR {sr.net_payable}",
    )
    db.commit()
    db.refresh(sr)
    return _serialize_salary(sr)


@router.post("/advances", status_code=status.HTTP_201_CREATED)
def record_driver_advance(
    payload: DriverAdvanceIn,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    driver = db.get(Driver, payload.driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")

    amt = to_decimal(payload.amount)
    adv = DriverAdvance(
        advance_code=generate_code(db, DriverAdvance, "advance_code", "ADV"),
        driver_id=driver.id,
        advance_date=payload.advance_date,
        amount=amt,
        adjusted_amount=Decimal("0.00"),
        remaining_amount=amt,
        payment_method=payload.payment_method,
        transaction_reference=payload.transaction_reference,
        notes=payload.notes,
    )
    db.add(adv)
    db.flush()
    log_audit(
        db,
        user_id=owner.id,
        action="RECORD_ADVANCE",
        entity_type="driver_advance",
        entity_id=adv.id,
        summary=f"Recorded advance {adv.advance_code} of INR {amt} to {driver.full_name}",
    )
    db.commit()
    return {
        "id": adv.id,
        "advance_code": adv.advance_code,
        "amount": float(adv.amount),
        "remaining_amount": float(adv.remaining_amount),
    }


@router.post("/{salary_id}/payments", status_code=status.HTTP_201_CREATED)
def record_salary_payment(
    salary_id: int,
    payload: SalaryPaymentIn,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    sr = db.get(DriverSalaryRecord, salary_id)
    if not sr:
        raise HTTPException(status_code=404, detail="Salary record not found")

    amt = to_decimal(payload.amount)
    if amt > to_decimal(sr.pending_amount):
        raise HTTPException(
            status_code=400,
            detail=f"Payment amount (INR {amt}) exceeds pending salary (INR {sr.pending_amount})",
        )

    pay = DriverSalaryPayment(
        payment_code=generate_code(db, DriverSalaryPayment, "payment_code", "SPAY"),
        salary_record_id=sr.id,
        driver_id=sr.driver_id,
        amount=amt,
        payment_date=payload.payment_date,
        payment_method=payload.payment_method,
        transaction_reference=payload.transaction_reference,
        notes=payload.notes,
    )
    db.add(pay)
    db.flush()

    all_pays = db.scalars(
        select(DriverSalaryPayment).where(DriverSalaryPayment.salary_record_id == sr.id)
    ).all()
    paid = sum((to_decimal(p.amount) for p in all_pays), Decimal("0.00"))
    pending = max(to_decimal(sr.net_payable) - paid, Decimal("0.00"))
    sr.paid_amount = paid
    sr.pending_amount = pending
    sr.payment_status = "Paid" if pending == Decimal("0.00") else "Partially Paid"

    log_audit(
        db,
        user_id=owner.id,
        action="SALARY_PAYMENT",
        entity_type="driver_salary_payment",
        entity_id=pay.id,
        summary=f"Paid INR {amt} against {sr.salary_code} ({sr.driver.full_name if sr.driver else sr.driver_id})",
    )
    db.commit()
    db.refresh(sr)
    return _serialize_salary(sr)


@router.get("/{salary_id}/receipt")
def download_salary_receipt(
    salary_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_owner),
):
    sr = db.get(DriverSalaryRecord, salary_id)
    if not sr:
        raise HTTPException(status_code=404, detail="Salary record not found")
    settings_map = {s.key: s.value for s in db.scalars(select(AppSetting)).all()}

    pdf_bytes = generate_salary_receipt_pdf(
        business_name=settings_map.get("business_name", "FleetPro Travels"),
        salary_data={
            "salary_code": sr.salary_code,
            "salary_month": sr.salary_month,
            "driver_name": sr.driver.full_name if sr.driver else "-",
            "salary_type": sr.salary_type,
            "base_salary": float(sr.base_salary),
            "working_days": sr.working_days,
            "daily_rate": float(sr.daily_rate),
            "eligible_trips": sr.eligible_trips,
            "trip_rate": float(sr.trip_rate),
            "trip_allowance": float(sr.trip_allowance),
            "allowances": float(sr.allowances),
            "bonus": float(sr.bonus),
            "deductions": float(sr.deductions),
            "advance_adjustment": float(sr.advance_adjustment),
            "gross_earned": float(sr.gross_earned),
            "net_payable": float(sr.net_payable),
            "paid_amount": float(sr.paid_amount),
            "pending_amount": float(sr.pending_amount),
        },
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="SalarySlip_{sr.salary_code}.pdf"'},
    )


@router.delete("/{salary_id}")
def delete_salary_record(
    salary_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    sr = db.get(DriverSalaryRecord, salary_id)
    if not sr:
        raise HTTPException(status_code=404, detail="Salary record not found")

    # Restore any adjusted advance amounts back to open driver advances (LIFO)
    to_restore = to_decimal(sr.advance_adjustment)
    if to_restore > Decimal("0.00"):
        adjusted_advs = db.scalars(
            select(DriverAdvance)
            .where(
                DriverAdvance.driver_id == sr.driver_id,
                DriverAdvance.adjusted_amount > Decimal("0.00"),
            )
            .order_by(DriverAdvance.advance_date.desc(), DriverAdvance.id.desc())
        ).all()
        for adv in adjusted_advs:
            if to_restore <= Decimal("0.00"):
                break
            give_back = min(to_decimal(adv.adjusted_amount), to_restore)
            adv.adjusted_amount = to_decimal(adv.adjusted_amount) - give_back
            adv.remaining_amount = to_decimal(adv.remaining_amount) + give_back
            to_restore -= give_back

    payments_count = len(sr.payments)
    summary = (
        f"Deleted salary record {sr.salary_code} ({sr.salary_month}, "
        f"paid INR {sr.paid_amount}, {payments_count} payment(s) removed)"
    )
    db.delete(sr)
    log_audit(
        db,
        user_id=owner.id,
        action="DELETE",
        entity_type="driver_salary",
        entity_id=salary_id,
        summary=summary,
    )
    db.commit()
    return {"message": "Salary record and linked payments deleted successfully"}


@router.delete("/advances/{advance_id}")
def delete_driver_advance(
    advance_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    adv = db.get(DriverAdvance, advance_id)
    if not adv:
        raise HTTPException(status_code=404, detail="Advance record not found")

    if to_decimal(adv.adjusted_amount) > Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Advance has already been adjusted against a salary record and cannot be deleted.",
        )

    summary = f"Deleted driver advance {adv.advance_code} (INR {adv.amount})"
    db.delete(adv)
    log_audit(
        db,
        user_id=owner.id,
        action="DELETE",
        entity_type="driver_advance",
        entity_id=advance_id,
        summary=summary,
    )
    db.commit()
    return {"message": "Advance deleted successfully"}
