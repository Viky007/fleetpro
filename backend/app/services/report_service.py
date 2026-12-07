import csv
import io
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any, Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.base import to_decimal
from app.models.driver import Driver
from app.models.finance import DriverSalaryRecord
from app.models.operations import FuelRecord, MaintenanceRecord
from app.models.vehicle import Vehicle
from app.services.pdf_service import generate_report_pdf


def build_report(
    db: Session,
    report_type: str,
    start_d: date,
    end_d: date,
    vehicle_id: Optional[int] = None,
    driver_id: Optional[int] = None,
) -> dict[str, Any]:
    if report_type not in ("fleet_summary", "all"):
        raise ValueError(f"Unsupported report type: {report_type}")

    start_ym = start_d.strftime("%Y-%m")
    end_ym = end_d.strftime("%Y-%m")

    # Vehicles (optionally narrowed by vehicle_id or assigned driver_id)
    v_q = select(Vehicle).order_by(Vehicle.id.asc())
    if vehicle_id:
        v_q = v_q.where(Vehicle.id == vehicle_id)
    elif driver_id:
        v_q = v_q.where(Vehicle.assigned_driver_id == driver_id)
    vehicles = db.scalars(v_q).all()
    filtered_vehicle_ids = [v.id for v in vehicles]

    # Drivers (optionally narrowed by driver_id or vehicle's assigned driver)
    d_q = select(Driver).order_by(Driver.id.asc())
    if driver_id:
        d_q = d_q.where(Driver.id == driver_id)
    elif vehicle_id:
        assigned_ids = [v.assigned_driver_id for v in vehicles if v.assigned_driver_id]
        d_q = d_q.where(Driver.id.in_(assigned_ids)) if assigned_ids else d_q.where(Driver.id == -1)
    drivers = db.scalars(d_q).all()

    # Fuel
    f_q = select(FuelRecord).where(FuelRecord.fuel_date >= start_d, FuelRecord.fuel_date <= end_d)
    if vehicle_id:
        f_q = f_q.where(FuelRecord.vehicle_id == vehicle_id)
    elif driver_id:
        f_q = (
            f_q.where(FuelRecord.vehicle_id.in_(filtered_vehicle_ids))
            if filtered_vehicle_ids
            else f_q.where(FuelRecord.id == -1)
        )
    fuel_records = db.scalars(f_q.order_by(FuelRecord.fuel_date.desc(), FuelRecord.id.desc())).all()

    # Maintenance
    m_q = select(MaintenanceRecord).where(
        MaintenanceRecord.service_date >= start_d,
        MaintenanceRecord.service_date <= end_d,
    )
    if vehicle_id:
        m_q = m_q.where(MaintenanceRecord.vehicle_id == vehicle_id)
    elif driver_id:
        m_q = (
            m_q.where(MaintenanceRecord.vehicle_id.in_(filtered_vehicle_ids))
            if filtered_vehicle_ids
            else m_q.where(MaintenanceRecord.id == -1)
        )
    maint_records = db.scalars(
        m_q.order_by(MaintenanceRecord.service_date.desc(), MaintenanceRecord.id.desc())
    ).all()

    # Driver Salaries
    s_q = select(DriverSalaryRecord).where(
        DriverSalaryRecord.salary_month >= start_ym,
        DriverSalaryRecord.salary_month <= end_ym,
    )
    if driver_id:
        s_q = s_q.where(DriverSalaryRecord.driver_id == driver_id)
    elif vehicle_id:
        assigned_ids = [v.assigned_driver_id for v in vehicles if v.assigned_driver_id]
        s_q = (
            s_q.where(DriverSalaryRecord.driver_id.in_(assigned_ids))
            if assigned_ids
            else s_q.where(DriverSalaryRecord.id == -1)
        )
    salary_records = db.scalars(
        s_q.order_by(DriverSalaryRecord.salary_month.desc(), DriverSalaryRecord.id.desc())
    ).all()

    # Per-vehicle & per-driver rollups
    fuel_by_v: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    maint_by_v: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    sal_by_d: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))

    fuel_total = Decimal("0.00")
    for fr in fuel_records:
        amt = to_decimal(fr.total_amount)
        fuel_total += amt
        fuel_by_v[fr.vehicle_id] += amt

    maint_total = Decimal("0.00")
    for mr in maint_records:
        if mr.status != "Cancelled":
            amt = to_decimal(mr.total_cost)
            maint_total += amt
            maint_by_v[mr.vehicle_id] += amt

    salary_gross = Decimal("0.00")
    salary_paid = Decimal("0.00")
    salary_pending = Decimal("0.00")
    for sr in salary_records:
        g = to_decimal(sr.gross_earned)
        salary_gross += g
        salary_paid += to_decimal(sr.paid_amount)
        salary_pending += to_decimal(sr.pending_amount)
        sal_by_d[sr.driver_id] += g

    columns = [
        "Section",
        "Code",
        "Date / Month",
        "Vehicle / Driver",
        "Details",
        "Status",
        "Amount (INR)",
    ]
    rows: list[list[Any]] = []

    for v in vehicles:
        v_spend = fuel_by_v[v.id] + maint_by_v[v.id]
        driver_label = v.assigned_driver.full_name if v.assigned_driver else "Unassigned"
        rows.append(
            [
                "Vehicle",
                v.vehicle_code,
                v.next_service_date.isoformat() if v.next_service_date else "-",
                f"{v.registration_number} ({v.vehicle_name})",
                f"{v.vehicle_type} | {v.current_odometer:,} km | Driver: {driver_label} | Fuel: {float(fuel_by_v[v.id]):,.2f} | Maint: {float(maint_by_v[v.id]):,.2f}",
                v.status,
                round(float(v_spend), 2),
            ]
        )

    for d in drivers:
        rows.append(
            [
                "Driver",
                d.driver_code,
                d.joining_date.isoformat(),
                d.full_name,
                f"{d.salary_type} | {d.phone} | Lic exp: {d.licence_expiry_date.isoformat()}",
                d.status,
                round(float(sal_by_d[d.id]), 2),
            ]
        )

    for fr in fuel_records:
        v_label = fr.vehicle.registration_number if fr.vehicle else f"Vehicle #{fr.vehicle_id}"
        rows.append(
            [
                "Fuel",
                fr.fuel_code,
                fr.fuel_date.isoformat(),
                v_label,
                f"{fr.fuel_type} | {float(fr.litres):.2f} L @ {float(fr.price_per_litre):.2f} | {fr.odometer:,} km | {fr.fuel_station or '-'}",
                "Recorded",
                round(float(fr.total_amount), 2),
            ]
        )

    for mr in maint_records:
        v_label = mr.vehicle.registration_number if mr.vehicle else f"Vehicle #{mr.vehicle_id}"
        rows.append(
            [
                "Maintenance",
                mr.maintenance_code,
                mr.service_date.isoformat(),
                v_label,
                f"{mr.category} | {mr.garage_name or '-'} | Labour: {float(mr.labour_cost):,.0f} | Parts: {float(mr.parts_cost):,.0f} | Other: {float(mr.other_cost):,.0f}",
                mr.status,
                round(float(mr.total_cost), 2),
            ]
        )

    for sr in salary_records:
        d_label = sr.driver.full_name if sr.driver else f"Driver #{sr.driver_id}"
        rows.append(
            [
                "Salary",
                sr.salary_code,
                sr.salary_month,
                d_label,
                f"{sr.salary_type} | Net: {float(sr.net_payable):,.2f} | Paid: {float(sr.paid_amount):,.2f} | Pending: {float(sr.pending_amount):,.2f}",
                sr.payment_status,
                round(float(sr.gross_earned), 2),
            ]
        )

    return {
        "title": "Complete Fleet Report",
        "columns": columns,
        "rows": rows,
        "summary": {
            "total_vehicles": len(vehicles),
            "active_drivers": sum(1 for d in drivers if d.status == "Active"),
            "total_drivers": len(drivers),
            "fuel_entries": len(fuel_records),
            "fuel_total": round(float(fuel_total), 2),
            "maintenance_entries": len(maint_records),
            "maintenance_total": round(float(maint_total), 2),
            "salary_entries": len(salary_records),
            "salary_gross_total": round(float(salary_gross), 2),
            "salary_paid_total": round(float(salary_paid), 2),
            "salary_pending_total": round(float(salary_pending), 2),
            "grand_total_spend": round(float(fuel_total + maint_total + salary_gross), 2),
        },
    }


def export_report_csv(report: dict[str, Any]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(report["columns"])
    for row in report["rows"]:
        writer.writerow(row)
    return buf.getvalue().encode("utf-8-sig")


def export_report_excel(report: dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = report["title"][:31]

    header_fill = PatternFill(start_color="2563EB", end_color="2563EB", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    ws.append(report["columns"])
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in report["rows"]:
        ws.append(row)

    for col in ws.columns:
        max_len = max((len(str(cell.value or "")) for cell in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 48)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def export_report_pdf(report: dict[str, Any], start_d: date, end_d: date) -> bytes:
    return generate_report_pdf(
        title=report["title"],
        subtitle=f"Period: {start_d.isoformat()} to {end_d.isoformat()} | Includes Vehicles, Drivers, Fuel, Maintenance & Salaries | Currency: INR",
        columns=report["columns"],
        rows=report["rows"],
    )
