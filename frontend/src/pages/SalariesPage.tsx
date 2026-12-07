import React, { useEffect, useState } from "react";
import { Plus, Wallet, FileDown, IndianRupee, Trash2 } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { formatDate, formatINR } from "../lib/format";
import { useToast } from "../context/ToastContext";
import { Modal } from "../components/ui/Modal";
import { ConfirmDialog } from "../components/ui/ConfirmDialog";
import { Badge } from "../components/ui/Badge";
import { EmptyState } from "../components/ui/EmptyState";
import { PageSkeleton } from "../components/ui/Skeleton";

interface SalaryRecordItem {
  id: number;
  salary_code: string;
  driver_id: number;
  driver_name: string;
  salary_month: string;
  salary_type: string;
  gross_earned: number;
  advance_adjustment: number;
  net_payable: number;
  paid_amount: number;
  pending_amount: number;
  payment_status: string;
}

interface AdvanceItem {
  id: number;
  advance_code: string;
  driver_name: string;
  advance_date: string;
  amount: number;
  adjusted_amount: number;
  remaining_amount: number;
  payment_method: string;
}

export function SalariesPage() {
  const { showToast } = useToast();
  const [salaries, setSalaries] = useState<SalaryRecordItem[]>([]);
  const [advances, setAdvances] = useState<AdvanceItem[]>([]);
  const [drivers, setDrivers] = useState<
    Array<{ id: number; full_name: string; salary_type: string; base_salary: number; daily_rate: number; per_trip_rate: number }>
  >([]);
  const [loading, setLoading] = useState(true);

  const [calcOpen, setCalcOpen] = useState(false);
  const [advOpen, setAdvOpen] = useState(false);
  const [payTarget, setPayTarget] = useState<SalaryRecordItem | null>(null);
  const [deleteSalaryTarget, setDeleteSalaryTarget] = useState<SalaryRecordItem | null>(null);
  const [deleteAdvanceTarget, setDeleteAdvanceTarget] = useState<AdvanceItem | null>(null);

  // Calculate form
  const [driverId, setDriverId] = useState("");
  const [salaryMonth, setSalaryMonth] = useState(new Date().toISOString().slice(0, 7));
  const [workingDays, setWorkingDays] = useState("26");
  const [eligibleTrips, setEligibleTrips] = useState("0");
  const [tripAllowance, setTripAllowance] = useState("0");
  const [allowances, setAllowances] = useState("0");
  const [bonus, setBonus] = useState("0");
  const [deductions, setDeductions] = useState("0");
  const [autoAdjust, setAutoAdjust] = useState(true);

  // Advance form
  const [advDriverId, setAdvDriverId] = useState("");
  const [advDate, setAdvDate] = useState(new Date().toISOString().slice(0, 10));
  const [advAmount, setAdvAmount] = useState("");
  const [advMethod, setAdvMethod] = useState("Cash");
  const [advNotes, setAdvNotes] = useState("");

  // Payment form
  const [payAmount, setPayAmount] = useState("");
  const [payDate, setPayDate] = useState(new Date().toISOString().slice(0, 10));
  const [payMethod, setPayMethod] = useState("Bank Transfer");
  const [payRef, setPayRef] = useState("");

  const loadData = async () => {
    setLoading(true);
    try {
      const [res, dList] = await Promise.all([
        api.get<{ salary_records: SalaryRecordItem[]; advances: AdvanceItem[] }>("/salaries"),
        api.get<Array<{ id: number; full_name: string; salary_type: string; base_salary: number; daily_rate: number; per_trip_rate: number }>>("/drivers"),
      ]);
      setSalaries(res.salary_records);
      setAdvances(res.advances);
      setDrivers(dList);
      if (dList[0] && !driverId) {
        setDriverId(String(dList[0].id));
        setAdvDriverId(String(dList[0].id));
      }
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load salaries", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const selectedDriver = drivers.find((d) => String(d.id) === driverId);

  const handleCalculate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/salaries/calculate", {
        driver_id: Number(driverId),
        salary_month: salaryMonth,
        working_days: Number(workingDays || 0),
        eligible_trips:
          selectedDriver?.salary_type === "Per Trip" || selectedDriver?.salary_type === "Hybrid"
            ? Number(eligibleTrips || 0)
            : null,
        trip_allowance: Number(tripAllowance || 0),
        allowances: Number(allowances || 0),
        bonus: Number(bonus || 0),
        deductions: Number(deductions || 0),
        auto_adjust_advances: autoAdjust,
      });
      showToast("Salary calculated and saved", "success");
      setCalcOpen(false);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Calculation failed", "error");
    }
  };

  const handleAdvance = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/salaries/advances", {
        driver_id: Number(advDriverId),
        advance_date: advDate,
        amount: Number(advAmount),
        payment_method: advMethod,
        notes: advNotes || null,
      });
      showToast("Driver advance recorded", "success");
      setAdvOpen(false);
      setAdvAmount("");
      setAdvNotes("");
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to record advance", "error");
    }
  };

  const handlePaySalary = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!payTarget) return;
    try {
      await api.post(`/salaries/${payTarget.id}/payments`, {
        amount: Number(payAmount),
        payment_date: payDate,
        payment_method: payMethod,
        transaction_reference: payRef || null,
      });
      showToast("Salary payment recorded", "success");
      setPayTarget(null);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Payment failed", "error");
    }
  };

  const handleDeleteSalary = async () => {
    if (!deleteSalaryTarget) return;
    try {
      await api.del(`/salaries/${deleteSalaryTarget.id}`);
      showToast("Salary record deleted", "success");
      setDeleteSalaryTarget(null);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Cannot delete salary record", "error");
      setDeleteSalaryTarget(null);
    }
  };

  const handleDeleteAdvance = async () => {
    if (!deleteAdvanceTarget) return;
    try {
      await api.del(`/salaries/advances/${deleteAdvanceTarget.id}`);
      showToast("Driver advance deleted", "success");
      setDeleteAdvanceTarget(null);
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Cannot delete advance", "error");
      setDeleteAdvanceTarget(null);
    }
  };

  if (loading && salaries.length === 0) return <PageSkeleton />;

  return (
    <div className="space-y-6">
      <div className="fp-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-[#172B4D]">Driver Payroll & Advances</h3>
          <p className="text-xs text-[#64748B]">Supports Monthly, Daily, Per Trip, and Hybrid calculation with FIFO advance adjustment</p>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={() => setAdvOpen(true)} className="fp-btn-secondary">
            <Plus className="w-4 h-4" /> Record Advance
          </button>
          <button onClick={() => setCalcOpen(true)} className="fp-btn-primary">
            <Plus className="w-4 h-4" /> Generate Salary
          </button>
        </div>
      </div>

      {salaries.length === 0 ? (
        <EmptyState
          icon={<Wallet className="w-6 h-6" />}
          title="No salary records generated"
          description="Generate monthly payroll for your drivers based on their configured salary method."
          action={<button onClick={() => setCalcOpen(true)} className="fp-btn-primary"><Plus className="w-4 h-4" /> Generate First Salary</button>}
        />
      ) : (
        <div className="fp-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <th className="fp-th">Code & Month</th>
                  <th className="fp-th">Driver & Method</th>
                  <th className="fp-th text-right">Gross Earned</th>
                  <th className="fp-th text-right">Advance Adj</th>
                  <th className="fp-th text-right">Net Payable</th>
                  <th className="fp-th text-right">Paid</th>
                  <th className="fp-th text-right">Pending</th>
                  <th className="fp-th">Status</th>
                  <th className="fp-th text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {salaries.map((s) => (
                  <tr key={s.id} className="hover:bg-[#F8FAFC] text-xs">
                    <td className="fp-td">
                      <p className="font-semibold text-[#172B4D]">{s.salary_code}</p>
                      <p className="text-[#64748B]">{s.salary_month}</p>
                    </td>
                    <td className="fp-td">
                      <p className="font-medium">{s.driver_name}</p>
                      <p className="text-[#2563EB]">{s.salary_type}</p>
                    </td>
                    <td className="fp-td text-right">{formatINR(s.gross_earned)}</td>
                    <td className="fp-td text-right text-[#64748B]">{formatINR(s.advance_adjustment)}</td>
                    <td className="fp-td text-right font-semibold">{formatINR(s.net_payable)}</td>
                    <td className="fp-td text-right text-[#16A34A]">{formatINR(s.paid_amount)}</td>
                    <td className="fp-td text-right font-bold text-[#D97706]">{formatINR(s.pending_amount)}</td>
                    <td className="fp-td"><Badge label={s.payment_status} /></td>
                    <td className="fp-td text-right">
                      <div className="inline-flex items-center gap-2">
                        {s.pending_amount > 0 && (
                          <button
                            onClick={() => {
                              setPayTarget(s);
                              setPayAmount(String(s.pending_amount));
                              setPayMethod("Bank Transfer");
                              setPayRef("");
                            }}
                            title="Pay Salary"
                            className="p-1.5 rounded-lg text-[#2563EB] hover:bg-[#EFF6FF]"
                          >
                            <IndianRupee className="w-4 h-4" />
                          </button>
                        )}
                        <button
                          onClick={() => api.download(`/salaries/${s.id}/receipt`, `SalarySlip_${s.salary_code}.pdf`)}
                          title="Salary Slip PDF"
                          className="p-1.5 rounded-lg text-[#475569] hover:bg-slate-100"
                        >
                          <FileDown className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => setDeleteSalaryTarget(s)}
                          title="Delete Salary Record"
                          className="p-1.5 rounded-lg text-[#DC2626] hover:bg-red-50"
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

      {/* Advances Table */}
      {advances.length > 0 && (
        <div className="fp-card overflow-hidden">
          <div className="px-5 py-3 border-b border-[#E2E8F0]">
            <h3 className="text-sm font-semibold text-[#172B4D]">Driver Advances</h3>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  <th className="fp-th">Code</th>
                  <th className="fp-th">Driver</th>
                  <th className="fp-th">Date</th>
                  <th className="fp-th text-right">Advance Given</th>
                  <th className="fp-th text-right">Adjusted</th>
                  <th className="fp-th text-right">Remaining</th>
                  <th className="fp-th text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {advances.map((a) => (
                  <tr key={a.id} className="text-xs">
                    <td className="fp-td font-medium">{a.advance_code}</td>
                    <td className="fp-td">{a.driver_name}</td>
                    <td className="fp-td text-[#64748B]">{formatDate(a.advance_date)}</td>
                    <td className="fp-td text-right">{formatINR(a.amount)}</td>
                    <td className="fp-td text-right text-[#16A34A]">{formatINR(a.adjusted_amount)}</td>
                    <td className="fp-td text-right font-semibold text-[#D97706]">{formatINR(a.remaining_amount)}</td>
                    <td className="fp-td text-right">
                      <button
                        onClick={() => setDeleteAdvanceTarget(a)}
                        title="Delete Advance"
                        className="p-1.5 rounded-lg text-[#DC2626] hover:bg-red-50"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Generate Salary Modal */}
      <Modal open={calcOpen} onClose={() => setCalcOpen(false)} title="Calculate & Generate Driver Salary" size="md">
        <form onSubmit={handleCalculate} className="space-y-4">
          <div>
            <label className="fp-label">Driver *</label>
            <select required value={driverId} onChange={(e) => setDriverId(e.target.value)} className="fp-input">
              {drivers.map((d) => (
                <option key={d.id} value={d.id}>{d.full_name} ({d.salary_type})</option>
              ))}
            </select>
          </div>
          <div>
            <label className="fp-label">Salary Month (YYYY-MM) *</label>
            <input required type="month" value={salaryMonth} onChange={(e) => setSalaryMonth(e.target.value)} className="fp-input" />
          </div>
          {selectedDriver?.salary_type === "Daily" && (
            <div>
              <label className="fp-label">Working Days *</label>
              <input type="number" min="0" max="31" value={workingDays} onChange={(e) => setWorkingDays(e.target.value)} className="fp-input" />
            </div>
          )}
          {(selectedDriver?.salary_type === "Per Trip" || selectedDriver?.salary_type === "Hybrid") && (
            <div>
              <label className="fp-label">Trip Count (Trips × Per Trip Rate)</label>
              <input type="number" min="0" value={eligibleTrips} onChange={(e) => setEligibleTrips(e.target.value)} className="fp-input" />
            </div>
          )}
          {selectedDriver?.salary_type === "Hybrid" && (
            <div>
              <label className="fp-label">Trip Allowance Override (₹, leave 0 to use Trip Count × Rate)</label>
              <input type="number" step="0.01" min="0" value={tripAllowance} onChange={(e) => setTripAllowance(e.target.value)} className="fp-input" />
            </div>
          )}
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="fp-label">Allowances (₹)</label>
              <input type="number" step="0.01" min="0" value={allowances} onChange={(e) => setAllowances(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Bonus (₹)</label>
              <input type="number" step="0.01" min="0" value={bonus} onChange={(e) => setBonus(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Deductions (₹)</label>
              <input type="number" step="0.01" min="0" value={deductions} onChange={(e) => setDeductions(e.target.value)} className="fp-input" />
            </div>
          </div>
          <label className="flex items-center gap-2 text-xs text-[#475569] cursor-pointer">
            <input type="checkbox" checked={autoAdjust} onChange={(e) => setAutoAdjust(e.target.checked)} />
            Automatically deduct open salary advances
          </label>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setCalcOpen(false)} className="fp-btn-secondary">Cancel</button>
            <button type="submit" className="fp-btn-primary">Generate Salary</button>
          </div>
        </form>
      </Modal>

      {/* Advance Modal */}
      <Modal open={advOpen} onClose={() => setAdvOpen(false)} title="Record Driver Salary Advance" size="md">
        <form onSubmit={handleAdvance} className="space-y-4">
          <div>
            <label className="fp-label">Driver *</label>
            <select required value={advDriverId} onChange={(e) => setAdvDriverId(e.target.value)} className="fp-input">
              {drivers.map((d) => <option key={d.id} value={d.id}>{d.full_name}</option>)}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="fp-label">Date *</label>
              <input required type="date" value={advDate} onChange={(e) => setAdvDate(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Amount (₹) *</label>
              <input required type="number" min="1" step="0.01" value={advAmount} onChange={(e) => setAdvAmount(e.target.value)} className="fp-input" />
            </div>
          </div>
          <div>
            <label className="fp-label">Payment Method</label>
            <select value={advMethod} onChange={(e) => setAdvMethod(e.target.value)} className="fp-input">
              <option value="Cash">Cash</option>
              <option value="UPI">UPI</option>
              <option value="Bank Transfer">Bank Transfer</option>
            </select>
          </div>
          <div>
            <label className="fp-label">Notes</label>
            <input value={advNotes} onChange={(e) => setAdvNotes(e.target.value)} className="fp-input" />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setAdvOpen(false)} className="fp-btn-secondary">Cancel</button>
            <button type="submit" className="fp-btn-primary">Save Advance</button>
          </div>
        </form>
      </Modal>

      {/* Pay Salary Modal */}
      <Modal open={Boolean(payTarget)} onClose={() => setPayTarget(null)} title={`Pay Salary (${payTarget?.driver_name})`} size="md">
        <form onSubmit={handlePaySalary} className="space-y-4">
          <div>
            <label className="fp-label">Payment Amount (₹) *</label>
            <input required type="number" min="1" step="0.01" value={payAmount} onChange={(e) => setPayAmount(e.target.value)} className="fp-input" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="fp-label">Payment Date *</label>
              <input required type="date" value={payDate} onChange={(e) => setPayDate(e.target.value)} className="fp-input" />
            </div>
            <div>
              <label className="fp-label">Method</label>
              <select value={payMethod} onChange={(e) => setPayMethod(e.target.value)} className="fp-input">
                <option value="Bank Transfer">Bank Transfer</option>
                <option value="UPI">UPI</option>
                <option value="Cash">Cash</option>
              </select>
            </div>
          </div>
          <div>
            <label className="fp-label">Transaction Reference</label>
            <input value={payRef} onChange={(e) => setPayRef(e.target.value)} className="fp-input" />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setPayTarget(null)} className="fp-btn-secondary">Cancel</button>
            <button type="submit" className="fp-btn-primary">Record Payment</button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteSalaryTarget)}
        onClose={() => setDeleteSalaryTarget(null)}
        onConfirm={handleDeleteSalary}
        title="Delete Salary Record"
        message={`Delete ${deleteSalaryTarget?.salary_code} for ${deleteSalaryTarget?.driver_name} (${deleteSalaryTarget?.salary_month})? Any linked salary payments will also be removed and any adjusted advances will be restored.`}
        confirmLabel="Delete Salary"
        danger
      />

      <ConfirmDialog
        open={Boolean(deleteAdvanceTarget)}
        onClose={() => setDeleteAdvanceTarget(null)}
        onConfirm={handleDeleteAdvance}
        title="Delete Driver Advance"
        message={`Delete advance ${deleteAdvanceTarget?.advance_code} (${formatINR(deleteAdvanceTarget?.amount)}) for ${deleteAdvanceTarget?.driver_name}? Advances already adjusted against a salary cannot be deleted.`}
        confirmLabel="Delete Advance"
        danger
      />
    </div>
  );
}
