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
from app.models.booking import Trip
from app.models.driver import Driver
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
from app.services.pnl_service import compute_pnl_summary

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
        pnl = compute_pnl_summary(db, date(2000, 1, 1), date.today())
        by_vid = {item["vehicle_id"]: item for item in pnl["vehicle_breakdown"]}

        results = []
        for v in vehicles:
            data = VehicleOut.model_validate(v).model_dump()
            metrics = by_vid.get(v.id, {})
            data["total_revenue"] = metrics.get("revenue", 0.0)
            data["total_expenses"] = metrics.get("total_expenses", 0.0)
            data["total_profit"] = metrics.get("profit", 0.0)
            data["trips_count"] = metrics.get("trips_count", 0)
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
    db: Session = Depends(get_db),
    _: User = Depends(get_current_owner),
):
    vehicle = db.get(Vehicle, vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    pnl = compute_pnl_summary(db, date(2000, 1, 1), date.today(), vehicle_id=vehicle_id)
    v_metrics = pnl["vehicle_breakdown"][0] if pnl["vehicle_breakdown"] else {}

    trips = db.scalars(
        select(Trip).where(Trip.vehicle_id == vehicle_id).order_by(Trip.id.desc())
    ).all()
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

    return {
        "vehicle": VehicleOut.model_validate(vehicle),
        "financial_summary": {
            "total_revenue": v_metrics.get("revenue", 0.0),
            "fuel_cost": v_metrics.get("fuel_cost", 0.0),
            "maintenance_cost": v_metrics.get("maintenance_cost", 0.0),
            "direct_trip_expenses": v_metrics.get("direct_trip_expenses", 0.0),
            "other_vehicle_expenses": v_metrics.get("other_vehicle_expenses", 0.0),
            "depreciation": v_metrics.get("depreciation", 0.0),
            "total_operating_expenses": v_metrics.get("total_expenses", 0.0),
            "total_profit": v_metrics.get("profit", 0.0),
            "completed_trips": v_metrics.get("trips_count", 0),
        },
        "documents": [VehicleDocumentOut.model_validate(d) for d in docs],
        "trip_history": [
            {
                "id": t.id,
                "trip_code": t.trip_code,
                "customer_name": t.customer.name if t.customer else "-",
                "driver_name": t.driver.full_name if t.driver else "-",
                "route": f"{t.booking.pickup_location} -> {t.booking.destination}" if t.booking else "-",
                "total_distance_km": t.total_distance_km,
                "actual_trip_amount": float(t.actual_trip_amount),
                "direct_expenses_total": float(t.direct_expenses_total),
                "trip_contribution": float(t.trip_contribution),
                "status": t.status,
                "completed_at": t.completed_at,
                "started_at": t.started_at,
            }
            for t in trips
        ],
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
