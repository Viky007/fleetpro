from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.core.cache import cached_call
from app.core.database import get_db, get_read_db
from app.models.base import to_decimal
from app.models.finance import FinancialAdjustment
from app.models.user import User
from app.models.vehicle import Vehicle
from app.schemas.finance import FinancialAdjustmentCreate
from app.services.audit_service import log_audit
from app.services.code_generator import generate_code
from app.services.pnl_service import (
    compute_monthly_series,
    compute_pnl_summary,
    resolve_date_range,
)

router = APIRouter(prefix="/pnl", tags=["Profit & Loss"])


@router.get("")
def get_profit_and_loss(
    period: str = Query(default="this_month"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    vehicle_id: Optional[int] = Query(default=None),
    year: Optional[int] = Query(default=None),
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    s_d, e_d = resolve_date_range(period, start_date, end_date)
    target_year = year or date.today().year
    key = f"pnl:{period}:{s_d.isoformat()}:{e_d.isoformat()}:{vehicle_id or ''}:{target_year}"

    def _build():
        summary = compute_pnl_summary(db, s_d, e_d, vehicle_id=vehicle_id)
        monthly = compute_monthly_series(db, target_year)

        adjustments = db.scalars(
            select(FinancialAdjustment)
            .where(
                FinancialAdjustment.adjustment_date >= s_d,
                FinancialAdjustment.adjustment_date <= e_d,
            )
            .order_by(FinancialAdjustment.adjustment_date.desc(), FinancialAdjustment.id.desc())
        ).all()

        return {
            "summary": summary,
            "monthly_series": monthly,
            "year": target_year,
            "adjustments": [
                {
                    "id": a.id,
                    "adjustment_code": a.adjustment_code,
                    "adjustment_date": a.adjustment_date,
                    "adjustment_type": a.adjustment_type,
                    "amount": float(a.amount),
                    "vehicle_id": a.vehicle_id,
                    "vehicle_label": a.vehicle.registration_number if a.vehicle else "Business-wide",
                    "reason": a.reason,
                }
                for a in adjustments
            ],
        }

    return cached_call(key, _build, ttl=25.0)


@router.post("/adjustments", status_code=status.HTTP_201_CREATED)
def create_financial_adjustment(
    payload: FinancialAdjustmentCreate,
    db: Session = Depends(get_db),
    owner: User = Depends(get_current_owner),
):
    if payload.vehicle_id is not None and not db.get(Vehicle, payload.vehicle_id):
        raise HTTPException(status_code=404, detail="Vehicle not found")

    adj = FinancialAdjustment(
        adjustment_code=generate_code(db, FinancialAdjustment, "adjustment_code", "ADJ"),
        adjustment_date=payload.adjustment_date,
        adjustment_type=payload.adjustment_type,
        amount=to_decimal(payload.amount),
        vehicle_id=payload.vehicle_id,
        reason=payload.reason.strip(),
        created_by=owner.id,
    )
    db.add(adj)
    db.flush()
    log_audit(
        db,
        user_id=owner.id,
        action="FINANCIAL_ADJUSTMENT",
        entity_type="financial_adjustment",
        entity_id=adj.id,
        summary=f"Created auditable P&L adjustment {adj.adjustment_code} ({adj.adjustment_type}): INR {adj.amount}",
        details={"reason": adj.reason},
    )
    db.commit()
    return {"id": adj.id, "adjustment_code": adj.adjustment_code}
