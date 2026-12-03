from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


TRIP_TYPES = [
    "Local",
    "Outstation",
    "Airport Pickup/Drop",
    "One Way",
    "Round Trip",
    "Hourly Rental",
    "Multi-Day Tour",
]

BOOKING_STATUSES = [
    "Pending",
    "Confirmed",
    "Vehicle Assigned",
    "In Progress",
    "Completed",
    "Cancelled",
]


class BookingCreate(BaseModel):
    customer_id: int
    vehicle_id: Optional[int] = None
    driver_id: Optional[int] = None
    pickup_location: str = Field(..., min_length=2, max_length=255)
    destination: str = Field(..., min_length=2, max_length=255)
    pickup_datetime: datetime
    return_datetime: datetime
    trip_type: str = Field(default="Outstation")
    estimated_km: int = Field(default=0, ge=0)
    estimated_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    advance_received: Decimal = Field(default=Decimal("0.00"), ge=0)
    advance_payment_method: str = Field(default="Cash")
    advance_reference: Optional[str] = None
    status: str = Field(default="Pending")
    notes: Optional[str] = None


class BookingUpdate(BaseModel):
    customer_id: Optional[int] = None
    vehicle_id: Optional[int] = None
    driver_id: Optional[int] = None
    pickup_location: Optional[str] = Field(default=None, min_length=2, max_length=255)
    destination: Optional[str] = Field(default=None, min_length=2, max_length=255)
    pickup_datetime: Optional[datetime] = None
    return_datetime: Optional[datetime] = None
    trip_type: Optional[str] = None
    estimated_km: Optional[int] = Field(default=None, ge=0)
    estimated_amount: Optional[Decimal] = Field(default=None, ge=0)
    status: Optional[str] = None
    notes: Optional[str] = None


class AssignBookingIn(BaseModel):
    vehicle_id: int
    driver_id: int


class StartTripIn(BaseModel):
    starting_km: Optional[int] = Field(default=None, ge=0)
    started_at: Optional[datetime] = None
    notes: Optional[str] = None


class CompleteTripIn(BaseModel):
    starting_km: int = Field(..., ge=0)
    ending_km: int = Field(..., ge=0)
    actual_trip_amount: Decimal = Field(..., ge=0)
    fuel_expenses: Decimal = Field(default=Decimal("0.00"), ge=0)
    toll_expenses: Decimal = Field(default=Decimal("0.00"), ge=0)
    parking_expenses: Decimal = Field(default=Decimal("0.00"), ge=0)
    driver_allowance: Decimal = Field(default=Decimal("0.00"), ge=0)
    other_expenses: Decimal = Field(default=Decimal("0.00"), ge=0)
    customer_payment: Decimal = Field(default=Decimal("0.00"), ge=0)
    payment_method: str = Field(default="Cash")
    transaction_reference: Optional[str] = None
    completed_at: Optional[datetime] = None
    notes: Optional[str] = None


class CancelBookingIn(BaseModel):
    reason: Optional[str] = None


class TripPaymentCreate(BaseModel):
    booking_id: Optional[int] = None
    trip_id: Optional[int] = None
    amount: Decimal = Field(..., gt=0)
    payment_date: Optional[datetime] = None
    payment_method: str = Field(default="Cash")
    transaction_reference: Optional[str] = None
    is_advance: bool = False
    notes: Optional[str] = None
