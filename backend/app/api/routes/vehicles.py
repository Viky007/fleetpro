from collections import defaultdict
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
from app.models.booking import Booking, Trip, TripExpense, TripPayment
from app.models.driver import Driver
from app.models.finance import BusinessExpense, FinancialAdjustment
from app.models.operations import FuelRecord, MaintenanceRecord
from app.models.user import User
from app.models.vehicle import Vehicle, VehicleDocument, VehicleFinance
from app.schemas.vehicle import (
    VEHICLE_STATUSES,
    VEHICLE_TYPES,
    VehicleCreate,
    VehicleDocumentOut,
    VehicleOut,
    VehicleUpdate,
)
from app.services.audit_service import log_audit
from app.services.code_generator import generate_code

router = APIRouter(prefix="/vehicles", tags=["Vehicles"])


def _upsert_finance(db: Session, vehicle: Vehicle, fin_data) -> None:
    if fin_data is None:
        return
    monthly_dep = fin_data.monthly_depreciation
    if monthly_dep is None:
        purchase_price = to_decimal(vehicle.purchase_price)
        salvage = to_decimal(fin_data.salvage_value)
        depreciable = max(purchase_price - salvage, Decimal("0.00"))
        months = max(fin_data.useful_life_years * 12, 1)
        monthly_dep = (depreciable / Decimal(months)).quantize(Decimal("0.01"))

    vf = vehicle.finance
    if not vf:
        vf = VehicleFinance(vehicle_id=vehicle.id)
        db.add(vf)

    vf.salvage_value = to_decimal(fin_data.salvage_value)
    vf.useful_life_years = fin_data.useful_life_years
    vf.monthly_depreciation = to_decimal(monthly_dep)
    vf.has_loan = fin_data.has_loan
    vf.loan_lender = fin_data.loan_lender
    vf.loan_principal_total = to_decimal(fin_data.loan_principal_total)
    vf.interest_rate_annual = to_decimal(fin_data.interest_rate_annual)
    vf.emi_amount = to_decimal(fin_data.emi_amount)
    vf.monthly_interest_component = to_decimal(fin_data.monthly_interest_component)
    vf.monthly_principal_component = to_decimal(fin_data.monthly_principal_component)
    vf.emi_due_day = fin_data.emi_due_day
    vf.loan_start_date = fin_data.loan_start_date
    vf.loan_end_date = fin_data.loan_end_date


@router.get("")
def list_vehicles(
    q: Optional[str] = Query(default=None),
    vehicle_type: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    key = f"vehicles:list:{q or ''}:{vehicle_type or ''}:{status_filter or ''}"

    def _build():
        stmt = select(Vehicle).order_by(Vehicle.id.desc())
        if q:
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    Vehicle.registration_number.ilike(like),
                    Vehicle.vehicle_name.ilike(like),
                    Vehicle.vehicle_code.ilike(like),
                    Vehicle.brand.ilike(like),
                    Vehicle.model.ilike(like),
                )
            )
        if vehicle_type:
            stmt = stmt.where(Vehicle.vehicle_type == vehicle_type)
        if status_filter:
            stmt = stmt.where(Vehicle.status == status_filter)

        vehicles = db.scalars(stmt).all()
        vehicle_ids = [v.id for v in vehicles]

        fuel_by_vid: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
        maint_by_vid: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))

        if vehicle_ids:
            for fr in db.scalars(select(FuelRecord).where(FuelRecord.vehicle_id.in_(vehicle_ids))).all():
                fuel_by_vid[fr.vehicle_id] += to_decimal(fr.total_amount)
            for mr in db.scalars(
                select(MaintenanceRecord).where(
                    MaintenanceRecord.vehicle_id.in_(vehicle_ids),
                    MaintenanceRecord.status != "Cancelled",
                )
            ).all():
                maint_by_vid[mr.vehicle_id] += to_decimal(mr.total_cost)

        results = []
        for v in vehicles:
            data = VehicleOut.model_validate(v).model_dump()
            f_cost = fuel_by_vid[v.id]
            m_cost = maint_by_vid[v.id]
            data["fuel_cost"] = float(f_cost)
            data["maintenance_cost"] = float(m_cost)
            data["total_expenses"] = float(f_cost + m_cost)
            results.append(data)
        return results

    return cached_call(key, _build, ttl=25.0)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_vehicle(
    payload: VehicleCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    reg = payload.registration_number.strip().upper()
    if db.scalar(select(Vehicle).where(Vehicle.registration_number == reg)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Vehicle with registration '{reg}' already exists",
        )
    if payload.vehicle_type not in VEHICLE_TYPES:
        raise HTTPException(status_code=400, detail="Invalid vehicle type")
    if payload.status not in VEHICLE_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid vehicle status")
    if payload.assigned_driver_id is not None:
        if not db.get(Driver, payload.assigned_driver_id):
            raise HTTPException(status_code=404, detail="Assigned driver not found")

    vehicle = Vehicle(
        vehicle_code=generate_code(db, Vehicle, "vehicle_code", "VEH"),
        registration_number=reg,
        vehicle_name=payload.vehicle_name.strip(),
        brand=payload.brand.strip(),
        model=payload.model.strip(),
        vehicle_type=payload.vehicle_type,
        manufacturing_year=payload.manufacturing_year,
        purchase_date=payload.purchase_date,
        purchase_price=to_decimal(payload.purchase_price),
        current_odometer=payload.current_odometer,
        assigned_driver_id=payload.assigned_driver_id,
        insurance_expiry=payload.insurance_expiry,
        fc_expiry=payload.fc_expiry,
        permit_expiry=payload.permit_expiry,
        puc_expiry=payload.puc_expiry,
        next_service_date=payload.next_service_date,
        next_service_km=payload.next_service_km,
        status=payload.status,
        notes=payload.notes,
    )
    db.add(vehicle)
    db.flush()

    if payload.finance is not None:
        _upsert_finance(db, vehicle, payload.finance)

    log_audit(
        db,
        user_id=owner.id,
        action="CREATE",
        entity_type="vehicle",
        entity_id=vehicle.id,
        summary=f"Registered vehicle {vehicle.vehicle_code} ({vehicle.registration_number})",
    )
    db.commit()
    db.refresh(vehicle)
    return VehicleOut.model_validate(vehicle)


@router.get("/{vehicle_id}")
def get_vehicle_details(
    vehicle_id: int,
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    vehicle = db.get(Vehicle, vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    fuel_history = db.scalars(
        select(FuelRecord).where(FuelRecord.vehicle_id == vehicle_id).order_by(FuelRecord.fuel_date.desc())
    ).all()
    maintenance_history = db.scalars(
        select(MaintenanceRecord)
        .where(MaintenanceRecord.vehicle_id == vehicle_id)
        .order_by(MaintenanceRecord.service_date.desc())
    ).all()
    docs = db.scalars(
        select(VehicleDocument)
        .where(VehicleDocument.vehicle_id == vehicle_id)
        .order_by(VehicleDocument.id.desc())
    ).all()

    fuel_cost = sum((to_decimal(f.total_amount) for f in fuel_history), Decimal("0.00"))
    maint_cost = sum(
        (to_decimal(m.total_cost) for m in maintenance_history if m.status != "Cancelled"),
        Decimal("0.00"),
    )

    return {
        "vehicle": VehicleOut.model_validate(vehicle),
        "expense_summary": {
            "fuel_cost": float(fuel_cost),
            "maintenance_cost": float(maint_cost),
            "total_expenses": float(fuel_cost + maint_cost),
        },
        "documents": [VehicleDocumentOut.model_validate(d) for d in docs],
        "fuel_history": [
            {
                "id": f.id,
                "fuel_code": f.fuel_code,
                "fuel_date": f.fuel_date,
                "fuel_type": f.fuel_type,
                "litres": float(f.litres),
                "price_per_litre": float(f.price_per_litre),
                "total_amount": float(f.total_amount),
                "odometer": f.odometer,
                "fuel_station": f.fuel_station,
            }
            for f in fuel_history
        ],
        "maintenance_history": [
            {
                "id": m.id,
                "maintenance_code": m.maintenance_code,
                "service_date": m.service_date,
                "category": m.category,
                "description": m.description,
                "garage_name": m.garage_name,
                "total_cost": float(m.total_cost),
                "status": m.status,
                "next_service_date": m.next_service_date,
                "next_service_km": m.next_service_km,
            }
            for m in maintenance_history
        ],
    }


@router.put("/{vehicle_id}", response_model=VehicleOut)
def update_vehicle(
    vehicle_id: int,
    payload: VehicleUpdate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    vehicle = db.get(Vehicle, vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    data = payload.model_dump(exclude_unset=True, exclude={"finance"})
    if "registration_number" in data and data["registration_number"]:
        reg = data["registration_number"].strip().upper()
        dup = db.scalar(
            select(Vehicle).where(Vehicle.registration_number == reg, Vehicle.id != vehicle_id)
        )
        if dup:
            raise HTTPException(status_code=409, detail=f"Registration '{reg}' already exists")
        data["registration_number"] = reg

    if "vehicle_type" in data and data["vehicle_type"] not in VEHICLE_TYPES:
        raise HTTPException(status_code=400, detail="Invalid vehicle type")
    if "status" in data and data["status"] not in VEHICLE_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid vehicle status")

    for k, val in data.items():
        if k == "purchase_price" and val is not None:
            setattr(vehicle, k, to_decimal(val))
        else:
            setattr(vehicle, k, val)

    if payload.finance is not None:
        _upsert_finance(db, vehicle, payload.finance)

    log_audit(
        db,
        user_id=owner.id,
        action="UPDATE",
        entity_type="vehicle",
        entity_id=vehicle.id,
        summary=f"Updated vehicle {vehicle.vehicle_code} ({vehicle.registration_number})",
    )
    db.commit()
    db.refresh(vehicle)
    return VehicleOut.model_validate(vehicle)


@router.post("/{vehicle_id}/deactivate", response_model=VehicleOut)
def deactivate_vehicle(
    vehicle_id: int,
    status_value: str = Query(default="Inactive"),
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    vehicle = db.get(Vehicle, vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    if status_value not in VEHICLE_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")

    vehicle.status = status_value
    log_audit(
        db,
        user_id=owner.id,
        action="STATUS_CHANGE",
        entity_type="vehicle",
        entity_id=vehicle.id,
        summary=f"Changed vehicle {vehicle.registration_number} status to {status_value}",
    )
    db.commit()
    db.refresh(vehicle)
    return VehicleOut.model_validate(vehicle)


@router.post("/{vehicle_id}/image", response_model=VehicleOut)
async def upload_vehicle_image(
    vehicle_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    vehicle = db.get(Vehicle, vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    rel_path, orig, _, _ = await save_upload_file(file, "vehicles")
    vehicle.image_path = rel_path
    log_audit(
        db,
        user_id=owner.id,
        action="UPLOAD_IMAGE",
        entity_type="vehicle",
        entity_id=vehicle.id,
        summary=f"Uploaded image '{orig}' for {vehicle.registration_number}",
    )
    db.commit()
    db.refresh(vehicle)
    return VehicleOut.model_validate(vehicle)


@router.post("/{vehicle_id}/documents", response_model=VehicleDocumentOut, status_code=201)
async def upload_vehicle_document(
    vehicle_id: int,
    document_type: str = Form(...),
    document_number: Optional[str] = Form(default=None),
    issue_date: Optional[date] = Form(default=None),
    expiry_date: Optional[date] = Form(default=None),
    notes: Optional[str] = Form(default=None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    vehicle = db.get(Vehicle, vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    rel_path, orig, _, _ = await save_upload_file(file, "vehicle_docs")
    doc = VehicleDocument(
        vehicle_id=vehicle.id,
        document_type=document_type.strip(),
        document_number=document_number,
        issue_date=issue_date,
        expiry_date=expiry_date,
        file_path=rel_path,
        original_filename=orig,
        notes=notes,
    )
    db.add(doc)

    # Sync expiry date on vehicle record if matching document type
    doc_lower = document_type.strip().lower()
    if expiry_date:
        if "insurance" in doc_lower:
            vehicle.insurance_expiry = expiry_date
        elif doc_lower in ("fc", "fitness", "fitness certificate"):
            vehicle.fc_expiry = expiry_date
        elif "permit" in doc_lower:
            vehicle.permit_expiry = expiry_date
        elif "puc" in doc_lower or "pollution" in doc_lower:
            vehicle.puc_expiry = expiry_date

    log_audit(
        db,
        user_id=owner.id,
        action="UPLOAD_DOCUMENT",
        entity_type="vehicle_document",
        entity_id=vehicle.id,
        summary=f"Uploaded {document_type} document for {vehicle.registration_number}",
    )
    db.commit()
    db.refresh(doc)
    return VehicleDocumentOut.model_validate(doc)


@router.delete("/{vehicle_id}/documents/{doc_id}")
def delete_vehicle_document(
    vehicle_id: int,
    doc_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    doc = db.scalar(
        select(VehicleDocument).where(
            VehicleDocument.id == doc_id, VehicleDocument.vehicle_id == vehicle_id
        )
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    db.delete(doc)
    log_audit(
        db,
        user_id=owner.id,
        action="DELETE_DOCUMENT",
        entity_type="vehicle_document",
        entity_id=doc_id,
        summary=f"Deleted vehicle document '{doc.original_filename}'",
    )
    db.commit()
    return {"message": "Document deleted"}


@router.delete("/{vehicle_id}")
def delete_vehicle(
    vehicle_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    vehicle = db.get(Vehicle, vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    # 1. Clear fuel_record_id links and delete fuel records for this vehicle
    fuel_records = db.scalars(select(FuelRecord).where(FuelRecord.vehicle_id == vehicle_id)).all()
    fuel_ids = [f.id for f in fuel_records]
    if fuel_ids:
        linked_texps = db.scalars(
            select(TripExpense).where(TripExpense.fuel_record_id.in_(fuel_ids))
        ).all()
        for te in linked_texps:
            te.fuel_record_id = None
        for fr in fuel_records:
            db.delete(fr)

    # 2. Delete maintenance records for this vehicle
    maint_records = db.scalars(
        select(MaintenanceRecord).where(MaintenanceRecord.vehicle_id == vehicle_id)
    ).all()
    for mr in maint_records:
        db.delete(mr)

    # 3. Delete trips and bookings linked to this vehicle (including payments & trip expenses)
    trips = db.scalars(select(Trip).where(Trip.vehicle_id == vehicle_id)).all()
    trip_ids = [t.id for t in trips]
    if trip_ids:
        for fr in db.scalars(select(FuelRecord).where(FuelRecord.trip_id.in_(trip_ids))).all():
            fr.trip_id = None
        for t in trips:
            db.delete(t)
        db.flush()

    bookings = db.scalars(select(Booking).where(Booking.vehicle_id == vehicle_id)).all()
    booking_ids = [b.id for b in bookings]
    if booking_ids:
        booking_payments = db.scalars(
            select(TripPayment).where(TripPayment.booking_id.in_(booking_ids))
        ).all()
        for bp in booking_payments:
            db.delete(bp)
        for b in bookings:
            db.delete(b)

    # 4. Unlink general business expenses & financial adjustments so business ledger stays intact
    for be in db.scalars(select(BusinessExpense).where(BusinessExpense.vehicle_id == vehicle_id)).all():
        be.vehicle_id = None
    for adj in db.scalars(
        select(FinancialAdjustment).where(FinancialAdjustment.vehicle_id == vehicle_id)
    ).all():
        adj.vehicle_id = None

    db.flush()

    summary = (
        f"Deleted vehicle {vehicle.vehicle_code} ({vehicle.registration_number}) "
        f"[bookings={len(bookings)}, trips={len(trips)}, fuel={len(fuel_records)}, maintenance={len(maint_records)}]"
    )
    db.delete(vehicle)
    log_audit(
        db,
        user_id=owner.id,
        action="DELETE",
        entity_type="vehicle",
        entity_id=vehicle_id,
        summary=summary,
    )
    db.commit()
    return {"message": "Vehicle and linked vehicle records deleted successfully"}
