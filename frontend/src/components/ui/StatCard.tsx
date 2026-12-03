import React from "react";

interface StatCardProps {
  label: string;
  value: string | number;
  subtext?: string;
  icon: React.ReactNode;
  tone?: "blue" | "green" | "amber" | "red" | "slate";
}

export function StatCard({ label, value, subtext, icon, tone = "blue" }: StatCardProps) {
  const toneClasses = {
    blue: "bg-[#EFF6FF] text-[#2563EB]",
    green: "bg-emerald-50 text-[#16A34A]",
    amber: "bg-amber-50 text-[#F59E0B]",
    red: "bg-red-50 text-[#DC2626]",
    slate: "bg-slate-100 text-[#475569]",
  }[tone];

  return (
    <div className="fp-card p-4 flex items-start justify-between gap-3 hover:border-blue-200 transition-colors">
      <div className="min-w-0">
        <p className="text-xs font-medium text-[#64748B] truncate">{label}</p>
        <p className="text-xl font-bold text-[#172B4D] mt-1 tracking-tight truncate">{value}</p>
        {subtext && <p className="text-[11px] text-[#64748B] mt-1 truncate">{subtext}</p>}
      </div>
      <div className={`p-2.5 rounded-lg shrink-0 ${toneClasses}`}>{icon}</div>
    </div>
  );
}
