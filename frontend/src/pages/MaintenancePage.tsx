import React, { useEffect, useState } from "react";
import { Plus, Wrench, CheckCircle2, Upload } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { formatDate, formatINR } from "../lib/format";
import { useToast } from "../context/ToastContext";
import { Modal } from "../components/ui/Modal";
import { Badge } from "../components/ui/Badge";
import { EmptyState } from "../components/ui/EmptyState";
import { PageSkeleton } from "../components/ui/Skeleton";

const CATEGORIES = [
  "Engine Oil",
  "General Service",
  "Tyre Replacement",
  "Battery",
  "Engine Repair",
  "Brake Repair",
  "AC Repair",
  "Electrical Repair",
  "Bodywork",
  "Insurance",
  "Other",
];

interface MaintenanceItem {
  id: number;
  maintenance_code: string;
  vehicle_id: number;
  vehicle_label: string;
  service_date: string;
  odometer: number;
  category: string;
  description: string;
  garage_name?: string | null;
  labour_cost: number;
  parts_cost: number;
  other_cost: number;
  total_cost: number;
  next_service_date?: string | null;
  next_service_km?: number | null;
  status: string;
  receipt_path?: string | null;
}

export function MaintenancePage() {
  const { showToast } = useToast();
  const [records, setRecords] = useState<MaintenanceItem[]>([]);
  const [totalCost, setTotalCost] = useState(0);
  const [vehicles, setVehicles] = useState<Array<{ id: number; registration_number: string; vehicle_name: string; current_odometer: number }>>([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);

  const [vehicleId, setVehicleId] = useState("");
  const [serviceDate, setServiceDate] = useState(new Date().toISOString().slice(0, 10));
  const [odometer, setOdometer] = useState("0");
  const [category, setCategory] = useState("General Service");
  const [description, setDescription] = useState("");
  const [garageName, setGarageName] = useState("");
  const [labourCost, setLabourCost] = useState("0");
  const [partsCost, setPartsCost] = useState("0");
  const [otherCost, setOtherCost] = useState("0");
  const [nextServiceDate, setNextServiceDate] = useState("");
  const [nextServiceKm, setNextServiceKm] = useState("");
  const [statusVal, setStatusVal] = useState("In Progress");
  const [markUnderMaint, setMarkUnderMaint] = useState(true);

  const loadData = async () => {
    setLoading(true);
    try {
      const [res, vList] = await Promise.all([
        api.get<{ records: MaintenanceItem[]; summary: { total_cost: number } }>("/maintenance"),
        api.get<Array<{ id: number; registration_number: string; vehicle_name: string; current_odometer: number }>>("/vehicles"),
      ]);
      setRecords(res.records);
      setTotalCost(res.summary.total_cost);
      setVehicles(vList);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load maintenance", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const openModal = () => {
    const first = vehicles[0];
    setVehicleId(first ? String(first.id) : "");
    setOdometer(first ? String(first.current_odometer) : "0");
    setServiceDate(new Date().toISOString().slice(0, 10));
    setCategory("General Service");
    setDescription("");
    setGarageName("");
    setLabourCost("0");
    setPartsCost("0");
    setOtherCost("0");
    setNextServiceDate("");
    setNextServiceKm("");
    setStatusVal("In Progress");
    setMarkUnderMaint(true);
    setModalOpen(true);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/maintenance", {
        vehicle_id: Number(vehicleId),
        service_date: serviceDate,
        odometer: Number(odometer || 0),
        category,
        description,
        garage_name: garageName || null,
        labour_cost: Number(labourCost || 0),
        parts_cost: Number(partsCost || 0),
        other_cost: Number(otherCost || 0),
        next_service_date: nextServiceDate || null,
        next_service_km: nextServiceKm ? Number(nextServiceKm) : null,
        status: statusVal,
        mark_vehicle_under_maintenance: markUnderMaint,
      });
      showToast("Maintenance record saved", "success");
      setModalOpen(false);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Save failed", "error");
    }
  };

  const handleComplete = async (rec: MaintenanceItem) => {
    try {
      await api.put(`/maintenance/${rec.id}`, {
        status: "Completed",
        mark_vehicle_available: true,
      });
      showToast("Maintenance completed & vehicle marked Available", "success");
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Update failed", "error");
    }
  };

  const handleUploadReceipt = async (id: number, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    try {
      await api.upload(`/maintenance/${id}/receipt`, fd);
      showToast("Maintenance receipt uploaded", "success");
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Upload failed", "error");
    }
  };

  if (loading && records.length === 0) return <PageSkeleton />;

  const previewTotal = Number(labourCost || 0) + Number(partsCost || 0) + Number(otherCost || 0);

  return (
    <div className="space-y-5">
      <div className="fp-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs text-[#64748B]">Total Maintenance Spend</p>
          <p className="text-lg font-bold text-[#DC2626]">{formatINR(totalCost)}</p>
        </div>
        <button onClick={openModal} className="fp-btn-primary">
          <Plus className="w-4 h-4" /> Log Maintenance
        </button>
      </div>

      {records.length === 0 ? (
        <EmptyState
          icon={<Wrench className="w-6 h-6" />}
          title="No maintenance records yet"
          description="Track scheduled services, repairs, parts & labour costs, and next service reminders."
          action={<button onClick={openModal} className="fp-btn-primary"><Plus className="w-4 h-4" /> Log Service</button>}
        />
      ) : (
        <div className="fp-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <th className="fp-th">Code & Date</th>
                  <th className="fp-th">Vehicle & Garage</th>
                  <th className="fp-th">Category & Work</th>
                  <th className="fp-th text-right">Labour / Parts / Other</th>
                  <th className="fp-th text-right">Total Cost</th>
                  <th className="fp-th">Next Service</th>
                  <th className="fp-th">Status</th>
                  <th className="fp-th text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {records.map((r) => (
                  <tr key={r.id} className="hover:bg-[#F8FAFC] text-xs">
                    <td className="fp-td">
                      <p className="font-semibold text-[#172B4D]">{r.maintenance_code}</p>
                      <p className="text-[#64748B]">{formatDate(r.service_date)}</p>
                    </td>
                    <td className="fp-td">
                      <p className="font-medium">{r.vehicle_label}</p>
                      <p className="text-[#64748B]">{r.garage_name || "-"}</p>
                    </td>
                    <td className="fp-td">
                      <p className="font-medium">{r.category}</p>
                      <p className="text-[#64748B] truncate max-w-xs">{r.description}</p>
                    </td>
                    <td className="fp-td text-right text-[#64748B]">
                      {formatINR(r.labour_cost)} / {formatINR(r.parts_cost)} / {formatINR(r.other_cost)}
                    </td>
                    <td className="fp-td text-right font-semibold text-[#DC2626]">{formatINR(r.total_cost)}</td>
                    <td className="fp-td text-[#64748B]">
                      {r.next_service_date ? formatDate(r.next_service_date) : "-"}
                      {r.next_service_km ? ` • ${r.next_service_km} km` : ""}
                    </td>
                    <td className="fp-td"><Badge label={r.status} /></td>
                    <td className="fp-td text-right">
                      <div className="inline-flex items-center gap-2">
                        {r.status !== "Completed" && (
                          <button onClick={() => handleComplete(r)} title="Complete & Mark Vehicle Available" className="text-[#16A34A] hover:text-emerald-700">
                            <CheckCircle2 className="w-4 h-4" />
                          </button>
                        )}
                        {r.receipt_path ? (
                          <button onClick={() => api.download(`/uploads/${r.receipt_path}`, `${r.maintenance_code}_bill`)} className="text-[#2563EB] hover:underline">
                            Bill
                          </button>
                        ) : (
                          <label className="cursor-pointer text-[#64748B] hover:text-[#2563EB]" title="Upload Bill">
                            <Upload className="w-4 h-4 inline" />
                            <input type="file" accept=".pdf,.jpg,.jpeg,.png,.webp" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) handleUploadReceipt(r.id, f); }} />
                          </label>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Log Maintenance / Service" size="lg">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="fp-label">Vehicle *</label>
              <select
                required
                value={vehicleId}
                onChange={(e) => {
                  setVehicleId(e.target.value);
                  const v = vehicles.find((x) => String(x.id) === e.target.value);
                  if (v) setOdometer(String(v.current_odometer));
                }}
                className="fp-input"
              >
                {vehicles.map((v) => (
                  <option key={v.id} value={v.id}>{v.registration_number} ({v.vehicle_name})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="fp-label">Category *</label>
              <select value={category} onChange={(e) => setCategory(e.target.value)} className="fp-input">
                {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
            <div>
              <label className="fp-label">Service Date *</label>
              <input required type="date" value={serviceDate} onChange={(e) => setServiceDate(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Odometer (km)</label>
              <input type="number" min="0" value={odometer} onChange={(e) => setOdometer(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Garage / Workshop Name</label>
              <input value={garageName} onChange={(e) => setGarageName(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Maintenance Status</label>
              <select value={statusVal} onChange={(e) => setStatusVal(e.target.value)} className="fp-input">
                <option value="Scheduled">Scheduled</option>
                <option value="In Progress">In Progress</option>
                <option value="Completed">Completed</option>
              </select>
            </div>
            <div>
              <label className="fp-label">Labour Cost (₹)</label>
              <input type="number" step="0.01" min="0" value={labourCost} onChange={(e) => setLabourCost(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Parts Cost (₹)</label>
              <input type="number" step="0.01" min="0" value={partsCost} onChange={(e) => setPartsCost(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Other Charges (₹)</label>
              <input type="number" step="0.01" min="0" value={otherCost} onChange={(e) => setOtherCost(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Next Service Date</label>
              <input type="date" value={nextServiceDate} onChange={(e) => setNextServiceDate(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Next Service KM</label>
              <input type="number" min="0" value={nextServiceKm} onChange={(e) => setNextServiceKm(e.target.value)} className="fp-input" />
            </div>
            <div className="flex items-center pt-5">
              <label className="flex items-center gap-2 text-xs text-[#172B4D] cursor-pointer">
                <input type="checkbox" checked={markUnderMaint} onChange={(e) => setMarkUnderMaint(e.target.checked)} />
                Mark vehicle as Under Maintenance
              </label>
            </div>
          </div>
          <div>
            <label className="fp-label">Description *</label>
            <textarea required rows={2} value={description} onChange={(e) => setDescription(e.target.value)} className="fp-input" placeholder="10,000 km oil & filter service..." />
          </div>
          <div className="p-3 rounded-lg bg-[#EFF6FF] border border-blue-200 text-xs flex justify-between">
            <span>Total Maintenance Cost:</span>
            <strong className="text-[#174EA6]">{formatINR(previewTotal)}</strong>
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setModalOpen(false)} className="fp-btn-secondary">Cancel</button>
            <button type="submit" className="fp-btn-primary">Save Maintenance</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
