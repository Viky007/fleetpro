import re
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.core.cache import cached_call
from app.core.database import get_db, get_read_db
from app.models.base import to_decimal
from app.models.booking import Booking, Trip, TripPayment
from app.models.customer import Customer
from app.models.user import User
from app.schemas.customer import CustomerCreate, CustomerOut, CustomerUpdate
from app.services.audit_service import log_audit
from app.services.code_generator import generate_code

router = APIRouter(prefix="/customers", tags=["Customers"])


def _normalize_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    return digits[-10:] if len(digits) >= 10 else digits


@router.get("")
def list_customers(
    q: Optional[str] = Query(default=None),
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    key = f"customers:list:{q or ''}"

    def _build():
        stmt = select(Customer).order_by(Customer.id.desc())
        if q:
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    Customer.name.ilike(like),
                    Customer.phone.ilike(like),
                    Customer.customer_code.ilike(like),
                    Customer.email.ilike(like),
                )
            )
        customers = db.scalars(stmt).all()
        customer_ids = [c.id for c in customers]

        bookings_by_cust: dict[int, list[Booking]] = {}
        trips_by_cust: dict[int, list[Trip]] = {}
        payments_by_cust: dict[int, list[TripPayment]] = {}

        if customer_ids:
            for b in db.scalars(
                select(Booking).where(
                    Booking.customer_id.in_(customer_ids), Booking.status != "Cancelled"
                )
            ).all():
                bookings_by_cust.setdefault(b.customer_id, []).append(b)
            for t in db.scalars(
                select(Trip).where(Trip.customer_id.in_(customer_ids), Trip.status != "Cancelled")
            ).all():
                trips_by_cust.setdefault(t.customer_id, []).append(t)
            for p in db.scalars(
                select(TripPayment).where(TripPayment.customer_id.in_(customer_ids))
            ).all():
                payments_by_cust.setdefault(p.customer_id, []).append(p)

        results = []
        for c in customers:
            bookings = bookings_by_cust.get(c.id, [])
            trips = trips_by_cust.get(c.id, [])
            payments = payments_by_cust.get(c.id, [])

            trip_by_booking = {t.booking_id: t for t in trips}
            total_value = Decimal("0.00")
            for b in bookings:
                t = trip_by_booking.get(b.id)
                if t and t.status == "Completed":
                    total_value += to_decimal(t.actual_trip_amount)
                else:
                    total_value += to_decimal(b.estimated_amount)

            total_paid = sum((to_decimal(p.amount) for p in payments), Decimal("0.00"))
            pending = max(total_value - total_paid, Decimal("0.00"))

            row = CustomerOut.model_validate(c).model_dump()
            row["total_bookings"] = len(bookings)
            row["total_booking_value"] = float(total_value)
            row["total_payments"] = float(total_paid)
            row["pending_balance"] = float(pending)
            results.append(row)
        return results

    return cached_call(key, _build, ttl=25.0)


@router.post("", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    raw_phone = payload.phone.strip()
    norm = _normalize_phone(raw_phone)
    existing_customers = db.scalars(select(Customer)).all()
    for existing in existing_customers:
        if existing.phone == raw_phone or (norm and _normalize_phone(existing.phone) == norm):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Customer already exists with phone '{existing.phone}' ({existing.name})",
            )

    customer = Customer(
        customer_code=generate_code(db, Customer, "customer_code", "CUS"),
        name=payload.name.strip(),
        phone=raw_phone,
        email=str(payload.email).strip().lower() if payload.email else None,
        address=payload.address,
        notes=payload.notes,
    )
    db.add(customer)
    db.flush()
    log_audit(
        db,
        user_id=owner.id,
        action="CREATE",
        entity_type="customer",
        entity_id=customer.id,
        summary=f"Created customer {customer.customer_code} ({customer.name})",
    )
    db.commit()
    db.refresh(customer)
    return CustomerOut.model_validate(customer)


@router.get("/{customer_id}")
def get_customer_details(
    customer_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_owner),
):
    customer = db.get(Customer, customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    bookings = db.scalars(
        select(Booking).where(Booking.customer_id == customer_id).order_by(Booking.id.desc())
    ).all()
    trips = db.scalars(
        select(Trip).where(Trip.customer_id == customer_id).order_by(Trip.id.desc())
    ).all()
    payments = db.scalars(
        select(TripPayment)
        .where(TripPayment.customer_id == customer_id)
        .order_by(TripPayment.payment_date.desc())
    ).all()

    trip_by_booking = {t.booking_id: t for t in trips}
    total_value = Decimal("0.00")
    for b in bookings:
        if b.status == "Cancelled":
            continue
        t = trip_by_booking.get(b.id)
        if t and t.status == "Completed":
            total_value += to_decimal(t.actual_trip_amount)
        else:
            total_value += to_decimal(b.estimated_amount)

    total_paid = sum((to_decimal(p.amount) for p in payments), Decimal("0.00"))
    pending = max(total_value - total_paid, Decimal("0.00"))

    return {
        "customer": CustomerOut.model_validate(customer),
        "summary": {
            "total_bookings": len(bookings),
            "total_booking_value": float(total_value),
            "total_payments": float(total_paid),
            "pending_balance": float(pending),
        },
        "bookings": [
            {
                "id": b.id,
                "booking_code": b.booking_code,
                "pickup_location": b.pickup_location,
                "destination": b.destination,
                "pickup_datetime": b.pickup_datetime,
                "return_datetime": b.return_datetime,
                "trip_type": b.trip_type,
                "estimated_amount": float(b.estimated_amount),
                "status": b.status,
                "vehicle": b.vehicle.registration_number if b.vehicle else "-",
                "driver": b.driver.full_name if b.driver else "-",
            }
            for b in bookings
        ],
        "trips": [
            {
                "id": t.id,
                "trip_code": t.trip_code,
                "total_distance_km": t.total_distance_km,
                "actual_trip_amount": float(t.actual_trip_amount),
                "amount_received": float(t.amount_received),
                "remaining_balance": float(t.remaining_balance),
                "payment_status": t.payment_status,
                "status": t.status,
                "completed_at": t.completed_at,
            }
            for t in trips
        ],
        "payments": [
            {
                "id": p.id,
                "payment_code": p.payment_code,
                "amount": float(p.amount),
                "is_advance": p.is_advance,
                "payment_date": p.payment_date,
                "payment_method": p.payment_method,
                "transaction_reference": p.transaction_reference,
            }
            for p in payments
        ],
    }


@router.put("/{customer_id}", response_model=CustomerOut)
def update_customer(
    customer_id: int,
    payload: CustomerUpdate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    customer = db.get(Customer, customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    data = payload.model_dump(exclude_unset=True)
    if "phone" in data and data["phone"]:
        raw_phone = data["phone"].strip()
        norm = _normalize_phone(raw_phone)
        others = db.scalars(select(Customer).where(Customer.id != customer_id)).all()
        for existing in others:
            if existing.phone == raw_phone or (norm and _normalize_phone(existing.phone) == norm):
                raise HTTPException(
                    status_code=409,
                    detail=f"Phone '{raw_phone}' already belongs to customer '{existing.name}'",
                )
        data["phone"] = raw_phone
    if "email" in data and data["email"]:
        data["email"] = str(data["email"]).strip().lower()

    for k, v in data.items():
        setattr(customer, k, v)

    log_audit(
        db,
        user_id=owner.id,
        action="UPDATE",
        entity_type="customer",
        entity_id=customer.id,
        summary=f"Updated customer {customer.customer_code} ({customer.name})",
    )
    db.commit()
    db.refresh(customer)
    return CustomerOut.model_validate(customer)
