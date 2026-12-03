from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import Date, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Money, TimestampMixin


class Driver(Base, TimestampMixin):
    __tablename__ = "drivers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    driver_code: Mapped[str] = mapped_column(String(24), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    licence_number: Mapped[str] = mapped_column(String(60), unique=True, index=True, nullable=False)
    licence_expiry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    joining_date: Mapped[date] = mapped_column(Date, nullable=False)
    salary_type: Mapped[str] = mapped_column(String(30), nullable=False, default="Monthly")
    base_salary: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    daily_rate: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    per_trip_rate: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"), nullable=False)
    emergency_contact: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    id_proof_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="Active", index=True, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    documents = relationship(
        "DriverDocument", back_populates="driver", cascade="all, delete-orphan"
    )


class DriverDocument(Base, TimestampMixin):
    __tablename__ = "driver_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    driver_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("drivers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_type: Mapped[str] = mapped_column(String(60), nullable=False)
    document_number: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    expiry_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    file_path: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    driver = relationship("Driver", back_populates="documents")
