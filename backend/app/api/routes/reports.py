from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.core.cache import cached_call
from app.core.database import get_read_db
from app.models.user import User
from app.services.pnl_service import resolve_date_range
from app.services.report_service import (
    build_report,
    export_report_csv,
    export_report_excel,
    export_report_pdf,
)

router = APIRouter(prefix="/reports", tags=["Reports"])

REPORT_CATALOG = [
    {"id": "daily_revenue", "name": "Daily Revenue Report", "category": "Revenue"},
    {"id": "weekly_revenue", "name": "Weekly Revenue Report", "category": "Revenue"},
    {"id": "monthly_revenue", "name": "Monthly Revenue Report", "category": "Revenue"},
    {"id": "yearly_revenue", "name": "Yearly Revenue Report", "category": "Revenue"},
    {"id": "profit_loss", "name": "Profit & Loss Report", "category": "Financial"},
    {"id": "vehicle_profit", "name": "Vehicle-wise Profit Report", "category": "Financial"},
    {"id": "driver_salary", "name": "Driver Salary Report", "category": "Payroll"},
    {"id": "fuel_expense", "name": "Fuel Expense Report", "category": "Operations"},
    {"id": "maintenance", "name": "Maintenance Report", "category": "Operations"},
    {"id": "customer_payment", "name": "Customer Payment Report", "category": "Receivables"},
    {"id": "pending_payment", "name": "Pending Payment Report", "category": "Receivables"},
    {"id": "trip_history", "name": "Trip History Report", "category": "Operations"},
    {"id": "general_expense", "name": "General Expense Report", "category": "Financial"},
]


@router.get("/catalog")
def get_report_catalog(_: User = Depends(get_current_owner)):
    return REPORT_CATALOG


@router.get("/{report_type}")
def get_report_data(
    report_type: str,
    period: str = Query(default="this_month"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    vehicle_id: Optional[int] = Query(default=None),
    driver_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    s_d, e_d = resolve_date_range(period, start_date, end_date)
    key = f"reports:{report_type}:{s_d.isoformat()}:{e_d.isoformat()}:{vehicle_id or ''}:{driver_id or ''}"

    def _build():
        try:
            report = build_report(
                db, report_type, s_d, e_d, vehicle_id=vehicle_id, driver_id=driver_id
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return {
            **report,
            "report_type": report_type,
            "start_date": s_d.isoformat(),
            "end_date": e_d.isoformat(),
        }

    return cached_call(key, _build, ttl=25.0)


@router.get("/{report_type}/export")
def export_report(
    report_type: str,
    format: str = Query(default="pdf", pattern=r"^(pdf|excel|csv)$"),
    period: str = Query(default="this_month"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    vehicle_id: Optional[int] = Query(default=None),
    driver_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    s_d, e_d = resolve_date_range(period, start_date, end_date)
    try:
        report = build_report(
            db, report_type, s_d, e_d, vehicle_id=vehicle_id, driver_id=driver_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    filename_base = f"FleetPro_{report_type}_{s_d.isoformat()}_{e_d.isoformat()}"
    if format == "csv":
        data = export_report_csv(report)
        return Response(
            content=data,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename_base}.csv"'},
        )
    if format == "excel":
        data = export_report_excel(report)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename_base}.xlsx"'},
        )
    data = export_report_pdf(report, s_d, e_d)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename_base}.pdf"'},
    )
