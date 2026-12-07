import { useEffect, useState } from "react";
import { FileDown, FileSpreadsheet, FileText, Truck, UserCheck, Fuel, Wrench, Wallet } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { formatINR } from "../lib/format";
import { useToast } from "../context/ToastContext";
import { StatCard } from "../components/ui/StatCard";
import { Badge } from "../components/ui/Badge";
import { PageSkeleton } from "../components/ui/Skeleton";

interface ReportSummary {
  total_vehicles: number;
  active_drivers: number;
  total_drivers: number;
  fuel_entries: number;
  fuel_total: number;
  maintenance_entries: number;
  maintenance_total: number;
  salary_entries: number;
  salary_gross_total: number;
  salary_paid_total: number;
  salary_pending_total: number;
  grand_total_spend: number;
}

interface ReportResponse {
  title: string;
  report_type: string;
  start_date: string;
  end_date: string;
  columns: string[];
  rows: Array<Array<string | number>>;
  summary: ReportSummary;
}

const SECTION_TABS = ["All", "Vehicle", "Driver", "Fuel", "Maintenance", "Salary"] as const;

export function ReportsPage() {
  const { showToast } = useToast();
  const [period, setPeriod] = useState("this_month");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [vehicleId, setVehicleId] = useState("");
  const [driverId, setDriverId] = useState("");
  const [activeSection, setActiveSection] = useState<(typeof SECTION_TABS)[number]>("All");

  const [vehicles, setVehicles] = useState<Array<{ id: number; registration_number: string }>>([]);
  const [drivers, setDrivers] = useState<Array<{ id: number; full_name: string }>>([]);
  const [report, setReport] = useState<ReportResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.get<Array<{ id: number; registration_number: string }>>("/vehicles"),
      api.get<Array<{ id: number; full_name: string }>>("/drivers"),
    ])
      .then(([v, d]) => {
        setVehicles(v);
        setDrivers(d);
      })
      .catch(() => {});
  }, []);

  const buildQuery = () => {
    const p = new URLSearchParams({ period });
    if (period === "custom" && startDate && endDate) {
      p.set("start_date", startDate);
      p.set("end_date", endDate);
    }
    if (vehicleId) p.set("vehicle_id", vehicleId);
    if (driverId) p.set("driver_id", driverId);
    return p.toString();
  };

  const loadReport = async () => {
    if (period === "custom" && (!startDate || !endDate)) return;
    setLoading(true);
    try {
      const res = await api.get<ReportResponse>(`/reports/fleet_summary?${buildQuery()}`);
      setReport(res);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load report", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadReport();
  }, [period, startDate, endDate, vehicleId, driverId]);

  const handleExport = async (fmt: "pdf" | "excel" | "csv") => {
    try {
      const ext = fmt === "excel" ? "xlsx" : fmt;
      await api.download(
        `/reports/fleet_summary/export?format=${fmt}&${buildQuery()}`,
        `FleetPro_Complete_Report.${ext}`
      );
      showToast(`Exported ${fmt.toUpperCase()} report`, "success");
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Export failed", "error");
    }
  };

  const filteredRows =
    report?.rows.filter((row) => activeSection === "All" || String(row[0]) === activeSection) ?? [];

  return (
    <div className="space-y-5">
      <div className="fp-card p-4 space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end">
          <div>
            <p className="text-sm font-semibold text-[#172B4D]">Complete Fleet Report</p>
            <p className="text-xs text-[#64748B]">All vehicles, drivers, fuel, maintenance & salaries in one report</p>
          </div>
          <div>
            <label className="fp-label">Date Period</label>
            <select value={period} onChange={(e) => setPeriod(e.target.value)} className="fp-input">
              <option value="today">Today</option>
              <option value="this_week">This Week</option>
              <option value="this_month">This Month</option>
              <option value="previous_month">Previous Month</option>
              <option value="this_year">This Year</option>
              <option value="all_time">All Time</option>
              <option value="custom">Custom Range</option>
            </select>
          </div>
          <div>
            <label className="fp-label">Vehicle Filter</label>
            <select value={vehicleId} onChange={(e) => setVehicleId(e.target.value)} className="fp-input">
              <option value="">All Vehicles</option>
              {vehicles.map((v) => <option key={v.id} value={v.id}>{v.registration_number}</option>)}
            </select>
          </div>
          <div>
            <label className="fp-label">Driver Filter</label>
            <select value={driverId} onChange={(e) => setDriverId(e.target.value)} className="fp-input">
              <option value="">All Drivers</option>
              {drivers.map((d) => <option key={d.id} value={d.id}>{d.full_name}</option>)}
            </select>
          </div>
        </div>

        {period === "custom" && (
          <div className="flex flex-wrap gap-3">
            <div>
              <label className="fp-label">Start Date</label>
              <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="fp-input w-auto" />
            </div>
            <div>
              <label className="fp-label">End Date</label>
              <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="fp-input w-auto" />
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-[#E2E8F0]">
          <p className="text-xs text-[#64748B]">
            {report ? `${report.title} (${report.start_date} to ${report.end_date}) • ${filteredRows.length} rows` : "Loading..."}
          </p>
          <div className="flex items-center gap-2">
            <button onClick={() => handleExport("pdf")} className="fp-btn-primary text-xs">
              <FileDown className="w-4 h-4" /> Export PDF
            </button>
            <button onClick={() => handleExport("excel")} className="fp-btn-secondary text-xs">
              <FileSpreadsheet className="w-4 h-4 text-[#16A34A]" /> Export Excel
            </button>
            <button onClick={() => handleExport("csv")} className="fp-btn-secondary text-xs">
              <FileText className="w-4 h-4 text-[#2563EB]" /> Export CSV
            </button>
          </div>
        </div>
      </div>

      {report?.summary && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
          <StatCard label="Vehicles" value={report.summary.total_vehicles} icon={<Truck className="w-5 h-5" />} tone="blue" />
          <StatCard label="Active Drivers" value={`${report.summary.active_drivers} / ${report.summary.total_drivers}`} icon={<UserCheck className="w-5 h-5" />} tone="slate" />
          <StatCard label="Fuel Cost" value={formatINR(report.summary.fuel_total)} icon={<Fuel className="w-5 h-5" />} tone="amber" />
          <StatCard label="Maintenance Cost" value={formatINR(report.summary.maintenance_total)} icon={<Wrench className="w-5 h-5" />} tone="red" />
          <StatCard label="Total Spend (incl. Salary)" value={formatINR(report.summary.grand_total_spend)} icon={<Wallet className="w-5 h-5" />} tone="blue" />
        </div>
      )}

      {loading || !report ? (
        <PageSkeleton />
      ) : (
        <div className="fp-card overflow-hidden">
          <div className="px-4 py-3 border-b border-[#E2E8F0] flex flex-wrap items-center gap-2">
            {SECTION_TABS.map((sec) => {
              const count =
                sec === "All"
                  ? report.rows.length
                  : report.rows.filter((r) => String(r[0]) === sec).length;
              return (
                <button
                  key={sec}
                  onClick={() => setActiveSection(sec)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                    activeSection === sec
                      ? "bg-[#2563EB] text-white"
                      : "bg-[#F1F5F9] text-[#475569] hover:bg-[#E2E8F0]"
                  }`}
                >
                  {sec} ({count})
                </button>
              );
            })}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  {report.columns.map((col, idx) => (
                    <th key={idx} className={`fp-th ${idx === report.columns.length - 1 ? "text-right" : ""}`}>
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {filteredRows.length === 0 ? (
                  <tr>
                    <td colSpan={report.columns.length} className="fp-td text-center text-xs text-[#64748B] py-8">
                      No records found for the selected filters.
                    </td>
                  </tr>
                ) : (
                  filteredRows.map((row, rIdx) => (
                    <tr key={rIdx} className="hover:bg-[#F8FAFC] text-xs">
                      {row.map((cell, cIdx) => (
                        <td
                          key={cIdx}
                          className={`fp-td ${cIdx === row.length - 1 ? "text-right font-semibold text-[#172B4D]" : ""}`}
                        >
                          {cIdx === 0 || cIdx === 5 ? (
                            <Badge label={String(cell ?? "-")} />
                          ) : cIdx === row.length - 1 ? (
                            formatINR(Number(cell ?? 0))
                          ) : (
                            String(cell ?? "-")
                          )}
                        </td>
                      ))}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
