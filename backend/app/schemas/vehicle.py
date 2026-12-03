from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


VEHICLE_TYPES = ["Sedan", "SUV", "Hatchback", "Tempo Traveller", "Mini Bus", "Bus", "Other"]
VEHICLE_STATUSES = ["Available", "Running", "Under Maintenance", "Inactive", "Sold"]


class VehicleFinanceIn(BaseModel):
    salvage_value: Decimal = Field(default=Decimal("0.00"), ge=0)
    useful_life_years: int = Field(default=8, ge=1, le=30)
    monthly_depreciation: Optional[Decimal] = Field(default=None, ge=0)
    has_loan: bool = False
    loan_lender: Optional[str] = Field(default=None, max_length=120)
    loan_principal_total: Decimal = Field(default=Decimal("0.00"), ge=0)
    interest_rate_annual: Decimal = Field(default=Decimal("0.00"), ge=0, le=100)
    emi_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    monthly_interest_component: Decimal = Field(default=Decimal("0.00"), ge=0)
    monthly_principal_component: Decimal = Field(default=Decimal("0.00"), ge=0)
    emi_due_day: Optional[int] = Field(default=None, ge=1, le=31)
    loan_start_date: Optional[date] = None
    loan_end_date: Optional[date] = None


class VehicleCreate(BaseModel):
    registration_number: str = Field(..., min_length=3, max_length=30)
    vehicle_name: str = Field(..., min_length=2, max_length=120)
    brand: str = Field(..., min_length=1, max_length=80)
    model: str = Field(..., min_length=1, max_length=80)
    vehicle_type: str = Field(..., max_length=40)
    manufacturing_year: int = Field(..., ge=1980, le=2035)
    purchase_date: Optional[date] = None
    purchase_price: Decimal = Field(default=Decimal("0.00"), ge=0)
    current_odometer: int = Field(default=0, ge=0)
    assigned_driver_id: Optional[int] = None
    insurance_expiry: Optional[date] = None
    fc_expiry: Optional[date] = None
    permit_expiry: Optional[date] = None
    puc_expiry: Optional[date] = None
    next_service_date: Optional[date] = None
    next_service_km: Optional[int] = Field(default=None, ge=0)
    status: str = Field(default="Available")
    notes: Optional[str] = None
    finance: Optional[VehicleFinanceIn] = None


class VehicleUpdate(BaseModel):
    registration_number: Optional[str] = Field(default=None, min_length=3, max_length=30)
    vehicle_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    brand: Optional[str] = Field(default=None, min_length=1, max_length=80)
    model: Optional[str] = Field(default=None, min_length=1, max_length=80)
    vehicle_type: Optional[str] = None
    manufacturing_year: Optional[int] = Field(default=None, ge=1980, le=2035)
    purchase_date: Optional[date] = None
    purchase_price: Optional[Decimal] = Field(default=None, ge=0)
    current_odometer: Optional[int] = Field(default=None, ge=0)
    assigned_driver_id: Optional[int] = None
    insurance_expiry: Optional[date] = None
    fc_expiry: Optional[date] = None
    permit_expiry: Optional[date] = None
    puc_expiry: Optional[date] = None
    next_service_date: Optional[date] = None
    next_service_km: Optional[int] = Field(default=None, ge=0)
    status: Optional[str] = None
    notes: Optional[str] = None
    finance: Optional[VehicleFinanceIn] = None


class VehicleDocumentOut(BaseModel):
    id: int
    vehicle_id: int
    document_type: str
    document_number: Optional[str] = None
    issue_date: Optional[date] = None
    expiry_date: Optional[date] = None
    file_path: str
    original_filename: str
    notes: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class VehicleFinanceOut(BaseModel):
    id: int
    vehicle_id: int
    salvage_value: float
    useful_life_years: int
    monthly_depreciation: float
    has_loan: bool
    loan_lender: Optional[str] = None
    loan_principal_total: float
    interest_rate_annual: float
    emi_amount: float
    monthly_interest_component: float
    monthly_principal_component: float
    emi_due_day: Optional[int] = None
    loan_start_date: Optional[date] = None
    loan_end_date: Optional[date] = None
    model_config = {"from_attributes": True}


class DriverRefOut(BaseModel):
    id: int
    driver_code: str
    full_name: str
    phone: str
    model_config = {"from_attributes": True}


class VehicleOut(BaseModel):
    id: int
    vehicle_code: str
    registration_number: str
    vehicle_name: str
    brand: str
    model: str
    vehicle_type: str
    manufacturing_year: int
    purchase_date: Optional[date] = None
    purchase_price: float
    current_odometer: int
    assigned_driver_id: Optional[int] = None
    assigned_driver: Optional[DriverRefOut] = None
    insurance_expiry: Optional[date] = None
    fc_expiry: Optional[date] = None
    permit_expiry: Optional[date] = None
    puc_expiry: Optional[date] = None
    next_service_date: Optional[date] = None
    next_service_km: Optional[int] = None
    status: str
    image_path: Optional[str] = None
    notes: Optional[str] = None
    finance: Optional[VehicleFinanceOut] = None
    created_at: datetime

    model_config = {"from_attributes": True}
