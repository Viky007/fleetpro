import { useEffect, useState } from "react";
import { FileDown, FileSpreadsheet, FileText } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { useToast } from "../context/ToastContext";
import { PageSkeleton } from "../components/ui/Skeleton";

interface CatalogItem {
  id: string;
  name: string;
  category: string;
}

interface ReportResponse {
  title: string;
  report_type: string;
  start_date: string;
  end_date: string;
  columns: string[];
  rows: Array<Array<string | number>>;
}

export function ReportsPage() {
  const { showToast } = useToast();
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [selectedReport, setSelectedReport] = useState("profit_loss");
  const [period, setPeriod] = useState("this_month");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [vehicleId, setVehicleId] = useState("");
  const [driverId, setDriverId] = useState("");

  const [vehicles, setVehicles] = useState<Array<{ id: number; registration_number: string }>>([]);
  const [drivers, setDrivers] = useState<Array<{ id: number; full_name: string }>>([]);
  const [report, setReport] = useState<ReportResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.get<CatalogItem[]>("/reports/catalog"),
      api.get<Array<{ id: number; registration_number: string }>>("/vehicles"),
      api.get<Array<{ id: number; full_name: string }>>("/drivers"),
    ])
      .then(([cat, v, d]) => {
        setCatalog(cat);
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
      const res = await api.get<ReportResponse>(`/reports/${selectedReport}?${buildQuery()}`);
      setReport(res);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load report", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadReport();
  }, [selectedReport, period, startDate, endDate, vehicleId, driverId]);

  const handleExport = async (fmt: "pdf" | "excel" | "csv") => {
    try {
      const ext = fmt === "excel" ? "xlsx" : fmt;
      await api.download(
        `/reports/${selectedReport}/export?format=${fmt}&${buildQuery()}`,
        `FleetPro_${selectedReport}.${ext}`
      );
      showToast(`Exported ${fmt.toUpperCase()} report`, "success");
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Export failed", "error");
    }
  };

  return (
    <div className="space-y-5">
      <div className="fp-card p-4 space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="lg:col-span-2">
            <label className="fp-label">Report Type</label>
            <select value={selectedReport} onChange={(e) => setSelectedReport(e.target.value)} className="fp-input">
              {catalog.map((c) => (
                <option key={c.id} value={c.id}>
                  [{c.category}] {c.name}
                </option>
              ))}
            </select>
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
            {report ? `${report.title} (${report.start_date} to ${report.end_date}) • ${report.rows.length} rows` : "Loading..."}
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

      {loading || !report ? (
        <PageSkeleton />
      ) : (
        <div className="fp-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  {report.columns.map((col, idx) => (
                    <th key={idx} className="fp-th">{col}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {report.rows.length === 0 ? (
                  <tr>
                    <td colSpan={report.columns.length} className="fp-td text-center text-xs text-[#64748B] py-8">
                      No records found for the selected filters.
                    </td>
                  </tr>
                ) : (
                  report.rows.map((row, rIdx) => (
                    <tr key={rIdx} className="hover:bg-[#F8FAFC] text-xs">
                      {row.map((cell, cIdx) => (
                        <td key={cIdx} className="fp-td">{String(cell ?? "-")}</td>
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
