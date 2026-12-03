import React, { useEffect, useState } from "react";
import { Plus, TrendingUp, IndianRupee, Receipt, ArrowRightLeft } from "lucide-react";
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend } from "recharts";
import { api, ApiError } from "../lib/api";
import { formatDate, formatINR } from "../lib/format";
import { useToast } from "../context/ToastContext";
import { Modal } from "../components/ui/Modal";
import { StatCard } from "../components/ui/StatCard";
import { PageSkeleton } from "../components/ui/Skeleton";

interface PnlResponse {
  summary: {
    start_date: string;
    end_date: string;
    total_revenue: number;
    trip_revenue: number;
    revenue_adjustments: number;
    total_operating_expenses: number;
    operating_profit: number;
    breakdown: {
      fuel_cost: number;
      trip_direct_other: number;
      maintenance_cost: number;
      driver_salary: number;
      loan_interest: number;
      taxes: number;
      other_business_expenses: number;
      depreciation: number;
      expense_adjustments: number;
    };
    cash_flow: {
      cash_inflow: number;
      cash_outflow: number;
      loan_principal_repayment: number;
      salary_payments_cash: number;
      driver_advances_cash: number;
      net_cash_flow: number;
    };
    vehicle_breakdown: Array<{
      vehicle_id: number;
      vehicle_code: string;
      registration_number: string;
      vehicle_name: string;
      trips_count: number;
      revenue: number;
      fuel_cost: number;
      maintenance_cost: number;
      direct_trip_expenses: number;
      other_vehicle_expenses: number;
      depreciation: number;
      total_expenses: number;
      profit: number;
    }>;
  };
  monthly_series: Array<{ month: string; revenue: number; expenses: number; profit: number }>;
  adjustments: Array<{
    id: number;
    adjustment_code: string;
    adjustment_date: string;
    adjustment_type: string;
    amount: number;
    vehicle_label: string;
    reason: string;
  }>;
}

export function ProfitLossPage() {
  const { showToast } = useToast();
  const [period, setPeriod] = useState("this_month");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [data, setData] = useState<PnlResponse | null>(null);
  const [vehicles, setVehicles] = useState<Array<{ id: number; registration_number: string }>>([]);
  const [loading, setLoading] = useState(true);
  const [adjOpen, setAdjOpen] = useState(false);

  const [adjDate, setAdjDate] = useState(new Date().toISOString().slice(0, 10));
  const [adjType, setAdjType] = useState("expense_add");
  const [adjAmount, setAdjAmount] = useState("");
  const [adjVehicleId, setAdjVehicleId] = useState("");
  const [adjReason, setAdjReason] = useState("");

  const loadData = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ period });
      if (period === "custom" && startDate && endDate) {
        params.set("start_date", startDate);
        params.set("end_date", endDate);
      }
      const [res, vList] = await Promise.all([
        api.get<PnlResponse>(`/pnl?${params.toString()}`),
        api.get<Array<{ id: number; registration_number: string }>>("/vehicles"),
      ]);
      setData(res);
      setVehicles(vList);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load P&L", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (period === "custom" && (!startDate || !endDate)) return;
    loadData();
  }, [period, startDate, endDate]);

  const handleCreateAdjustment = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/pnl/adjustments", {
        adjustment_date: adjDate,
        adjustment_type: adjType,
        amount: Number(adjAmount),
        vehicle_id: adjVehicleId ? Number(adjVehicleId) : null,
        reason: adjReason,
      });
      showToast("Auditable adjustment recorded", "success");
      setAdjOpen(false);
      setAdjAmount("");
      setAdjReason("");
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Adjustment failed", "error");
    }
  };

  if (loading || !data) return <PageSkeleton />;
  const { summary } = data;
  const bd = summary.breakdown;
  const cf = summary.cash_flow;

  return (
    <div className="space-y-6">
      {/* Toolbar */}
      <div className="fp-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <select value={period} onChange={(e) => setPeriod(e.target.value)} className="fp-input w-auto text-xs">
            <option value="today">Today</option>
            <option value="this_week">This Week</option>
            <option value="this_month">This Month</option>
            <option value="previous_month">Previous Month</option>
            <option value="this_year">This Year</option>
            <option value="all_time">All Time</option>
            <option value="custom">Custom Range</option>
          </select>
          {period === "custom" && (
            <>
              <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="fp-input w-auto text-xs" />
              <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="fp-input w-auto text-xs" />
            </>
          )}
          <span className="text-xs text-[#64748B]">
            ({summary.start_date} to {summary.end_date})
          </span>
        </div>
        <button onClick={() => setAdjOpen(true)} className="fp-btn-secondary text-xs">
          <Plus className="w-4 h-4" /> Auditable Adjustment
        </button>
      </div>

      {/* Top P&L KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Total Earned Revenue" value={formatINR(summary.total_revenue)} icon={<IndianRupee className="w-5 h-5" />} tone="green" />
        <StatCard label="Total Operating Expenses" value={formatINR(summary.total_operating_expenses)} icon={<Receipt className="w-5 h-5" />} tone="red" />
        <StatCard
          label="Net Operating Profit"
          value={formatINR(summary.operating_profit)}
          icon={<TrendingUp className="w-5 h-5" />}
          tone={summary.operating_profit >= 0 ? "green" : "red"}
        />
        <StatCard
          label="Net Cash Flow"
          value={formatINR(cf.net_cash_flow)}
          subtext={`In: ${formatINR(cf.cash_inflow)} | Out: ${formatINR(cf.cash_outflow)}`}
          icon={<ArrowRightLeft className="w-5 h-5" />}
          tone={cf.net_cash_flow >= 0 ? "blue" : "amber"}
        />
      </div>

      {/* Operating P&L vs Cash Flow Side-by-Side */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="fp-card p-5 space-y-3 text-sm">
          <h3 className="font-semibold text-[#172B4D] border-b border-[#E2E8F0] pb-2">
            Operating Profit & Loss Statement (Accrual / Earned Basis)
          </h3>
          <div className="space-y-2 text-xs">
            <div className="flex justify-between"><span>Earned Trip Revenue (Completed Trips)</span><span className="font-semibold text-[#16A34A]">{formatINR(summary.trip_revenue)}</span></div>
            <div className="flex justify-between"><span>Revenue Adjustments</span><span>{formatINR(summary.revenue_adjustments)}</span></div>
            <div className="flex justify-between border-t border-[#E2E8F0] pt-1.5 font-semibold"><span>Total Revenue</span><span>{formatINR(summary.total_revenue)}</span></div>
            <div className="pt-2 text-[11px] font-semibold uppercase text-[#64748B]">Operating Expenses</div>
            <div className="flex justify-between"><span>Fuel Cost (Non-Duplicated)</span><span>{formatINR(bd.fuel_cost)}</span></div>
            <div className="flex justify-between"><span>Direct Trip Expenses (Toll/Parking/Batta)</span><span>{formatINR(bd.trip_direct_other)}</span></div>
            <div className="flex justify-between"><span>Maintenance Cost</span><span>{formatINR(bd.maintenance_cost)}</span></div>
            <div className="flex justify-between"><span>Driver Salary (Gross Earned)</span><span>{formatINR(bd.driver_salary)}</span></div>
            <div className="flex justify-between"><span>Loan Interest</span><span>{formatINR(bd.loan_interest)}</span></div>
            <div className="flex justify-between"><span>Taxes & Road Tax</span><span>{formatINR(bd.taxes)}</span></div>
            <div className="flex justify-between"><span>Other General Business Expenses</span><span>{formatINR(bd.other_business_expenses)}</span></div>
            <div className="flex justify-between"><span>Vehicle Depreciation</span><span>{formatINR(bd.depreciation)}</span></div>
            <div className="flex justify-between"><span>Expense Adjustments</span><span>{formatINR(bd.expense_adjustments)}</span></div>
            <div className="flex justify-between border-t border-[#E2E8F0] pt-1.5 font-semibold text-[#DC2626]"><span>Total Operating Expenses</span><span>{formatINR(summary.total_operating_expenses)}</span></div>
            <div className="flex justify-between border-t-2 border-[#172B4D] pt-2 text-sm font-bold">
              <span>Net Operating Profit</span>
              <span className={summary.operating_profit >= 0 ? "text-[#16A34A]" : "text-[#DC2626]"}>{formatINR(summary.operating_profit)}</span>
            </div>
          </div>
        </div>

        <div className="fp-card p-5 space-y-4">
          <h3 className="font-semibold text-sm text-[#172B4D] border-b border-[#E2E8F0] pb-2">
            Cash Flow Summary (Actual Cash Movement)
          </h3>
          <div className="space-y-2 text-xs">
            <div className="flex justify-between"><span>Cash Inflow (Customer Advances & Trip Payments)</span><span className="font-semibold text-[#16A34A]">{formatINR(cf.cash_inflow)}</span></div>
            <div className="flex justify-between"><span>Salary Cash Payments Made</span><span>{formatINR(cf.salary_payments_cash)}</span></div>
            <div className="flex justify-between"><span>Driver Advances Paid Out</span><span>{formatINR(cf.driver_advances_cash)}</span></div>
            <div className="flex justify-between"><span>Loan Principal Repayment (Cash-flow only)</span><span>{formatINR(cf.loan_principal_repayment)}</span></div>
            <div className="flex justify-between border-t border-[#E2E8F0] pt-1.5 font-semibold text-[#DC2626]"><span>Total Cash Outflow</span><span>{formatINR(cf.cash_outflow)}</span></div>
            <div className="flex justify-between border-t-2 border-[#172B4D] pt-2 text-sm font-bold">
              <span>Net Cash Flow</span>
              <span className={cf.net_cash_flow >= 0 ? "text-[#2563EB]" : "text-[#DC2626]"}>{formatINR(cf.net_cash_flow)}</span>
            </div>
          </div>

          <div className="h-52 pt-2">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.monthly_series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="month" tick={{ fontSize: 10, fill: "#64748B" }} />
                <YAxis tick={{ fontSize: 10, fill: "#64748B" }} />
                <Tooltip formatter={(val: number) => formatINR(val)} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="revenue" name="Revenue" fill="#2563EB" />
                <Bar dataKey="profit" name="Operating Profit" fill="#16A34A" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Vehicle-wise Profit Table */}
      <div className="fp-card overflow-hidden">
        <div className="px-5 py-3.5 border-b border-[#E2E8F0]">
          <h3 className="text-sm font-semibold text-[#172B4D]">Vehicle-wise Profit & Loss</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse">
            <thead>
              <tr>
                <th className="fp-th">Vehicle</th>
                <th className="fp-th text-right">Trips</th>
                <th className="fp-th text-right">Revenue</th>
                <th className="fp-th text-right">Fuel</th>
                <th className="fp-th text-right">Maintenance</th>
                <th className="fp-th text-right">Direct & Other</th>
                <th className="fp-th text-right">Depreciation</th>
                <th className="fp-th text-right">Total Exp</th>
                <th className="fp-th text-right">Vehicle Profit</th>
              </tr>
            </thead>
            <tbody>
              {summary.vehicle_breakdown.map((v) => (
                <tr key={v.vehicle_id} className="text-xs hover:bg-[#F8FAFC]">
                  <td className="fp-td font-medium">{v.registration_number} ({v.vehicle_name})</td>
                  <td className="fp-td text-right">{v.trips_count}</td>
                  <td className="fp-td text-right text-[#16A34A] font-medium">{formatINR(v.revenue)}</td>
                  <td className="fp-td text-right">{formatINR(v.fuel_cost)}</td>
                  <td className="fp-td text-right">{formatINR(v.maintenance_cost)}</td>
                  <td className="fp-td text-right">{formatINR(v.direct_trip_expenses + v.other_vehicle_expenses)}</td>
                  <td className="fp-td text-right">{formatINR(v.depreciation)}</td>
                  <td className="fp-td text-right text-[#DC2626]">{formatINR(v.total_expenses)}</td>
                  <td className={`fp-td text-right font-bold ${v.profit >= 0 ? "text-[#174EA6]" : "text-[#DC2626]"}`}>
                    {formatINR(v.profit)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Auditable Adjustments */}
      {data.adjustments.length > 0 && (
        <div className="fp-card overflow-hidden">
          <div className="px-5 py-3 border-b border-[#E2E8F0]">
            <h3 className="text-sm font-semibold text-[#172B4D]">Auditable Financial Adjustments</h3>
          </div>
          <div className="divide-y divide-[#E2E8F0] text-xs">
            {data.adjustments.map((a) => (
              <div key={a.id} className="px-5 py-3 flex justify-between">
                <div>
                  <p className="font-semibold">{a.adjustment_code} • {a.adjustment_type} ({a.vehicle_label})</p>
                  <p className="text-[#64748B]">{a.reason} • {formatDate(a.adjustment_date)}</p>
                </div>
                <span className="font-semibold">{formatINR(a.amount)}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      <Modal open={adjOpen} onClose={() => setAdjOpen(false)} title="Create Auditable P&L Adjustment" size="md">
        <form onSubmit={handleCreateAdjustment} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="fp-label">Date *</label>
              <input required type="date" value={adjDate} onChange={(e) => setAdjDate(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Adjustment Type *</label>
              <select value={adjType} onChange={(e) => setAdjType(e.target.value)} className="fp-input">
                <option value="revenue_credit">Revenue Credit (+)</option>
                <option value="revenue_debit">Revenue Debit (-)</option>
                <option value="expense_add">Expense Addition (+)</option>
                <option value="expense_reduce">Expense Reduction (-)</option>
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="fp-label">Amount (₹) *</label>
              <input required type="number" min="1" step="0.01" value={adjAmount} onChange={(e) => setAdjAmount(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Vehicle (Optional)</label>
              <select value={adjVehicleId} onChange={(e) => setAdjVehicleId(e.target.value)} className="fp-input">
                <option value="">Business-wide</option>
                {vehicles.map((v) => <option key={v.id} value={v.id}>{v.registration_number}</option>)}
              </select>
            </div>
          </div>
          <div>
            <label className="fp-label">Audit Reason *</label>
            <textarea required rows={2} value={adjReason} onChange={(e) => setAdjReason(e.target.value)} className="fp-input" placeholder="Explain correction for audit trail..." />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setAdjOpen(false)} className="fp-btn-secondary">Cancel</button>
            <button type="submit" className="fp-btn-primary">Save Adjustment</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
