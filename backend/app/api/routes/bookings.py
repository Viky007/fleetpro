from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.core.cache import cached_call
from app.core.database import get_db, get_read_db
from app.models.base import to_decimal
from app.models.booking import Booking, Trip, TripExpense, TripPayment
from app.models.customer import Customer
from app.models.driver import Driver
from app.models.system import AppSetting
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.booking import (
    BOOKING_STATUSES,
    TRIP_TYPES,
    AssignBookingIn,
    BookingCreate,
    BookingUpdate,
    CancelBookingIn,
    CompleteTripIn,
    StartTripIn,
)
from app.services.audit_service import log_audit
from app.services.code_generator import generate_code
from app.services.pdf_service import generate_trip_invoice_pdf

router = APIRouter(tags=["Bookings & Trips"])


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _check_assignment_overlap(
    db: Session,
    *,
    vehicle_id: Optional[int],
    driver_id: Optional[int],
    pickup_dt: datetime,
    return_dt: datetime,
    exclude_booking_id: Optional[int] = None,
) -> None:
    p_utc = _as_utc(pickup_dt)
    r_utc = _as_utc(return_dt)
    if r_utc < p_utc:
        raise HTTPException(
            status_code=400, detail="Return date/time must be after pickup date/time"
        )

    active_statuses = ("Confirmed", "Vehicle Assigned", "In Progress")

    if vehicle_id is not None:
        v = db.get(Vehicle, vehicle_id)
        if not v:
            raise HTTPException(status_code=404, detail="Vehicle not found")
        if v.status in ("Under Maintenance", "Inactive", "Sold"):
            raise HTTPException(
                status_code=409,
                detail=f"Vehicle {v.registration_number} cannot be assigned (status: {v.status})",
            )
        candidates = db.scalars(
            select(Booking).where(
                Booking.vehicle_id == vehicle_id,
                Booking.status.in_(active_statuses),
            )
        ).all()
        for b in candidates:
            if exclude_booking_id and b.id == exclude_booking_id:
                continue
            bp = _as_utc(b.pickup_datetime)
            br = _as_utc(b.return_datetime)
            if bp < r_utc and br > p_utc:
                raise HTTPException(
                    status_code=409,
                    detail=f"Vehicle {v.registration_number} is already booked on {b.booking_code} ({bp.strftime('%Y-%m-%d %H:%M')} to {br.strftime('%Y-%m-%d %H:%M')})",
                )

    if driver_id is not None:
        d = db.get(Driver, driver_id)
        if not d:
            raise HTTPException(status_code=404, detail="Driver not found")
        if d.status != "Active":
            raise HTTPException(
                status_code=409,
                detail=f"Driver {d.full_name} cannot be assigned (status: {d.status})",
            )
        candidates = db.scalars(
            select(Booking).where(
                Booking.driver_id == driver_id,
                Booking.status.in_(active_statuses),
            )
        ).all()
        for b in candidates:
            if exclude_booking_id and b.id == exclude_booking_id:
                continue
            bp = _as_utc(b.pickup_datetime)
            br = _as_utc(b.return_datetime)
            if bp < r_utc and br > p_utc:
                raise HTTPException(
                    status_code=409,
                    detail=f"Driver {d.full_name} is already assigned to {b.booking_code} ({bp.strftime('%Y-%m-%d %H:%M')} to {br.strftime('%Y-%m-%d %H:%M')})",
                )


def _serialize_booking(
    db: Session, b: Booking, prefetched_payments: Optional[list[TripPayment]] = None
) -> dict:
    payments = (
        prefetched_payments
        if prefetched_payments is not None
        else db.scalars(
            select(TripPayment)
            .where(TripPayment.booking_id == b.id)
            .order_by(TripPayment.payment_date.asc())
        ).all()
    )
    total_paid = sum((to_decimal(p.amount) for p in payments), Decimal("0.00"))
    trip = b.trip
    total_fare = to_decimal(trip.actual_trip_amount) if trip and trip.status == "Completed" else to_decimal(b.estimated_amount)
    remaining = max(total_fare - total_paid, Decimal("0.00"))

    return {
        "id": b.id,
        "booking_code": b.booking_code,
        "customer_id": b.customer_id,
        "customer_name": b.customer.name if b.customer else "-",
        "customer_phone": b.customer.phone if b.customer else "-",
        "vehicle_id": b.vehicle_id,
        "vehicle_label": f"{b.vehicle.registration_number} ({b.vehicle.vehicle_name})" if b.vehicle else None,
        "driver_id": b.driver_id,
        "driver_name": b.driver.full_name if b.driver else None,
        "pickup_location": b.pickup_location,
        "destination": b.destination,
        "pickup_datetime": b.pickup_datetime,
        "return_datetime": b.return_datetime,
        "trip_type": b.trip_type,
        "estimated_km": b.estimated_km,
        "estimated_amount": float(b.estimated_amount),
        "advance_received": float(b.advance_received),
        "total_paid": float(total_paid),
        "remaining_balance": float(remaining),
        "status": b.status,
        "notes": b.notes,
        "cancellation_reason": b.cancellation_reason,
        "created_at": b.created_at,
        "trip": (
            {
                "id": trip.id,
                "trip_code": trip.trip_code,
                "started_at": trip.started_at,
                "completed_at": trip.completed_at,
                "starting_km": trip.starting_km,
                "ending_km": trip.ending_km,
                "total_distance_km": trip.total_distance_km,
                "actual_trip_amount": float(trip.actual_trip_amount),
                "direct_expenses_total": float(trip.direct_expenses_total),
                "trip_contribution": float(trip.trip_contribution),
                "amount_received": float(trip.amount_received),
                "remaining_balance": float(trip.remaining_balance),
                "payment_status": trip.payment_status,
                "status": trip.status,
                "expenses": [
                    {
                        "id": e.id,
                        "category": e.category,
                        "description": e.description,
                        "amount": float(e.amount),
                    }
                    for e in trip.expenses
                ],
            }
            if trip
            else None
        ),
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


@router.get("/bookings")
def list_bookings(
    q: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    trip_type: Optional[str] = Query(default=None),
    vehicle_id: Optional[int] = Query(default=None),
    driver_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    key = f"bookings:list:{q or ''}:{status_filter or ''}:{trip_type or ''}:{vehicle_id or ''}:{driver_id or ''}"

    def _build():
        stmt = select(Booking).order_by(Booking.id.desc())
        if q:
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    Booking.booking_code.ilike(like),
                    Booking.pickup_location.ilike(like),
                    Booking.destination.ilike(like),
                )
            )
        if status_filter:
            stmt = stmt.where(Booking.status == status_filter)
        if trip_type:
            stmt = stmt.where(Booking.trip_type == trip_type)
        if vehicle_id:
            stmt = stmt.where(Booking.vehicle_id == vehicle_id)
        if driver_id:
            stmt = stmt.where(Booking.driver_id == driver_id)

        bookings = db.scalars(stmt).all()
        booking_ids = [b.id for b in bookings]
        payments_by_booking: dict[int, list[TripPayment]] = {}
        if booking_ids:
            all_payments = db.scalars(
                select(TripPayment)
                .where(TripPayment.booking_id.in_(booking_ids))
                .order_by(TripPayment.payment_date.asc())
            ).all()
            for p in all_payments:
                payments_by_booking.setdefault(p.booking_id, []).append(p)

        return [
            _serialize_booking(db, b, prefetched_payments=payments_by_booking.get(b.id, []))
            for b in bookings
        ]

    return cached_call(key, _build, ttl=25.0)


@router.post("/bookings", status_code=status.HTTP_201_CREATED)
def create_booking(
    payload: BookingCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    customer = db.get(Customer, payload.customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    if payload.trip_type not in TRIP_TYPES:
        raise HTTPException(status_code=400, detail="Invalid trip type")
    if payload.status not in BOOKING_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid booking status")

    _check_assignment_overlap(
        db,
        vehicle_id=payload.vehicle_id,
        driver_id=payload.driver_id,
        pickup_dt=payload.pickup_datetime,
        return_dt=payload.return_datetime,
    )

    resolved_status = payload.status
    if payload.vehicle_id and payload.driver_id and resolved_status in ("Pending", "Confirmed"):
        resolved_status = "Vehicle Assigned"

    booking = Booking(
        booking_code=generate_code(db, Booking, "booking_code", "BKG"),
        customer_id=customer.id,
        vehicle_id=payload.vehicle_id,
        driver_id=payload.driver_id,
        pickup_location=payload.pickup_location.strip(),
        destination=payload.destination.strip(),
        pickup_datetime=_as_utc(payload.pickup_datetime),
        return_datetime=_as_utc(payload.return_datetime),
        trip_type=payload.trip_type,
        estimated_km=payload.estimated_km,
        estimated_amount=to_decimal(payload.estimated_amount),
        advance_received=to_decimal(payload.advance_received),
        status=resolved_status,
        notes=payload.notes,
    )
    db.add(booking)
    db.flush()

    if payload.advance_received > Decimal("0.00"):
        adv_payment = TripPayment(
            payment_code=generate_code(db, TripPayment, "payment_code", "PAY"),
            booking_id=booking.id,
            trip_id=None,
            customer_id=customer.id,
            amount=to_decimal(payload.advance_received),
            is_advance=True,
            payment_date=datetime.now(timezone.utc),
            payment_method=payload.advance_payment_method,
            transaction_reference=payload.advance_reference,
            notes=f"Booking advance for {booking.booking_code}",
        )
        db.add(adv_payment)

    log_audit(
        db,
        user_id=owner.id,
        action="CREATE",
        entity_type="booking",
        entity_id=booking.id,
        summary=f"Created booking {booking.booking_code} for {customer.name}",
    )
    db.commit()
    db.refresh(booking)
    return _serialize_booking(db, booking)


@router.get("/bookings/{booking_id}")
def get_booking(
    booking_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_owner),
):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    return _serialize_booking(db, booking)


@router.put("/bookings/{booking_id}")
def update_booking(
    booking_id: int,
    payload: BookingUpdate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.status in ("Completed", "Cancelled"):
        raise HTTPException(
            status_code=400, detail=f"Cannot edit a {booking.status.lower()} booking"
        )

    data = payload.model_dump(exclude_unset=True)
    new_v = data.get("vehicle_id", booking.vehicle_id)
    new_d = data.get("driver_id", booking.driver_id)
    new_p = data.get("pickup_datetime", booking.pickup_datetime)
    new_r = data.get("return_datetime", booking.return_datetime)

    _check_assignment_overlap(
        db,
        vehicle_id=new_v,
        driver_id=new_d,
        pickup_dt=new_p,
        return_dt=new_r,
        exclude_booking_id=booking.id,
    )

    for k, v in data.items():
        if k in ("pickup_datetime", "return_datetime") and v is not None:
            setattr(booking, k, _as_utc(v))
        elif k == "estimated_amount" and v is not None:
            setattr(booking, k, to_decimal(v))
        else:
            setattr(booking, k, v)

    log_audit(
        db,
        user_id=owner.id,
        action="UPDATE",
        entity_type="booking",
        entity_id=booking.id,
        summary=f"Updated booking {booking.booking_code}",
    )
    db.commit()
    db.refresh(booking)
    return _serialize_booking(db, booking)


@router.post("/bookings/{booking_id}/assign")
def assign_booking(
    booking_id: int,
    payload: AssignBookingIn,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.status in ("Completed", "Cancelled"):
        raise HTTPException(status_code=400, detail="Cannot assign a completed or cancelled booking")

    _check_assignment_overlap(
        db,
        vehicle_id=payload.vehicle_id,
        driver_id=payload.driver_id,
        pickup_dt=booking.pickup_datetime,
        return_dt=booking.return_datetime,
        exclude_booking_id=booking.id,
    )

    booking.vehicle_id = payload.vehicle_id
    booking.driver_id = payload.driver_id
    if booking.status in ("Pending", "Confirmed"):
        booking.status = "Vehicle Assigned"

    log_audit(
        db,
        user_id=owner.id,
        action="ASSIGN",
        entity_type="booking",
        entity_id=booking.id,
        summary=f"Assigned vehicle #{payload.vehicle_id} & driver #{payload.driver_id} to {booking.booking_code}",
    )
    db.commit()
    db.refresh(booking)
    return _serialize_booking(db, booking)


@router.post("/bookings/{booking_id}/start")
def start_trip(
    booking_id: int,
    payload: StartTripIn,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    if not booking.vehicle_id or not booking.driver_id:
        raise HTTPException(
            status_code=400, detail="Assign both a vehicle and a driver before starting the trip"
        )
    if booking.status in ("In Progress", "Completed", "Cancelled"):
        raise HTTPException(status_code=400, detail=f"Booking is already {booking.status}")

    _check_assignment_overlap(
        db,
        vehicle_id=booking.vehicle_id,
        driver_id=booking.driver_id,
        pickup_dt=booking.pickup_datetime,
        return_dt=booking.return_datetime,
        exclude_booking_id=booking.id,
    )

    vehicle = db.get(Vehicle, booking.vehicle_id)
    start_km = payload.starting_km if payload.starting_km is not None else vehicle.current_odometer
    started_at = _as_utc(payload.started_at) if payload.started_at else datetime.now(timezone.utc)

    trip = Trip(
        trip_code=generate_code(db, Trip, "trip_code", "TRP"),
        booking_id=booking.id,
        customer_id=booking.customer_id,
        vehicle_id=booking.vehicle_id,
        driver_id=booking.driver_id,
        started_at=started_at,
        starting_km=start_km,
        actual_trip_amount=to_decimal(booking.estimated_amount),
        status="In Progress",
        notes=payload.notes,
    )
    db.add(trip)
    db.flush()

    # Link existing booking advances to the newly started trip
    existing_payments = db.scalars(
        select(TripPayment).where(TripPayment.booking_id == booking.id)
    ).all()
    received = Decimal("0.00")
    for p in existing_payments:
        p.trip_id = trip.id
        received += to_decimal(p.amount)

    trip.amount_received = received
    trip.remaining_balance = max(to_decimal(trip.actual_trip_amount) - received, Decimal("0.00"))
    if received <= Decimal("0.00"):
        trip.payment_status = "Unpaid"
    elif trip.remaining_balance > Decimal("0.00"):
        trip.payment_status = "Partially Paid"
    else:
        trip.payment_status = "Fully Paid"

    booking.status = "In Progress"
    vehicle.status = "Running"

    log_audit(
        db,
        user_id=owner.id,
        action="START_TRIP",
        entity_type="trip",
        entity_id=trip.id,
        summary=f"Started trip {trip.trip_code} for booking {booking.booking_code}",
    )
    db.commit()
    db.refresh(booking)
    return _serialize_booking(db, booking)


@router.post("/bookings/{booking_id}/complete")
def complete_trip(
    booking_id: int,
    payload: CompleteTripIn,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.status == "Cancelled":
        raise HTTPException(status_code=400, detail="Cannot complete a cancelled booking")
    if booking.status == "Completed":
        raise HTTPException(status_code=400, detail="Trip is already completed")
    if not booking.vehicle_id or not booking.driver_id:
        raise HTTPException(status_code=400, detail="Vehicle and driver must be assigned")
    if payload.ending_km < payload.starting_km:
        raise HTTPException(
            status_code=400, detail="Ending KM cannot be less than Starting KM"
        )

    vehicle = db.get(Vehicle, booking.vehicle_id)
    completed_at = _as_utc(payload.completed_at) if payload.completed_at else datetime.now(timezone.utc)

    trip = booking.trip
    if not trip:
        trip = Trip(
            trip_code=generate_code(db, Trip, "trip_code", "TRP"),
            booking_id=booking.id,
            customer_id=booking.customer_id,
            vehicle_id=booking.vehicle_id,
            driver_id=booking.driver_id,
            started_at=booking.pickup_datetime,
            starting_km=payload.starting_km,
            status="In Progress",
        )
        db.add(trip)
        db.flush()

    distance = payload.ending_km - payload.starting_km
    trip_amount = to_decimal(payload.actual_trip_amount)

    expense_items = [
        ("Fuel", to_decimal(payload.fuel_expenses), "Direct trip fuel expense"),
        ("Toll", to_decimal(payload.toll_expenses), "Toll charges"),
        ("Parking", to_decimal(payload.parking_expenses), "Parking charges"),
        ("Driver Allowance", to_decimal(payload.driver_allowance), "Driver trip allowance / batta"),
        ("Other", to_decimal(payload.other_expenses), "Other direct trip expenses"),
    ]
    direct_total = Decimal("0.00")
    for cat, amt, desc in expense_items:
        if amt > Decimal("0.00"):
            direct_total += amt
            db.add(
                TripExpense(
                    trip_id=trip.id,
                    category=cat,
                    description=desc,
                    amount=amt,
                )
            )

    if payload.customer_payment > Decimal("0.00"):
        db.add(
            TripPayment(
                payment_code=generate_code(db, TripPayment, "payment_code", "PAY"),
                trip_id=trip.id,
                booking_id=booking.id,
                customer_id=booking.customer_id,
                amount=to_decimal(payload.customer_payment),
                is_advance=False,
                payment_date=completed_at,
                payment_method=payload.payment_method,
                transaction_reference=payload.transaction_reference,
                notes=f"Payment at trip completion for {trip.trip_code}",
            )
        )
    db.flush()

    # Link all booking payments to trip and recalculate totals
    all_payments = db.scalars(
        select(TripPayment).where(TripPayment.booking_id == booking.id)
    ).all()
    received = Decimal("0.00")
    for p in all_payments:
        p.trip_id = trip.id
        received += to_decimal(p.amount)

    remaining = max(trip_amount - received, Decimal("0.00"))
    if received <= Decimal("0.00"):
        pay_status = "Unpaid"
    elif remaining > Decimal("0.00"):
        pay_status = "Partially Paid"
    else:
        pay_status = "Fully Paid"

    trip.starting_km = payload.starting_km
    trip.ending_km = payload.ending_km
    trip.total_distance_km = distance
    trip.actual_trip_amount = trip_amount
    trip.direct_expenses_total = direct_total
    trip.trip_contribution = trip_amount - direct_total
    trip.amount_received = received
    trip.remaining_balance = remaining
    trip.payment_status = pay_status
    trip.completed_at = completed_at
    trip.status = "Completed"
    trip.notes = payload.notes or trip.notes

    booking.status = "Completed"
    if vehicle:
        if payload.ending_km > vehicle.current_odometer:
            vehicle.current_odometer = payload.ending_km
        if vehicle.status == "Running":
            vehicle.status = "Available"

    log_audit(
        db,
        user_id=owner.id,
        action="COMPLETE_TRIP",
        entity_type="trip",
        entity_id=trip.id,
        summary=f"Completed trip {trip.trip_code}: {distance} km, Revenue INR {trip_amount}, Contribution INR {trip.trip_contribution}",
    )
    db.commit()
    db.refresh(booking)
    return _serialize_booking(db, booking)


@router.post("/bookings/{booking_id}/cancel")
def cancel_booking(
    booking_id: int,
    payload: CancelBookingIn,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    booking = db.get(Booking, booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.status == "Completed":
        raise HTTPException(status_code=400, detail="Cannot cancel an already completed trip")

    booking.status = "Cancelled"
    booking.cancellation_reason = payload.reason
    if booking.trip:
        booking.trip.status = "Cancelled"
    if booking.vehicle_id:
        v = db.get(Vehicle, booking.vehicle_id)
        if v and v.status == "Running":
            v.status = "Available"

    log_audit(
        db,
        user_id=owner.id,
        action="CANCEL",
        entity_type="booking",
        entity_id=booking.id,
        summary=f"Cancelled booking {booking.booking_code}",
    )
    db.commit()
    db.refresh(booking)
    return _serialize_booking(db, booking)


@router.get("/trips/{trip_id}/invoice")
def download_trip_invoice(
    trip_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_owner),
):
    trip = db.get(Trip, trip_id)
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")

    settings_map = {s.key: s.value for s in db.scalars(select(AppSetting)).all()}
    pdf_bytes = generate_trip_invoice_pdf(
        business_name=settings_map.get("business_name", "FleetPro Travels"),
        business_phone=settings_map.get("business_phone", ""),
        business_address=settings_map.get("business_address", ""),
        gst_number=settings_map.get("gst_number", ""),
        trip_data={
            "trip_code": trip.trip_code,
            "booking_code": trip.booking.booking_code if trip.booking else "-",
            "customer_name": trip.customer.name if trip.customer else "-",
            "customer_phone": trip.customer.phone if trip.customer else "-",
            "vehicle_label": f"{trip.vehicle.registration_number} ({trip.vehicle.vehicle_name})" if trip.vehicle else "-",
            "driver_name": trip.driver.full_name if trip.driver else "-",
            "pickup_location": trip.booking.pickup_location if trip.booking else "-",
            "destination": trip.booking.destination if trip.booking else "-",
            "trip_type": trip.booking.trip_type if trip.booking else "-",
            "total_distance_km": trip.total_distance_km,
            "starting_km": trip.starting_km,
            "ending_km": trip.ending_km,
            "actual_trip_amount": float(trip.actual_trip_amount),
            "amount_received": float(trip.amount_received),
            "remaining_balance": float(trip.remaining_balance),
            "payment_status": trip.payment_status,
        },
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="Invoice_{trip.trip_code}.pdf"'},
    )
