import React, { useEffect, useState } from "react";
import { FileDown, Plus, IndianRupee } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { formatDateTime, formatINR } from "../lib/format";
import { useToast } from "../context/ToastContext";
import { Modal } from "../components/ui/Modal";
import { Badge } from "../components/ui/Badge";
import { EmptyState } from "../components/ui/EmptyState";
import { PageSkeleton } from "../components/ui/Skeleton";

interface PaymentItem {
  id: number;
  payment_code: string;
  trip_code?: string | null;
  booking_code?: string | null;
  customer_name: string;
  total_trip_amount: number;
  advance: number;
  amount: number;
  remaining_balance: number;
  is_advance: boolean;
  payment_date: string;
  payment_method: string;
  transaction_reference?: string | null;
  payment_status: string;
}

interface PendingTripItem {
  trip_id: number;
  trip_code: string;
  booking_id: number;
  booking_code: string;
  customer_name: string;
  customer_phone: string;
  total_trip_amount: number;
  amount_received: number;
  remaining_balance: number;
  payment_status: string;
}

export function PaymentsPage() {
  const { showToast } = useToast();
  const [payments, setPayments] = useState<PaymentItem[]>([]);
  const [pendingTrips, setPendingTrips] = useState<PendingTripItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);

  const [selectedTripId, setSelectedTripId] = useState("");
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState("UPI");
  const [reference, setReference] = useState("");
  const [notes, setNotes] = useState("");

  const loadData = async () => {
    setLoading(true);
    try {
      const res = await api.get<{ payments: PaymentItem[]; pending_trips: PendingTripItem[] }>("/payments");
      setPayments(res.payments);
      setPendingTrips(res.pending_trips);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load payments", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const openCollectModal = (pt?: PendingTripItem) => {
    if (pt) {
      setSelectedTripId(String(pt.trip_id));
      setAmount(String(pt.remaining_balance));
    } else if (pendingTrips[0]) {
      setSelectedTripId(String(pendingTrips[0].trip_id));
      setAmount(String(pendingTrips[0].remaining_balance));
    } else {
      setSelectedTripId("");
      setAmount("");
    }
    setMethod("UPI");
    setReference("");
    setNotes("");
    setModalOpen(true);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trip = pendingTrips.find((t) => String(t.trip_id) === selectedTripId);
    if (!trip) return;
    try {
      await api.post("/payments", {
        trip_id: trip.trip_id,
        booking_id: trip.booking_id,
        amount: Number(amount),
        payment_method: method,
        transaction_reference: reference || null,
        notes: notes || null,
      });
      showToast("Payment recorded and balance updated", "success");
      setModalOpen(false);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Payment failed", "error");
    }
  };

  if (loading && payments.length === 0) return <PageSkeleton />;

  return (
    <div className="space-y-6">
      {/* Pending Receivables */}
      <div className="fp-card overflow-hidden">
        <div className="px-5 py-4 border-b border-[#E2E8F0] flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-[#172B4D]">Outstanding Trip Balances</h3>
            <p className="text-xs text-[#64748B]">Collect partial or final customer payments against trips</p>
          </div>
          {pendingTrips.length > 0 && (
            <button onClick={() => openCollectModal()} className="fp-btn-primary text-xs">
              <Plus className="w-4 h-4" /> Record Payment
            </button>
          )}
        </div>
        {pendingTrips.length === 0 ? (
          <p className="p-5 text-xs text-[#64748B]">All completed trips are fully paid!</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <th className="fp-th">Trip / Booking</th>
                  <th className="fp-th">Customer</th>
                  <th className="fp-th text-right">Total Fare</th>
                  <th className="fp-th text-right">Received</th>
                  <th className="fp-th text-right">Pending</th>
                  <th className="fp-th">Status</th>
                  <th className="fp-th text-right">Action</th>
                </tr>
              </thead>
              <tbody>
                {pendingTrips.map((t) => (
                  <tr key={t.trip_id} className="hover:bg-[#F8FAFC]">
                    <td className="fp-td text-xs">
                      <p className="font-semibold text-[#172B4D]">{t.trip_code}</p>
                      <p className="text-[#64748B]">{t.booking_code}</p>
                    </td>
                    <td className="fp-td text-xs">
                      <p className="font-medium">{t.customer_name}</p>
                      <p className="text-[#64748B]">{t.customer_phone}</p>
                    </td>
                    <td className="fp-td text-right text-xs">{formatINR(t.total_trip_amount)}</td>
                    <td className="fp-td text-right text-xs text-[#16A34A]">{formatINR(t.amount_received)}</td>
                    <td className="fp-td text-right text-xs font-bold text-[#D97706]">{formatINR(t.remaining_balance)}</td>
                    <td className="fp-td"><Badge label={t.payment_status} /></td>
                    <td className="fp-td text-right">
                      <button onClick={() => openCollectModal(t)} className="fp-btn-secondary text-xs py-1 px-2.5">
                        Collect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Payment Ledger */}
      {payments.length === 0 ? (
        <EmptyState
          icon={<IndianRupee className="w-6 h-6" />}
          title="No customer payments recorded"
          description="Advances and trip payments will appear here with downloadable PDF receipts."
        />
      ) : (
        <div className="fp-card overflow-hidden">
          <div className="px-5 py-4 border-b border-[#E2E8F0]">
            <h3 className="text-sm font-semibold text-[#172B4D]">Payment Receipts Ledger</h3>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <th className="fp-th">Payment ID</th>
                  <th className="fp-th">Date</th>
                  <th className="fp-th">Customer & Trip</th>
                  <th className="fp-th">Method & Ref</th>
                  <th className="fp-th text-right">Amount Received</th>
                  <th className="fp-th text-right">Remaining Bal</th>
                  <th className="fp-th text-right">Receipt</th>
                </tr>
              </thead>
              <tbody>
                {payments.map((p) => (
                  <tr key={p.id} className="hover:bg-[#F8FAFC]">
                    <td className="fp-td text-xs font-semibold">
                      {p.payment_code} {p.is_advance && <span className="ml-1 text-[10px] px-1.5 py-0.5 rounded bg-[#EFF6FF] text-[#2563EB]">ADV</span>}
                    </td>
                    <td className="fp-td text-xs text-[#64748B]">{formatDateTime(p.payment_date)}</td>
                    <td className="fp-td text-xs">
                      <p className="font-medium text-[#172B4D]">{p.customer_name}</p>
                      <p className="text-[#64748B]">{p.trip_code || p.booking_code}</p>
                    </td>
                    <td className="fp-td text-xs">
                      <p>{p.payment_method}</p>
                      <p className="text-[#64748B]">{p.transaction_reference || "-"}</p>
                    </td>
                    <td className="fp-td text-right font-semibold text-[#16A34A]">{formatINR(p.amount)}</td>
                    <td className="fp-td text-right text-xs font-medium text-[#D97706]">{formatINR(p.remaining_balance)}</td>
                    <td className="fp-td text-right">
                      <button
                        onClick={() => api.download(`/payments/${p.id}/receipt`, `Receipt_${p.payment_code}.pdf`)}
                        className="inline-flex items-center gap-1 text-xs font-medium text-[#2563EB] hover:underline"
                      >
                        <FileDown className="w-3.5 h-3.5" /> PDF
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Record Customer Payment" size="md">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="fp-label">Select Trip *</label>
            <select required value={selectedTripId} onChange={(e) => setSelectedTripId(e.target.value)} className="fp-input">
              {pendingTrips.map((t) => (
                <option key={t.trip_id} value={t.trip_id}>
                  {t.trip_code} – {t.customer_name} (Due: {formatINR(t.remaining_balance)})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="fp-label">Amount Received (₹) *</label>
            <input required type="number" min="1" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} className="fp-input" />
          </div>
          <div>
            <label className="fp-label">Payment Method</label>
            <select value={method} onChange={(e) => setMethod(e.target.value)} className="fp-input">
              <option value="UPI">UPI</option>
              <option value="Cash">Cash</option>
              <option value="Bank Transfer">Bank Transfer</option>
              <option value="Card">Card</option>
              <option value="Other">Other</option>
            </select>
          </div>
          <div>
            <label className="fp-label">Transaction Reference</label>
            <input value={reference} onChange={(e) => setReference(e.target.value)} className="fp-input" />
          </div>
          <div>
            <label className="fp-label">Notes</label>
            <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} className="fp-input" />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setModalOpen(false)} className="fp-btn-secondary">Cancel</button>
            <button type="submit" className="fp-btn-primary">Save Payment</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
