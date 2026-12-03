from datetime import date
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field


class FuelRecordCreate(BaseModel):
    vehicle_id: int
    trip_id: Optional[int] = None
    fuel_date: date
    fuel_type: str = Field(default="Diesel", max_length=30)
    litres: Decimal = Field(..., gt=0)
    price_per_litre: Decimal = Field(..., gt=0)
    odometer: int = Field(..., ge=0)
    fuel_station: Optional[str] = Field(default=None, max_length=120)
    included_in_trip_expense: bool = False
    notes: Optional[str] = None


class FuelRecordUpdate(BaseModel):
    vehicle_id: Optional[int] = None
    trip_id: Optional[int] = None
    fuel_date: Optional[date] = None
    fuel_type: Optional[str] = None
    litres: Optional[Decimal] = Field(default=None, gt=0)
    price_per_litre: Optional[Decimal] = Field(default=None, gt=0)
    odometer: Optional[int] = Field(default=None, ge=0)
    fuel_station: Optional[str] = None
    included_in_trip_expense: Optional[bool] = None
    notes: Optional[str] = None


class MaintenanceItemIn(BaseModel):
    item_name: str = Field(..., min_length=1, max_length=120)
    quantity: Decimal = Field(default=Decimal("1.00"), gt=0)
    unit_cost: Decimal = Field(default=Decimal("0.00"), ge=0)


class MaintenanceCreate(BaseModel):
    vehicle_id: int
    service_date: date
    odometer: int = Field(default=0, ge=0)
    category: str = Field(..., max_length=60)
    description: str = Field(..., min_length=2)
    garage_name: Optional[str] = Field(default=None, max_length=120)
    labour_cost: Decimal = Field(default=Decimal("0.00"), ge=0)
    parts_cost: Decimal = Field(default=Decimal("0.00"), ge=0)
    other_cost: Decimal = Field(default=Decimal("0.00"), ge=0)
    next_service_date: Optional[date] = None
    next_service_km: Optional[int] = Field(default=None, ge=0)
    status: str = Field(default="In Progress")
    mark_vehicle_under_maintenance: bool = False
    items: List[MaintenanceItemIn] = Field(default_factory=list)


class MaintenanceUpdate(BaseModel):
    service_date: Optional[date] = None
    odometer: Optional[int] = Field(default=None, ge=0)
    category: Optional[str] = None
    description: Optional[str] = None
    garage_name: Optional[str] = None
    labour_cost: Optional[Decimal] = Field(default=None, ge=0)
    parts_cost: Optional[Decimal] = Field(default=None, ge=0)
    other_cost: Optional[Decimal] = Field(default=None, ge=0)
    next_service_date: Optional[date] = None
    next_service_km: Optional[int] = Field(default=None, ge=0)
    status: Optional[str] = None
    mark_vehicle_available: bool = False
    mark_vehicle_under_maintenance: bool = False
    items: Optional[List[MaintenanceItemIn]] = None
