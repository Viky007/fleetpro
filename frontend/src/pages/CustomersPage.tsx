import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Plus, Search, Eye, Edit, Users } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { formatDate, formatINR } from "../lib/format";
import { useToast } from "../context/ToastContext";
import { Modal } from "../components/ui/Modal";
import { Badge } from "../components/ui/Badge";
import { EmptyState } from "../components/ui/EmptyState";
import { PageSkeleton } from "../components/ui/Skeleton";

const customerSchema = z.object({
  name: z.string().min(2, "Customer name required"),
  phone: z.string().min(7, "Phone number required"),
  email: z.string().email("Invalid email").optional().or(z.literal("")),
  address: z.string().optional(),
  notes: z.string().optional(),
});

type CustomerFormData = z.infer<typeof customerSchema>;

interface CustomerItem {
  id: number;
  customer_code: string;
  name: string;
  phone: string;
  email?: string | null;
  address?: string | null;
  notes?: string | null;
  total_bookings: number;
  total_booking_value: number;
  total_payments: number;
  pending_balance: number;
}

interface CustomerDetailResponse {
  customer: CustomerItem;
  summary: {
    total_bookings: number;
    total_booking_value: number;
    total_payments: number;
    pending_balance: number;
  };
  bookings: Array<{
    id: number;
    booking_code: string;
    pickup_location: string;
    destination: string;
    pickup_datetime: string;
    estimated_amount: number;
    status: string;
  }>;
  payments: Array<{
    id: number;
    payment_code: string;
    amount: number;
    payment_date: string;
    payment_method: string;
  }>;
}

export function CustomersPage() {
  const { showToast } = useToast();
  const [customers, setCustomers] = useState<CustomerItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<CustomerItem | null>(null);
  const [detailData, setDetailData] = useState<CustomerDetailResponse | null>(null);
  const [detailOpen, setDetailOpen] = useState(false);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<CustomerFormData>({
    resolver: zodResolver(customerSchema),
  });

  const loadData = async () => {
    setLoading(true);
    try {
      const params = search.trim() ? `?q=${encodeURIComponent(search.trim())}` : "";
      const res = await api.get<CustomerItem[]>(`/customers${params}`);
      setCustomers(res);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load customers", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const openCreate = () => {
    setEditing(null);
    reset({ name: "", phone: "", email: "", address: "", notes: "" });
    setFormOpen(true);
  };

  const openEdit = (c: CustomerItem) => {
    setEditing(c);
    reset({
      name: c.name,
      phone: c.phone,
      email: c.email || "",
      address: c.address || "",
      notes: c.notes || "",
    });
    setFormOpen(true);
  };

  const onSubmit = async (values: CustomerFormData) => {
    const payload = {
      ...values,
      email: values.email || null,
    };
    try {
      if (editing) {
        await api.put(`/customers/${editing.id}`, payload);
        showToast("Customer updated", "success");
      } else {
        await api.post("/customers", payload);
        showToast("Customer added", "success");
      }
      setFormOpen(false);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Save failed", "error");
    }
  };

  const openDetails = async (id: number) => {
    try {
      const res = await api.get<CustomerDetailResponse>(`/customers/${id}`);
      setDetailData(res);
      setDetailOpen(true);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load customer", "error");
    }
  };

  if (loading && customers.length === 0) return <PageSkeleton />;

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
              placeholder="Search customer, phone..."
              className="fp-input pl-9"
            />
          </div>
          <button onClick={loadData} className="fp-btn-secondary">
            Search
          </button>
        </div>
        <button onClick={openCreate} className="fp-btn-primary">
          <Plus className="w-4 h-4" /> Add Customer
        </button>
      </div>

      {customers.length === 0 ? (
        <EmptyState
          icon={<Users className="w-6 h-6" />}
          title="No customers found"
          description="Add your rental and tour customers. Duplicate phone numbers are automatically prevented."
          action={
            <button onClick={openCreate} className="fp-btn-primary">
              <Plus className="w-4 h-4" /> Add First Customer
            </button>
          }
        />
      ) : (
        <div className="fp-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <th className="fp-th">Customer</th>
                  <th className="fp-th">Contact</th>
                  <th className="fp-th text-right">Bookings</th>
                  <th className="fp-th text-right">Total Value</th>
                  <th className="fp-th text-right">Paid</th>
                  <th className="fp-th text-right">Pending Balance</th>
                  <th className="fp-th text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {customers.map((c) => (
                  <tr key={c.id} className="hover:bg-[#F8FAFC]">
                    <td className="fp-td">
                      <p className="font-semibold text-[#172B4D]">{c.name}</p>
                      <p className="text-xs text-[#64748B]">{c.customer_code}</p>
                    </td>
                    <td className="fp-td text-xs">
                      <p className="font-medium">{c.phone}</p>
                      <p className="text-[#64748B]">{c.email || "-"}</p>
                    </td>
                    <td className="fp-td text-right font-medium">{c.total_bookings}</td>
                    <td className="fp-td text-right font-medium">{formatINR(c.total_booking_value)}</td>
                    <td className="fp-td text-right font-medium text-[#16A34A]">{formatINR(c.total_payments)}</td>
                    <td className="fp-td text-right font-semibold text-[#D97706]">{formatINR(c.pending_balance)}</td>
                    <td className="fp-td text-right">
                      <div className="inline-flex items-center gap-1">
                        <button onClick={() => openDetails(c.id)} className="p-1.5 rounded-lg text-[#2563EB] hover:bg-[#EFF6FF]">
                          <Eye className="w-4 h-4" />
                        </button>
                        <button onClick={() => openEdit(c)} className="p-1.5 rounded-lg text-[#475569] hover:bg-slate-100">
                          <Edit className="w-4 h-4" />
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

      <Modal open={formOpen} onClose={() => setFormOpen(false)} title={editing ? "Edit Customer" : "Add Customer"} size="md">
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div>
            <label className="fp-label">Customer Name *</label>
            <input {...register("name")} className="fp-input" />
            {errors.name && <p className="text-xs text-red-600 mt-1">{errors.name.message}</p>}
          </div>
          <div>
            <label className="fp-label">Phone Number *</label>
            <input {...register("phone")} className="fp-input" placeholder="+91 9876543210" />
            {errors.phone && <p className="text-xs text-red-600 mt-1">{errors.phone.message}</p>}
          </div>
          <div>
            <label className="fp-label">Email</label>
            <input type="email" {...register("email")} className="fp-input" />
            {errors.email && <p className="text-xs text-red-600 mt-1">{errors.email.message}</p>}
          </div>
          <div>
            <label className="fp-label">Address</label>
            <textarea {...register("address")} rows={2} className="fp-input" />
          </div>
          <div>
            <label className="fp-label">Customer Notes</label>
            <textarea {...register("notes")} rows={2} className="fp-input" />
          </div>
          <div className="flex justify-end gap-2 pt-3 border-t border-[#E2E8F0]">
            <button type="button" onClick={() => setFormOpen(false)} className="fp-btn-secondary">Cancel</button>
            <button type="submit" disabled={isSubmitting} className="fp-btn-primary">
              {isSubmitting ? "Saving..." : editing ? "Save Customer" : "Add Customer"}
            </button>
          </div>
        </form>
      </Modal>

      <Modal
        open={detailOpen}
        onClose={() => setDetailOpen(false)}
        title={detailData ? `${detailData.customer.name} (${detailData.customer.customer_code})` : "Customer Details"}
        size="lg"
      >
        {detailData && (
          <div className="space-y-4">
            <div className="grid grid-cols-3 gap-3">
              <div className="p-3 rounded-lg bg-[#EFF6FF] border border-blue-100">
                <p className="text-[11px] text-[#64748B]">Booking Value</p>
                <p className="text-base font-bold text-[#174EA6]">{formatINR(detailData.summary.total_booking_value)}</p>
              </div>
              <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-100">
                <p className="text-[11px] text-[#64748B]">Total Payments</p>
                <p className="text-base font-bold text-[#16A34A]">{formatINR(detailData.summary.total_payments)}</p>
              </div>
              <div className="p-3 rounded-lg bg-amber-50 border border-amber-100">
                <p className="text-[11px] text-[#64748B]">Pending Balance</p>
                <p className="text-base font-bold text-[#D97706]">{formatINR(detailData.summary.pending_balance)}</p>
              </div>
            </div>
            <div className="border border-[#E2E8F0] rounded-lg p-3 text-xs space-y-2">
              <h4 className="font-semibold text-[#64748B] uppercase">Booking & Trip History</h4>
              {detailData.bookings.map((b) => (
                <div key={b.id} className="flex items-center justify-between border-b border-slate-100 pb-1.5">
                  <div>
                    <p className="font-medium text-[#172B4D]">{b.booking_code} • {b.pickup_location} → {b.destination}</p>
                    <p className="text-[#64748B]">{formatDate(b.pickup_datetime)}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="font-medium">{formatINR(b.estimated_amount)}</span>
                    <Badge label={b.status} />
                  </div>
                </div>
              ))}
              {detailData.bookings.length === 0 && <p className="text-[#94A3B8]">No bookings yet.</p>}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
