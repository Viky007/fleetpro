import { useEffect, useState } from "react";
import { Bell, CheckCheck, Check, X } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { formatDate } from "../lib/format";
import { useToast } from "../context/ToastContext";
import { Badge } from "../components/ui/Badge";
import { EmptyState } from "../components/ui/EmptyState";
import { PageSkeleton } from "../components/ui/Skeleton";

interface NotificationItem {
  id: number;
  category: string;
  severity: string;
  title: string;
  message: string;
  due_date?: string | null;
  is_read: boolean;
}

export function NotificationsPage() {
  const { showToast } = useToast();
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [loading, setLoading] = useState(true);

  const loadData = async () => {
    setLoading(true);
    try {
      const res = await api.get<{ notifications: NotificationItem[] }>("/notifications");
      setItems(res.notifications);
      window.dispatchEvent(new Event("fleetpro:notifications-updated"));
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load notifications", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const markRead = async (id: number) => {
    await api.post(`/notifications/${id}/read`);
    loadData();
  };

  const markAllRead = async () => {
    await api.post("/notifications/read-all");
    showToast("All notifications marked as read", "success");
    loadData();
  };

  const dismiss = async (id: number) => {
    await api.post(`/notifications/${id}/dismiss`);
    loadData();
  };

  if (loading) return <PageSkeleton />;

  return (
    <div className="space-y-5">
      <div className="fp-card p-4 flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold text-[#172B4D]">Documents, Service & Financial Alerts</h3>
          <p className="text-xs text-[#64748B]">Auto-monitored from vehicle expiry dates, licences, pending payments, salaries, and EMIs</p>
        </div>
        {items.some((i) => !i.is_read) && (
          <button onClick={markAllRead} className="fp-btn-secondary text-xs">
            <CheckCheck className="w-4 h-4" /> Mark All Read
          </button>
        )}
      </div>

      {items.length === 0 ? (
        <EmptyState
          icon={<Bell className="w-6 h-6" />}
          title="All clear!"
          description="No expiring documents, upcoming services, pending receivables, or salary alerts right now."
        />
      ) : (
        <div className="fp-card divide-y divide-[#E2E8F0]">
          {items.map((n) => (
            <div key={n.id} className={`p-4 flex items-start justify-between gap-4 ${!n.is_read ? "bg-[#EFF6FF]/40" : ""}`}>
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <Badge label={n.category} variant={n.severity} />
                  <h4 className="text-sm font-semibold text-[#172B4D]">{n.title}</h4>
                  {!n.is_read && <span className="w-2 h-2 rounded-full bg-[#2563EB]" />}
                </div>
                <p className="text-xs text-[#475569]">{n.message}</p>
                {n.due_date && <p className="text-[11px] text-[#64748B]">Due Date: {formatDate(n.due_date)}</p>}
              </div>
              <div className="flex items-center gap-1 shrink-0">
                {!n.is_read && (
                  <button onClick={() => markRead(n.id)} title="Mark Read" className="p-1.5 rounded-lg text-[#2563EB] hover:bg-[#EFF6FF]">
                    <Check className="w-4 h-4" />
                  </button>
                )}
                <button onClick={() => dismiss(n.id)} title="Dismiss" className="p-1.5 rounded-lg text-[#64748B] hover:bg-slate-100">
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
