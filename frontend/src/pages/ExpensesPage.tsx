import React, { useEffect, useState } from "react";
import { Plus, Receipt, Upload, Trash2 } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { formatDate, formatINR } from "../lib/format";
import { useToast } from "../context/ToastContext";
import { Modal } from "../components/ui/Modal";
import { Badge } from "../components/ui/Badge";
import { EmptyState } from "../components/ui/EmptyState";
import { PageSkeleton } from "../components/ui/Skeleton";

interface ExpenseItem {
  id: number;
  expense_code: string;
  expense_date: string;
  category: string;
  description: string;
  amount: number;
  vehicle_label?: string | null;
  payment_method: string;
  receipt_path?: string | null;
  is_cash_flow_only: boolean;
}

interface CategoryItem {
  id: number;
  name: string;
  is_cash_flow_only: boolean;
}

export function ExpensesPage() {
  const { showToast } = useToast();
  const [expenses, setExpenses] = useState<ExpenseItem[]>([]);
  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [vehicles, setVehicles] = useState<Array<{ id: number; registration_number: string; vehicle_name: string }>>([]);
  const [summary, setSummary] = useState({ total_operating: 0, total_cash_flow_only: 0, grand_total: 0 });
  const [loading, setLoading] = useState(true);

  const [modalOpen, setModalOpen] = useState(false);
  const [catOpen, setCatOpen] = useState(false);

  const [expenseDate, setExpenseDate] = useState(new Date().toISOString().slice(0, 10));
  const [category, setCategory] = useState("Office Rent");
  const [description, setDescription] = useState("");
  const [amount, setAmount] = useState("");
  const [vehicleId, setVehicleId] = useState("");
  const [paymentMethod, setPaymentMethod] = useState("Bank Transfer");

  const [newCatName, setNewCatName] = useState("");

  const loadData = async () => {
    setLoading(true);
    try {
      const [expRes, catRes, vehRes] = await Promise.all([
        api.get<{ expenses: ExpenseItem[]; summary: typeof summary }>("/expenses"),
        api.get<CategoryItem[]>("/expenses/categories"),
        api.get<Array<{ id: number; registration_number: string; vehicle_name: string }>>("/vehicles"),
      ]);
      setExpenses(expRes.expenses);
      setSummary(expRes.summary);
      setCategories(catRes);
      setVehicles(vehRes);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load expenses", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/expenses", {
        expense_date: expenseDate,
        category,
        description,
        amount: Number(amount),
        vehicle_id: vehicleId ? Number(vehicleId) : null,
        payment_method: paymentMethod,
      });
      showToast("Expense recorded", "success");
      setModalOpen(false);
      setDescription("");
      setAmount("");
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to save expense", "error");
    }
  };

  const handleCreateCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/expenses/categories", { name: newCatName });
      showToast("Custom category created", "success");
      setCatOpen(false);
      setNewCatName("");
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to create category", "error");
    }
  };

  const handleUploadReceipt = async (id: number, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    try {
      await api.upload(`/expenses/${id}/receipt`, fd);
      showToast("Receipt uploaded", "success");
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Upload failed", "error");
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await api.del(`/expenses/${id}`);
      showToast("Expense deleted", "info");
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Delete failed", "error");
    }
  };

  if (loading && expenses.length === 0) return <PageSkeleton />;

  return (
    <div className="space-y-5">
      <div className="fp-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-6 text-xs">
          <div>
            <p className="text-[#64748B]">Operating Business Expenses</p>
            <p className="text-lg font-bold text-[#DC2626]">{formatINR(summary.total_operating)}</p>
          </div>
          <div>
            <p className="text-[#64748B]">Cash Flow Only (Loan Principal)</p>
            <p className="text-lg font-bold text-[#172B4D]">{formatINR(summary.total_cash_flow_only)}</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={() => setCatOpen(true)} className="fp-btn-secondary">
            + Custom Category
          </button>
          <button onClick={() => setModalOpen(true)} className="fp-btn-primary">
            <Plus className="w-4 h-4" /> Add Expense
          </button>
        </div>
      </div>

      {expenses.length === 0 ? (
        <EmptyState
          icon={<Receipt className="w-6 h-6" />}
          title="No general business expenses"
          description="Record office rent, electricity, road tax, permits, loan interest, loan principal, staff, and marketing expenses."
          action={<button onClick={() => setModalOpen(true)} className="fp-btn-primary"><Plus className="w-4 h-4" /> Add Expense</button>}
        />
      ) : (
        <div className="fp-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <th className="fp-th">Code & Date</th>
                  <th className="fp-th">Category & Type</th>
                  <th className="fp-th">Description</th>
                  <th className="fp-th">Vehicle</th>
                  <th className="fp-th">Method</th>
                  <th className="fp-th text-right">Amount</th>
                  <th className="fp-th text-right">Receipt / Actions</th>
                </tr>
              </thead>
              <tbody>
                {expenses.map((e) => (
                  <tr key={e.id} className="hover:bg-[#F8FAFC] text-xs">
                    <td className="fp-td">
                      <p className="font-semibold text-[#172B4D]">{e.expense_code}</p>
                      <p className="text-[#64748B]">{formatDate(e.expense_date)}</p>
                    </td>
                    <td className="fp-td">
                      <p className="font-medium">{e.category}</p>
                      {e.is_cash_flow_only && <Badge label="Cash Flow Only" variant="warning" />}
                    </td>
                    <td className="fp-td max-w-xs">{e.description}</td>
                    <td className="fp-td text-[#64748B]">{e.vehicle_label || "Business-wide"}</td>
                    <td className="fp-td">{e.payment_method}</td>
                    <td className="fp-td text-right font-semibold text-[#DC2626]">{formatINR(e.amount)}</td>
                    <td className="fp-td text-right">
                      <div className="inline-flex items-center gap-2">
                        {e.receipt_path ? (
                          <button onClick={() => api.download(`/uploads/${e.receipt_path}`, `${e.expense_code}_receipt`)} className="text-[#2563EB] hover:underline">
                            Receipt
                          </button>
                        ) : (
                          <label className="cursor-pointer text-[#64748B] hover:text-[#2563EB]">
                            <Upload className="w-4 h-4 inline" />
                            <input type="file" accept=".pdf,.jpg,.jpeg,.png,.webp" className="hidden" onChange={(ev) => { const f = ev.target.files?.[0]; if (f) handleUploadReceipt(e.id, f); }} />
                          </label>
                        )}
                        <button onClick={() => handleDelete(e.id)} className="text-[#DC2626] hover:text-red-700">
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

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Record Business Expense" size="md">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="fp-label">Date *</label>
              <input required type="date" value={expenseDate} onChange={(e) => setExpenseDate(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Category *</label>
              <select value={category} onChange={(e) => setCategory(e.target.value)} className="fp-input">
                {categories.map((c) => (
                  <option key={c.id} value={c.name}>{c.name}</option>
                ))}
              </select>
            </div>
          </div>
          <div>
            <label className="fp-label">Description *</label>
            <input required value={description} onChange={(e) => setDescription(e.target.value)} className="fp-input" placeholder="Monthly office rent / Road tax" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="fp-label">Amount (₹) *</label>
              <input required type="number" step="0.01" min="1" value={amount} onChange={(e) => setAmount(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Payment Method</label>
              <select value={paymentMethod} onChange={(e) => setPaymentMethod(e.target.value)} className="fp-input">
                <option value="Bank Transfer">Bank Transfer</option>
                <option value="UPI">UPI</option>
                <option value="Cash">Cash</option>
                <option value="Card">Card</option>
              </select>
            </div>
          </div>
          <div>
            <label className="fp-label">Vehicle (Optional)</label>
            <select value={vehicleId} onChange={(e) => setVehicleId(e.target.value)} className="fp-input">
              <option value="">Business-wide Expense</option>
              {vehicles.map((v) => <option key={v.id} value={v.id}>{v.registration_number} ({v.vehicle_name})</option>)}
            </select>
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setModalOpen(false)} className="fp-btn-secondary">Cancel</button>
            <button type="submit" className="fp-btn-primary">Save Expense</button>
          </div>
        </form>
      </Modal>

      <Modal open={catOpen} onClose={() => setCatOpen(false)} title="Create Custom Expense Category" size="md">
        <form onSubmit={handleCreateCategory} className="space-y-4">
          <div>
            <label className="fp-label">Category Name *</label>
            <input required value={newCatName} onChange={(e) => setNewCatName(e.target.value)} className="fp-input" placeholder="FASTag Topup" />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setCatOpen(false)} className="fp-btn-secondary">Cancel</button>
            <button type="submit" className="fp-btn-primary">Create Category</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
