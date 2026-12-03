import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  Plus,
  Search,
  Play,
  CheckCircle2,
  XCircle,
  UserPlus,
  IndianRupee,
  FileDown,
  CalendarClock,
} from "lucide-react";
import { api, ApiError } from "../lib/api";
import { formatDateTime, formatINR } from "../lib/format";
import { useToast } from "../context/ToastContext";
import { Modal } from "../components/ui/Modal";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import { Badge } from "../components/ui/Badge";
import { EmptyState } from "../components/ui/EmptyState";
import { PageSkeleton } from "../components/ui/Skeleton";

const TRIP_TYPES = [
  "Local",
  "Outstation",
  "Airport Pickup/Drop",
  "One Way",
  "Round Trip",
  "Hourly Rental",
  "Multi-Day Tour",
];
const BOOKING_STATUSES = [
  "Pending",
  "Confirmed",
  "Vehicle Assigned",
  "In Progress",
  "Completed",
  "Cancelled",
];
const PAYMENT_METHODS = ["Cash", "UPI", "Bank Transfer", "Card", "Other"];

interface BookingRow {
  id: number;
  booking_code: string;
  customer_id: number;
  customer_name: string;
  customer_phone: string;
  vehicle_id?: number | null;
  vehicle_label?: string | null;
  driver_id?: number | null;
  driver_name?: string | null;
  pickup_location: string;
  destination: string;
  pickup_datetime: string;
  return_datetime: string;
  trip_type: string;
  estimated_km: number;
  estimated_amount: number;
  advance_received: number;
  total_paid: number;
  remaining_balance: number;
  status: string;
  notes?: string | null;
  trip?: {
    id: number;
    trip_code: string;
    starting_km: number;
    ending_km?: number | null;
    total_distance_km: number;
    actual_trip_amount: number;
    direct_expenses_total: number;
    trip_contribution: number;
    amount_received: number;
    remaining_balance: number;
    payment_status: string;
    status: string;
  } | null;
  payments: Array<{
    id: number;
    payment_code: string;
    amount: number;
    is_advance: boolean;
    payment_date: string;
    payment_method: string;
  }>;
}

export function BookingsTripsPage() {
  const { showToast } = useToast();
  const [searchParams] = useSearchParams();
  const [bookings, setBookings] = useState<BookingRow[]>([]);
  const [customers, setCustomers] = useState<Array<{ id: number; name: string; phone: string }>>([]);
  const [vehicles, setVehicles] = useState<Array<{ id: number; registration_number: string; vehicle_name: string; current_odometer: number; status: string }>>([]);
  const [drivers, setDrivers] = useState<Array<{ id: number; full_name: string; status: string }>>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState(searchParams.get("q") || "");
  const [statusFilter, setStatusFilter] = useState("");

  // Modals
  const [createOpen, setCreateOpen] = useState(false);
  const [assignTarget, setAssignTarget] = useState<BookingRow | null>(null);
  const [startTarget, setStartTarget] = useState<BookingRow | null>(null);
  const [completeTarget, setCompleteTarget] = useState<BookingRow | null>(null);
  const [payTarget, setPayTarget] = useState<BookingRow | null>(null);
  const [cancelTarget, setCancelTarget] = useState<BookingRow | null>(null);

  // Create booking form
  const [customerId, setCustomerId] = useState("");
  const [vehicleId, setVehicleId] = useState("");
  const [driverId, setDriverId] = useState("");
  const [pickupLocation, setPickupLocation] = useState("");
  const [destination, setDestination] = useState("");
  const [pickupDatetime, setPickupDatetime] = useState("");
  const [returnDatetime, setReturnDatetime] = useState("");
  const [tripType, setTripType] = useState("Outstation");
  const [estimatedKm, setEstimatedKm] = useState("0");
  const [estimatedAmount, setEstimatedAmount] = useState("0");
  const [advanceReceived, setAdvanceReceived] = useState("0");
  const [advanceMethod, setAdvanceMethod] = useState("Cash");
  const [bookingNotes, setBookingNotes] = useState("");

  // Assign form
  const [assignVehicleId, setAssignVehicleId] = useState("");
  const [assignDriverId, setAssignDriverId] = useState("");

  // Start trip form
  const [startKm, setStartKm] = useState("");

  // Complete trip form
  const [compStartKm, setCompStartKm] = useState("0");
  const [compEndKm, setCompEndKm] = useState("0");
  const [compAmount, setCompAmount] = useState("0");
  const [compFuel, setCompFuel] = useState("0");
  const [compToll, setCompToll] = useState("0");
  const [compParking, setCompParking] = useState("0");
  const [compAllowance, setCompAllowance] = useState("0");
  const [compOther, setCompOther] = useState("0");
  const [compPayment, setCompPayment] = useState("0");
  const [compPayMethod, setCompPayMethod] = useState("Cash");
  const [compRef, setCompRef] = useState("");

  // Add payment form
  const [payAmount, setPayAmount] = useState("");
  const [payMethod, setPayMethod] = useState("UPI");
  const [payRef, setPayRef] = useState("");

  const loadData = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set("q", search.trim());
      if (statusFilter) params.set("status", statusFilter);
      const [bList, cList, vList, dList] = await Promise.all([
        api.get<BookingRow[]>(`/bookings?${params.toString()}`),
        api.get<Array<{ id: number; name: string; phone: string }>>("/customers"),
        api.get<Array<{ id: number; registration_number: string; vehicle_name: string; current_odometer: number; status: string }>>("/vehicles"),
        api.get<Array<{ id: number; full_name: string; status: string }>>("/drivers"),
      ]);
      setBookings(bList);
      setCustomers(cList);
      setVehicles(vList);
      setDrivers(dList);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load bookings", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [statusFilter]);

  const openCreateModal = () => {
    const now = new Date();
    const later = new Date(now.getTime() + 6 * 3600 * 1000);
    setCustomerId(customers[0] ? String(customers[0].id) : "");
    setVehicleId("");
    setDriverId("");
    setPickupLocation("");
    setDestination("");
    setPickupDatetime(now.toISOString().slice(0, 16));
    setReturnDatetime(later.toISOString().slice(0, 16));
    setTripType("Outstation");
    setEstimatedKm("100");
    setEstimatedAmount("3500");
    setAdvanceReceived("0");
    setAdvanceMethod("Cash");
    setBookingNotes("");
    setCreateOpen(true);
  };

  const handleCreateBooking = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/bookings", {
        customer_id: Number(customerId),
        vehicle_id: vehicleId ? Number(vehicleId) : null,
        driver_id: driverId ? Number(driverId) : null,
        pickup_location: pickupLocation,
        destination,
        pickup_datetime: new Date(pickupDatetime).toISOString(),
        return_datetime: new Date(returnDatetime).toISOString(),
        trip_type: tripType,
        estimated_km: Number(estimatedKm || 0),
        estimated_amount: Number(estimatedAmount || 0),
        advance_received: Number(advanceReceived || 0),
        advance_payment_method: advanceMethod,
        notes: bookingNotes || null,
      });
      showToast("Booking created successfully", "success");
      setCreateOpen(false);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to create booking", "error");
    }
  };

  const handleAssign = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!assignTarget) return;
    try {
      await api.post(`/bookings/${assignTarget.id}/assign`, {
        vehicle_id: Number(assignVehicleId),
        driver_id: Number(assignDriverId),
      });
      showToast("Vehicle and driver assigned", "success");
      setAssignTarget(null);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Assignment conflict", "error");
    }
  };

  const handleStartTrip = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!startTarget) return;
    try {
      await api.post(`/bookings/${startTarget.id}/start`, {
        starting_km: startKm ? Number(startKm) : null,
      });
      showToast("Trip started! Vehicle marked Running.", "success");
      setStartTarget(null);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to start trip", "error");
    }
  };

  const openCompleteModal = (b: BookingRow) => {
    setCompleteTarget(b);
    const v = vehicles.find((x) => x.id === b.vehicle_id);
    const sKm = b.trip?.starting_km ?? v?.current_odometer ?? 0;
    setCompStartKm(String(sKm));
    setCompEndKm(String(sKm + (b.estimated_km || 0)));
    setCompAmount(String(b.estimated_amount));
    setCompFuel("0");
    setCompToll("0");
    setCompParking("0");
    setCompAllowance("0");
    setCompOther("0");
    setCompPayment(String(Math.max(b.estimated_amount - b.total_paid, 0)));
    setCompPayMethod("Cash");
    setCompRef("");
  };

  const handleCompleteTrip = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!completeTarget) return;
    try {
      await api.post(`/bookings/${completeTarget.id}/complete`, {
        starting_km: Number(compStartKm),
        ending_km: Number(compEndKm),
        actual_trip_amount: Number(compAmount),
        fuel_expenses: Number(compFuel || 0),
        toll_expenses: Number(compToll || 0),
        parking_expenses: Number(compParking || 0),
        driver_allowance: Number(compAllowance || 0),
        other_expenses: Number(compOther || 0),
        customer_payment: Number(compPayment || 0),
        payment_method: compPayMethod,
        transaction_reference: compRef || null,
      });
      showToast("Trip completed and accounting updated!", "success");
      setCompleteTarget(null);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Completion failed", "error");
    }
  };

  const handleRecordPayment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!payTarget) return;
    try {
      await api.post("/payments", {
        booking_id: payTarget.id,
        trip_id: payTarget.trip?.id || null,
        amount: Number(payAmount),
        payment_method: payMethod,
        transaction_reference: payRef || null,
      });
      showToast("Payment recorded", "success");
      setPayTarget(null);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Payment failed", "error");
    }
  };

  const handleCancelBooking = async () => {
    if (!cancelTarget) return;
    try {
      await api.post(`/bookings/${cancelTarget.id}/cancel`, { reason: "Cancelled by owner" });
      showToast("Booking cancelled", "info");
      setCancelTarget(null);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Cancel failed", "error");
    }
  };

  const calcDistance = Math.max(Number(compEndKm || 0) - Number(compStartKm || 0), 0);
  const calcDirectExp =
    Number(compFuel || 0) +
    Number(compToll || 0) +
    Number(compParking || 0) +
    Number(compAllowance || 0) +
    Number(compOther || 0);
  const calcContribution = Number(compAmount || 0) - calcDirectExp;

  if (loading && bookings.length === 0) return <PageSkeleton />;

  return (
    <div className="space-y-5">
      <div className="fp-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 flex-1">
          <div className="relative min-w-[220px] flex-1 max-w-xs">
            <Search className="w-4 h-4 text-[#94A3B8] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && loadData()}
              placeholder="Search code, pickup, destination..."
              className="fp-input pl-9"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="fp-input w-auto"
          >
            <option value="">All Statuses</option>
            {BOOKING_STATUSES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <button onClick={loadData} className="fp-btn-secondary">
            Filter
          </button>
        </div>
        <button onClick={openCreateModal} className="fp-btn-primary">
          <Plus className="w-4 h-4" /> New Booking
        </button>
      </div>

      {bookings.length === 0 ? (
        <EmptyState
          icon={<CalendarClock className="w-6 h-6" />}
          title="No bookings yet"
          description="Create a booking, assign a vehicle & driver (overlap-protected), start the trip, and complete it with direct expenses."
          action={
            <button onClick={openCreateModal} className="fp-btn-primary">
              <Plus className="w-4 h-4" /> Create First Booking
            </button>
          }
        />
      ) : (
        <div className="fp-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <th className="fp-th">Booking / Trip</th>
                  <th className="fp-th">Customer & Route</th>
                  <th className="fp-th">Vehicle & Driver</th>
                  <th className="fp-th">Schedule</th>
                  <th className="fp-th text-right">Amount / Paid / Bal</th>
                  <th className="fp-th">Status</th>
                  <th className="fp-th text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {bookings.map((b) => (
                  <tr key={b.id} className="hover:bg-[#F8FAFC]">
                    <td className="fp-td">
                      <p className="font-semibold text-[#172B4D]">{b.booking_code}</p>
                      <p className="text-xs text-[#64748B]">
                        {b.trip ? b.trip.trip_code : b.trip_type}
                      </p>
                    </td>
                    <td className="fp-td">
                      <p className="font-medium text-xs text-[#172B4D]">
                        {b.customer_name} ({b.customer_phone})
                      </p>
                      <p className="text-xs text-[#64748B]">
                        {b.pickup_location} → {b.destination}
                      </p>
                    </td>
                    <td className="fp-td text-xs">
                      <p className="font-medium">{b.vehicle_label || <span className="text-[#94A3B8]">No Vehicle</span>}</p>
                      <p className="text-[#64748B]">{b.driver_name || "No Driver"}</p>
                    </td>
                    <td className="fp-td text-xs text-[#64748B]">
                      <p>{formatDateTime(b.pickup_datetime)}</p>
                      <p>to {formatDateTime(b.return_datetime)}</p>
                    </td>
                    <td className="fp-td text-right text-xs">
                      <p className="font-semibold text-[#172B4D]">
                        {formatINR(b.trip?.status === "Completed" ? b.trip.actual_trip_amount : b.estimated_amount)}
                      </p>
                      <p className="text-[#16A34A]">Paid: {formatINR(b.total_paid)}</p>
                      {b.remaining_balance > 0 && b.status !== "Cancelled" && (
                        <p className="text-[#D97706] font-medium">Due: {formatINR(b.remaining_balance)}</p>
                      )}
                    </td>
                    <td className="fp-td">
                      <Badge label={b.status} />
                    </td>
                    <td className="fp-td text-right">
                      <div className="inline-flex items-center gap-1 flex-wrap justify-end">
                        {["Pending", "Confirmed", "Vehicle Assigned"].includes(b.status) && (
                          <button
                            onClick={() => {
                              setAssignTarget(b);
                              setAssignVehicleId(b.vehicle_id ? String(b.vehicle_id) : "");
                              setAssignDriverId(b.driver_id ? String(b.driver_id) : "");
                            }}
                            title="Assign Vehicle & Driver"
                            className="p-1.5 rounded-lg text-[#2563EB] hover:bg-[#EFF6FF]"
                          >
                            <UserPlus className="w-4 h-4" />
                          </button>
                        )}
                        {["Confirmed", "Vehicle Assigned"].includes(b.status) && b.vehicle_id && b.driver_id && (
                          <button
                            onClick={() => {
                              setStartTarget(b);
                              const v = vehicles.find((x) => x.id === b.vehicle_id);
                              setStartKm(String(v?.current_odometer ?? 0));
                            }}
                            title="Start Trip"
                            className="p-1.5 rounded-lg text-[#16A34A] hover:bg-emerald-50"
                          >
                            <Play className="w-4 h-4" />
                          </button>
                        )}
                        {["Vehicle Assigned", "In Progress"].includes(b.status) && b.vehicle_id && b.driver_id && (
                          <button
                            onClick={() => openCompleteModal(b)}
                            title="Complete Trip"
                            className="p-1.5 rounded-lg text-[#16A34A] hover:bg-emerald-50"
                          >
                            <CheckCircle2 className="w-4 h-4" />
                          </button>
                        )}
                        {b.status !== "Cancelled" && b.remaining_balance > 0 && (
                          <button
                            onClick={() => {
                              setPayTarget(b);
                              setPayAmount(String(b.remaining_balance));
                              setPayMethod("UPI");
                              setPayRef("");
                            }}
                            title="Record Customer Payment"
                            className="p-1.5 rounded-lg text-[#2563EB] hover:bg-[#EFF6FF]"
                          >
                            <IndianRupee className="w-4 h-4" />
                          </button>
                        )}
                        {b.trip && (
                          <button
                            onClick={() =>
                              api.download(`/trips/${b.trip!.id}/invoice`, `Invoice_${b.trip!.trip_code}.pdf`)
                            }
                            title="Download PDF Invoice"
                            className="p-1.5 rounded-lg text-[#475569] hover:bg-slate-100"
                          >
                            <FileDown className="w-4 h-4" />
                          </button>
                        )}
                        {!["Completed", "Cancelled"].includes(b.status) && (
                          <button
                            onClick={() => setCancelTarget(b)}
                            title="Cancel Booking"
                            className="p-1.5 rounded-lg text-[#DC2626] hover:bg-red-50"
                          >
                            <XCircle className="w-4 h-4" />
                          </button>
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

      {/* Create Booking Modal */}
      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Create New Booking" size="xl">
        <form onSubmit={handleCreateBooking} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="fp-label">Customer *</label>
              <select required value={customerId} onChange={(e) => setCustomerId(e.target.value)} className="fp-input">
                <option value="">Select customer</option>
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} ({c.phone})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="fp-label">Trip Type *</label>
              <select value={tripType} onChange={(e) => setTripType(e.target.value)} className="fp-input">
                {TRIP_TYPES.map((t) => (
                  <option key={t} value={t}>{t}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="fp-label">Estimated KM</label>
              <input type="number" min="0" value={estimatedKm} onChange={(e) => setEstimatedKm(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Pickup Location *</label>
              <input required value={pickupLocation} onChange={(e) => setPickupLocation(e.target.value)} className="fp-input" placeholder="Chennai Airport" />
            </div>
            <div>
              <label className="fp-label">Destination *</label>
              <input required value={destination} onChange={(e) => setDestination(e.target.value)} className="fp-input" placeholder="Pondicherry" />
            </div>
            <div>
              <label className="fp-label">Estimated Amount (₹) *</label>
              <input required type="number" min="0" step="0.01" value={estimatedAmount} onChange={(e) => setEstimatedAmount(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Pickup Date & Time *</label>
              <input required type="datetime-local" value={pickupDatetime} onChange={(e) => setPickupDatetime(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Return Date & Time *</label>
              <input required type="datetime-local" value={returnDatetime} onChange={(e) => setReturnDatetime(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Advance Received (₹)</label>
              <input type="number" min="0" step="0.01" value={advanceReceived} onChange={(e) => setAdvanceReceived(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Vehicle (Optional)</label>
              <select value={vehicleId} onChange={(e) => setVehicleId(e.target.value)} className="fp-input">
                <option value="">Assign Later</option>
                {vehicles.filter((v) => v.status === "Available" || v.status === "Running").map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.registration_number} ({v.vehicle_name})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="fp-label">Driver (Optional)</label>
              <select value={driverId} onChange={(e) => setDriverId(e.target.value)} className="fp-input">
                <option value="">Assign Later</option>
                {drivers.filter((d) => d.status === "Active").map((d) => (
                  <option key={d.id} value={d.id}>{d.full_name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="fp-label">Advance Payment Method</label>
              <select value={advanceMethod} onChange={(e) => setAdvanceMethod(e.target.value)} className="fp-input">
                {PAYMENT_METHODS.map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label className="fp-label">Booking Notes</label>
            <textarea rows={2} value={bookingNotes} onChange={(e) => setBookingNotes(e.target.value)} className="fp-input" />
          </div>
          <div className="flex justify-end gap-2 pt-3 border-t border-[#E2E8F0]">
            <button type="button" onClick={() => setCreateOpen(false)} className="fp-btn-secondary">Cancel</button>
            <button type="submit" className="fp-btn-primary">Create Booking</button>
          </div>
        </form>
      </Modal>

      {/* Assign Vehicle & Driver Modal */}
      <Modal open={Boolean(assignTarget)} onClose={() => setAssignTarget(null)} title={`Assign Vehicle & Driver (${assignTarget?.booking_code})`} size="md">
        <form onSubmit={handleAssign} className="space-y-4">
          <div>
            <label className="fp-label">Vehicle *</label>
            <select required value={assignVehicleId} onChange={(e) => setAssignVehicleId(e.target.value)} className="fp-input">
              <option value="">Select Vehicle</option>
              {vehicles.map((v) => (
                <option key={v.id} value={v.id}>{v.registration_number} ({v.status})</option>
              ))}
            </select>
          </div>
          <div>
            <label className="fp-label">Driver *</label>
            <select required value={assignDriverId} onChange={(e) => setAssignDriverId(e.target.value)} className="fp-input">
              <option value="">Select Driver</option>
              {drivers.map((d) => (
                <option key={d.id} value={d.id}>{d.full_name} ({d.status})</option>
              ))}
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setAssignTarget(null)} className="fp-btn-secondary">Cancel</button>
            <button type="submit" className="fp-btn-primary">Assign</button>
          </div>
        </form>
      </Modal>

      {/* Start Trip Modal */}
      <Modal open={Boolean(startTarget)} onClose={() => setStartTarget(null)} title={`Start Trip (${startTarget?.booking_code})`} size="md">
        <form onSubmit={handleStartTrip} className="space-y-4">
          <div>
            <label className="fp-label">Starting Odometer KM</label>
            <input type="number" min="0" value={startKm} onChange={(e) => setStartKm(e.target.value)} className="fp-input" required />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setStartTarget(null)} className="fp-btn-secondary">Cancel</button>
            <button type="submit" className="fp-btn-primary">Start Trip Now</button>
          </div>
        </form>
      </Modal>

      {/* Complete Trip Modal */}
      <Modal open={Boolean(completeTarget)} onClose={() => setCompleteTarget(null)} title={`Complete Trip (${completeTarget?.booking_code})`} size="xl">
        <form onSubmit={handleCompleteTrip} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="fp-label">Actual Starting KM *</label>
              <input required type="number" min="0" value={compStartKm} onChange={(e) => setCompStartKm(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Actual Ending KM *</label>
              <input required type="number" min="0" value={compEndKm} onChange={(e) => setCompEndKm(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Actual Trip Amount (₹) *</label>
              <input required type="number" min="0" step="0.01" value={compAmount} onChange={(e) => setCompAmount(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Direct Fuel Expense (₹)</label>
              <input type="number" min="0" step="0.01" value={compFuel} onChange={(e) => setCompFuel(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Toll Expenses (₹)</label>
              <input type="number" min="0" step="0.01" value={compToll} onChange={(e) => setCompToll(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Parking Expenses (₹)</label>
              <input type="number" min="0" step="0.01" value={compParking} onChange={(e) => setCompParking(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Driver Allowance / Batta (₹)</label>
              <input type="number" min="0" step="0.01" value={compAllowance} onChange={(e) => setCompAllowance(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Other Trip Expenses (₹)</label>
              <input type="number" min="0" step="0.01" value={compOther} onChange={(e) => setCompOther(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Customer Payment Now (₹)</label>
              <input type="number" min="0" step="0.01" value={compPayment} onChange={(e) => setCompPayment(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Payment Method</label>
              <select value={compPayMethod} onChange={(e) => setCompPayMethod(e.target.value)} className="fp-input">
                {PAYMENT_METHODS.map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </div>
            <div className="sm:col-span-2">
              <label className="fp-label">Transaction Reference</label>
              <input value={compRef} onChange={(e) => setCompRef(e.target.value)} className="fp-input" placeholder="UPI Ref / Cash Receipt" />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3 p-3 rounded-lg bg-[#EFF6FF] border border-blue-200 text-xs">
            <div>
              <span className="text-[#64748B]">Total Distance:</span>{" "}
              <strong className="text-[#172B4D]">{calcDistance} km</strong>
            </div>
            <div>
              <span className="text-[#64748B]">Direct Expenses:</span>{" "}
              <strong className="text-[#DC2626]">{formatINR(calcDirectExp)}</strong>
            </div>
            <div>
              <span className="text-[#64748B]">Trip Contribution:</span>{" "}
              <strong className="text-[#16A34A]">{formatINR(calcContribution)}</strong>
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setCompleteTarget(null)} className="fp-btn-secondary">Cancel</button>
            <button type="submit" className="fp-btn-primary">Complete Trip & Save</button>
          </div>
        </form>
      </Modal>

      {/* Record Payment Modal */}
      <Modal open={Boolean(payTarget)} onClose={() => setPayTarget(null)} title={`Record Payment (${payTarget?.booking_code})`} size="md">
        <form onSubmit={handleRecordPayment} className="space-y-4">
          <div>
            <label className="fp-label">Amount Received (₹) *</label>
            <input required type="number" min="1" step="0.01" value={payAmount} onChange={(e) => setPayAmount(e.target.value)} className="fp-input" />
          </div>
          <div>
            <label className="fp-label">Payment Method</label>
            <select value={payMethod} onChange={(e) => setPayMethod(e.target.value)} className="fp-input">
              {PAYMENT_METHODS.map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="fp-label">Transaction Reference</label>
            <input value={payRef} onChange={(e) => setPayRef(e.target.value)} className="fp-input" />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setPayTarget(null)} className="fp-btn-secondary">Cancel</button>
            <button type="submit" className="fp-btn-primary">Save Payment</button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(cancelTarget)}
        onClose={() => setCancelTarget(null)}
        onConfirm={handleCancelBooking}
        title="Cancel Booking"
        message={`Cancel booking ${cancelTarget?.booking_code}? Cancelled bookings will not count toward trip revenue.`}
        confirmLabel="Cancel Booking"
        danger
      />
    </div>
  );
}
