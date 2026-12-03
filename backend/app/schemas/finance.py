from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


class SalaryCalculateIn(BaseModel):
    driver_id: int
    salary_month: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    salary_type: Optional[str] = None
    base_salary: Optional[Decimal] = Field(default=None, ge=0)
    working_days: int = Field(default=0, ge=0, le=31)
    daily_rate: Optional[Decimal] = Field(default=None, ge=0)
    eligible_trips: Optional[int] = Field(default=None, ge=0)
    trip_rate: Optional[Decimal] = Field(default=None, ge=0)
    trip_allowance: Decimal = Field(default=Decimal("0.00"), ge=0)
    allowances: Decimal = Field(default=Decimal("0.00"), ge=0)
    bonus: Decimal = Field(default=Decimal("0.00"), ge=0)
    deductions: Decimal = Field(default=Decimal("0.00"), ge=0)
    advance_adjustment: Optional[Decimal] = Field(default=None, ge=0)
    auto_adjust_advances: bool = True
    notes: Optional[str] = None


class SalaryPaymentIn(BaseModel):
    amount: Decimal = Field(..., gt=0)
    payment_date: date
    payment_method: str = Field(default="Bank Transfer")
    transaction_reference: Optional[str] = None
    notes: Optional[str] = None


class DriverAdvanceIn(BaseModel):
    driver_id: int
    advance_date: date
    amount: Decimal = Field(..., gt=0)
    payment_method: str = Field(default="Cash")
    transaction_reference: Optional[str] = None
    notes: Optional[str] = None


class BusinessExpenseCreate(BaseModel):
    expense_date: date
    category: str = Field(..., min_length=2, max_length=80)
    description: str = Field(..., min_length=2)
    amount: Decimal = Field(..., gt=0)
    vehicle_id: Optional[int] = None
    payment_method: str = Field(default="Cash")
    is_cash_flow_only: Optional[bool] = None
    notes: Optional[str] = None


class BusinessExpenseUpdate(BaseModel):
    expense_date: Optional[date] = None
    category: Optional[str] = None
    description: Optional[str] = None
    amount: Optional[Decimal] = Field(default=None, gt=0)
    vehicle_id: Optional[int] = None
    payment_method: Optional[str] = None
    is_cash_flow_only: Optional[bool] = None
    notes: Optional[str] = None


class ExpenseCategoryCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    is_operating_expense: bool = True
    is_cash_flow_only: bool = False


class FinancialAdjustmentCreate(BaseModel):
    adjustment_date: date
    adjustment_type: str = Field(..., pattern=r"^(revenue_credit|revenue_debit|expense_add|expense_reduce)$")
    amount: Decimal = Field(..., gt=0)
    vehicle_id: Optional[int] = None
    reason: str = Field(..., min_length=3)
