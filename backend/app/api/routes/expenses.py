from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.core.cache import cached_call
from app.core.database import get_db, get_read_db
from app.core.storage import save_upload_file
from app.models.base import to_decimal
from app.models.finance import BusinessExpense, ExpenseCategory
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.finance import (
    BusinessExpenseCreate,
    BusinessExpenseUpdate,
    ExpenseCategoryCreate,
)
from app.services.audit_service import log_audit
from app.services.code_generator import generate_code

router = APIRouter(prefix="/expenses", tags=["Business Expenses"])


@router.get("/categories")
def list_expense_categories(
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    def _build():
        cats = db.scalars(select(ExpenseCategory).order_by(ExpenseCategory.name.asc())).all()
        return [
            {
                "id": c.id,
                "name": c.name,
                "is_system": c.is_system,
                "is_operating_expense": c.is_operating_expense,
                "is_cash_flow_only": c.is_cash_flow_only,
            }
            for c in cats
        ]

    return cached_call("expenses:categories", _build, ttl=60.0)


@router.post("/categories", status_code=status.HTTP_201_CREATED)
def create_expense_category(
    payload: ExpenseCategoryCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    name = payload.name.strip()
    if db.scalar(select(ExpenseCategory).where(ExpenseCategory.name == name)):
        raise HTTPException(status_code=409, detail="Category already exists")
    cat = ExpenseCategory(
        name=name,
        is_system=False,
        is_operating_expense=payload.is_operating_expense,
        is_cash_flow_only=payload.is_cash_flow_only,
    )
    db.add(cat)
    db.flush()
    log_audit(
        db,
        user_id=owner.id,
        action="CREATE",
        entity_type="expense_category",
        entity_id=cat.id,
        summary=f"Created custom expense category '{name}'",
    )
    db.commit()
    return {"id": cat.id, "name": cat.name, "is_cash_flow_only": cat.is_cash_flow_only}


@router.get("")
def list_expenses(
    category: Optional[str] = Query(default=None),
    vehicle_id: Optional[int] = Query(default=None),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    key = f"expenses:list:{category or ''}:{vehicle_id or ''}:{start_date or ''}:{end_date or ''}"

    def _build():
        stmt = select(BusinessExpense).order_by(
            BusinessExpense.expense_date.desc(), BusinessExpense.id.desc()
        )
        if category:
            stmt = stmt.where(BusinessExpense.category == category)
        if vehicle_id:
            stmt = stmt.where(BusinessExpense.vehicle_id == vehicle_id)
        if start_date:
            stmt = stmt.where(BusinessExpense.expense_date >= start_date)
        if end_date:
            stmt = stmt.where(BusinessExpense.expense_date <= end_date)
        items = db.scalars(stmt).all()

        total_operating = sum(
            (to_decimal(e.amount) for e in items if not e.is_cash_flow_only), Decimal("0.00")
        )
        total_cash_flow_only = sum(
            (to_decimal(e.amount) for e in items if e.is_cash_flow_only), Decimal("0.00")
        )

        return {
            "expenses": [
                {
                    "id": e.id,
                    "expense_code": e.expense_code,
                    "expense_date": e.expense_date,
                    "category": e.category,
                    "description": e.description,
                    "amount": float(e.amount),
                    "vehicle_id": e.vehicle_id,
                    "vehicle_label": f"{e.vehicle.registration_number} ({e.vehicle.vehicle_name})" if e.vehicle else None,
                    "payment_method": e.payment_method,
                    "receipt_path": e.receipt_path,
                    "is_cash_flow_only": e.is_cash_flow_only,
                    "notes": e.notes,
                }
                for e in items
            ],
            "summary": {
                "total_operating": float(total_operating),
                "total_cash_flow_only": float(total_cash_flow_only),
                "grand_total": float(total_operating + total_cash_flow_only),
            },
        }

    return cached_call(key, _build, ttl=25.0)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_expense(
    payload: BusinessExpenseCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    if payload.vehicle_id is not None and not db.get(Vehicle, payload.vehicle_id):
        raise HTTPException(status_code=404, detail="Vehicle not found")

    cat = db.scalar(select(ExpenseCategory).where(ExpenseCategory.name == payload.category.strip()))
    is_cf_only = (
        payload.is_cash_flow_only
        if payload.is_cash_flow_only is not None
        else (cat.is_cash_flow_only if cat else payload.category.strip() == "Loan Principal")
    )

    exp = BusinessExpense(
        expense_code=generate_code(db, BusinessExpense, "expense_code", "EXP"),
        expense_date=payload.expense_date,
        category=payload.category.strip(),
        description=payload.description.strip(),
        amount=to_decimal(payload.amount),
        vehicle_id=payload.vehicle_id,
        payment_method=payload.payment_method,
        is_cash_flow_only=is_cf_only,
        notes=payload.notes,
    )
    db.add(exp)
    db.flush()
    log_audit(
        db,
        user_id=owner.id,
        action="CREATE",
        entity_type="business_expense",
        entity_id=exp.id,
        summary=f"Recorded expense {exp.expense_code} ({exp.category}): INR {exp.amount}",
    )
    db.commit()
    return {"id": exp.id, "expense_code": exp.expense_code, "amount": float(exp.amount)}


@router.put("/{expense_id}")
def update_expense(
    expense_id: int,
    payload: BusinessExpenseUpdate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    exp = db.get(BusinessExpense, expense_id)
    if not exp:
        raise HTTPException(status_code=404, detail="Expense not found")

    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        if k == "amount" and v is not None:
            setattr(exp, k, to_decimal(v))
        else:
            setattr(exp, k, v)

    log_audit(
        db,
        user_id=owner.id,
        action="UPDATE",
        entity_type="business_expense",
        entity_id=exp.id,
        summary=f"Updated expense {exp.expense_code}",
    )
    db.commit()
    return {"id": exp.id, "expense_code": exp.expense_code}


@router.post("/{expense_id}/receipt")
async def upload_expense_receipt(
    expense_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    exp = db.get(BusinessExpense, expense_id)
    if not exp:
        raise HTTPException(status_code=404, detail="Expense not found")
    rel_path, orig, _, _ = await save_upload_file(file, "expense_receipts")
    exp.receipt_path = rel_path
    log_audit(
        db,
        user_id=owner.id,
        action="UPLOAD_RECEIPT",
        entity_type="business_expense",
        entity_id=exp.id,
        summary=f"Uploaded expense receipt '{orig}' for {exp.expense_code}",
    )
    db.commit()
    return {"receipt_path": rel_path}


@router.delete("/{expense_id}")
def delete_expense(
    expense_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    exp = db.get(BusinessExpense, expense_id)
    if not exp:
        raise HTTPException(status_code=404, detail="Expense not found")
    db.delete(exp)
    log_audit(
        db,
        user_id=owner.id,
        action="DELETE",
        entity_type="business_expense",
        entity_id=expense_id,
        summary=f"Deleted expense {exp.expense_code}",
    )
    db.commit()
    return {"message": "Expense deleted"}
