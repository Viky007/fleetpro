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
from app.models.booking import Trip, TripExpense
from app.models.operations import FuelRecord
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.operations import FuelRecordCreate, FuelRecordUpdate
from app.services.audit_service import log_audit
from app.services.code_generator import generate_code

router = APIRouter(prefix="/fuel", tags=["Fuel Management"])


@router.get("")
def list_fuel_records(
    vehicle_id: Optional[int] = Query(default=None),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    key = f"fuel:list:{vehicle_id or ''}:{start_date or ''}:{end_date or ''}"

    def _build():
        stmt = select(FuelRecord).order_by(FuelRecord.fuel_date.desc(), FuelRecord.id.desc())
        if vehicle_id:
            stmt = stmt.where(FuelRecord.vehicle_id == vehicle_id)
        if start_date:
            stmt = stmt.where(FuelRecord.fuel_date >= start_date)
        if end_date:
            stmt = stmt.where(FuelRecord.fuel_date <= end_date)
        records = db.scalars(stmt).all()

        by_vehicle_recs = defaultdict(list)
        for r in records:
            by_vehicle_recs[r.vehicle_id].append(r)

        total_litres = sum((to_decimal(r.litres) for r in records), Decimal("0.00"))
        total_amount = sum((to_decimal(r.total_amount) for r in records), Decimal("0.00"))
        total_distance = 0
        vehicle_wise = []

        missing_dist_vids = [
            vid for vid, recs in by_vehicle_recs.items()
            if len(recs) < 2 or max(x.odometer for x in recs) - min(x.odometer for x in recs) <= 0
        ]
        trips_dist_by_vid: dict[int, int] = defaultdict(int)
        if missing_dist_vids:
            for t in db.scalars(
                select(Trip).where(Trip.vehicle_id.in_(missing_dist_vids), Trip.status == "Completed")
            ).all():
                trips_dist_by_vid[t.vehicle_id] += t.total_distance_km

        for vid, v_recs in by_vehicle_recs.items():
            ordered = sorted(v_recs, key=lambda x: (x.odometer, x.fuel_date, x.id))
            v_litres = sum((to_decimal(x.litres) for x in ordered), Decimal("0.00"))
            v_cost = sum((to_decimal(x.total_amount) for x in ordered), Decimal("0.00"))
            v_dist = (ordered[-1].odometer - ordered[0].odometer) if len(ordered) >= 2 else 0
            if v_dist <= 0:
                v_dist = trips_dist_by_vid.get(vid, 0)
            total_distance += max(v_dist, 0)
            avg_mileage = round(v_dist / float(v_litres), 2) if v_litres > 0 and v_dist > 0 else 0.0
            cost_per_km = round(float(v_cost) / v_dist, 2) if v_dist > 0 else 0.0
            v_obj = ordered[0].vehicle
            vehicle_wise.append(
                {
                    "vehicle_id": vid,
                    "registration_number": v_obj.registration_number if v_obj else str(vid),
                    "vehicle_name": v_obj.vehicle_name if v_obj else "-",
                    "total_litres": float(v_litres),
                    "total_cost": float(v_cost),
                    "distance_km": v_dist,
                    "average_mileage": avg_mileage,
                    "cost_per_km": cost_per_km,
                }
            )

        overall_mileage = round(total_distance / float(total_litres), 2) if total_litres > 0 and total_distance > 0 else 0.0
        overall_cost_km = round(float(total_amount) / total_distance, 2) if total_distance > 0 else 0.0

        return {
            "records": [
                {
                    "id": r.id,
                    "fuel_code": r.fuel_code,
                    "vehicle_id": r.vehicle_id,
                    "vehicle_label": f"{r.vehicle.registration_number} ({r.vehicle.vehicle_name})" if r.vehicle else "-",
                    "trip_id": r.trip_id,
                    "trip_code": r.trip.trip_code if r.trip else None,
                    "fuel_date": r.fuel_date,
                    "fuel_type": r.fuel_type,
                    "litres": float(r.litres),
                    "price_per_litre": float(r.price_per_litre),
                    "total_amount": float(r.total_amount),
                    "odometer": r.odometer,
                    "fuel_station": r.fuel_station,
                    "receipt_path": r.receipt_path,
                    "included_in_trip_expense": r.included_in_trip_expense,
                    "notes": r.notes,
                }
                for r in records
            ],
            "summary": {
                "total_amount": float(total_amount),
                "total_litres": float(total_litres),
                "average_mileage": overall_mileage,
                "fuel_cost_per_km": overall_cost_km,
                "vehicle_wise": vehicle_wise,
            },
        }

    return cached_call(key, _build, ttl=25.0)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_fuel_record(
    payload: FuelRecordCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    vehicle = db.get(Vehicle, payload.vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    included_in_trip = payload.included_in_trip_expense
    if payload.trip_id:
        trip = db.get(Trip, payload.trip_id)
        if not trip:
            raise HTTPException(status_code=404, detail="Linked trip not found")
        # Prevent double-counting if trip already has a Fuel direct expense
        has_trip_fuel = db.scalar(
            select(TripExpense).where(
                TripExpense.trip_id == trip.id, TripExpense.category == "Fuel"
            )
        )
        if has_trip_fuel:
            included_in_trip = True

    total_amount = (to_decimal(payload.litres) * to_decimal(payload.price_per_litre)).quantize(
        Decimal("0.01")
    )

    record = FuelRecord(
        fuel_code=generate_code(db, FuelRecord, "fuel_code", "FUEL"),
        vehicle_id=vehicle.id,
        trip_id=payload.trip_id,
        fuel_date=payload.fuel_date,
        fuel_type=payload.fuel_type,
        litres=to_decimal(payload.litres),
        price_per_litre=to_decimal(payload.price_per_litre),
        total_amount=total_amount,
        odometer=payload.odometer,
        fuel_station=payload.fuel_station,
        included_in_trip_expense=included_in_trip,
        notes=payload.notes,
    )
    db.add(record)
    if payload.odometer > vehicle.current_odometer:
        vehicle.current_odometer = payload.odometer

    db.flush()
    log_audit(
        db,
        user_id=owner.id,
        action="CREATE",
        entity_type="fuel_record",
        entity_id=record.id,
        summary=f"Logged fuel {record.fuel_code}: {record.litres}L = INR {record.total_amount} for {vehicle.registration_number}",
    )
    db.commit()
    db.refresh(record)
    return {
        "id": record.id,
        "fuel_code": record.fuel_code,
        "total_amount": float(record.total_amount),
        "included_in_trip_expense": record.included_in_trip_expense,
    }


@router.put("/{fuel_id}")
def update_fuel_record(
    fuel_id: int,
    payload: FuelRecordUpdate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    record = db.get(FuelRecord, fuel_id)
    if not record:
        raise HTTPException(status_code=404, detail="Fuel record not found")

    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        if k in ("litres", "price_per_litre") and v is not None:
            setattr(record, k, to_decimal(v))
        else:
            setattr(record, k, v)

    record.total_amount = (to_decimal(record.litres) * to_decimal(record.price_per_litre)).quantize(
        Decimal("0.01")
    )
    log_audit(
        db,
        user_id=owner.id,
        action="UPDATE",
        entity_type="fuel_record",
        entity_id=record.id,
        summary=f"Updated fuel record {record.fuel_code}",
    )
    db.commit()
    return {"id": record.id, "fuel_code": record.fuel_code, "total_amount": float(record.total_amount)}


@router.post("/{fuel_id}/receipt")
async def upload_fuel_receipt(
    fuel_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    record = db.get(FuelRecord, fuel_id)
    if not record:
        raise HTTPException(status_code=404, detail="Fuel record not found")
    rel_path, orig, _, _ = await save_upload_file(file, "fuel_receipts")
    record.receipt_path = rel_path
    log_audit(
        db,
        user_id=owner.id,
        action="UPLOAD_RECEIPT",
        entity_type="fuel_record",
        entity_id=record.id,
        summary=f"Uploaded fuel receipt '{orig}' for {record.fuel_code}",
    )
    db.commit()
    return {"receipt_path": rel_path}


@router.delete("/{fuel_id}")
def delete_fuel_record(
    fuel_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    record = db.get(FuelRecord, fuel_id)
    if not record:
        raise HTTPException(status_code=404, detail="Fuel record not found")
    db.delete(record)
    log_audit(
        db,
        user_id=owner.id,
        action="DELETE",
        entity_type="fuel_record",
        entity_id=fuel_id,
        summary=f"Deleted fuel record {record.fuel_code}",
    )
    db.commit()
    return {"message": "Fuel record deleted"}
