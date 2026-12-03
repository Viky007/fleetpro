from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.core.cache import cached_call
from app.core.database import get_db, get_read_db
from app.core.storage import save_upload_file
from app.models.base import to_decimal
from app.models.operations import MaintenanceItem, MaintenanceRecord
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.operations import MaintenanceCreate, MaintenanceUpdate
from app.services.audit_service import log_audit
from app.services.code_generator import generate_code

router = APIRouter(prefix="/maintenance", tags=["Maintenance"])


@router.get("")
def list_maintenance_records(
    vehicle_id: Optional[int] = Query(default=None),
    category: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    key = f"maintenance:list:{vehicle_id or ''}:{category or ''}:{status_filter or ''}"

    def _build():
        stmt = select(MaintenanceRecord).order_by(
            MaintenanceRecord.service_date.desc(), MaintenanceRecord.id.desc()
        )
        if vehicle_id:
            stmt = stmt.where(MaintenanceRecord.vehicle_id == vehicle_id)
        if category:
            stmt = stmt.where(MaintenanceRecord.category == category)
        if status_filter:
            stmt = stmt.where(MaintenanceRecord.status == status_filter)

        records = db.scalars(stmt).all()

        by_vehicle = defaultdict(lambda: Decimal("0.00"))
        by_month = defaultdict(lambda: Decimal("0.00"))
        for r in records:
            if r.status != "Cancelled":
                by_vehicle[r.vehicle.registration_number if r.vehicle else str(r.vehicle_id)] += to_decimal(
                    r.total_cost
                )
                by_month[r.service_date.strftime("%Y-%m")] += to_decimal(r.total_cost)

        return {
            "records": [
                {
                    "id": r.id,
                    "maintenance_code": r.maintenance_code,
                    "vehicle_id": r.vehicle_id,
                    "vehicle_label": f"{r.vehicle.registration_number} ({r.vehicle.vehicle_name})" if r.vehicle else "-",
                    "service_date": r.service_date,
                    "odometer": r.odometer,
                    "category": r.category,
                    "description": r.description,
                    "garage_name": r.garage_name,
                    "labour_cost": float(r.labour_cost),
                    "parts_cost": float(r.parts_cost),
                    "other_cost": float(r.other_cost),
                    "total_cost": float(r.total_cost),
                    "next_service_date": r.next_service_date,
                    "next_service_km": r.next_service_km,
                    "status": r.status,
                    "receipt_path": r.receipt_path,
                    "items": [
                        {
                            "id": it.id,
                            "item_name": it.item_name,
                            "quantity": float(it.quantity),
                            "unit_cost": float(it.unit_cost),
                            "total_cost": float(it.total_cost),
                        }
                        for it in r.items
                    ],
                }
                for r in records
            ],
            "summary": {
                "total_cost": float(sum((to_decimal(r.total_cost) for r in records if r.status != "Cancelled"), Decimal("0.00"))),
                "by_vehicle": [{"vehicle": k, "total": float(v)} for k, v in by_vehicle.items()],
                "by_month": [{"month": k, "total": float(v)} for k, v in sorted(by_month.items())],
            },
        }

    return cached_call(key, _build, ttl=25.0)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_maintenance_record(
    payload: MaintenanceCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    vehicle = db.get(Vehicle, payload.vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    items_total = Decimal("0.00")
    item_models = []
    for it in payload.items:
        line_total = (to_decimal(it.quantity) * to_decimal(it.unit_cost)).quantize(Decimal("0.01"))
        items_total += line_total
        item_models.append(
            MaintenanceItem(
                item_name=it.item_name.strip(),
                quantity=to_decimal(it.quantity),
                unit_cost=to_decimal(it.unit_cost),
                total_cost=line_total,
            )
        )

    parts_cost = to_decimal(payload.parts_cost)
    if parts_cost == Decimal("0.00") and items_total > Decimal("0.00"):
        parts_cost = items_total

    labour = to_decimal(payload.labour_cost)
    other = to_decimal(payload.other_cost)
    total_cost = labour + parts_cost + other

    rec = MaintenanceRecord(
        maintenance_code=generate_code(db, MaintenanceRecord, "maintenance_code", "MNT"),
        vehicle_id=vehicle.id,
        service_date=payload.service_date,
        odometer=payload.odometer,
        category=payload.category,
        description=payload.description.strip(),
        garage_name=payload.garage_name,
        labour_cost=labour,
        parts_cost=parts_cost,
        other_cost=other,
        total_cost=total_cost,
        next_service_date=payload.next_service_date,
        next_service_km=payload.next_service_km,
        status=payload.status,
    )
    db.add(rec)
    db.flush()

    for m in item_models:
        m.maintenance_id = rec.id
        db.add(m)

    if payload.odometer > vehicle.current_odometer:
        vehicle.current_odometer = payload.odometer
    if payload.next_service_date:
        vehicle.next_service_date = payload.next_service_date
    if payload.next_service_km:
        vehicle.next_service_km = payload.next_service_km

    if payload.mark_vehicle_under_maintenance and payload.status != "Completed":
        vehicle.status = "Under Maintenance"

    log_audit(
        db,
        user_id=owner.id,
        action="CREATE",
        entity_type="maintenance_record",
        entity_id=rec.id,
        summary=f"Logged maintenance {rec.maintenance_code} (INR {rec.total_cost}) for {vehicle.registration_number}",
    )
    db.commit()
    return {"id": rec.id, "maintenance_code": rec.maintenance_code, "total_cost": float(rec.total_cost)}


@router.put("/{maintenance_id}")
def update_maintenance_record(
    maintenance_id: int,
    payload: MaintenanceUpdate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    rec = db.get(MaintenanceRecord, maintenance_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Maintenance record not found")

    data = payload.model_dump(
        exclude_unset=True,
        exclude={"mark_vehicle_available", "mark_vehicle_under_maintenance", "items"},
    )
    for k, v in data.items():
        if k in ("labour_cost", "parts_cost", "other_cost") and v is not None:
            setattr(rec, k, to_decimal(v))
        else:
            setattr(rec, k, v)

    if payload.items is not None:
        for old in list(rec.items):
            db.delete(old)
        items_total = Decimal("0.00")
        for it in payload.items:
            line_total = (to_decimal(it.quantity) * to_decimal(it.unit_cost)).quantize(Decimal("0.01"))
            items_total += line_total
            db.add(
                MaintenanceItem(
                    maintenance_id=rec.id,
                    item_name=it.item_name.strip(),
                    quantity=to_decimal(it.quantity),
                    unit_cost=to_decimal(it.unit_cost),
                    total_cost=line_total,
                )
            )
        if rec.parts_cost == Decimal("0.00") and items_total > Decimal("0.00"):
            rec.parts_cost = items_total

    rec.total_cost = to_decimal(rec.labour_cost) + to_decimal(rec.parts_cost) + to_decimal(rec.other_cost)

    vehicle = db.get(Vehicle, rec.vehicle_id)
    if vehicle:
        if rec.next_service_date:
            vehicle.next_service_date = rec.next_service_date
        if rec.next_service_km:
            vehicle.next_service_km = rec.next_service_km
        if payload.mark_vehicle_available or rec.status == "Completed":
            if payload.mark_vehicle_available and vehicle.status == "Under Maintenance":
                vehicle.status = "Available"
        elif payload.mark_vehicle_under_maintenance:
            vehicle.status = "Under Maintenance"

    log_audit(
        db,
        user_id=owner.id,
        action="UPDATE",
        entity_type="maintenance_record",
        entity_id=rec.id,
        summary=f"Updated maintenance {rec.maintenance_code} (status: {rec.status})",
    )
    db.commit()
    return {"id": rec.id, "maintenance_code": rec.maintenance_code, "total_cost": float(rec.total_cost)}


@router.post("/{maintenance_id}/receipt")
async def upload_maintenance_receipt(
    maintenance_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    rec = db.get(MaintenanceRecord, maintenance_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Maintenance record not found")
    rel_path, orig, _, _ = await save_upload_file(file, "maintenance_receipts")
    rec.receipt_path = rel_path
    log_audit(
        db,
        user_id=owner.id,
        action="UPLOAD_RECEIPT",
        entity_type="maintenance_record",
        entity_id=rec.id,
        summary=f"Uploaded receipt '{orig}' for {rec.maintenance_code}",
    )
    db.commit()
    return {"receipt_path": rel_path}
