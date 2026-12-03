import csv
import io
from collections import defaultdict
from datetime import date, datetime, time, timezone
from typing import Any, List, Optional, Tuple

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.base import to_decimal
from app.models.booking import Trip, TripPayment
from app.models.finance import BusinessExpense, DriverSalaryRecord
from app.models.operations import FuelRecord, MaintenanceRecord
from app.services.pdf_service import generate_report_pdf
from app.services.pnl_service import compute_pnl_summary


def _dt_bounds(start_d: date, end_d: date) -> Tuple[datetime, datetime]:
    return (
        datetime.combine(start_d, time.min, tzinfo=timezone.utc),
        datetime.combine(end_d, time.max, tzinfo=timezone.utc),
    )


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def build_report(
    db: Session,
    report_type: str,
    start_d: date,
    end_d: date,
    vehicle_id: Optional[int] = None,
    driver_id: Optional[int] = None,
) -> dict[str, Any]:
    start_dt, end_dt = _dt_bounds(start_d, end_d)

    def _filtered_completed_trips():
        q = select(Trip).where(Trip.status == "Completed")
        if vehicle_id:
            q = q.where(Trip.vehicle_id == vehicle_id)
        if driver_id:
            q = q.where(Trip.driver_id == driver_id)
        rows = db.scalars(q.order_by(Trip.completed_at.desc())).all()
        return [t for t in rows if t.completed_at and start_dt <= _as_utc(t.completed_at) <= end_dt]

    if report_type in ("daily_revenue", "weekly_revenue", "monthly_revenue", "yearly_revenue"):
        trips = _filtered_completed_trips()
        buckets: dict[str, dict[str, Any]] = defaultdict(
            lambda: {"trips": 0, "distance_km": 0, "revenue": 0.0, "direct_expenses": 0.0, "contribution": 0.0, "collected": 0.0}
        )
        for t in trips:
            dt = _as_utc(t.completed_at).date()
            if report_type == "daily_revenue":
                key = dt.isoformat()
            elif report_type == "weekly_revenue":
                iso = dt.isocalendar()
                key = f"{iso.year}-W{iso.week:02d}"
            elif report_type == "monthly_revenue":
                key = dt.strftime("%Y-%m")
            else:
                key = str(dt.year)
            b = buckets[key]
            b["trips"] += 1
            b["distance_km"] += t.total_distance_km
            b["revenue"] += float(t.actual_trip_amount)
            b["direct_expenses"] += float(t.direct_expenses_total)
            b["contribution"] += float(t.trip_contribution)
            b["collected"] += float(t.amount_received)

        titles = {
            "daily_revenue": "Daily Revenue Report",
            "weekly_revenue": "Weekly Revenue Report",
            "monthly_revenue": "Monthly Revenue Report",
            "yearly_revenue": "Yearly Revenue Report",
        }
        columns = ["Period", "Completed Trips", "Distance (km)", "Trip Revenue (INR)", "Direct Expenses (INR)", "Contribution (INR)", "Collected (INR)"]
        rows = [
            [
                k,
                v["trips"],
                v["distance_km"],
                round(v["revenue"], 2),
                round(v["direct_expenses"], 2),
                round(v["contribution"], 2),
                round(v["collected"], 2),
            ]
            for k, v in sorted(buckets.items())
        ]
        return {"title": titles[report_type], "columns": columns, "rows": rows}

    if report_type == "profit_loss":
        pnl = compute_pnl_summary(db, start_d, end_d, vehicle_id=vehicle_id)
        bd = pnl["breakdown"]
        cf = pnl["cash_flow"]
        columns = ["Line Item", "Category", "Amount (INR)"]
        rows = [
            ["Trip Revenue (Completed Trips)", "Income", round(pnl["trip_revenue"], 2)],
            ["Revenue Adjustments", "Income", round(pnl["revenue_adjustments"], 2)],
            ["Total Earned Revenue", "Income Total", round(pnl["total_revenue"], 2)],
            ["Fuel Cost", "Operating Expense", round(bd["fuel_cost"], 2)],
            ["Trip Direct Other Expenses", "Operating Expense", round(bd["trip_direct_other"], 2)],
            ["Maintenance Cost", "Operating Expense", round(bd["maintenance_cost"], 2)],
            ["Driver Salary (Earned)", "Operating Expense", round(bd["driver_salary"], 2)],
            ["Loan Interest", "Operating Expense", round(bd["loan_interest"], 2)],
            ["Taxes & Road Tax", "Operating Expense", round(bd["taxes"], 2)],
            ["Other Business Expenses", "Operating Expense", round(bd["other_business_expenses"], 2)],
            ["Vehicle Depreciation", "Operating Expense", round(bd["depreciation"], 2)],
            ["Expense Adjustments", "Operating Expense", round(bd["expense_adjustments"], 2)],
            ["Total Operating Expenses", "Expense Total", round(pnl["total_operating_expenses"], 2)],
            ["Net Operating Profit", "Profit", round(pnl["operating_profit"], 2)],
            ["Cash Inflow (Payments Received)", "Cash Flow", round(cf["cash_inflow"], 2)],
            ["Cash Outflow (incl. Loan Principal)", "Cash Flow", round(cf["cash_outflow"], 2)],
            ["Net Cash Flow", "Cash Flow", round(cf["net_cash_flow"], 2)],
        ]
        return {"title": "Profit & Loss Report", "columns": columns, "rows": rows}

    if report_type == "vehicle_profit":
        pnl = compute_pnl_summary(db, start_d, end_d, vehicle_id=vehicle_id)
        columns = ["Vehicle Code", "Reg No", "Vehicle", "Trips", "Revenue (INR)", "Fuel (INR)", "Maintenance (INR)", "Other & Dep (INR)", "Total Expenses (INR)", "Net Profit (INR)"]
        rows = [
            [
                v["vehicle_code"],
                v["registration_number"],
                v["vehicle_name"],
                v["trips_count"],
                round(v["revenue"], 2),
                round(v["fuel_cost"], 2),
                round(v["maintenance_cost"], 2),
                round(v["direct_trip_expenses"] + v["other_vehicle_expenses"] + v["depreciation"], 2),
                round(v["total_expenses"], 2),
                round(v["profit"], 2),
            ]
            for v in pnl["vehicle_breakdown"]
        ]
        return {"title": "Vehicle-wise Profit Report", "columns": columns, "rows": rows}

    if report_type == "driver_salary":
        start_ym = start_d.strftime("%Y-%m")
        end_ym = end_d.strftime("%Y-%m")
        q = select(DriverSalaryRecord).where(
            DriverSalaryRecord.salary_month >= start_ym,
            DriverSalaryRecord.salary_month <= end_ym,
        )
        if driver_id:
            q = q.where(DriverSalaryRecord.driver_id == driver_id)
        records = db.scalars(q.order_by(DriverSalaryRecord.salary_month.desc())).all()
        columns = ["Salary Code", "Month", "Driver", "Method", "Gross Earned (INR)", "Advance Adj (INR)", "Net Payable (INR)", "Paid (INR)", "Pending (INR)", "Status"]
        rows = [
            [
                r.salary_code,
                r.salary_month,
                r.driver.full_name if r.driver else f"Driver #{r.driver_id}",
                r.salary_type,
                float(r.gross_earned),
                float(r.advance_adjustment),
                float(r.net_payable),
                float(r.paid_amount),
                float(r.pending_amount),
                r.payment_status,
            ]
            for r in records
        ]
        return {"title": "Driver Salary Report", "columns": columns, "rows": rows}

    if report_type == "fuel_expense":
        q = select(FuelRecord).where(FuelRecord.fuel_date >= start_d, FuelRecord.fuel_date <= end_d)
        if vehicle_id:
            q = q.where(FuelRecord.vehicle_id == vehicle_id)
        records = db.scalars(q.order_by(FuelRecord.fuel_date.desc())).all()
        columns = ["Fuel Code", "Date", "Vehicle", "Fuel Type", "Litres", "Price/L (INR)", "Total (INR)", "Odometer", "Station", "Linked to Trip"]
        rows = [
            [
                r.fuel_code,
                r.fuel_date.isoformat(),
                r.vehicle.registration_number if r.vehicle else str(r.vehicle_id),
                r.fuel_type,
                float(r.litres),
                float(r.price_per_litre),
                float(r.total_amount),
                r.odometer,
                r.fuel_station or "-",
                "Yes (Trip)" if r.included_in_trip_expense else "No",
            ]
            for r in records
        ]
        return {"title": "Fuel Expense Report", "columns": columns, "rows": rows}

    if report_type == "maintenance":
        q = select(MaintenanceRecord).where(
            MaintenanceRecord.service_date >= start_d,
            MaintenanceRecord.service_date <= end_d,
        )
        if vehicle_id:
            q = q.where(MaintenanceRecord.vehicle_id == vehicle_id)
        records = db.scalars(q.order_by(MaintenanceRecord.service_date.desc())).all()
        columns = ["Code", "Date", "Vehicle", "Category", "Garage", "Labour (INR)", "Parts (INR)", "Other (INR)", "Total (INR)", "Status"]
        rows = [
            [
                r.maintenance_code,
                r.service_date.isoformat(),
                r.vehicle.registration_number if r.vehicle else str(r.vehicle_id),
                r.category,
                r.garage_name or "-",
                float(r.labour_cost),
                float(r.parts_cost),
                float(r.other_cost),
                float(r.total_cost),
                r.status,
            ]
            for r in records
        ]
        return {"title": "Maintenance Report", "columns": columns, "rows": rows}

    if report_type == "customer_payment":
        payments = db.scalars(select(TripPayment).order_by(TripPayment.payment_date.desc())).all()
        filtered = [p for p in payments if p.payment_date and start_dt <= _as_utc(p.payment_date) <= end_dt]
        columns = ["Payment Code", "Date", "Customer", "Booking/Trip", "Method", "Advance", "Amount (INR)", "Reference"]
        rows = [
            [
                p.payment_code,
                _as_utc(p.payment_date).strftime("%Y-%m-%d"),
                p.customer.name if p.customer else str(p.customer_id),
                p.trip.trip_code if p.trip else (p.booking.booking_code if p.booking else "-"),
                p.payment_method,
                "Yes" if p.is_advance else "No",
                float(p.amount),
                p.transaction_reference or "-",
            ]
            for p in filtered
        ]
        return {"title": "Customer Payment Report", "columns": columns, "rows": rows}

    if report_type == "pending_payment":
        q = select(Trip).where(Trip.remaining_balance > 0, Trip.status != "Cancelled")
        if vehicle_id:
            q = q.where(Trip.vehicle_id == vehicle_id)
        if driver_id:
            q = q.where(Trip.driver_id == driver_id)
        trips = db.scalars(q.order_by(Trip.id.desc())).all()
        columns = ["Trip Code", "Customer", "Phone", "Vehicle", "Trip Amount (INR)", "Received (INR)", "Pending Balance (INR)", "Payment Status"]
        rows = [
            [
                t.trip_code,
                t.customer.name if t.customer else "-",
                t.customer.phone if t.customer else "-",
                t.vehicle.registration_number if t.vehicle else "-",
                float(t.actual_trip_amount),
                float(t.amount_received),
                float(t.remaining_balance),
                t.payment_status,
            ]
            for t in trips
        ]
        return {"title": "Pending Payment Report", "columns": columns, "rows": rows}

    if report_type == "trip_history":
        q = select(Trip)
        if vehicle_id:
            q = q.where(Trip.vehicle_id == vehicle_id)
        if driver_id:
            q = q.where(Trip.driver_id == driver_id)
        trips = db.scalars(q.order_by(Trip.id.desc())).all()
        filtered = []
        for t in trips:
            ref_dt = t.completed_at or t.started_at or t.created_at
            if ref_dt and start_dt <= _as_utc(ref_dt) <= end_dt:
                filtered.append(t)
        columns = ["Trip Code", "Date", "Customer", "Route", "Vehicle", "Driver", "Distance (km)", "Revenue (INR)", "Direct Exp (INR)", "Contribution (INR)", "Status"]
        rows = [
            [
                t.trip_code,
                _as_utc(t.completed_at or t.started_at or t.created_at).strftime("%Y-%m-%d"),
                t.customer.name if t.customer else "-",
                f"{t.booking.pickup_location} -> {t.booking.destination}" if t.booking else "-",
                t.vehicle.registration_number if t.vehicle else "-",
                t.driver.full_name if t.driver else "-",
                t.total_distance_km,
                float(t.actual_trip_amount),
                float(t.direct_expenses_total),
                float(t.trip_contribution),
                t.status,
            ]
            for t in filtered
        ]
        return {"title": "Trip History Report", "columns": columns, "rows": rows}

    if report_type == "general_expense":
        q = select(BusinessExpense).where(
            BusinessExpense.expense_date >= start_d,
            BusinessExpense.expense_date <= end_d,
        )
        if vehicle_id:
            q = q.where(BusinessExpense.vehicle_id == vehicle_id)
        expenses = db.scalars(q.order_by(BusinessExpense.expense_date.desc())).all()
        columns = ["Expense Code", "Date", "Category", "Description", "Vehicle", "Payment Method", "Type", "Amount (INR)"]
        rows = [
            [
                e.expense_code,
                e.expense_date.isoformat(),
                e.category,
                e.description,
                e.vehicle.registration_number if e.vehicle else "Business-wide",
                e.payment_method,
                "Cash Flow Only" if e.is_cash_flow_only else "Operating",
                float(e.amount),
            ]
            for e in expenses
        ]
        return {"title": "General Expense Report", "columns": columns, "rows": rows}

    raise ValueError(f"Unsupported report type: {report_type}")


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
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 40)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def export_report_pdf(report: dict[str, Any], start_d: date, end_d: date) -> bytes:
    return generate_report_pdf(
        title=report["title"],
        subtitle=f"Period: {start_d.isoformat()} to {end_d.isoformat()} | Currency: INR",
        columns=report["columns"],
        rows=report["rows"],
    )
