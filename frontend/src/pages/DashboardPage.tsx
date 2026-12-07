import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Truck,
  CheckCircle2,
  Navigation,
  Wrench,
  UserCheck,
  Fuel,
  Wallet,
  AlertTriangle,
  Calendar,
} from "lucide-react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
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
    total_fuel_expense: number;
    total_maintenance_expense: number;
    total_driver_salaries: number;
    pending_driver_salaries: number;
  };
  charts: {
    monthly_series: Array<{
      month: string;
      month_key: string;
      fuel_cost: number;
      maintenance_cost: number;
      driver_salary: number;
    }>;
    vehicle_expenses: Array<{
      vehicle_id: number;
      registration_number: string;
      vehicle_name: string;
      fuel_cost: number;
      maintenance_cost: number;
      total_expenses: number;
    }>;
  };
  recent_maintenance: Array<{
    id: number;
    maintenance_code: string;
    vehicle: string;
    category: string;
    total_cost: number;
    service_date: string;
    status: string;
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

      {/* Summary KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Total Vehicles" value={kpis.total_vehicles} icon={<Truck className="w-5 h-5" />} tone="blue" />
        <StatCard label="Available Vehicles" value={kpis.available_vehicles} icon={<CheckCircle2 className="w-5 h-5" />} tone="green" />
        <StatCard label="Running Vehicles" value={kpis.running_vehicles} icon={<Navigation className="w-5 h-5" />} tone="blue" />
        <StatCard label="Under Maintenance" value={kpis.vehicles_under_maintenance} icon={<Wrench className="w-5 h-5" />} tone="amber" />
        <StatCard label="Active Drivers" value={kpis.total_drivers} icon={<UserCheck className="w-5 h-5" />} tone="slate" />
        <StatCard label="Fuel Expenses" value={formatINR(kpis.total_fuel_expense)} icon={<Fuel className="w-5 h-5" />} tone="amber" />
        <StatCard label="Maintenance Cost" value={formatINR(kpis.total_maintenance_expense)} icon={<Wrench className="w-5 h-5" />} tone="red" />
        <StatCard label="Driver Salaries" value={formatINR(kpis.total_driver_salaries)} icon={<Wallet className="w-5 h-5" />} tone="blue" />
        <StatCard label="Pending Salaries" value={formatINR(kpis.pending_driver_salaries)} icon={<Wallet className="w-5 h-5" />} tone="amber" />
      </div>

      {/* Analytics Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="fp-card p-5">
          <h3 className="text-sm font-semibold text-[#172B4D] mb-4">Monthly Fuel & Maintenance Costs</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.monthly_series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#64748B" }} />
                <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                <Tooltip formatter={(val: number) => formatINR(val)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="fuel_cost" name="Fuel Cost" fill="#F59E0B" radius={[4, 4, 0, 0]} />
                <Bar dataKey="maintenance_cost" name="Maintenance Cost" fill="#DC2626" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="fp-card p-5">
          <h3 className="text-sm font-semibold text-[#172B4D] mb-4">Monthly Driver Salaries</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.monthly_series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#64748B" }} />
                <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                <Tooltip formatter={(val: number) => formatINR(val)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="driver_salary" name="Driver Salaries" fill="#2563EB" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="fp-card p-5 lg:col-span-2">
          <h3 className="text-sm font-semibold text-[#172B4D] mb-4">Vehicle-wise Fuel & Maintenance Costs</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.vehicle_expenses}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="registration_number" tick={{ fontSize: 11, fill: "#64748B" }} />
                <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                <Tooltip formatter={(val: number) => formatINR(val)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="fuel_cost" name="Fuel" fill="#F59E0B" radius={[4, 4, 0, 0]} />
                <Bar dataKey="maintenance_cost" name="Maintenance" fill="#DC2626" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Bottom Operational Lists */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="fp-card overflow-hidden">
          <div className="px-5 py-3.5 border-b border-[#E2E8F0] flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#172B4D]">Recent Maintenance</h3>
            <button onClick={() => navigate("/maintenance")} className="text-xs font-medium text-[#2563EB] hover:underline">
              View All
            </button>
          </div>
          <div className="divide-y divide-[#E2E8F0]">
            {data.recent_maintenance.length === 0 ? (
              <p className="p-5 text-xs text-[#64748B]">No maintenance records yet.</p>
            ) : (
              data.recent_maintenance.map((m) => (
                <div key={m.id} className="px-5 py-3 flex items-center justify-between text-xs">
                  <div>
                    <p className="font-semibold text-[#172B4D]">
                      {m.maintenance_code} • {m.vehicle}
                    </p>
                    <p className="text-[#64748B] mt-0.5">
                      {m.category} • {formatDate(m.service_date)}
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="font-semibold text-[#172B4D]">{formatINR(m.total_cost)}</p>
                    <Badge label={m.status} />
                  </div>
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
