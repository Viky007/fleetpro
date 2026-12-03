from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.core.cache import cached_call
from app.core.database import get_db, get_read_db
from app.core.storage import save_upload_file
from app.models.base import to_decimal
from app.models.booking import Booking, Trip
from app.models.driver import Driver, DriverDocument
from app.models.finance import DriverAdvance, DriverSalaryPayment, DriverSalaryRecord
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.driver import (
    DRIVER_STATUSES,
    SALARY_TYPES,
    DriverCreate,
    DriverDocumentOut,
    DriverOut,
    DriverUpdate,
)
from app.services.audit_service import log_audit
from app.services.code_generator import generate_code

router = APIRouter(prefix="/drivers", tags=["Drivers"])


@router.get("")
def list_drivers(
    q: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    salary_type: Optional[str] = Query(default=None),
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    key = f"drivers:list:{q or ''}:{status_filter or ''}:{salary_type or ''}"

    def _build():
        stmt = select(Driver).order_by(Driver.id.desc())
        if q:
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    Driver.full_name.ilike(like),
                    Driver.phone.ilike(like),
                    Driver.driver_code.ilike(like),
                    Driver.licence_number.ilike(like),
                )
            )
        if status_filter:
            stmt = stmt.where(Driver.status == status_filter)
        if salary_type:
            stmt = stmt.where(Driver.salary_type == salary_type)

        drivers = db.scalars(stmt).all()
        vehicles = db.scalars(select(Vehicle).where(Vehicle.assigned_driver_id.isnot(None))).all()
        vehicle_by_driver = {v.assigned_driver_id: v for v in vehicles}

        driver_ids = [d.id for d in drivers]
        salaries_by_driver: dict[int, list[DriverSalaryRecord]] = {}
        if driver_ids:
            all_salaries = db.scalars(
                select(DriverSalaryRecord).where(DriverSalaryRecord.driver_id.in_(driver_ids))
            ).all()
            for s in all_salaries:
                salaries_by_driver.setdefault(s.driver_id, []).append(s)

        results = []
        for d in drivers:
            data = DriverOut.model_validate(d).model_dump()
            v = vehicle_by_driver.get(d.id)
            data["assigned_vehicle"] = (
                {
                    "id": v.id,
                    "vehicle_code": v.vehicle_code,
                    "registration_number": v.registration_number,
                    "vehicle_name": v.vehicle_name,
                }
                if v
                else None
            )
            salaries = salaries_by_driver.get(d.id, [])
            data["total_earned"] = float(sum((to_decimal(s.gross_earned) for s in salaries), Decimal("0.00")))
            data["total_paid"] = float(sum((to_decimal(s.paid_amount) for s in salaries), Decimal("0.00")))
            data["salary_pending"] = float(sum((to_decimal(s.pending_amount) for s in salaries), Decimal("0.00")))
            results.append(data)
        return results

    return cached_call(key, _build, ttl=25.0)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_driver(
    payload: DriverCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    phone = payload.phone.strip()
    licence = payload.licence_number.strip().upper()

    if db.scalar(select(Driver).where(Driver.phone == phone)):
        raise HTTPException(status_code=409, detail=f"Driver with phone '{phone}' already exists")
    if db.scalar(select(Driver).where(Driver.licence_number == licence)):
        raise HTTPException(
            status_code=409, detail=f"Driver with licence '{licence}' already exists"
        )
    if payload.salary_type not in SALARY_TYPES:
        raise HTTPException(status_code=400, detail="Invalid salary type")
    if payload.status not in DRIVER_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid driver status")

    driver = Driver(
        driver_code=generate_code(db, Driver, "driver_code", "DRV"),
        full_name=payload.full_name.strip(),
        phone=phone,
        address=payload.address,
        licence_number=licence,
        licence_expiry_date=payload.licence_expiry_date,
        joining_date=payload.joining_date,
        salary_type=payload.salary_type,
        base_salary=to_decimal(payload.base_salary),
        daily_rate=to_decimal(payload.daily_rate),
        per_trip_rate=to_decimal(payload.per_trip_rate),
        emergency_contact=payload.emergency_contact,
        status=payload.status,
        notes=payload.notes,
    )
    db.add(driver)
    db.flush()

    if payload.assigned_vehicle_id is not None:
        vehicle = db.get(Vehicle, payload.assigned_vehicle_id)
        if not vehicle:
            raise HTTPException(status_code=404, detail="Assigned vehicle not found")
        vehicle.assigned_driver_id = driver.id

    log_audit(
        db,
        user_id=owner.id,
        action="CREATE",
        entity_type="driver",
        entity_id=driver.id,
        summary=f"Registered driver {driver.driver_code} ({driver.full_name})",
    )
    db.commit()
    db.refresh(driver)
    return DriverOut.model_validate(driver)


@router.get("/{driver_id}")
def get_driver_details(
    driver_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_owner),
):
    driver = db.get(Driver, driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")

    assigned_vehicle = db.scalar(select(Vehicle).where(Vehicle.assigned_driver_id == driver_id))
    trips = db.scalars(
        select(Trip)
        .where(Trip.driver_id == driver_id, Trip.status == "Completed")
        .order_by(Trip.completed_at.desc())
    ).all()
    salaries = db.scalars(
        select(DriverSalaryRecord)
        .where(DriverSalaryRecord.driver_id == driver_id)
        .order_by(DriverSalaryRecord.salary_month.desc())
    ).all()
    advances = db.scalars(
        select(DriverAdvance)
        .where(DriverAdvance.driver_id == driver_id)
        .order_by(DriverAdvance.advance_date.desc())
    ).all()
    payments = db.scalars(
        select(DriverSalaryPayment)
        .where(DriverSalaryPayment.driver_id == driver_id)
        .order_by(DriverSalaryPayment.payment_date.desc())
    ).all()
    docs = db.scalars(
        select(DriverDocument)
        .where(DriverDocument.driver_id == driver_id)
        .order_by(DriverDocument.id.desc())
    ).all()

    total_earnings = sum((to_decimal(s.gross_earned) for s in salaries), Decimal("0.00"))
    total_paid = sum((to_decimal(s.paid_amount) for s in salaries), Decimal("0.00"))
    salary_pending = sum((to_decimal(s.pending_amount) for s in salaries), Decimal("0.00"))
    unadjusted_advances = sum((to_decimal(a.remaining_amount) for a in advances), Decimal("0.00"))

    return {
        "driver": DriverOut.model_validate(driver),
        "assigned_vehicle": (
            {
                "id": assigned_vehicle.id,
                "vehicle_code": assigned_vehicle.vehicle_code,
                "registration_number": assigned_vehicle.registration_number,
                "vehicle_name": assigned_vehicle.vehicle_name,
            }
            if assigned_vehicle
            else None
        ),
        "summary": {
            "completed_trips": len(trips),
            "total_earnings": float(total_earnings),
            "total_paid_salary": float(total_paid),
            "salary_pending": float(salary_pending),
            "unadjusted_advances": float(unadjusted_advances),
        },
        "completed_trips": [
            {
                "id": t.id,
                "trip_code": t.trip_code,
                "vehicle": t.vehicle.registration_number if t.vehicle else "-",
                "customer": t.customer.name if t.customer else "-",
                "route": f"{t.booking.pickup_location} -> {t.booking.destination}" if t.booking else "-",
                "total_distance_km": t.total_distance_km,
                "actual_trip_amount": float(t.actual_trip_amount),
                "completed_at": t.completed_at,
            }
            for t in trips
        ],
        "advances": [
            {
                "id": a.id,
                "advance_code": a.advance_code,
                "advance_date": a.advance_date,
                "amount": float(a.amount),
                "adjusted_amount": float(a.adjusted_amount),
                "remaining_amount": float(a.remaining_amount),
                "payment_method": a.payment_method,
                "notes": a.notes,
            }
            for a in advances
        ],
        "payment_history": [
            {
                "id": p.id,
                "payment_code": p.payment_code,
                "salary_month": p.salary_record.salary_month if p.salary_record else "-",
                "amount": float(p.amount),
                "payment_date": p.payment_date,
                "payment_method": p.payment_method,
                "transaction_reference": p.transaction_reference,
                "notes": p.notes,
            }
            for p in payments
        ],
        "documents": [DriverDocumentOut.model_validate(doc) for doc in docs],
    }


@router.put("/{driver_id}", response_model=DriverOut)
def update_driver(
    driver_id: int,
    payload: DriverUpdate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    driver = db.get(Driver, driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")

    data = payload.model_dump(exclude_unset=True, exclude={"assigned_vehicle_id"})
    if "phone" in data and data["phone"]:
        phone = data["phone"].strip()
        if db.scalar(select(Driver).where(Driver.phone == phone, Driver.id != driver_id)):
            raise HTTPException(status_code=409, detail="Phone number already assigned to another driver")
        data["phone"] = phone
    if "licence_number" in data and data["licence_number"]:
        lic = data["licence_number"].strip().upper()
        if db.scalar(select(Driver).where(Driver.licence_number == lic, Driver.id != driver_id)):
            raise HTTPException(status_code=409, detail="Licence number already exists")
        data["licence_number"] = lic
    if "salary_type" in data and data["salary_type"] not in SALARY_TYPES:
        raise HTTPException(status_code=400, detail="Invalid salary type")
    if "status" in data and data["status"] not in DRIVER_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")

    for k, v in data.items():
        if k in ("base_salary", "daily_rate", "per_trip_rate") and v is not None:
            setattr(driver, k, to_decimal(v))
        else:
            setattr(driver, k, v)

    if "assigned_vehicle_id" in payload.model_fields_set:
        # Clear previous vehicle assignment if changing
        prev_vehicles = db.scalars(select(Vehicle).where(Vehicle.assigned_driver_id == driver_id)).all()
        for pv in prev_vehicles:
            pv.assigned_driver_id = None
        if payload.assigned_vehicle_id is not None:
            vehicle = db.get(Vehicle, payload.assigned_vehicle_id)
            if not vehicle:
                raise HTTPException(status_code=404, detail="Assigned vehicle not found")
            vehicle.assigned_driver_id = driver.id

    log_audit(
        db,
        user_id=owner.id,
        action="UPDATE",
        entity_type="driver",
        entity_id=driver.id,
        summary=f"Updated driver {driver.driver_code} ({driver.full_name})",
    )
    db.commit()
    db.refresh(driver)
    return DriverOut.model_validate(driver)


@router.post("/{driver_id}/id-proof", response_model=DriverOut)
async def upload_driver_id_proof(
    driver_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    driver = db.get(Driver, driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")
    rel_path, orig, _, _ = await save_upload_file(file, "driver_docs")
    driver.id_proof_path = rel_path
    doc = DriverDocument(
        driver_id=driver.id,
        document_type="ID Proof",
        file_path=rel_path,
        original_filename=orig,
    )
    db.add(doc)
    log_audit(
        db,
        user_id=owner.id,
        action="UPLOAD_ID_PROOF",
        entity_type="driver",
        entity_id=driver.id,
        summary=f"Uploaded ID proof for driver {driver.full_name}",
    )
    db.commit()
    db.refresh(driver)
    return DriverOut.model_validate(driver)


@router.post("/{driver_id}/documents", response_model=DriverDocumentOut, status_code=201)
async def upload_driver_document(
    driver_id: int,
    document_type: str = Form(...),
    document_number: Optional[str] = Form(default=None),
    expiry_date: Optional[date] = Form(default=None),
    notes: Optional[str] = Form(default=None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    driver = db.get(Driver, driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")
    rel_path, orig, _, _ = await save_upload_file(file, "driver_docs")
    doc = DriverDocument(
        driver_id=driver.id,
        document_type=document_type.strip(),
        document_number=document_number,
        expiry_date=expiry_date,
        file_path=rel_path,
        original_filename=orig,
        notes=notes,
    )
    db.add(doc)
    if "id" in document_type.lower() and not driver.id_proof_path:
        driver.id_proof_path = rel_path
    log_audit(
        db,
        user_id=owner.id,
        action="UPLOAD_DOCUMENT",
        entity_type="driver_document",
        entity_id=driver.id,
        summary=f"Uploaded {document_type} for driver {driver.full_name}",
    )
    db.commit()
    db.refresh(doc)
    return DriverDocumentOut.model_validate(doc)


@router.post("/{driver_id}/deactivate", response_model=DriverOut)
def deactivate_driver(
    driver_id: int,
    status_value: str = Query(default="Inactive"),
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    driver = db.get(Driver, driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")
    if status_value not in DRIVER_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid driver status")

    driver.status = status_value
    if status_value == "Inactive":
        assigned_vehicles = db.scalars(
            select(Vehicle).where(Vehicle.assigned_driver_id == driver_id)
        ).all()
        for v in assigned_vehicles:
            v.assigned_driver_id = None

    log_audit(
        db,
        user_id=owner.id,
        action="STATUS_CHANGE",
        entity_type="driver",
        entity_id=driver.id,
        summary=f"Changed driver {driver.full_name} ({driver.driver_code}) status to {status_value}",
    )
    db.commit()
    db.refresh(driver)
    return DriverOut.model_validate(driver)


@router.delete("/{driver_id}")
def delete_driver(
    driver_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    driver = db.get(Driver, driver_id)
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")

    has_booking = db.scalar(select(Booking.id).where(Booking.driver_id == driver_id))
    has_trip = db.scalar(select(Trip.id).where(Trip.driver_id == driver_id))
    has_salary = db.scalar(
        select(DriverSalaryRecord.id).where(DriverSalaryRecord.driver_id == driver_id)
    )
    has_advance = db.scalar(select(DriverAdvance.id).where(DriverAdvance.driver_id == driver_id))

    if has_booking or has_trip or has_salary or has_advance:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Driver has trip, booking, or salary history and cannot be permanently deleted. Mark them Inactive instead.",
        )

    assigned_vehicles = db.scalars(
        select(Vehicle).where(Vehicle.assigned_driver_id == driver_id)
    ).all()
    for v in assigned_vehicles:
        v.assigned_driver_id = None

    summary = f"Deleted driver {driver.driver_code} ({driver.full_name})"
    db.delete(driver)
    log_audit(
        db,
        user_id=owner.id,
        action="DELETE",
        entity_type="driver",
        entity_id=driver_id,
        summary=summary,
    )
    db.commit()
    return {"message": "Driver removed successfully"}
