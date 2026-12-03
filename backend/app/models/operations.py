from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, Date, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Money, TimestampMixin


class FuelRecord(Base, TimestampMixin):
    __tablename__ = "fuel_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    fuel_code: Mapped[str] = mapped_column(String(24), unique=True, index=True, nullable=False)
    vehicle_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    trip_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("trips.id", ondelete="SET NULL"), nullable=True, index=True
    )
    fuel_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    fuel_type: Mapped[str] = mapped_column(String(30), default="Diesel", nullable=False)
    litres: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    price_per_litre: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    odometer: Mapped[int] = mapped_column(Integer, nullable=False)
    fuel_station: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    receipt_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    included_in_trip_expense: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    vehicle = relationship("Vehicle", lazy="joined")
    trip = relationship("Trip", foreign_keys=[trip_id])


class MaintenanceRecord(Base, TimestampMixin):
    __tablename__ = "maintenance_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    maintenance_code: Mapped[str] = mapped_column(
        String(24), unique=True, index=True, nullable=False
    )
    vehicle_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    service_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    odometer: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    garage_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)

    labour_cost: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    parts_cost: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    other_cost: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    total_cost: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)

    next_service_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    next_service_km: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default="Scheduled", index=True, nullable=False
    )  # Scheduled, In Progress, Completed
    receipt_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    vehicle = relationship("Vehicle", lazy="joined")
    items = relationship(
        "MaintenanceItem", back_populates="maintenance", cascade="all, delete-orphan"
    )


class MaintenanceItem(Base, TimestampMixin):
    __tablename__ = "maintenance_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    maintenance_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("maintenance_records.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_name: Mapped[str] = mapped_column(String(120), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("1.00"), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    total_cost: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)

    maintenance = relationship("MaintenanceRecord", back_populates="items")
