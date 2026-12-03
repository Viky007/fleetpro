from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Money, TimestampMixin


class DriverSalaryRecord(Base, TimestampMixin):
    __tablename__ = "driver_salary_records"
    __table_args__ = (
        UniqueConstraint("driver_id", "salary_month", name="uq_driver_salary_month"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    salary_code: Mapped[str] = mapped_column(String(24), unique=True, index=True, nullable=False)
    driver_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("drivers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    salary_month: Mapped[str] = mapped_column(String(7), nullable=False, index=True)  # YYYY-MM
    salary_type: Mapped[str] = mapped_column(String(30), nullable=False)

    base_salary: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    working_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    daily_rate: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    eligible_trips: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    trip_rate: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    trip_allowance: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    allowances: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    bonus: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    deductions: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    advance_adjustment: Mapped[Decimal] = mapped_column(
        Money, default=Decimal("0.00"), nullable=False
    )

    gross_earned: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    net_payable: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    pending_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    payment_status: Mapped[str] = mapped_column(
        String(30), default="Unpaid", index=True, nullable=False
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    driver = relationship("Driver", lazy="joined")
    payments = relationship(
        "DriverSalaryPayment", back_populates="salary_record", cascade="all, delete-orphan"
    )


class DriverSalaryPayment(Base, TimestampMixin):
    __tablename__ = "driver_salary_payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    payment_code: Mapped[str] = mapped_column(String(24), unique=True, index=True, nullable=False)
    salary_record_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("driver_salary_records.id", ondelete="CASCADE"), nullable=False, index=True
    )
    driver_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("drivers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    payment_method: Mapped[str] = mapped_column(String(40), nullable=False)
    transaction_reference: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    salary_record = relationship("DriverSalaryRecord", back_populates="payments")
    driver = relationship("Driver", lazy="joined")


class DriverAdvance(Base, TimestampMixin):
    __tablename__ = "driver_advances"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    advance_code: Mapped[str] = mapped_column(String(24), unique=True, index=True, nullable=False)
    driver_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("drivers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    advance_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    adjusted_amount: Mapped[Decimal] = mapped_column(
        Money, default=Decimal("0.00"), nullable=False
    )
    remaining_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(40), nullable=False)
    transaction_reference: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    driver = relationship("Driver", lazy="joined")


class ExpenseCategory(Base, TimestampMixin):
    __tablename__ = "expense_categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_operating_expense: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_cash_flow_only: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class PaymentMethod(Base, TimestampMixin):
    __tablename__ = "payment_methods"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class BusinessExpense(Base, TimestampMixin):
    __tablename__ = "business_expenses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    expense_code: Mapped[str] = mapped_column(String(24), unique=True, index=True, nullable=False)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    vehicle_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("vehicles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    payment_method: Mapped[str] = mapped_column(String(40), nullable=False)
    receipt_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_cash_flow_only: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    vehicle = relationship("Vehicle", lazy="joined")


class FinancialAdjustment(Base, TimestampMixin):
    """Auditable P&L / accounting correction entry."""

    __tablename__ = "financial_adjustments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    adjustment_code: Mapped[str] = mapped_column(String(24), unique=True, index=True, nullable=False)
    adjustment_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    adjustment_type: Mapped[str] = mapped_column(
        String(40), nullable=False
    )  # revenue_credit, revenue_debit, expense_add, expense_reduce
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    vehicle_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("vehicles.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    vehicle = relationship("Vehicle", lazy="joined")
