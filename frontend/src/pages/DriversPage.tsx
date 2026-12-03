import React, { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Plus, Search, Eye, Edit, UserCheck, Upload, Power, Trash2 } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { formatDate, formatINR } from "../lib/format";
import { useToast } from "../context/ToastContext";
import { Modal } from "../components/ui/Modal";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import { Badge } from "../components/ui/Badge";
import { EmptyState } from "../components/ui/EmptyState";
import { PageSkeleton } from "../components/ui/Skeleton";

const SALARY_TYPES = ["Monthly", "Daily", "Per Trip", "Hybrid"];
const DRIVER_STATUSES = ["Active", "On Leave", "Inactive"];

const driverSchema = z.object({
  full_name: z.string().min(2, "Full name required"),
  phone: z.string().min(7, "Phone number required"),
  address: z.string().optional(),
  licence_number: z.string().min(4, "Licence number required"),
  licence_expiry_date: z.string().min(1, "Licence expiry required"),
  joining_date: z.string().min(1, "Joining date required"),
  salary_type: z.string().min(1),
  base_salary: z.coerce.number().min(0).default(0),
  daily_rate: z.coerce.number().min(0).default(0),
  per_trip_rate: z.coerce.number().min(0).default(0),
  assigned_vehicle_id: z.string().optional(),
  emergency_contact: z.string().optional(),
  status: z.string().min(1),
  notes: z.string().optional(),
});

type DriverFormData = z.infer<typeof driverSchema>;

interface DriverItem {
  id: number;
  driver_code: string;
  full_name: string;
  phone: string;
  address?: string | null;
  licence_number: string;
  licence_expiry_date: string;
  joining_date: string;
  salary_type: string;
  base_salary: number;
  daily_rate: number;
  per_trip_rate: number;
  emergency_contact?: string | null;
  id_proof_path?: string | null;
  status: string;
  notes?: string | null;
  assigned_vehicle?: { id: number; registration_number: string; vehicle_name: string } | null;
  total_earned: number;
  total_paid: number;
  salary_pending: number;
}

interface DriverDetailResponse {
  driver: DriverItem;
  assigned_vehicle?: { id: number; registration_number: string; vehicle_name: string } | null;
  summary: {
    completed_trips: number;
    total_earnings: number;
    total_paid_salary: number;
    salary_pending: number;
    unadjusted_advances: number;
  };
  completed_trips: Array<{
    id: number;
    trip_code: string;
    vehicle: string;
    customer: string;
    route: string;
    total_distance_km: number;
    actual_trip_amount: number;
  }>;
  advances: Array<{
    id: number;
    advance_code: string;
    advance_date: string;
    amount: number;
    adjusted_amount: number;
    remaining_amount: number;
  }>;
  payment_history: Array<{
    id: number;
    payment_code: string;
    salary_month: string;
    amount: number;
    payment_date: string;
    payment_method: string;
  }>;
}

export function DriversPage() {
  const { showToast } = useToast();
  const [drivers, setDrivers] = useState<DriverItem[]>([]);
  const [vehicles, setVehicles] = useState<Array<{ id: number; registration_number: string; vehicle_name: string }>>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<DriverItem | null>(null);
  const [detailData, setDetailData] = useState<DriverDetailResponse | null>(null);
  const [detailOpen, setDetailOpen] = useState(false);
  const [deactivateTarget, setDeactivateTarget] = useState<DriverItem | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<DriverItem | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<DriverFormData>({
    resolver: zodResolver(driverSchema),
    defaultValues: {
      salary_type: "Monthly",
      status: "Active",
      base_salary: 0,
      daily_rate: 0,
      per_trip_rate: 0,
    },
  });

  const salaryType = watch("salary_type");

  const loadData = async () => {
    setLoading(true);
    try {
      const params = search.trim() ? `?q=${encodeURIComponent(search.trim())}` : "";
      const [dList, vList] = await Promise.all([
        api.get<DriverItem[]>(`/drivers${params}`),
        api.get<Array<{ id: number; registration_number: string; vehicle_name: string }>>("/vehicles"),
      ]);
      setDrivers(dList);
      setVehicles(vList);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load drivers", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const openCreate = () => {
    setEditing(null);
    reset({
      full_name: "",
      phone: "",
      address: "",
      licence_number: "",
      licence_expiry_date: "",
      joining_date: new Date().toISOString().slice(0, 10),
      salary_type: "Monthly",
      base_salary: 15000,
      daily_rate: 0,
      per_trip_rate: 0,
      assigned_vehicle_id: "",
      emergency_contact: "",
      status: "Active",
      notes: "",
    });
    setFormOpen(true);
  };

  const openEdit = (d: DriverItem) => {
    setEditing(d);
    reset({
      full_name: d.full_name,
      phone: d.phone,
      address: d.address || "",
      licence_number: d.licence_number,
      licence_expiry_date: d.licence_expiry_date,
      joining_date: d.joining_date,
      salary_type: d.salary_type,
      base_salary: d.base_salary,
      daily_rate: d.daily_rate,
      per_trip_rate: d.per_trip_rate,
      assigned_vehicle_id: d.assigned_vehicle ? String(d.assigned_vehicle.id) : "",
      emergency_contact: d.emergency_contact || "",
      status: d.status,
      notes: d.notes || "",
    });
    setFormOpen(true);
  };

  const onSubmit = async (values: DriverFormData) => {
    const payload = {
      ...values,
      assigned_vehicle_id: values.assigned_vehicle_id ? Number(values.assigned_vehicle_id) : null,
    };
    try {
      if (editing) {
        await api.put(`/drivers/${editing.id}`, payload);
        showToast("Driver updated successfully", "success");
      } else {
        await api.post("/drivers", payload);
        showToast("Driver registered successfully", "success");
      }
      setFormOpen(false);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Save failed", "error");
    }
  };

  const openDetails = async (id: number) => {
    try {
      const res = await api.get<DriverDetailResponse>(`/drivers/${id}`);
      setDetailData(res);
      setDetailOpen(true);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load driver details", "error");
    }
  };

  const handleUploadIdProof = async (driverId: number, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    try {
      await api.upload(`/drivers/${driverId}/id-proof`, fd);
      showToast("ID Proof uploaded successfully", "success");
      openDetails(driverId);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Upload failed", "error");
    }
  };

  const handleDeactivate = async () => {
    if (!deactivateTarget) return;
    const nextStatus = deactivateTarget.status === "Inactive" ? "Active" : "Inactive";
    try {
      await api.post(`/drivers/${deactivateTarget.id}/deactivate?status_value=${nextStatus}`);
      showToast(`Driver marked as ${nextStatus}`, "success");
      setDeactivateTarget(null);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Status update failed", "error");
    }
  };

  const handleDeleteDriver = async () => {
    if (!deleteTarget) return;
    try {
      await api.del(`/drivers/${deleteTarget.id}`);
      showToast("Driver removed permanently", "success");
      setDeleteTarget(null);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Cannot remove driver", "error");
      setDeleteTarget(null);
    }
  };

  if (loading && drivers.length === 0) return <PageSkeleton />;

  return (
    <div className="space-y-5">
      <div className="fp-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 flex-1 max-w-sm">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-[#94A3B8] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && loadData()}
              placeholder="Search name, phone, licence..."
              className="fp-input pl-9"
            />
          </div>
          <button onClick={loadData} className="fp-btn-secondary">
            Search
          </button>
        </div>
        <button onClick={openCreate} className="fp-btn-primary">
          <Plus className="w-4 h-4" /> Add Driver
        </button>
      </div>

      {drivers.length === 0 ? (
        <EmptyState
          icon={<UserCheck className="w-6 h-6" />}
          title="No drivers registered"
          description="Add your drivers with Monthly, Daily, Per Trip, or Hybrid salary methods."
          action={
            <button onClick={openCreate} className="fp-btn-primary">
              <Plus className="w-4 h-4" /> Register First Driver
            </button>
          }
        />
      ) : (
        <div className="fp-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <th className="fp-th">Driver</th>
                  <th className="fp-th">Licence & Expiry</th>
                  <th className="fp-th">Salary Method</th>
                  <th className="fp-th">Assigned Vehicle</th>
                  <th className="fp-th">Status</th>
                  <th className="fp-th text-right">Salary Pending</th>
                  <th className="fp-th text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {drivers.map((d) => (
                  <tr key={d.id} className="hover:bg-[#F8FAFC]">
                    <td className="fp-td">
                      <p className="font-semibold text-[#172B4D]">{d.full_name}</p>
                      <p className="text-xs text-[#64748B]">
                        {d.driver_code} • {d.phone}
                      </p>
                    </td>
                    <td className="fp-td">
                      <p className="font-medium text-xs">{d.licence_number}</p>
                      <p className="text-xs text-[#64748B]">Exp: {formatDate(d.licence_expiry_date)}</p>
                    </td>
                    <td className="fp-td">
                      <span className="font-medium text-xs text-[#2563EB] bg-[#EFF6FF] px-2 py-0.5 rounded">
                        {d.salary_type}
                      </span>
                      <p className="text-xs text-[#64748B] mt-0.5">
                        {d.salary_type === "Monthly" && `${formatINR(d.base_salary)}/mo`}
                        {d.salary_type === "Daily" && `${formatINR(d.daily_rate)}/day`}
                        {d.salary_type === "Per Trip" && `${formatINR(d.per_trip_rate)}/trip`}
                        {d.salary_type === "Hybrid" && `${formatINR(d.base_salary)} + ${formatINR(d.per_trip_rate)}/trip`}
                      </p>
                    </td>
                    <td className="fp-td text-xs">
                      {d.assigned_vehicle ? (
                        <span className="font-medium">{d.assigned_vehicle.registration_number}</span>
                      ) : (
                        <span className="text-[#94A3B8]">Unassigned</span>
                      )}
                    </td>
                    <td className="fp-td">
                      <Badge label={d.status} />
                    </td>
                    <td className="fp-td text-right font-semibold text-[#D97706]">
                      {formatINR(d.salary_pending)}
                    </td>
                    <td className="fp-td text-right">
                      <div className="inline-flex items-center gap-1">
                        <button
                          onClick={() => openDetails(d.id)}
                          className="p-1.5 rounded-lg text-[#2563EB] hover:bg-[#EFF6FF]"
                          title="Driver Details"
                        >
                          <Eye className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => openEdit(d)}
                          className="p-1.5 rounded-lg text-[#475569] hover:bg-slate-100"
                          title="Edit Driver"
                        >
                          <Edit className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => setDeactivateTarget(d)}
                          className="p-1.5 rounded-lg text-[#F59E0B] hover:bg-amber-50"
                          title={d.status === "Inactive" ? "Reactivate Driver" : "Deactivate Driver"}
                        >
                          <Power className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => setDeleteTarget(d)}
                          className="p-1.5 rounded-lg text-[#DC2626] hover:bg-red-50"
                          title="Remove Driver"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Add/Edit Modal */}
      <Modal
        open={formOpen}
        onClose={() => setFormOpen(false)}
        title={editing ? `Edit Driver (${editing.driver_code})` : "Register Driver"}
        size="lg"
      >
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="fp-label">Full Name *</label>
              <input {...register("full_name")} className="fp-input" />
              {errors.full_name && <p className="text-xs text-red-600 mt-1">{errors.full_name.message}</p>}
            </div>
            <div>
              <label className="fp-label">Phone Number *</label>
              <input {...register("phone")} className="fp-input" />
              {errors.phone && <p className="text-xs text-red-600 mt-1">{errors.phone.message}</p>}
            </div>
            <div>
              <label className="fp-label">Driving Licence Number *</label>
              <input {...register("licence_number")} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Licence Expiry Date *</label>
              <input type="date" {...register("licence_expiry_date")} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Joining Date *</label>
              <input type="date" {...register("joining_date")} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Emergency Contact</label>
              <input {...register("emergency_contact")} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Salary Method *</label>
              <select {...register("salary_type")} className="fp-input">
                {SALARY_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
            {(salaryType === "Monthly" || salaryType === "Hybrid") && (
              <div>
                <label className="fp-label">Monthly Base Salary (₹)</label>
                <input type="number" step="0.01" {...register("base_salary")} className="fp-input" />
              </div>
            )}
            {salaryType === "Daily" && (
              <div>
                <label className="fp-label">Daily Rate (₹)</label>
                <input type="number" step="0.01" {...register("daily_rate")} className="fp-input" />
              </div>
            )}
            {(salaryType === "Per Trip" || salaryType === "Hybrid") && (
              <div>
                <label className="fp-label">Per Trip Rate / Allowance (₹)</label>
                <input type="number" step="0.01" {...register("per_trip_rate")} className="fp-input" />
              </div>
            )}
            <div>
              <label className="fp-label">Assigned Vehicle</label>
              <select {...register("assigned_vehicle_id")} className="fp-input">
                <option value="">None</option>
                {vehicles.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.registration_number} ({v.vehicle_name})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="fp-label">Status</label>
              <select {...register("status")} className="fp-input">
                {DRIVER_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label className="fp-label">Address</label>
            <textarea {...register("address")} rows={2} className="fp-input" />
          </div>
          <div className="flex justify-end gap-2 pt-3 border-t border-[#E2E8F0]">
            <button type="button" onClick={() => setFormOpen(false)} className="fp-btn-secondary">
              Cancel
            </button>
            <button type="submit" disabled={isSubmitting} className="fp-btn-primary">
              {isSubmitting ? "Saving..." : editing ? "Save Driver" : "Register Driver"}
            </button>
          </div>
        </form>
      </Modal>

      {/* Driver Details Modal */}
      <Modal
        open={detailOpen}
        onClose={() => setDetailOpen(false)}
        title={detailData ? `${detailData.driver.full_name} (${detailData.driver.driver_code})` : "Driver Details"}
        size="xl"
      >
        {detailData && (
          <div className="space-y-5">
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
              <div className="p-3 rounded-lg bg-[#EFF6FF] border border-blue-100">
                <p className="text-[11px] text-[#64748B]">Completed Trips</p>
                <p className="text-base font-bold text-[#174EA6]">{detailData.summary.completed_trips}</p>
              </div>
              <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                <p className="text-[11px] text-[#64748B]">Total Earnings</p>
                <p className="text-base font-bold text-[#172B4D]">{formatINR(detailData.summary.total_earnings)}</p>
              </div>
              <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-100">
                <p className="text-[11px] text-[#64748B]">Total Paid</p>
                <p className="text-base font-bold text-[#16A34A]">{formatINR(detailData.summary.total_paid_salary)}</p>
              </div>
              <div className="p-3 rounded-lg bg-amber-50 border border-amber-100">
                <p className="text-[11px] text-[#64748B]">Salary Pending</p>
                <p className="text-base font-bold text-[#D97706]">{formatINR(detailData.summary.salary_pending)}</p>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                <p className="text-[11px] text-[#64748B]">Open Advances</p>
                <p className="text-base font-bold text-[#172B4D]">{formatINR(detailData.summary.unadjusted_advances)}</p>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-lg border border-[#E2E8F0] text-xs">
              <div>
                <span className="text-[#64748B]">ID Proof: </span>
                {detailData.driver.id_proof_path ? (
                  <button
                    onClick={() => api.download(`/uploads/${detailData.driver.id_proof_path}`, "driver_id_proof")}
                    className="text-[#2563EB] font-medium hover:underline"
                  >
                    Download Uploaded ID Proof
                  </button>
                ) : (
                  <span className="text-[#D97706] font-medium">Not Uploaded</span>
                )}
              </div>
              <label className="fp-btn-secondary text-xs cursor-pointer">
                <Upload className="w-3.5 h-3.5" /> Upload ID Proof
                <input
                  type="file"
                  accept=".pdf,.jpg,.jpeg,.png,.webp"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) handleUploadIdProof(detailData.driver.id, f);
                  }}
                />
              </label>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              <div className="p-3 rounded-lg border border-[#E2E8F0]">
                <h4 className="font-semibold text-[#64748B] uppercase mb-2">Completed Trips</h4>
                <div className="space-y-1.5 max-h-44 overflow-y-auto">
                  {detailData.completed_trips.map((t) => (
                    <div key={t.id} className="flex justify-between border-b border-slate-100 pb-1">
                      <span>{t.trip_code} • {t.route}</span>
                      <span className="font-medium">{t.total_distance_km} km</span>
                    </div>
                  ))}
                  {detailData.completed_trips.length === 0 && <p className="text-[#94A3B8]">No completed trips.</p>}
                </div>
              </div>
              <div className="p-3 rounded-lg border border-[#E2E8F0]">
                <h4 className="font-semibold text-[#64748B] uppercase mb-2">Salary Payment History</h4>
                <div className="space-y-1.5 max-h-44 overflow-y-auto">
                  {detailData.payment_history.map((p) => (
                    <div key={p.id} className="flex justify-between border-b border-slate-100 pb-1">
                      <span>{p.payment_code} • {p.salary_month} ({p.payment_method})</span>
                      <span className="font-semibold text-[#16A34A]">{formatINR(p.amount)}</span>
                    </div>
                  ))}
                  {detailData.payment_history.length === 0 && <p className="text-[#94A3B8]">No salary payments yet.</p>}
                </div>
              </div>
            </div>
          </div>
        )}
      </Modal>

      <ConfirmDialog
        open={Boolean(deactivateTarget)}
        onClose={() => setDeactivateTarget(null)}
        onConfirm={handleDeactivate}
        title={deactivateTarget?.status === "Inactive" ? "Reactivate Driver" : "Deactivate Driver"}
        message={`Mark ${deactivateTarget?.full_name} as ${
          deactivateTarget?.status === "Inactive" ? "Active" : "Inactive"
        }? Deactivated drivers cannot be assigned to new trips, while keeping past trip and salary records intact.`}
        confirmLabel="Confirm"
        danger={deactivateTarget?.status !== "Inactive"}
      />

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDeleteDriver}
        title="Remove Driver Permanently"
        message={`Remove ${deleteTarget?.full_name} (${deleteTarget?.driver_code})? Drivers with existing trip, booking, or salary records cannot be deleted and should be deactivated instead.`}
        confirmLabel="Remove Driver"
        danger
      />
    </div>
  );
}
