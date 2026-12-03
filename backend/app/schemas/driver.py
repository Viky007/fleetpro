from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


SALARY_TYPES = ["Monthly", "Daily", "Per Trip", "Hybrid"]
DRIVER_STATUSES = ["Active", "On Leave", "Inactive"]


class DriverCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=7, max_length=20)
    address: Optional[str] = None
    licence_number: str = Field(..., min_length=4, max_length=60)
    licence_expiry_date: date
    joining_date: date
    salary_type: str = Field(default="Monthly")
    base_salary: Decimal = Field(default=Decimal("0.00"), ge=0)
    daily_rate: Decimal = Field(default=Decimal("0.00"), ge=0)
    per_trip_rate: Decimal = Field(default=Decimal("0.00"), ge=0)
    assigned_vehicle_id: Optional[int] = None
    emergency_contact: Optional[str] = Field(default=None, max_length=120)
    status: str = Field(default="Active")
    notes: Optional[str] = None


class DriverUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    phone: Optional[str] = Field(default=None, min_length=7, max_length=20)
    address: Optional[str] = None
    licence_number: Optional[str] = Field(default=None, min_length=4, max_length=60)
    licence_expiry_date: Optional[date] = None
    joining_date: Optional[date] = None
    salary_type: Optional[str] = None
    base_salary: Optional[Decimal] = Field(default=None, ge=0)
    daily_rate: Optional[Decimal] = Field(default=None, ge=0)
    per_trip_rate: Optional[Decimal] = Field(default=None, ge=0)
    assigned_vehicle_id: Optional[int] = None
    emergency_contact: Optional[str] = None
    status: Optional[str] = None
    notes: Optional[str] = None


class DriverDocumentOut(BaseModel):
    id: int
    driver_id: int
    document_type: str
    document_number: Optional[str] = None
    expiry_date: Optional[date] = None
    file_path: str
    original_filename: str
    notes: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class DriverOut(BaseModel):
    id: int
    driver_code: str
    full_name: str
    phone: str
    address: Optional[str] = None
    licence_number: str
    licence_expiry_date: date
    joining_date: date
    salary_type: str
    base_salary: float
    daily_rate: float
    per_trip_rate: float
    emergency_contact: Optional[str] = None
    id_proof_path: Optional[str] = None
    status: str
    notes: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}
