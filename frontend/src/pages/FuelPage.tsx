import React, { useEffect, useState } from "react";
import { Plus, Fuel as FuelIcon, Upload, Trash2 } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { formatDate, formatINR } from "../lib/format";
import { useToast } from "../context/ToastContext";
import { Modal } from "../components/ui/Modal";
import { StatCard } from "../components/ui/StatCard";
import { EmptyState } from "../components/ui/EmptyState";
import { PageSkeleton } from "../components/ui/Skeleton";

interface FuelRecordItem {
  id: number;
  fuel_code: string;
  vehicle_id: number;
  vehicle_label: string;
  trip_id?: number | null;
  trip_code?: string | null;
  fuel_date: string;
  fuel_type: string;
  litres: number;
  price_per_litre: number;
  total_amount: number;
  odometer: number;
  fuel_station?: string | null;
  receipt_path?: string | null;
  included_in_trip_expense: boolean;
}

interface FuelResponse {
  records: FuelRecordItem[];
  summary: {
    total_amount: number;
    total_litres: number;
    average_mileage: number;
    fuel_cost_per_km: number;
    vehicle_wise: Array<{
      vehicle_id: number;
      registration_number: string;
      total_litres: number;
      total_cost: number;
      average_mileage: number;
      cost_per_km: number;
    }>;
  };
}

export function FuelPage() {
  const { showToast } = useToast();
  const [data, setData] = useState<FuelResponse | null>(null);
  const [vehicles, setVehicles] = useState<Array<{ id: number; registration_number: string; vehicle_name: string; current_odometer: number }>>([]);
  const [bookings, setBookings] = useState<Array<{ id: number; trip?: { id: number; trip_code: string } | null }>>([]);
  const [loading, setLoading] = useState(true);
  const [filterVehicle, setFilterVehicle] = useState("");
  const [modalOpen, setModalOpen] = useState(false);

  const [vehicleId, setVehicleId] = useState("");
  const [tripId, setTripId] = useState("");
  const [fuelDate, setFuelDate] = useState(new Date().toISOString().slice(0, 10));
  const [fuelType, setFuelType] = useState("Diesel");
  const [litres, setLitres] = useState("40");
  const [pricePerLitre, setPricePerLitre] = useState("94.50");
  const [odometer, setOdometer] = useState("0");
  const [station, setStation] = useState("");
  const [includedInTrip, setIncludedInTrip] = useState(false);

  const loadData = async () => {
    setLoading(true);
    try {
      const qs = filterVehicle ? `?vehicle_id=${filterVehicle}` : "";
      const [res, vList, bList] = await Promise.all([
        api.get<FuelResponse>(`/fuel${qs}`),
        api.get<Array<{ id: number; registration_number: string; vehicle_name: string; current_odometer: number }>>("/vehicles"),
        api.get<Array<{ id: number; trip?: { id: number; trip_code: string } | null }>>("/bookings"),
      ]);
      setData(res);
      setVehicles(vList);
      setBookings(bList);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load fuel records", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [filterVehicle]);

  const openModal = () => {
    const first = vehicles[0];
    setVehicleId(first ? String(first.id) : "");
    setOdometer(first ? String(first.current_odometer) : "0");
    setTripId("");
    setFuelDate(new Date().toISOString().slice(0, 10));
    setFuelType("Diesel");
    setLitres("40");
    setPricePerLitre("94.50");
    setStation("");
    setIncludedInTrip(false);
    setModalOpen(true);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/fuel", {
        vehicle_id: Number(vehicleId),
        trip_id: tripId ? Number(tripId) : null,
        fuel_date: fuelDate,
        fuel_type: fuelType,
        litres: Number(litres),
        price_per_litre: Number(pricePerLitre),
        odometer: Number(odometer),
        fuel_station: station || null,
        included_in_trip_expense: includedInTrip,
      });
      showToast("Fuel entry recorded", "success");
      setModalOpen(false);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Save failed", "error");
    }
  };

  const handleUploadReceipt = async (fuelId: number, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    try {
      await api.upload(`/fuel/${fuelId}/receipt`, fd);
      showToast("Fuel receipt uploaded", "success");
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Upload failed", "error");
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await api.del(`/fuel/${id}`);
      showToast("Fuel record deleted", "info");
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Delete failed", "error");
    }
  };

  if (loading && !data) return <PageSkeleton />;

  const trips = bookings.filter((b) => b.trip).map((b) => b.trip!);
  const totalPreview = (Number(litres || 0) * Number(pricePerLitre || 0)).toFixed(2);

  return (
    <div className="space-y-5">
      {data && (
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
          <StatCard label="Total Fuel Expense" value={formatINR(data.summary.total_amount)} icon={<FuelIcon className="w-5 h-5" />} tone="amber" />
          <StatCard label="Total Litres" value={`${data.summary.total_litres.toFixed(2)} L`} icon={<FuelIcon className="w-5 h-5" />} tone="blue" />
          <StatCard label="Average Mileage" value={`${data.summary.average_mileage} km/L`} icon={<FuelIcon className="w-5 h-5" />} tone="green" />
          <StatCard label="Fuel Cost / KM" value={formatINR(data.summary.fuel_cost_per_km)} icon={<FuelIcon className="w-5 h-5" />} tone="slate" />
        </div>
      )}

      <div className="fp-card p-4 flex flex-wrap items-center justify-between gap-3">
        <select value={filterVehicle} onChange={(e) => setFilterVehicle(e.target.value)} className="fp-input w-auto">
          <option value="">All Vehicles</option>
          {vehicles.map((v) => (
            <option key={v.id} value={v.id}>{v.registration_number} ({v.vehicle_name})</option>
          ))}
        </select>
        <button onClick={openModal} className="fp-btn-primary">
          <Plus className="w-4 h-4" /> Log Fuel Entry
        </button>
      </div>

      {!data || data.records.length === 0 ? (
        <EmptyState
          icon={<FuelIcon className="w-6 h-6" />}
          title="No fuel entries recorded"
          description="Track fuel refills, odometer mileage, fuel cost per km, and upload pump receipts."
          action={<button onClick={openModal} className="fp-btn-primary"><Plus className="w-4 h-4" /> Add Fuel Entry</button>}
        />
      ) : (
        <div className="fp-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <th className="fp-th">Code & Date</th>
                  <th className="fp-th">Vehicle & Station</th>
                  <th className="fp-th text-right">Litres × Rate</th>
                  <th className="fp-th text-right">Total Cost</th>
                  <th className="fp-th text-right">Odometer</th>
                  <th className="fp-th">Trip Link</th>
                  <th className="fp-th text-right">Receipt / Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.records.map((r) => (
                  <tr key={r.id} className="hover:bg-[#F8FAFC] text-xs">
                    <td className="fp-td">
                      <p className="font-semibold text-[#172B4D]">{r.fuel_code}</p>
                      <p className="text-[#64748B]">{formatDate(r.fuel_date)}</p>
                    </td>
                    <td className="fp-td">
                      <p className="font-medium">{r.vehicle_label}</p>
                      <p className="text-[#64748B]">{r.fuel_type} • {r.fuel_station || "-"}</p>
                    </td>
                    <td className="fp-td text-right">{r.litres} L × {formatINR(r.price_per_litre)}</td>
                    <td className="fp-td text-right font-semibold text-[#D97706]">{formatINR(r.total_amount)}</td>
                    <td className="fp-td text-right">{r.odometer.toLocaleString()} km</td>
                    <td className="fp-td">
                      {r.trip_code ? (
                        <span>{r.trip_code} {r.included_in_trip_expense && <span className="text-[10px] text-[#64748B]">(In Trip Exp)</span>}</span>
                      ) : "-"}
                    </td>
                    <td className="fp-td text-right">
                      <div className="inline-flex items-center gap-2">
                        {r.receipt_path ? (
                          <button onClick={() => api.download(`/uploads/${r.receipt_path}`, `${r.fuel_code}_receipt`)} className="text-[#2563EB] hover:underline">
                            Receipt
                          </button>
                        ) : (
                          <label className="cursor-pointer text-[#64748B] hover:text-[#2563EB]" title="Upload Receipt">
                            <Upload className="w-4 h-4 inline" />
                            <input type="file" accept=".pdf,.jpg,.jpeg,.png,.webp" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) handleUploadReceipt(r.id, f); }} />
                          </label>
                        )}
                        <button onClick={() => handleDelete(r.id)} className="text-[#DC2626] hover:text-red-700" title="Delete">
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

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Log Fuel Record" size="lg">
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
              <label className="fp-label">Date *</label>
              <input required type="date" value={fuelDate} onChange={(e) => setFuelDate(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Fuel Type</label>
              <select value={fuelType} onChange={(e) => setFuelType(e.target.value)} className="fp-input">
                <option value="Diesel">Diesel</option>
                <option value="Petrol">Petrol</option>
                <option value="CNG">CNG</option>
                <option value="EV">EV</option>
              </select>
            </div>
            <div>
              <label className="fp-label">Odometer Reading (km) *</label>
              <input required type="number" min="0" value={odometer} onChange={(e) => setOdometer(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Litres *</label>
              <input required type="number" step="0.01" min="0.1" value={litres} onChange={(e) => setLitres(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Price per Litre (₹) *</label>
              <input required type="number" step="0.01" min="0.1" value={pricePerLitre} onChange={(e) => setPricePerLitre(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Fuel Station</label>
              <input value={station} onChange={(e) => setStation(e.target.value)} className="fp-input" placeholder="IndianOil Highway" />
            </div>
            <div>
              <label className="fp-label">Linked Trip (Optional)</label>
              <select value={tripId} onChange={(e) => setTripId(e.target.value)} className="fp-input">
                <option value="">None (Standalone)</option>
                {trips.map((t) => (
                  <option key={t.id} value={t.id}>{t.trip_code}</option>
                ))}
              </select>
            </div>
          </div>
          {tripId && (
            <label className="flex items-center gap-2 text-xs text-[#475569] cursor-pointer">
              <input type="checkbox" checked={includedInTrip} onChange={(e) => setIncludedInTrip(e.target.checked)} />
              Already included in Trip Direct Fuel Expense (prevents double-counting in P&L)
            </label>
          )}
          <div className="p-3 rounded-lg bg-[#EFF6FF] border border-blue-200 text-xs flex justify-between">
            <span className="text-[#64748B]">Calculated Total Fuel Amount:</span>
            <strong className="text-[#174EA6]">{formatINR(totalPreview)}</strong>
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setModalOpen(false)} className="fp-btn-secondary">Cancel</button>
            <button type="submit" className="fp-btn-primary">Save Fuel Record</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
