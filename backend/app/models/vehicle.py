from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, Date, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Money, TimestampMixin


class Vehicle(Base, TimestampMixin):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    vehicle_code: Mapped[str] = mapped_column(String(24), unique=True, index=True, nullable=False)
    registration_number: Mapped[str] = mapped_column(
        String(30), unique=True, index=True, nullable=False
    )
    vehicle_name: Mapped[str] = mapped_column(String(120), nullable=False)
    brand: Mapped[str] = mapped_column(String(80), nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    manufacturing_year: Mapped[int] = mapped_column(Integer, nullable=False)
    purchase_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    purchase_price: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    current_odometer: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    assigned_driver_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("drivers.id", ondelete="SET NULL"), nullable=True, index=True
    )

    insurance_expiry: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    fc_expiry: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    permit_expiry: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    puc_expiry: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)

    next_service_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    next_service_km: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    status: Mapped[str] = mapped_column(
        String(30), default="Available", index=True, nullable=False
    )
    image_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    assigned_driver = relationship("Driver", foreign_keys=[assigned_driver_id], lazy="joined")
    documents = relationship(
        "VehicleDocument", back_populates="vehicle", cascade="all, delete-orphan"
    )
    finance = relationship(
        "VehicleFinance", back_populates="vehicle", uselist=False, cascade="all, delete-orphan"
    )


class VehicleDocument(Base, TimestampMixin):
    __tablename__ = "vehicle_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    vehicle_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_type: Mapped[str] = mapped_column(String(60), nullable=False)
    document_number: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    issue_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    file_path: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    vehicle = relationship("Vehicle", back_populates="documents")


class VehicleFinance(Base, TimestampMixin):
    __tablename__ = "vehicle_finance"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    vehicle_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    salvage_value: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    useful_life_years: Mapped[int] = mapped_column(Integer, default=8, nullable=False)
    monthly_depreciation: Mapped[Decimal] = mapped_column(
        Money, default=Decimal("0.00"), nullable=False
    )

    has_loan: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    loan_lender: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    loan_principal_total: Mapped[Decimal] = mapped_column(
        Money, default=Decimal("0.00"), nullable=False
    )
    interest_rate_annual: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("0.00"), nullable=False
    )
    emi_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    monthly_interest_component: Mapped[Decimal] = mapped_column(
        Money, default=Decimal("0.00"), nullable=False
    )
    monthly_principal_component: Mapped[Decimal] = mapped_column(
        Money, default=Decimal("0.00"), nullable=False
    )
    emi_due_day: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    loan_start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    loan_end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    vehicle = relationship("Vehicle", back_populates="finance")


Index("ix_vehicles_type_status", Vehicle.vehicle_type, Vehicle.status)
