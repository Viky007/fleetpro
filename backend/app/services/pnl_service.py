from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.base import to_decimal
from app.models.booking import Booking, Trip, TripExpense, TripPayment
from app.models.driver import Driver
from app.models.finance import (
    BusinessExpense,
    DriverAdvance,
    DriverSalaryPayment,
    DriverSalaryRecord,
    FinancialAdjustment,
)
from app.models.operations import FuelRecord, MaintenanceRecord
from app.models.vehicle import Vehicle, VehicleFinance


def resolve_date_range(
    period: str = "this_month",
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> Tuple[date, date]:
    today = date.today()
    if period == "today":
        return today, today
    if period == "this_week":
        start = today - timedelta(days=today.weekday())
        return start, today
    if period == "this_month":
        return today.replace(day=1), today
    if period == "previous_month":
        first_this = today.replace(day=1)
        last_prev = first_this - timedelta(days=1)
        return last_prev.replace(day=1), last_prev
    if period == "this_year":
        return date(today.year, 1, 1), today
    if period == "all_time":
        return date(2000, 1, 1), today
    if period == "custom" and start_date and end_date:
        return (start_date, end_date) if start_date <= end_date else (end_date, start_date)
    if start_date and end_date:
        return (start_date, end_date) if start_date <= end_date else (end_date, start_date)
    return today.replace(day=1), today


def _dt_bounds(start_d: date, end_d: date) -> Tuple[datetime, datetime]:
    start_dt = datetime.combine(start_d, time.min, tzinfo=timezone.utc)
    end_dt = datetime.combine(end_d, time.max, tzinfo=timezone.utc)
    return start_dt, end_dt


def _months_in_range(start_d: date, end_d: date) -> list[str]:
    months = []
    cur = start_d.replace(day=1)
    end_first = end_d.replace(day=1)
    while cur <= end_first:
        months.append(cur.strftime("%Y-%m"))
        _, last_day = monthrange(cur.year, cur.month)
        cur = cur.replace(day=last_day) + timedelta(days=1)
    return months


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_pnl_summary(
    db: Session,
    start_d: date,
    end_d: date,
    vehicle_id: Optional[int] = None,
) -> dict[str, Any]:
    start_dt, end_dt = _dt_bounds(start_d, end_d)
    months = set(_months_in_range(start_d, end_d))

    # 1. Completed Trips (Earned Revenue & Direct Trip Expenses)
    trip_q = select(Trip).where(Trip.status == "Completed")
    if vehicle_id:
        trip_q = trip_q.where(Trip.vehicle_id == vehicle_id)
    all_completed_trips = db.scalars(trip_q).all()

    completed_trips = [
        t
        for t in all_completed_trips
        if t.completed_at and start_dt <= _as_utc(t.completed_at) <= end_dt
    ]

    trip_revenue = sum((to_decimal(t.actual_trip_amount) for t in completed_trips), Decimal("0.00"))
    completed_trip_ids = {t.id for t in completed_trips}

    trip_fuel_expense = Decimal("0.00")
    trip_other_direct_expense = Decimal("0.00")
    trip_direct_by_vehicle: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    trip_fuel_by_vehicle: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    revenue_by_vehicle: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    trips_count_by_vehicle: dict[int, int] = defaultdict(int)

    for t in completed_trips:
        revenue_by_vehicle[t.vehicle_id] += to_decimal(t.actual_trip_amount)
        trips_count_by_vehicle[t.vehicle_id] += 1

    if completed_trip_ids:
        trip_expenses = db.scalars(
            select(TripExpense).where(TripExpense.trip_id.in_(completed_trip_ids))
        ).all()
        trip_vid_map = {t.id: t.vehicle_id for t in completed_trips}
        for te in trip_expenses:
            amt = to_decimal(te.amount)
            vid = trip_vid_map.get(te.trip_id)
            if te.category == "Fuel":
                trip_fuel_expense += amt
                if vid:
                    trip_fuel_by_vehicle[vid] += amt
            else:
                trip_other_direct_expense += amt
                if vid:
                    trip_direct_by_vehicle[vid] += amt

    # 2. Standalone Fuel Records (exclude ones already included in trip direct expenses!)
    fuel_q = select(FuelRecord).where(
        FuelRecord.fuel_date >= start_d,
        FuelRecord.fuel_date <= end_d,
    )
    if vehicle_id:
        fuel_q = fuel_q.where(FuelRecord.vehicle_id == vehicle_id)
    fuel_records = db.scalars(fuel_q).all()

    standalone_fuel_cost = Decimal("0.00")
    total_fuel_cash_outflow = Decimal("0.00")
    for fr in fuel_records:
        amt = to_decimal(fr.total_amount)
        total_fuel_cash_outflow += amt
        if not fr.included_in_trip_expense:
            standalone_fuel_cost += amt
            trip_fuel_by_vehicle[fr.vehicle_id] += amt

    total_fuel_cost = standalone_fuel_cost + trip_fuel_expense

    # 3. Maintenance Records
    maint_q = select(MaintenanceRecord).where(
        MaintenanceRecord.service_date >= start_d,
        MaintenanceRecord.service_date <= end_d,
        MaintenanceRecord.status != "Cancelled",
    )
    if vehicle_id:
        maint_q = maint_q.where(MaintenanceRecord.vehicle_id == vehicle_id)
    maint_records = db.scalars(maint_q).all()
    maintenance_by_vehicle: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    total_maintenance_cost = Decimal("0.00")
    for mr in maint_records:
        amt = to_decimal(mr.total_cost)
        total_maintenance_cost += amt
        maintenance_by_vehicle[mr.vehicle_id] += amt

    # 4. Driver Salaries (only when not filtering to a single vehicle, or allocate proportionally if desired)
    total_driver_salary = Decimal("0.00")
    if not vehicle_id:
        salary_records = db.scalars(
            select(DriverSalaryRecord).where(DriverSalaryRecord.salary_month.in_(months))
        ).all()
        total_driver_salary = sum(
            (to_decimal(sr.gross_earned) for sr in salary_records), Decimal("0.00")
        )

    # 5. Business Expenses
    exp_q = select(BusinessExpense).where(
        BusinessExpense.expense_date >= start_d,
        BusinessExpense.expense_date <= end_d,
    )
    if vehicle_id:
        exp_q = exp_q.where(BusinessExpense.vehicle_id == vehicle_id)
    biz_expenses = db.scalars(exp_q).all()

    loan_interest_cost = Decimal("0.00")
    loan_principal_cashflow = Decimal("0.00")
    taxes_cost = Decimal("0.00")
    other_operating_expenses = Decimal("0.00")
    biz_op_by_vehicle: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    expense_by_category: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))

    for be in biz_expenses:
        amt = to_decimal(be.amount)
        expense_by_category[be.category] += amt
        if be.is_cash_flow_only or be.category == "Loan Principal":
            loan_principal_cashflow += amt
        else:
            if be.category == "Loan Interest":
                loan_interest_cost += amt
            elif be.category in ("Taxes", "Road Tax"):
                taxes_cost += amt
            else:
                other_operating_expenses += amt
            if be.vehicle_id:
                biz_op_by_vehicle[be.vehicle_id] += amt

    # 6. Vehicle Depreciation (from VehicleFinance for active months in range)
    v_q = select(Vehicle)
    if vehicle_id:
        v_q = v_q.where(Vehicle.id == vehicle_id)
    vehicles = db.scalars(v_q.order_by(Vehicle.id.asc())).all()
    vehicle_map = {v.id: v for v in vehicles}

    vf_q = select(VehicleFinance)
    if vehicle_id:
        vf_q = vf_q.where(VehicleFinance.vehicle_id == vehicle_id)
    finances = db.scalars(vf_q).all()
    depreciation_by_vehicle: dict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    total_depreciation = Decimal("0.00")
    months_count = max(len(months), 1)
    for vf in finances:
        v = vehicle_map.get(vf.vehicle_id)
        if not v or v.status in ("Sold",):
            continue
        dep = to_decimal(vf.monthly_depreciation) * months_count
        total_depreciation += dep
        depreciation_by_vehicle[vf.vehicle_id] += dep

    # 7. Auditable Adjustments
    adj_q = select(FinancialAdjustment).where(
        FinancialAdjustment.adjustment_date >= start_d,
        FinancialAdjustment.adjustment_date <= end_d,
    )
    if vehicle_id:
        adj_q = adj_q.where(FinancialAdjustment.vehicle_id == vehicle_id)
    adjustments = db.scalars(adj_q).all()
    rev_adjustment = Decimal("0.00")
    exp_adjustment = Decimal("0.00")
    for adj in adjustments:
        amt = to_decimal(adj.amount)
        if adj.adjustment_type == "revenue_credit":
            rev_adjustment += amt
        elif adj.adjustment_type == "revenue_debit":
            rev_adjustment -= amt
        elif adj.adjustment_type == "expense_add":
            exp_adjustment += amt
        elif adj.adjustment_type == "expense_reduce":
            exp_adjustment -= amt

    total_revenue = trip_revenue + rev_adjustment
    total_operating_expenses = (
        total_fuel_cost
        + trip_other_direct_expense
        + total_maintenance_cost
        + total_driver_salary
        + loan_interest_cost
        + taxes_cost
        + other_operating_expenses
        + total_depreciation
        + exp_adjustment
    )
    net_operating_profit = total_revenue - total_operating_expenses

    # 8. Cash Flow Statement (Actual Cash Received vs Cash Paid Out)
    pay_q = select(TripPayment).where(
        TripPayment.payment_date >= start_dt,
        TripPayment.payment_date <= end_dt,
    )
    all_payments = db.scalars(pay_q).all()
    if vehicle_id:
        v_booking_ids = set(
            db.scalars(select(Booking.id).where(Booking.vehicle_id == vehicle_id)).all()
        )
        all_payments = [p for p in all_payments if p.booking_id in v_booking_ids]

    cash_inflow = sum((to_decimal(p.amount) for p in all_payments), Decimal("0.00"))

    salary_cash_outflow = Decimal("0.00")
    advances_cash_outflow = Decimal("0.00")
    if not vehicle_id:
        sal_payments = db.scalars(
            select(DriverSalaryPayment).where(
                DriverSalaryPayment.payment_date >= start_d,
                DriverSalaryPayment.payment_date <= end_d,
            )
        ).all()
        salary_cash_outflow = sum((to_decimal(sp.amount) for sp in sal_payments), Decimal("0.00"))

        adv_records = db.scalars(
            select(DriverAdvance).where(
                DriverAdvance.advance_date >= start_d,
                DriverAdvance.advance_date <= end_d,
            )
        ).all()
        advances_cash_outflow = sum((to_decimal(ar.amount) for ar in adv_records), Decimal("0.00"))

    cash_outflow = (
        total_fuel_cash_outflow
        + trip_other_direct_expense
        + total_maintenance_cost
        + salary_cash_outflow
        + advances_cash_outflow
        + loan_interest_cost
        + taxes_cost
        + other_operating_expenses
        + loan_principal_cashflow
    )
    net_cash_flow = cash_inflow - cash_outflow

    # 9. Vehicle-wise Breakdown (reusing preloaded vehicles)
    vehicle_breakdown = []
    for v in vehicles:
        v_rev = revenue_by_vehicle[v.id]
        v_fuel = trip_fuel_by_vehicle[v.id]
        v_maint = maintenance_by_vehicle[v.id]
        v_direct = trip_direct_by_vehicle[v.id]
        v_biz = biz_op_by_vehicle[v.id]
        v_dep = depreciation_by_vehicle[v.id]
        v_exp = v_fuel + v_maint + v_direct + v_biz + v_dep
        v_profit = v_rev - v_exp
        vehicle_breakdown.append(
            {
                "vehicle_id": v.id,
                "vehicle_code": v.vehicle_code,
                "registration_number": v.registration_number,
                "vehicle_name": v.vehicle_name,
                "trips_count": trips_count_by_vehicle[v.id],
                "revenue": float(v_rev),
                "fuel_cost": float(v_fuel),
                "maintenance_cost": float(v_maint),
                "direct_trip_expenses": float(v_direct),
                "other_vehicle_expenses": float(v_biz),
                "depreciation": float(v_dep),
                "total_expenses": float(v_exp),
                "profit": float(v_profit),
            }
        )

    return {
        "start_date": start_d.isoformat(),
        "end_date": end_d.isoformat(),
        "total_revenue": float(total_revenue),
        "trip_revenue": float(trip_revenue),
        "revenue_adjustments": float(rev_adjustment),
        "total_operating_expenses": float(total_operating_expenses),
        "operating_profit": float(net_operating_profit),
        "breakdown": {
            "fuel_cost": float(total_fuel_cost),
            "trip_direct_other": float(trip_other_direct_expense),
            "maintenance_cost": float(total_maintenance_cost),
            "driver_salary": float(total_driver_salary),
            "loan_interest": float(loan_interest_cost),
            "taxes": float(taxes_cost),
            "other_business_expenses": float(other_operating_expenses),
            "depreciation": float(total_depreciation),
            "expense_adjustments": float(exp_adjustment),
        },
        "cash_flow": {
            "cash_inflow": float(cash_inflow),
            "cash_outflow": float(cash_outflow),
            "loan_principal_repayment": float(loan_principal_cashflow),
            "salary_payments_cash": float(salary_cash_outflow),
            "driver_advances_cash": float(advances_cash_outflow),
            "net_cash_flow": float(net_cash_flow),
        },
        "general_expense_categories": {k: float(v) for k, v in expense_by_category.items()},
        "vehicle_breakdown": vehicle_breakdown,
        "completed_trips_count": len(completed_trips),
    }


def compute_monthly_series(db: Session, year: int) -> list[dict[str, Any]]:
    """Compute all 12 months of revenue, expenses, profit, fuel, and maintenance in one DB pass."""
    year_start_d = date(year, 1, 1)
    year_end_d = date(year, 12, 31)
    year_start_dt, year_end_dt = _dt_bounds(year_start_d, year_end_d)

    rev_by_m = defaultdict(lambda: Decimal("0.00"))
    fuel_by_m = defaultdict(lambda: Decimal("0.00"))
    maint_by_m = defaultdict(lambda: Decimal("0.00"))
    exp_by_m = defaultdict(lambda: Decimal("0.00"))

    completed_trips = db.scalars(
        select(Trip).where(
            Trip.status == "Completed",
            Trip.completed_at >= year_start_dt,
            Trip.completed_at <= year_end_dt,
        )
    ).all()
    trip_month_map: dict[int, int] = {}
    for t in completed_trips:
        if t.completed_at:
            m = _as_utc(t.completed_at).month
            trip_month_map[t.id] = m
            rev_by_m[m] += to_decimal(t.actual_trip_amount)

    if trip_month_map:
        trip_exps = db.scalars(
            select(TripExpense).where(TripExpense.trip_id.in_(trip_month_map.keys()))
        ).all()
        for te in trip_exps:
            m = trip_month_map[te.trip_id]
            amt = to_decimal(te.amount)
            exp_by_m[m] += amt
            if te.category == "Fuel":
                fuel_by_m[m] += amt

    fuel_recs = db.scalars(
        select(FuelRecord).where(
            FuelRecord.fuel_date >= year_start_d,
            FuelRecord.fuel_date <= year_end_d,
            FuelRecord.included_in_trip_expense.is_(False),
        )
    ).all()
    for fr in fuel_recs:
        m = fr.fuel_date.month
        amt = to_decimal(fr.total_amount)
        fuel_by_m[m] += amt
        exp_by_m[m] += amt

    maint_recs = db.scalars(
        select(MaintenanceRecord).where(
            MaintenanceRecord.service_date >= year_start_d,
            MaintenanceRecord.service_date <= year_end_d,
            MaintenanceRecord.status != "Cancelled",
        )
    ).all()
    for mr in maint_recs:
        m = mr.service_date.month
        amt = to_decimal(mr.total_cost)
        maint_by_m[m] += amt
        exp_by_m[m] += amt

    sal_recs = db.scalars(
        select(DriverSalaryRecord).where(
            DriverSalaryRecord.salary_month >= f"{year}-01",
            DriverSalaryRecord.salary_month <= f"{year}-12",
        )
    ).all()
    for sr in sal_recs:
        try:
            m = int(sr.salary_month.split("-")[1])
            exp_by_m[m] += to_decimal(sr.gross_earned)
        except (ValueError, IndexError):
            pass

    biz_exps = db.scalars(
        select(BusinessExpense).where(
            BusinessExpense.expense_date >= year_start_d,
            BusinessExpense.expense_date <= year_end_d,
            BusinessExpense.is_cash_flow_only.is_(False),
            BusinessExpense.category != "Loan Principal",
        )
    ).all()
    for be in biz_exps:
        exp_by_m[be.expense_date.month] += to_decimal(be.amount)

    # Monthly depreciation across active non-sold vehicles
    vehicles = db.scalars(select(Vehicle)).all()
    active_vids = {v.id for v in vehicles if v.status != "Sold"}
    finances = db.scalars(select(VehicleFinance)).all()
    monthly_dep_total = sum(
        (to_decimal(vf.monthly_depreciation) for vf in finances if vf.vehicle_id in active_vids),
        Decimal("0.00"),
    )

    adjs = db.scalars(
        select(FinancialAdjustment).where(
            FinancialAdjustment.adjustment_date >= year_start_d,
            FinancialAdjustment.adjustment_date <= year_end_d,
        )
    ).all()
    for adj in adjs:
        m = adj.adjustment_date.month
        amt = to_decimal(adj.amount)
        if adj.adjustment_type == "revenue_credit":
            rev_by_m[m] += amt
        elif adj.adjustment_type == "revenue_debit":
            rev_by_m[m] -= amt
        elif adj.adjustment_type == "expense_add":
            exp_by_m[m] += amt
        elif adj.adjustment_type == "expense_reduce":
            exp_by_m[m] -= amt

    series = []
    for month in range(1, 13):
        s_d = date(year, month, 1)
        rev = rev_by_m[month]
        exp = exp_by_m[month] + (monthly_dep_total if rev > 0 or exp_by_m[month] > 0 else Decimal("0.00"))
        series.append(
            {
                "month": s_d.strftime("%b"),
                "month_key": s_d.strftime("%Y-%m"),
                "revenue": float(rev),
                "expenses": float(exp),
                "profit": float(rev - exp),
                "fuel_cost": float(fuel_by_m[month]),
                "maintenance_cost": float(maint_by_m[month]),
            }
        )
    return series
