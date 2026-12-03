import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Truck,
  CheckCircle2,
  Navigation,
  Wrench,
  UserCheck,
  MapPin,
  IndianRupee,
  Receipt,
  TrendingUp,
  Clock,
  Wallet,
  AlertTriangle,
  Calendar,
} from "lucide-react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from "recharts";
import { api } from "../lib/api";
import { formatDate, formatINR } from "../lib/format";
import { StatCard } from "../components/ui/StatCard";
import { Badge } from "../components/ui/Badge";
import { PageSkeleton } from "../components/ui/Skeleton";

interface DashboardResponse {
  date_range: { start_date: string; end_date: string; period: string };
  kpis: {
    total_vehicles: number;
    available_vehicles: number;
    running_vehicles: number;
    vehicles_under_maintenance: number;
    total_drivers: number;
    total_trips: number;
    total_revenue: number;
    total_expenses: number;
    net_profit: number;
    pending_customer_payments: number;
    pending_driver_salaries: number;
  };
  charts: {
    monthly_series: Array<{
      month: string;
      revenue: number;
      expenses: number;
      profit: number;
      fuel_cost: number;
      maintenance_cost: number;
    }>;
    vehicle_comparison: Array<{
      vehicle_id: number;
      registration_number: string;
      vehicle_name: string;
      revenue: number;
      profit: number;
      fuel_cost: number;
      maintenance_cost: number;
    }>;
  };
  recent_trips: Array<{
    id: number;
    trip_code: string;
    customer_name: string;
    vehicle: string;
    route: string;
    actual_trip_amount: number;
    status: string;
  }>;
  recent_payments: Array<{
    id: number;
    payment_code: string;
    customer_name: string;
    amount: number;
    payment_method: string;
    payment_date: string;
    is_advance: boolean;
  }>;
  recent_expenses: Array<{
    id: number;
    expense_code: string;
    category: string;
    description: string;
    amount: number;
    expense_date: string;
  }>;
  upcoming_services: Array<{
    vehicle_id: number;
    registration_number: string;
    vehicle_name: string;
    next_service_date?: string | null;
    next_service_km?: number | null;
    current_odometer: number;
  }>;
  expiring_documents: Array<{
    entity_type: string;
    entity_id: number;
    label: string;
    expiry_date: string;
    days_left: number;
  }>;
  pending_customer_payments_list: Array<{
    trip_id: number;
    trip_code: string;
    customer_name: string;
    remaining_balance: number;
    payment_status: string;
  }>;
  pending_driver_salaries_list: Array<{
    salary_id: number;
    salary_code: string;
    driver_name: string;
    salary_month: string;
    pending_amount: number;
  }>;
}

const PERIOD_OPTIONS = [
  { value: "today", label: "Today" },
  { value: "this_week", label: "This Week" },
  { value: "this_month", label: "This Month" },
  { value: "previous_month", label: "Previous Month" },
  { value: "this_year", label: "This Year" },
  { value: "custom", label: "Custom Date Range" },
];

export function DashboardPage() {
  const navigate = useNavigate();
  const [period, setPeriod] = useState("this_month");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const loadDashboard = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ period });
      if (period === "custom" && startDate && endDate) {
        params.set("start_date", startDate);
        params.set("end_date", endDate);
      }
      const res = await api.get<DashboardResponse>(`/dashboard?${params.toString()}`);
      setData(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (period === "custom" && (!startDate || !endDate)) return;
    loadDashboard();
  }, [period, startDate, endDate]);

  if (loading || !data) return <PageSkeleton />;

  const { kpis, charts } = data;

  return (
    <div className="space-y-6">
      {/* Filter Header */}
      <div className="fp-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-xs text-[#64748B]">
          <Calendar className="w-4 h-4 text-[#2563EB]" />
          <span>
            Showing data from <strong className="text-[#172B4D]">{data.date_range.start_date}</strong> to{" "}
            <strong className="text-[#172B4D]">{data.date_range.end_date}</strong>
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
            className="fp-input w-auto text-xs py-1.5"
          >
            {PERIOD_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
          {period === "custom" && (
            <>
              <input
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="fp-input w-auto text-xs py-1.5"
              />
              <input
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="fp-input w-auto text-xs py-1.5"
              />
            </>
          )}
        </div>
      </div>

      {/* 11 Summary KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Total Vehicles" value={kpis.total_vehicles} icon={<Truck className="w-5 h-5" />} tone="blue" />
        <StatCard label="Available Vehicles" value={kpis.available_vehicles} icon={<CheckCircle2 className="w-5 h-5" />} tone="green" />
        <StatCard label="Running Vehicles" value={kpis.running_vehicles} icon={<Navigation className="w-5 h-5" />} tone="blue" />
        <StatCard label="Under Maintenance" value={kpis.vehicles_under_maintenance} icon={<Wrench className="w-5 h-5" />} tone="amber" />
        <StatCard label="Active Drivers" value={kpis.total_drivers} icon={<UserCheck className="w-5 h-5" />} tone="slate" />
        <StatCard label="Completed Trips" value={kpis.total_trips} icon={<MapPin className="w-5 h-5" />} tone="blue" />
        <StatCard label="Total Revenue" value={formatINR(kpis.total_revenue)} icon={<IndianRupee className="w-5 h-5" />} tone="green" />
        <StatCard label="Total Expenses" value={formatINR(kpis.total_expenses)} icon={<Receipt className="w-5 h-5" />} tone="red" />
        <StatCard
          label="Net Profit"
          value={formatINR(kpis.net_profit)}
          icon={<TrendingUp className="w-5 h-5" />}
          tone={kpis.net_profit >= 0 ? "green" : "red"}
        />
        <StatCard label="Pending Customer Payments" value={formatINR(kpis.pending_customer_payments)} icon={<Clock className="w-5 h-5" />} tone="amber" />
        <StatCard label="Pending Driver Salaries" value={formatINR(kpis.pending_driver_salaries)} icon={<Wallet className="w-5 h-5" />} tone="amber" />
      </div>

      {/* 6 Analytics Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="fp-card p-5">
          <h3 className="text-sm font-semibold text-[#172B4D] mb-4">Monthly Revenue vs Expenses</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.monthly_series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#64748B" }} />
                <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                <Tooltip formatter={(val: number) => formatINR(val)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="revenue" name="Revenue" fill="#2563EB" radius={[4, 4, 0, 0]} />
                <Bar dataKey="expenses" name="Expenses" fill="#94A3B8" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="fp-card p-5">
          <h3 className="text-sm font-semibold text-[#172B4D] mb-4">Monthly Net Profit</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={charts.monthly_series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#64748B" }} />
                <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                <Tooltip formatter={(val: number) => formatINR(val)} />
                <Line type="monotone" dataKey="profit" name="Net Profit" stroke="#16A34A" strokeWidth={2.5} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="fp-card p-5">
          <h3 className="text-sm font-semibold text-[#172B4D] mb-4">Vehicle-wise Revenue</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.vehicle_comparison}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="registration_number" tick={{ fontSize: 11, fill: "#64748B" }} />
                <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                <Tooltip formatter={(val: number) => formatINR(val)} />
                <Bar dataKey="revenue" name="Revenue" fill="#2563EB" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="fp-card p-5">
          <h3 className="text-sm font-semibold text-[#172B4D] mb-4">Vehicle-wise Profit</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.vehicle_comparison}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="registration_number" tick={{ fontSize: 11, fill: "#64748B" }} />
                <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                <Tooltip formatter={(val: number) => formatINR(val)} />
                <Bar dataKey="profit" name="Profit" fill="#174EA6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="fp-card p-5">
          <h3 className="text-sm font-semibold text-[#172B4D] mb-4">Monthly Fuel Expense</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.monthly_series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#64748B" }} />
                <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                <Tooltip formatter={(val: number) => formatINR(val)} />
                <Bar dataKey="fuel_cost" name="Fuel Cost" fill="#F59E0B" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="fp-card p-5">
          <h3 className="text-sm font-semibold text-[#172B4D] mb-4">Monthly Maintenance Expense</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.monthly_series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#64748B" }} />
                <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                <Tooltip formatter={(val: number) => formatINR(val)} />
                <Bar dataKey="maintenance_cost" name="Maintenance Cost" fill="#DC2626" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Bottom Operational Lists */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="fp-card overflow-hidden">
          <div className="px-5 py-3.5 border-b border-[#E2E8F0] flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#172B4D]">Recent Trips</h3>
            <button onClick={() => navigate("/bookings")} className="text-xs font-medium text-[#2563EB] hover:underline">
              View All
            </button>
          </div>
          <div className="divide-y divide-[#E2E8F0]">
            {data.recent_trips.length === 0 ? (
              <p className="p-5 text-xs text-[#64748B]">No trips recorded yet.</p>
            ) : (
              data.recent_trips.map((t) => (
                <div key={t.id} className="px-5 py-3 flex items-center justify-between text-xs">
                  <div>
                    <p className="font-semibold text-[#172B4D]">
                      {t.trip_code} • {t.customer_name}
                    </p>
                    <p className="text-[#64748B] mt-0.5">
                      {t.vehicle} • {t.route}
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="font-semibold text-[#172B4D]">{formatINR(t.actual_trip_amount)}</p>
                    <Badge label={t.status} />
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="fp-card overflow-hidden">
          <div className="px-5 py-3.5 border-b border-[#E2E8F0] flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#172B4D]">Recent Payments</h3>
            <button onClick={() => navigate("/payments")} className="text-xs font-medium text-[#2563EB] hover:underline">
              View All
            </button>
          </div>
          <div className="divide-y divide-[#E2E8F0]">
            {data.recent_payments.length === 0 ? (
              <p className="p-5 text-xs text-[#64748B]">No customer payments recorded yet.</p>
            ) : (
              data.recent_payments.map((p) => (
                <div key={p.id} className="px-5 py-3 flex items-center justify-between text-xs">
                  <div>
                    <p className="font-semibold text-[#172B4D]">
                      {p.payment_code} • {p.customer_name}
                    </p>
                    <p className="text-[#64748B] mt-0.5">
                      {p.payment_method} {p.is_advance ? "• Advance" : ""} • {formatDate(p.payment_date)}
                    </p>
                  </div>
                  <p className="font-semibold text-[#16A34A]">{formatINR(p.amount)}</p>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="fp-card overflow-hidden">
          <div className="px-5 py-3.5 border-b border-[#E2E8F0] flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#172B4D]">Recent Business Expenses</h3>
            <button onClick={() => navigate("/expenses")} className="text-xs font-medium text-[#2563EB] hover:underline">
              View All
            </button>
          </div>
          <div className="divide-y divide-[#E2E8F0]">
            {data.recent_expenses.length === 0 ? (
              <p className="p-5 text-xs text-[#64748B]">No business expenses recorded yet.</p>
            ) : (
              data.recent_expenses.map((e) => (
                <div key={e.id} className="px-5 py-3 flex items-center justify-between text-xs">
                  <div>
                    <p className="font-semibold text-[#172B4D]">{e.category}</p>
                    <p className="text-[#64748B] mt-0.5">
                      {e.description} • {formatDate(e.expense_date)}
                    </p>
                  </div>
                  <p className="font-semibold text-[#DC2626]">{formatINR(e.amount)}</p>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="fp-card overflow-hidden">
          <div className="px-5 py-3.5 border-b border-[#E2E8F0] flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#172B4D] flex items-center gap-1.5">
              <AlertTriangle className="w-4 h-4 text-[#F59E0B]" /> Expiring Documents & Service Alerts
            </h3>
            <button onClick={() => navigate("/notifications")} className="text-xs font-medium text-[#2563EB] hover:underline">
              Notifications
            </button>
          </div>
          <div className="divide-y divide-[#E2E8F0]">
            {data.expiring_documents.length === 0 && data.upcoming_services.length === 0 ? (
              <p className="p-5 text-xs text-[#64748B]">All vehicle documents and services are up to date.</p>
            ) : (
              <>
                {data.expiring_documents.slice(0, 4).map((d, i) => (
                  <div key={`doc-${i}`} className="px-5 py-3 flex items-center justify-between text-xs">
                    <div>
                      <p className="font-semibold text-[#172B4D]">{d.label}</p>
                      <p className="text-[#64748B]">Expires {formatDate(d.expiry_date)}</p>
                    </div>
                    <Badge
                      label={d.days_left < 0 ? `Expired ${Math.abs(d.days_left)}d` : `${d.days_left}d left`}
                      variant={d.days_left <= 7 ? "danger" : "warning"}
                    />
                  </div>
                ))}
                {data.upcoming_services.slice(0, 3).map((s) => (
                  <div key={`svc-${s.vehicle_id}`} className="px-5 py-3 flex items-center justify-between text-xs">
                    <div>
                      <p className="font-semibold text-[#172B4D]">
                        Service Due: {s.registration_number}
                      </p>
                      <p className="text-[#64748B]">
                        {s.next_service_date ? `Date: ${formatDate(s.next_service_date)} ` : ""}
                        {s.next_service_km ? `• Target: ${s.next_service_km} km (Curr: ${s.current_odometer} km)` : ""}
                      </p>
                    </div>
                    <Badge label="Service" variant="warning" />
                  </div>
                ))}
              </>
            )}
          </div>
        </div>

        <div className="fp-card overflow-hidden">
          <div className="px-5 py-3.5 border-b border-[#E2E8F0] flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#172B4D]">Pending Customer Payments</h3>
            <button onClick={() => navigate("/payments")} className="text-xs font-medium text-[#2563EB] hover:underline">
              Collect
            </button>
          </div>
          <div className="divide-y divide-[#E2E8F0]">
            {data.pending_customer_payments_list.length === 0 ? (
              <p className="p-5 text-xs text-[#64748B]">No pending customer receivables.</p>
            ) : (
              data.pending_customer_payments_list.map((p) => (
                <div key={p.trip_id} className="px-5 py-3 flex items-center justify-between text-xs">
                  <div>
                    <p className="font-semibold text-[#172B4D]">{p.customer_name}</p>
                    <p className="text-[#64748B]">{p.trip_code}</p>
                  </div>
                  <p className="font-semibold text-[#D97706]">{formatINR(p.remaining_balance)}</p>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="fp-card overflow-hidden">
          <div className="px-5 py-3.5 border-b border-[#E2E8F0] flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#172B4D]">Pending Driver Salaries</h3>
            <button onClick={() => navigate("/salaries")} className="text-xs font-medium text-[#2563EB] hover:underline">
              Payroll
            </button>
          </div>
          <div className="divide-y divide-[#E2E8F0]">
            {data.pending_driver_salaries_list.length === 0 ? (
              <p className="p-5 text-xs text-[#64748B]">All generated driver salaries are paid.</p>
            ) : (
              data.pending_driver_salaries_list.map((s) => (
                <div key={s.salary_id} className="px-5 py-3 flex items-center justify-between text-xs">
                  <div>
                    <p className="font-semibold text-[#172B4D]">{s.driver_name}</p>
                    <p className="text-[#64748B]">
                      {s.salary_code} • {s.salary_month}
                    </p>
                  </div>
                  <p className="font-semibold text-[#D97706]">{formatINR(s.pending_amount)}</p>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
