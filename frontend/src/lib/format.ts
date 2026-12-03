export function formatINR(value: number | string | null | undefined): string {
  const num = Number(value ?? 0);
  if (Number.isNaN(num)) return "₹0.00";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(num);
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "-";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "-";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function statusBadgeClass(status: string): string {
  const s = (status || "").toLowerCase();
  if (
    ["available", "active", "completed", "fully paid", "paid"].includes(s)
  ) {
    return "bg-emerald-50 text-[#16A34A] border-emerald-200";
  }
  if (
    ["running", "in progress", "vehicle assigned", "confirmed", "partially paid", "scheduled"].includes(s)
  ) {
    return "bg-[#EFF6FF] text-[#2563EB] border-blue-200";
  }
  if (["pending", "under maintenance", "on leave", "warning"].includes(s)) {
    return "bg-amber-50 text-[#D97706] border-amber-200";
  }
  if (["cancelled", "inactive", "sold", "unpaid", "danger"].includes(s)) {
    return "bg-red-50 text-[#DC2626] border-red-200";
  }
  return "bg-slate-100 text-[#64748B] border-slate-200";
}
