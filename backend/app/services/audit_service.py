import json
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.finance import ExpenseCategory, PaymentMethod
from app.models.system import AppSetting, AuditLog


DEFAULT_EXPENSE_CATEGORIES = [
    ("Office Rent", True, True, False),
    ("Electricity", True, True, False),
    ("Road Tax", True, True, False),
    ("Permit Charges", True, True, False),
    ("Insurance", True, True, False),
    ("Loan Interest", True, True, False),
    ("Loan Principal", True, False, True),
    ("Taxes", True, True, False),
    ("Office Staff", True, True, False),
    ("Marketing", True, True, False),
    ("Miscellaneous", True, True, False),
]

DEFAULT_PAYMENT_METHODS = ["Cash", "UPI", "Bank Transfer", "Card", "Other"]

DEFAULT_APP_SETTINGS = [
    ("business_name", "FleetPro Travels", "Registered business name for invoices and receipts"),
    ("business_phone", "+91 98765 43210", "Business contact phone"),
    ("business_email", "owner@fleetpro.in", "Business contact email"),
    ("business_address", "India", "Business office address"),
    ("gst_number", "", "Optional GSTIN"),
    ("currency_symbol", "₹", "Currency symbol"),
    ("reminder_days", "30,15,7", "Comma-separated days before document expiry to alert"),
    ("service_km_threshold", "500", "Kilometres before next service to trigger alert"),
]


def log_audit(
    db: Session,
    *,
    user_id: Optional[int],
    action: str,
    entity_type: str,
    entity_id: Optional[Any] = None,
    summary: str,
    details: Optional[dict[str, Any]] = None,
    ip_address: Optional[str] = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        summary=summary[:255],
        details_json=json.dumps(details, default=str) if details else None,
        ip_address=ip_address,
        logged_at=datetime.now(timezone.utc),
    )
    db.add(entry)
    return entry


def ensure_default_reference_data(db: Session) -> None:
    for name, is_sys, is_op, is_cf_only in DEFAULT_EXPENSE_CATEGORIES:
        existing = db.scalar(select(ExpenseCategory).where(ExpenseCategory.name == name))
        if not existing:
            db.add(
                ExpenseCategory(
                    name=name,
                    is_system=is_sys,
                    is_operating_expense=is_op,
                    is_cash_flow_only=is_cf_only,
                )
            )

    for method_name in DEFAULT_PAYMENT_METHODS:
        existing = db.scalar(select(PaymentMethod).where(PaymentMethod.name == method_name))
        if not existing:
            db.add(PaymentMethod(name=method_name, is_active=True))

    for key, val, desc in DEFAULT_APP_SETTINGS:
        existing = db.scalar(select(AppSetting).where(AppSetting.key == key))
        if not existing:
            db.add(AppSetting(key=key, value=val, description=desc))

    db.commit()
