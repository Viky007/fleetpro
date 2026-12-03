import React, { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  Plus,
  Search,
  Eye,
  Edit,
  Power,
  Upload,
  Truck,
  FileText,
  Trash2,
} from "lucide-react";
import { api, ApiError } from "../lib/api";
import { formatDate, formatINR } from "../lib/format";
import { useToast } from "../context/ToastContext";
import { Modal } from "../components/ui/Modal";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import { Badge } from "../components/ui/Badge";
import { EmptyState } from "../components/ui/EmptyState";
import { PageSkeleton } from "../components/ui/Skeleton";

const VEHICLE_TYPES = ["Sedan", "SUV", "Hatchback", "Tempo Traveller", "Mini Bus", "Bus", "Other"];
const VEHICLE_STATUSES = ["Available", "Running", "Under Maintenance", "Inactive", "Sold"];

const vehicleSchema = z.object({
  registration_number: z.string().min(3, "Registration number required"),
  vehicle_name: z.string().min(2, "Vehicle name required"),
  brand: z.string().min(1, "Brand required"),
  model: z.string().min(1, "Model required"),
  vehicle_type: z.string().min(1),
  manufacturing_year: z.coerce.number().int().min(1980).max(2035),
  purchase_date: z.string().optional(),
  purchase_price: z.coerce.number().min(0),
  current_odometer: z.coerce.number().int().min(0),
  assigned_driver_id: z.string().optional(),
  insurance_expiry: z.string().optional(),
  fc_expiry: z.string().optional(),
  permit_expiry: z.string().optional(),
  puc_expiry: z.string().optional(),
  next_service_date: z.string().optional(),
  next_service_km: z.string().optional(),
  status: z.string().min(1),
  notes: z.string().optional(),
  useful_life_years: z.coerce.number().int().min(1).max(30).default(8),
  salvage_value: z.coerce.number().min(0).default(0),
  has_loan: z.boolean().default(false),
  loan_lender: z.string().optional(),
  emi_amount: z.coerce.number().min(0).default(0),
  emi_due_day: z.string().optional(),
});

type VehicleFormData = z.infer<typeof vehicleSchema>;

interface VehicleItem {
  id: number;
  vehicle_code: string;
  registration_number: string;
  vehicle_name: string;
  brand: string;
  model: string;
  vehicle_type: string;
  manufacturing_year: number;
  purchase_date?: string | null;
  purchase_price: number;
  current_odometer: number;
  assigned_driver_id?: number | null;
  assigned_driver?: { id: number; full_name: string; driver_code: string } | null;
  insurance_expiry?: string | null;
  fc_expiry?: string | null;
  permit_expiry?: string | null;
  puc_expiry?: string | null;
  next_service_date?: string | null;
  next_service_km?: number | null;
  status: string;
  image_path?: string | null;
  notes?: string | null;
  finance?: {
    salvage_value: number;
    useful_life_years: number;
    monthly_depreciation: number;
    has_loan: boolean;
    loan_lender?: string | null;
    emi_amount: number;
    emi_due_day?: number | null;
  } | null;
  total_revenue: number;
  total_expenses: number;
  total_profit: number;
  trips_count: number;
}

interface VehicleDetailResponse {
  vehicle: VehicleItem;
  financial_summary: {
    total_revenue: number;
    fuel_cost: number;
    maintenance_cost: number;
    direct_trip_expenses: number;
    other_vehicle_expenses: number;
    depreciation: number;
    total_operating_expenses: number;
    total_profit: number;
    completed_trips: number;
  };
  documents: Array<{
    id: number;
    document_type: string;
    document_number?: string | null;
    expiry_date?: string | null;
    file_path: string;
    original_filename: string;
  }>;
  trip_history: Array<{
    id: number;
    trip_code: string;
    customer_name: string;
    driver_name: string;
    route: string;
    total_distance_km: number;
    actual_trip_amount: number;
    trip_contribution: number;
    status: string;
  }>;
  fuel_history: Array<{
    id: number;
    fuel_code: string;
    fuel_date: string;
    litres: number;
    total_amount: number;
    odometer: number;
  }>;
  maintenance_history: Array<{
    id: number;
    maintenance_code: string;
    service_date: string;
    category: string;
    total_cost: number;
    status: string;
  }>;
}

export function VehiclesPage() {
  const { showToast } = useToast();
  const [vehicles, setVehicles] = useState<VehicleItem[]>([]);
  const [drivers, setDrivers] = useState<Array<{ id: number; full_name: string; driver_code: string }>>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [filterType, setFilterType] = useState("");
  const [filterStatus, setFilterStatus] = useState("");

  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<VehicleItem | null>(null);
  const [detailData, setDetailData] = useState<VehicleDetailResponse | null>(null);
  const [detailOpen, setDetailOpen] = useState(false);
  const [deactivateTarget, setDeactivateTarget] = useState<VehicleItem | null>(null);

  // Document upload state
  const [docType, setDocType] = useState("Insurance");
  const [docNumber, setDocNumber] = useState("");
  const [docExpiry, setDocExpiry] = useState("");
  const [docFile, setDocFile] = useState<File | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<VehicleFormData>({
    resolver: zodResolver(vehicleSchema),
    defaultValues: {
      vehicle_type: "SUV",
      manufacturing_year: new Date().getFullYear(),
      purchase_price: 0,
      current_odometer: 0,
      status: "Available",
      useful_life_years: 8,
      salvage_value: 0,
      has_loan: false,
      emi_amount: 0,
    },
  });

  const hasLoan = watch("has_loan");

  const loadData = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set("q", search.trim());
      if (filterType) params.set("vehicle_type", filterType);
      if (filterStatus) params.set("status", filterStatus);
      const [vList, dList] = await Promise.all([
        api.get<VehicleItem[]>(`/vehicles?${params.toString()}`),
        api.get<Array<{ id: number; full_name: string; driver_code: string }>>("/drivers"),
      ]);
      setVehicles(vList);
      setDrivers(dList);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load vehicles", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [filterType, filterStatus]);

  const openCreate = () => {
    setEditing(null);
    reset({
      registration_number: "",
      vehicle_name: "",
      brand: "",
      model: "",
      vehicle_type: "SUV",
      manufacturing_year: new Date().getFullYear(),
      purchase_date: "",
      purchase_price: 0,
      current_odometer: 0,
      assigned_driver_id: "",
      insurance_expiry: "",
      fc_expiry: "",
      permit_expiry: "",
      puc_expiry: "",
      next_service_date: "",
      next_service_km: "",
      status: "Available",
      notes: "",
      useful_life_years: 8,
      salvage_value: 0,
      has_loan: false,
      loan_lender: "",
      emi_amount: 0,
      emi_due_day: "",
    });
    setFormOpen(true);
  };

  const openEdit = (v: VehicleItem) => {
    setEditing(v);
    reset({
      registration_number: v.registration_number,
      vehicle_name: v.vehicle_name,
      brand: v.brand,
      model: v.model,
      vehicle_type: v.vehicle_type,
      manufacturing_year: v.manufacturing_year,
      purchase_date: v.purchase_date || "",
      purchase_price: v.purchase_price,
      current_odometer: v.current_odometer,
      assigned_driver_id: v.assigned_driver_id ? String(v.assigned_driver_id) : "",
      insurance_expiry: v.insurance_expiry || "",
      fc_expiry: v.fc_expiry || "",
      permit_expiry: v.permit_expiry || "",
      puc_expiry: v.puc_expiry || "",
      next_service_date: v.next_service_date || "",
      next_service_km: v.next_service_km ? String(v.next_service_km) : "",
      status: v.status,
      notes: v.notes || "",
      useful_life_years: v.finance?.useful_life_years ?? 8,
      salvage_value: v.finance?.salvage_value ?? 0,
      has_loan: v.finance?.has_loan ?? false,
      loan_lender: v.finance?.loan_lender || "",
      emi_amount: v.finance?.emi_amount ?? 0,
      emi_due_day: v.finance?.emi_due_day ? String(v.finance.emi_due_day) : "",
    });
    setFormOpen(true);
  };

  const onSubmit = async (values: VehicleFormData) => {
    const payload = {
      registration_number: values.registration_number,
      vehicle_name: values.vehicle_name,
      brand: values.brand,
      model: values.model,
      vehicle_type: values.vehicle_type,
      manufacturing_year: values.manufacturing_year,
      purchase_date: values.purchase_date || null,
      purchase_price: values.purchase_price,
      current_odometer: values.current_odometer,
      assigned_driver_id: values.assigned_driver_id ? Number(values.assigned_driver_id) : null,
      insurance_expiry: values.insurance_expiry || null,
      fc_expiry: values.fc_expiry || null,
      permit_expiry: values.permit_expiry || null,
      puc_expiry: values.puc_expiry || null,
      next_service_date: values.next_service_date || null,
      next_service_km: values.next_service_km ? Number(values.next_service_km) : null,
      status: values.status,
      notes: values.notes || null,
      finance: {
        salvage_value: values.salvage_value,
        useful_life_years: values.useful_life_years,
        has_loan: values.has_loan,
        loan_lender: values.loan_lender || null,
        emi_amount: values.emi_amount,
        emi_due_day: values.emi_due_day ? Number(values.emi_due_day) : null,
      },
    };
    try {
      if (editing) {
        await api.put(`/vehicles/${editing.id}`, payload);
        showToast("Vehicle updated successfully", "success");
      } else {
        await api.post("/vehicles", payload);
        showToast("Vehicle registered successfully", "success");
      }
      setFormOpen(false);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to save vehicle", "error");
    }
  };

  const openDetails = async (id: number) => {
    try {
      const res = await api.get<VehicleDetailResponse>(`/vehicles/${id}`);
      setDetailData(res);
      setDetailOpen(true);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load vehicle details", "error");
    }
  };

  const handleDeactivate = async () => {
    if (!deactivateTarget) return;
    const nextStatus = deactivateTarget.status === "Inactive" ? "Available" : "Inactive";
    try {
      await api.post(`/vehicles/${deactivateTarget.id}/deactivate?status_value=${nextStatus}`);
      showToast(`Vehicle marked as ${nextStatus}`, "success");
      setDeactivateTarget(null);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Action failed", "error");
    }
  };

  const handleUploadImage = async (vehicleId: number, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    try {
      await api.upload(`/vehicles/${vehicleId}/image`, fd);
      showToast("Vehicle image uploaded", "success");
      openDetails(vehicleId);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Image upload failed", "error");
    }
  };

  const handleUploadDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detailData || !docFile) return;
    const fd = new FormData();
    fd.append("document_type", docType);
    if (docNumber) fd.append("document_number", docNumber);
    if (docExpiry) fd.append("expiry_date", docExpiry);
    fd.append("file", docFile);
    try {
      await api.upload(`/vehicles/${detailData.vehicle.id}/documents`, fd);
      showToast("Document uploaded and expiry synced", "success");
      setDocNumber("");
      setDocExpiry("");
      setDocFile(null);
      openDetails(detailData.vehicle.id);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Upload failed", "error");
    }
  };

  const handleDeleteDoc = async (docId: number) => {
    if (!detailData) return;
    try {
      await api.del(`/vehicles/${detailData.vehicle.id}/documents/${docId}`);
      showToast("Document removed", "info");
      openDetails(detailData.vehicle.id);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Delete failed", "error");
    }
  };

  if (loading && vehicles.length === 0) return <PageSkeleton />;

  return (
    <div className="space-y-5">
      {/* Toolbar */}
      <div className="fp-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 flex-1">
          <div className="relative min-w-[220px] flex-1 max-w-xs">
            <Search className="w-4 h-4 text-[#94A3B8] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && loadData()}
              placeholder="Search reg no, model..."
              className="fp-input pl-9"
            />
          </div>
          <select
            value={filterType}
            onChange={(e) => setFilterType(e.target.value)}
            className="fp-input w-auto"
          >
            <option value="">All Types</option>
            {VEHICLE_TYPES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
          <select
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
            className="fp-input w-auto"
          >
            <option value="">All Statuses</option>
            {VEHICLE_STATUSES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <button onClick={loadData} className="fp-btn-secondary">
            Search
          </button>
        </div>
        <button onClick={openCreate} className="fp-btn-primary">
          <Plus className="w-4 h-4" /> Add Vehicle
        </button>
      </div>

      {/* Vehicle Table */}
      {vehicles.length === 0 ? (
        <EmptyState
          icon={<Truck className="w-6 h-6" />}
          title="No vehicles found"
          description="Register your fleet vehicles (5–10 vehicles) to track trips, fuel, maintenance, documents, and vehicle-wise profit."
          action={
            <button onClick={openCreate} className="fp-btn-primary">
              <Plus className="w-4 h-4" /> Register First Vehicle
            </button>
          }
        />
      ) : (
        <div className="fp-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <th className="fp-th">Vehicle</th>
                  <th className="fp-th">Type & Odometer</th>
                  <th className="fp-th">Assigned Driver</th>
                  <th className="fp-th">Status</th>
                  <th className="fp-th text-right">Revenue</th>
                  <th className="fp-th text-right">Expenses</th>
                  <th className="fp-th text-right">Net Profit</th>
                  <th className="fp-th text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {vehicles.map((v) => (
                  <tr key={v.id} className="hover:bg-[#F8FAFC] transition-colors">
                    <td className="fp-td">
                      <p className="font-semibold text-[#172B4D]">{v.registration_number}</p>
                      <p className="text-xs text-[#64748B]">
                        {v.vehicle_code} • {v.vehicle_name} ({v.manufacturing_year})
                      </p>
                    </td>
                    <td className="fp-td">
                      <p className="font-medium">{v.vehicle_type}</p>
                      <p className="text-xs text-[#64748B]">{v.current_odometer.toLocaleString()} km</p>
                    </td>
                    <td className="fp-td">
                      {v.assigned_driver ? (
                        <span className="text-sm font-medium">{v.assigned_driver.full_name}</span>
                      ) : (
                        <span className="text-xs text-[#94A3B8]">Unassigned</span>
                      )}
                    </td>
                    <td className="fp-td">
                      <Badge label={v.status} />
                    </td>
                    <td className="fp-td text-right font-medium text-[#16A34A]">
                      {formatINR(v.total_revenue)}
                    </td>
                    <td className="fp-td text-right font-medium text-[#DC2626]">
                      {formatINR(v.total_expenses)}
                    </td>
                    <td
                      className={`fp-td text-right font-semibold ${
                        v.total_profit >= 0 ? "text-[#172B4D]" : "text-[#DC2626]"
                      }`}
                    >
                      {formatINR(v.total_profit)}
                    </td>
                    <td className="fp-td text-right">
                      <div className="inline-flex items-center gap-1">
                        <button
                          onClick={() => openDetails(v.id)}
                          title="View Details"
                          className="p-1.5 rounded-lg text-[#2563EB] hover:bg-[#EFF6FF]"
                        >
                          <Eye className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => openEdit(v)}
                          title="Edit Vehicle"
                          className="p-1.5 rounded-lg text-[#475569] hover:bg-slate-100"
                        >
                          <Edit className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => setDeactivateTarget(v)}
                          title={v.status === "Inactive" ? "Reactivate" : "Deactivate"}
                          className="p-1.5 rounded-lg text-[#F59E0B] hover:bg-amber-50"
                        >
                          <Power className="w-4 h-4" />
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
        title={editing ? `Edit Vehicle (${editing.vehicle_code})` : "Register New Vehicle"}
        size="xl"
      >
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="fp-label">Registration Number *</label>
              <input {...register("registration_number")} className="fp-input" placeholder="TN01AB1234" />
              {errors.registration_number && (
                <p className="text-xs text-red-600 mt-1">{errors.registration_number.message}</p>
              )}
            </div>
            <div>
              <label className="fp-label">Vehicle Name *</label>
              <input {...register("vehicle_name")} className="fp-input" placeholder="Innova Crysta GX" />
            </div>
            <div>
              <label className="fp-label">Vehicle Type *</label>
              <select {...register("vehicle_type")} className="fp-input">
                {VEHICLE_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="fp-label">Brand *</label>
              <input {...register("brand")} className="fp-input" placeholder="Toyota" />
            </div>
            <div>
              <label className="fp-label">Model *</label>
              <input {...register("model")} className="fp-input" placeholder="Innova Crysta" />
            </div>
            <div>
              <label className="fp-label">Manufacturing Year *</label>
              <input type="number" {...register("manufacturing_year")} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Purchase Date</label>
              <input type="date" {...register("purchase_date")} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Purchase Price (₹)</label>
              <input type="number" step="0.01" {...register("purchase_price")} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Current Odometer (km)</label>
              <input type="number" {...register("current_odometer")} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Assigned Driver</label>
              <select {...register("assigned_driver_id")} className="fp-input">
                <option value="">Unassigned</option>
                {drivers.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.full_name} ({d.driver_code})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="fp-label">Vehicle Status</label>
              <select {...register("status")} className="fp-input">
                {VEHICLE_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="fp-label">Insurance Expiry</label>
              <input type="date" {...register("insurance_expiry")} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">FC Expiry</label>
              <input type="date" {...register("fc_expiry")} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Permit Expiry</label>
              <input type="date" {...register("permit_expiry")} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">PUC Expiry</label>
              <input type="date" {...register("puc_expiry")} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Next Service Date</label>
              <input type="date" {...register("next_service_date")} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Next Service KM</label>
              <input type="number" {...register("next_service_km")} className="fp-input" placeholder="60000" />
            </div>
          </div>

          <div className="border-t border-[#E2E8F0] pt-4">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-[#64748B] mb-3">
              Depreciation & Loan Settings (For Profit & Loss)
            </h4>
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
              <div>
                <label className="fp-label">Useful Life (Years)</label>
                <input type="number" {...register("useful_life_years")} className="fp-input" />
              </div>
              <div>
                <label className="fp-label">Salvage Value (₹)</label>
                <input type="number" step="0.01" {...register("salvage_value")} className="fp-input" />
              </div>
              <div className="flex items-center pt-5">
                <label className="flex items-center gap-2 text-sm text-[#172B4D] cursor-pointer">
                  <input type="checkbox" {...register("has_loan")} className="rounded border-slate-300" />
                  Vehicle has active loan
                </label>
              </div>
            </div>
            {hasLoan && (
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mt-3">
                <div>
                  <label className="fp-label">Loan Lender</label>
                  <input {...register("loan_lender")} className="fp-input" placeholder="HDFC Bank" />
                </div>
                <div>
                  <label className="fp-label">Monthly EMI (₹)</label>
                  <input type="number" step="0.01" {...register("emi_amount")} className="fp-input" />
                </div>
                <div>
                  <label className="fp-label">EMI Due Day (1–31)</label>
                  <input type="number" min="1" max="31" {...register("emi_due_day")} className="fp-input" />
                </div>
              </div>
            )}
          </div>

          <div>
            <label className="fp-label">Notes</label>
            <textarea {...register("notes")} rows={2} className="fp-input" />
          </div>

          <div className="flex justify-end gap-2 pt-3 border-t border-[#E2E8F0]">
            <button type="button" onClick={() => setFormOpen(false)} className="fp-btn-secondary">
              Cancel
            </button>
            <button type="submit" disabled={isSubmitting} className="fp-btn-primary">
              {isSubmitting ? "Saving..." : editing ? "Save Changes" : "Register Vehicle"}
            </button>
          </div>
        </form>
      </Modal>

      {/* Vehicle Details Modal */}
      <Modal
        open={detailOpen}
        onClose={() => setDetailOpen(false)}
        title={detailData ? `${detailData.vehicle.registration_number} – ${detailData.vehicle.vehicle_name}` : "Vehicle Details"}
        subtitle={detailData ? `${detailData.vehicle.vehicle_code} • ${detailData.vehicle.brand} ${detailData.vehicle.model}` : undefined}
        size="xl"
      >
        {detailData && (
          <div className="space-y-6">
            {/* Financial Summary */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="p-3 rounded-lg bg-[#EFF6FF] border border-blue-100">
                <p className="text-[11px] text-[#64748B]">Total Revenue</p>
                <p className="text-base font-bold text-[#174EA6]">{formatINR(detailData.financial_summary.total_revenue)}</p>
              </div>
              <div className="p-3 rounded-lg bg-red-50 border border-red-100">
                <p className="text-[11px] text-[#64748B]">Operating Expenses</p>
                <p className="text-base font-bold text-[#DC2626]">{formatINR(detailData.financial_summary.total_operating_expenses)}</p>
              </div>
              <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-100">
                <p className="text-[11px] text-[#64748B]">Net Profit</p>
                <p className="text-base font-bold text-[#16A34A]">{formatINR(detailData.financial_summary.total_profit)}</p>
              </div>
              <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                <p className="text-[11px] text-[#64748B]">Completed Trips</p>
                <p className="text-base font-bold text-[#172B4D]">{detailData.financial_summary.completed_trips}</p>
              </div>
            </div>

            {/* Expense Breakdown + Image & Document Expiries */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              <div className="p-4 rounded-lg border border-[#E2E8F0] space-y-2">
                <h4 className="font-semibold text-[#172B4D] text-sm">Document & Service Dates</h4>
                <div className="flex justify-between"><span className="text-[#64748B]">Insurance Expiry:</span><span>{formatDate(detailData.vehicle.insurance_expiry)}</span></div>
                <div className="flex justify-between"><span className="text-[#64748B]">FC Expiry:</span><span>{formatDate(detailData.vehicle.fc_expiry)}</span></div>
                <div className="flex justify-between"><span className="text-[#64748B]">Permit Expiry:</span><span>{formatDate(detailData.vehicle.permit_expiry)}</span></div>
                <div className="flex justify-between"><span className="text-[#64748B]">PUC Expiry:</span><span>{formatDate(detailData.vehicle.puc_expiry)}</span></div>
                <div className="flex justify-between"><span className="text-[#64748B]">Next Service:</span><span>{formatDate(detailData.vehicle.next_service_date)} ({detailData.vehicle.next_service_km || "-"} km)</span></div>
              </div>
              <div className="p-4 rounded-lg border border-[#E2E8F0] space-y-2">
                <h4 className="font-semibold text-[#172B4D] text-sm">Expense Breakdown & Photo</h4>
                <div className="flex justify-between"><span className="text-[#64748B]">Fuel Cost:</span><span>{formatINR(detailData.financial_summary.fuel_cost)}</span></div>
                <div className="flex justify-between"><span className="text-[#64748B]">Maintenance Cost:</span><span>{formatINR(detailData.financial_summary.maintenance_cost)}</span></div>
                <div className="flex justify-between"><span className="text-[#64748B]">Direct Trip Exp:</span><span>{formatINR(detailData.financial_summary.direct_trip_expenses)}</span></div>
                <div className="flex justify-between"><span className="text-[#64748B]">Depreciation:</span><span>{formatINR(detailData.financial_summary.depreciation)}</span></div>
                <div className="pt-2">
                  <label className="fp-btn-secondary text-xs cursor-pointer">
                    <Upload className="w-3.5 h-3.5" /> Upload Vehicle Photo
                    <input
                      type="file"
                      accept=".jpg,.jpeg,.png,.webp"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) handleUploadImage(detailData.vehicle.id, f);
                      }}
                    />
                  </label>
                </div>
              </div>
            </div>

            {/* Document Uploads */}
            <div className="p-4 rounded-lg border border-[#E2E8F0] space-y-3">
              <h4 className="font-semibold text-[#172B4D] text-sm">Vehicle Documents</h4>
              <form onSubmit={handleUploadDoc} className="grid grid-cols-1 sm:grid-cols-5 gap-2 items-end">
                <div>
                  <label className="fp-label">Type</label>
                  <select value={docType} onChange={(e) => setDocType(e.target.value)} className="fp-input text-xs">
                    <option value="Insurance">Insurance</option>
                    <option value="FC">FC</option>
                    <option value="Permit">Permit</option>
                    <option value="PUC">PUC</option>
                    <option value="RC">RC</option>
                    <option value="Other">Other</option>
                  </select>
                </div>
                <div>
                  <label className="fp-label">Doc Number</label>
                  <input value={docNumber} onChange={(e) => setDocNumber(e.target.value)} className="fp-input text-xs" placeholder="Policy / Doc #" />
                </div>
                <div>
                  <label className="fp-label">Expiry Date</label>
                  <input type="date" value={docExpiry} onChange={(e) => setDocExpiry(e.target.value)} className="fp-input text-xs" />
                </div>
                <div>
                  <label className="fp-label">File (PDF/Image)</label>
                  <input type="file" accept=".pdf,.jpg,.jpeg,.png,.webp" onChange={(e) => setDocFile(e.target.files?.[0] || null)} className="text-xs w-full" />
                </div>
                <button type="submit" disabled={!docFile} className="fp-btn-primary text-xs py-2">
                  Upload
                </button>
              </form>
              {detailData.documents.length > 0 && (
                <div className="divide-y divide-[#E2E8F0] border-t border-[#E2E8F0] pt-2">
                  {detailData.documents.map((doc) => (
                    <div key={doc.id} className="py-2 flex items-center justify-between text-xs">
                      <div className="flex items-center gap-2">
                        <FileText className="w-4 h-4 text-[#2563EB]" />
                        <span className="font-medium">{doc.document_type}</span>
                        <span className="text-[#64748B]">{doc.original_filename}</span>
                        {doc.expiry_date && <span className="text-[#64748B]">• Exp: {formatDate(doc.expiry_date)}</span>}
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => api.download(`/uploads/${doc.file_path}`, doc.original_filename)}
                          className="text-[#2563EB] hover:underline"
                        >
                          Download
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteDoc(doc.id)}
                          className="text-[#DC2626] hover:underline"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Trip / Fuel / Maintenance Mini Tables */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="border border-[#E2E8F0] rounded-lg p-3">
                <h4 className="font-semibold text-xs uppercase tracking-wider text-[#64748B] mb-2">
                  Recent Trips ({detailData.trip_history.length})
                </h4>
                <div className="space-y-2 max-h-48 overflow-y-auto text-xs">
                  {detailData.trip_history.map((t) => (
                    <div key={t.id} className="flex justify-between border-b border-slate-100 pb-1.5">
                      <div>
                        <p className="font-medium text-[#172B4D]">{t.trip_code} • {t.customer_name}</p>
                        <p className="text-[#64748B]">{t.route} ({t.total_distance_km} km)</p>
                      </div>
                      <span className="font-semibold text-[#16A34A]">{formatINR(t.actual_trip_amount)}</span>
                    </div>
                  ))}
                  {detailData.trip_history.length === 0 && <p className="text-[#94A3B8]">No trips yet.</p>}
                </div>
              </div>
              <div className="border border-[#E2E8F0] rounded-lg p-3">
                <h4 className="font-semibold text-xs uppercase tracking-wider text-[#64748B] mb-2">
                  Maintenance & Fuel ({detailData.maintenance_history.length} / {detailData.fuel_history.length})
                </h4>
                <div className="space-y-2 max-h-48 overflow-y-auto text-xs">
                  {detailData.maintenance_history.map((m) => (
                    <div key={m.id} className="flex justify-between border-b border-slate-100 pb-1.5">
                      <span>{m.maintenance_code} • {m.category} ({formatDate(m.service_date)})</span>
                      <span className="font-semibold text-[#DC2626]">{formatINR(m.total_cost)}</span>
                    </div>
                  ))}
                  {detailData.fuel_history.map((f) => (
                    <div key={f.id} className="flex justify-between border-b border-slate-100 pb-1.5">
                      <span>{f.fuel_code} • {f.litres}L ({formatDate(f.fuel_date)})</span>
                      <span className="font-semibold text-[#D97706]">{formatINR(f.total_amount)}</span>
                    </div>
                  ))}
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
        title={deactivateTarget?.status === "Inactive" ? "Reactivate Vehicle" : "Deactivate Vehicle"}
        message={`Are you sure you want to mark ${deactivateTarget?.registration_number} as ${
          deactivateTarget?.status === "Inactive" ? "Available" : "Inactive"
        }?`}
        confirmLabel="Confirm"
        danger={deactivateTarget?.status !== "Inactive"}
      />
    </div>
  );
}
