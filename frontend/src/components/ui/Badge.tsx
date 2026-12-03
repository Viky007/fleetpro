import { statusBadgeClass } from "../../lib/format";

export function Badge({ label, variant }: { label: string; variant?: string }) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${statusBadgeClass(
        variant || label
      )}`}
    >
      {label}
    </span>
  );
}
