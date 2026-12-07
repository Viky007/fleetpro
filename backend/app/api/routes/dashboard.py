from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_owner
from app.core.cache import cached_call
from app.core.database import get_read_db
from app.models.base import to_decimal
from app.models.driver import Driver
from app.models.finance import DriverSalaryRecord
from app.models.operations import FuelRecord, MaintenanceRecord
from app.models.system import Notification
from app.models.user import User
from app.models.vehicle import Vehicle
from app.services.pnl_service import resolve_date_range

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("")
def get_dashboard(
    period: str = Query(default="this_month"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_read_db),
    _: User = Depends(get_current_owner),
):
    s_d, e_d = resolve_date_range(period, start_date, end_date)
    cache_key = f"dashboard:{period}:{s_d.isoformat()}:{e_d.isoformat()}"

    def _build() -> dict:
        all_vehicles = db.scalars(select(Vehicle)).all()
        total_vehicles = len(all_vehicles)
        available_vehicles = sum(1 for v in all_vehicles if v.status == "Available")
        running_vehicles = sum(1 for v in all_vehicles if v.status == "Running")
        maintenance_vehicles = sum(1 for v in all_vehicles if v.status == "Under Maintenance")

        active_drivers = db.scalars(select(Driver).where(Driver.status == "Active")).all()
        total_drivers = len(active_drivers)

        # Period Fuel, Maintenance, Business Expenses, Salaries
        fuel_rows = db.scalars(
            select(FuelRecord).where(FuelRecord.fuel_date >= s_d, FuelRecord.fuel_date <= e_d)
        ).all()
        maint_rows = db.scalars(
            select(MaintenanceRecord).where(
                MaintenanceRecord.service_date >= s_d,
                MaintenanceRecord.service_date <= e_d,
                MaintenanceRecord.status != "Cancelled",
            )
        ).all()

        start_ym, end_ym = s_d.strftime("%Y-%m"), e_d.strftime("%Y-%m")
        period_salaries = db.scalars(
            select(DriverSalaryRecord).where(
                DriverSalaryRecord.salary_month >= start_ym,
                DriverSalaryRecord.salary_month <= end_ym,
            )
        ).all()

        total_fuel = sum((to_decimal(f.total_amount) for f in fuel_rows), Decimal("0.00"))
        total_maint = sum((to_decimal(m.total_cost) for m in maint_rows), Decimal("0.00"))
        total_salary = sum((to_decimal(s.gross_earned) for s in period_salaries), Decimal("0.00"))

        pending_salaries_all = db.scalars(
            select(DriverSalaryRecord)
            .where(DriverSalaryRecord.pending_amount > Decimal("0.00"))
            .order_by(DriverSalaryRecord.id.desc())
        ).all()
        pending_driver_salaries = sum(
            (to_decimal(s.pending_amount) for s in pending_salaries_all),
            Decimal("0.00"),
        )

        # Vehicle-wise spend comparison (fuel + maintenance)
        fuel_by_v: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
        maint_by_v: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
        for f in fuel_rows:
            fuel_by_v[f.vehicle_id] += to_decimal(f.total_amount)
        for m in maint_rows:
            maint_by_v[m.vehicle_id] += to_decimal(m.total_cost)

        vehicle_expenses = [
            {
                "vehicle_id": v.id,
                "registration_number": v.registration_number,
                "vehicle_name": v.vehicle_name,
                "fuel_cost": float(fuel_by_v[v.id]),
                "maintenance_cost": float(maint_by_v[v.id]),
                "total_expenses": float(fuel_by_v[v.id] + maint_by_v[v.id]),
            }
            for v in all_vehicles
        ]

        # Monthly Fuel, Maintenance & Driver Salaries for the selected year
        year = e_d.year
        y_start, y_end = date(year, 1, 1), date(year, 12, 31)
        y_fuel = db.scalars(
            select(FuelRecord).where(FuelRecord.fuel_date >= y_start, FuelRecord.fuel_date <= y_end)
        ).all()
        y_maint = db.scalars(
            select(MaintenanceRecord).where(
                MaintenanceRecord.service_date >= y_start,
                MaintenanceRecord.service_date <= y_end,
                MaintenanceRecord.status != "Cancelled",
            )
        ).all()
        y_sal = db.scalars(
            select(DriverSalaryRecord).where(
                DriverSalaryRecord.salary_month >= f"{year}-01",
                DriverSalaryRecord.salary_month <= f"{year}-12",
            )
        ).all()

        m_fuel: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
        m_maint: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
        m_sal: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
        for f in y_fuel:
            m_fuel[f.fuel_date.month] += to_decimal(f.total_amount)
        for m in y_maint:
            m_maint[m.service_date.month] += to_decimal(m.total_cost)
        for s in y_sal:
            try:
                m_sal[int(s.salary_month.split("-")[1])] += to_decimal(s.gross_earned)
            except (ValueError, IndexError):
                pass

        monthly_series = [
            {
                "month": date(year, mo, 1).strftime("%b"),
                "month_key": f"{year}-{mo:02d}",
                "fuel_cost": float(m_fuel[mo]),
                "maintenance_cost": float(m_maint[mo]),
                "driver_salary": float(m_sal[mo]),
            }
            for mo in range(1, 13)
        ]

        recent_maintenance = db.scalars(
            select(MaintenanceRecord)
            .order_by(MaintenanceRecord.service_date.desc(), MaintenanceRecord.id.desc())
            .limit(6)
        ).all()

        today = date.today()
        horizon = today + timedelta(days=30)
        active_vehicles = [v for v in all_vehicles if v.status not in ("Inactive", "Sold")]

        upcoming_services = []
        expiring_documents = []
        for v in active_vehicles:
            if v.next_service_date and v.next_service_date <= horizon:
                upcoming_services.append(
                    {
                        "vehicle_id": v.id,
                        "registration_number": v.registration_number,
                        "vehicle_name": v.vehicle_name,
                        "next_service_date": v.next_service_date,
                        "next_service_km": v.next_service_km,
                        "current_odometer": v.current_odometer,
                    }
                )
            elif v.next_service_km and (v.next_service_km - v.current_odometer) <= 500:
                upcoming_services.append(
                    {
                        "vehicle_id": v.id,
                        "registration_number": v.registration_number,
                        "vehicle_name": v.vehicle_name,
                        "next_service_date": v.next_service_date,
                        "next_service_km": v.next_service_km,
                        "current_odometer": v.current_odometer,
                    }
                )

            for doc_name, exp_d in [
                ("Insurance", v.insurance_expiry),
                ("FC", v.fc_expiry),
                ("Permit", v.permit_expiry),
                ("PUC", v.puc_expiry),
            ]:
                if exp_d and exp_d <= horizon:
                    expiring_documents.append(
                        {
                            "entity_type": "vehicle",
                            "entity_id": v.id,
                            "label": f"{v.registration_number} - {doc_name}",
                            "expiry_date": exp_d,
                            "days_left": (exp_d - today).days,
                        }
                    )

        for d in active_drivers:
            if d.licence_expiry_date <= horizon:
                expiring_documents.append(
                    {
                        "entity_type": "driver",
                        "entity_id": d.id,
                        "label": f"{d.full_name} - Driving Licence",
                        "expiry_date": d.licence_expiry_date,
                        "days_left": (d.licence_expiry_date - today).days,
                    }
                )

        expiring_documents.sort(key=lambda x: x["expiry_date"])

        unread_count = (
            db.scalar(
                select(func.count(Notification.id)).where(
                    Notification.is_read.is_(False),
                    Notification.is_dismissed.is_(False),
                )
            )
            or 0
        )

        return {
            "date_range": {
                "start_date": s_d.isoformat(),
                "end_date": e_d.isoformat(),
                "period": period,
            },
            "kpis": {
                "total_vehicles": total_vehicles,
                "available_vehicles": available_vehicles,
                "running_vehicles": running_vehicles,
                "vehicles_under_maintenance": maintenance_vehicles,
                "total_drivers": total_drivers,
                "total_fuel_expense": float(total_fuel),
                "total_maintenance_expense": float(total_maint),
                "total_driver_salaries": float(total_salary),
                "pending_driver_salaries": float(pending_driver_salaries),
            },
            "charts": {
                "monthly_series": monthly_series,
                "vehicle_expenses": vehicle_expenses,
            },
            "recent_maintenance": [
                {
                    "id": m.id,
                    "maintenance_code": m.maintenance_code,
                    "vehicle": m.vehicle.registration_number if m.vehicle else "-",
                    "category": m.category,
                    "total_cost": float(m.total_cost),
                    "service_date": m.service_date,
                    "status": m.status,
                }
                for m in recent_maintenance
            ],
            "upcoming_services": upcoming_services,
            "expiring_documents": expiring_documents,
            "pending_driver_salaries_list": [
                {
                    "salary_id": s.id,
                    "salary_code": s.salary_code,
                    "driver_name": s.driver.full_name if s.driver else "-",
                    "salary_month": s.salary_month,
                    "pending_amount": float(s.pending_amount),
                }
                for s in pending_salaries_all[:6]
            ],
            "unread_notifications_count": unread_count,
        }

    return cached_call(cache_key, _build, ttl=20.0)
