from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.core.cache import cached_call
from app.core.database import get_db, get_read_db
from app.models.base import to_decimal
from app.models.booking import Booking, Trip, TripPayment
from app.models.system import AppSetting
from app.models.user import User
from app.schemas.booking import TripPaymentCreate
from app.services.audit_service import log_audit
from app.services.code_generator import generate_code
from app.services.pdf_service import generate_payment_receipt_pdf

router = APIRouter(prefix="/payments", tags=["Income & Payments"])


def _serialize_payment(p: TripPayment) -> dict:
    trip = p.trip
    booking = p.booking
    total_trip_amount = (
        float(trip.actual_trip_amount)
        if trip
        else (float(booking.estimated_amount) if booking else float(p.amount))
    )
    remaining = float(trip.remaining_balance) if trip else max(total_trip_amount - float(p.amount), 0.0)
    return {
        "id": p.id,
        "payment_code": p.payment_code,
        "trip_id": p.trip_id,
        "trip_code": trip.trip_code if trip else None,
        "booking_id": p.booking_id,
        "booking_code": booking.booking_code if booking else None,
        "customer_id": p.customer_id,
        "customer_name": p.customer.name if p.customer else "-",
        "total_trip_amount": total_trip_amount,
        "advance": float(booking.advance_received) if booking else 0.0,
        "amount": float(p.amount),
        "remaining_balance": remaining,
        "is_advance": p.is_advance,
        "payment_date": p.payment_date,
        "payment_method": p.payment_method,
        "transaction_reference": p.transaction_reference,
        "notes": p.notes,
        "payment_status": trip.payment_status if trip else "Partially Paid",
    }


@router.get("")
def list_payments(
    customer_id: Optional[int] = Query(default=None),
    payment_method: Optional[str] = Query(default=None),
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    key = f"payments:list:{customer_id or ''}:{payment_method or ''}"

    def _build():
        stmt = select(TripPayment).order_by(TripPayment.payment_date.desc(), TripPayment.id.desc())
        if customer_id:
            stmt = stmt.where(TripPayment.customer_id == customer_id)
        if payment_method:
            stmt = stmt.where(TripPayment.payment_method == payment_method)
        payments = db.scalars(stmt).all()

        pending_trips = db.scalars(
            select(Trip)
            .where(Trip.remaining_balance > Decimal("0.00"), Trip.status != "Cancelled")
            .order_by(Trip.id.desc())
        ).all()

        return {
            "payments": [_serialize_payment(p) for p in payments],
            "pending_trips": [
                {
                    "trip_id": t.id,
                    "trip_code": t.trip_code,
                    "booking_id": t.booking_id,
                    "booking_code": t.booking.booking_code if t.booking else "-",
                    "customer_id": t.customer_id,
                    "customer_name": t.customer.name if t.customer else "-",
                    "customer_phone": t.customer.phone if t.customer else "-",
                    "total_trip_amount": float(t.actual_trip_amount),
                    "amount_received": float(t.amount_received),
                    "remaining_balance": float(t.remaining_balance),
                    "payment_status": t.payment_status,
                }
                for t in pending_trips
            ],
        }

    return cached_call(key, _build, ttl=25.0)


@router.post("", status_code=status.HTTP_201_CREATED)
def record_payment(
    payload: TripPaymentCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    trip = db.get(Trip, payload.trip_id) if payload.trip_id else None
    booking = db.get(Booking, payload.booking_id) if payload.booking_id else (trip.booking if trip else None)

    if not booking:
        raise HTTPException(status_code=404, detail="Booking or trip not found")
    if booking.status == "Cancelled":
        raise HTTPException(status_code=400, detail="Cannot record payment for a cancelled booking")

    if not trip and booking.trip:
        trip = booking.trip

    pay_dt = payload.payment_date or datetime.now(timezone.utc)
    if pay_dt.tzinfo is None:
        pay_dt = pay_dt.replace(tzinfo=timezone.utc)

    payment = TripPayment(
        payment_code=generate_code(db, TripPayment, "payment_code", "PAY"),
        trip_id=trip.id if trip else None,
        booking_id=booking.id,
        customer_id=booking.customer_id,
        amount=to_decimal(payload.amount),
        is_advance=payload.is_advance,
        payment_date=pay_dt,
        payment_method=payload.payment_method,
        transaction_reference=payload.transaction_reference,
        notes=payload.notes,
    )
    db.add(payment)
    db.flush()

    if payload.is_advance:
        booking.advance_received = to_decimal(booking.advance_received) + to_decimal(payload.amount)

    if trip:
        all_trip_payments = db.scalars(
            select(TripPayment).where(TripPayment.booking_id == booking.id)
        ).all()
        received = Decimal("0.00")
        for p in all_trip_payments:
            p.trip_id = trip.id
            received += to_decimal(p.amount)
        remaining = max(to_decimal(trip.actual_trip_amount) - received, Decimal("0.00"))
        trip.amount_received = received
        trip.remaining_balance = remaining
        if received <= Decimal("0.00"):
            trip.payment_status = "Unpaid"
        elif remaining > Decimal("0.00"):
            trip.payment_status = "Partially Paid"
        else:
            trip.payment_status = "Fully Paid"

    log_audit(
        db,
        user_id=owner.id,
        action="RECORD_PAYMENT",
        entity_type="trip_payment",
        entity_id=payment.id,
        summary=f"Recorded payment {payment.payment_code} of INR {payment.amount} for {booking.booking_code}",
    )
    db.commit()
    db.refresh(payment)
    return _serialize_payment(payment)


@router.get("/{payment_id}/receipt")
def download_payment_receipt(
    payment_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_owner),
):
    payment = db.get(TripPayment, payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")

    settings_map = {s.key: s.value for s in db.scalars(select(AppSetting)).all()}
    trip = payment.trip
    booking = payment.booking
    total_amt = float(trip.actual_trip_amount) if trip else (float(booking.estimated_amount) if booking else float(payment.amount))
    remaining = float(trip.remaining_balance) if trip else max(total_amt - float(payment.amount), 0.0)

    pdf_bytes = generate_payment_receipt_pdf(
        business_name=settings_map.get("business_name", "FleetPro Travels"),
        business_phone=settings_map.get("business_phone", ""),
        payment_data={
            "payment_code": payment.payment_code,
            "payment_date": payment.payment_date.strftime("%Y-%m-%d %H:%M"),
            "customer_name": payment.customer.name if payment.customer else "-",
            "trip_or_booking": trip.trip_code if trip else (booking.booking_code if booking else "-"),
            "payment_method": payment.payment_method,
            "transaction_reference": payment.transaction_reference,
            "is_advance": payment.is_advance,
            "amount": float(payment.amount),
            "total_trip_amount": total_amt,
            "remaining_balance": remaining,
        },
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="Receipt_{payment.payment_code}.pdf"'},
    )
