import React, { useEffect, useState } from "react";
import { Download, Save, Shield, History } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { formatDateTime } from "../lib/format";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { PageSkeleton } from "../components/ui/Skeleton";

interface AuditLogItem {
  id: number;
  action: string;
  entity_type: string;
  summary: string;
  logged_at: string;
}

export function SettingsPage() {
  const { user, refreshUser } = useAuth();
  const { showToast } = useToast();

  const [settings, setSettings] = useState<Record<string, string>>({});
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [loading, setLoading] = useState(true);

  const [fullName, setFullName] = useState(user?.full_name || "");
  const [email, setEmail] = useState(user?.email || "");
  const [phone, setPhone] = useState(user?.phone || "");

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");

  const loadData = async () => {
    setLoading(true);
    try {
      const [sRes, logRes] = await Promise.all([
        api.get<{ settings: Record<string, string> }>("/settings"),
        api.get<AuditLogItem[]>("/settings/audit-logs?limit=40"),
      ]);
      setSettings(sRes.settings);
      setAuditLogs(logRes);
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Failed to load settings", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const saveBusinessSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.put("/settings", { values: settings });
      showToast("Business & notification settings updated", "success");
      loadData();
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Update failed", "error");
    }
  };

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.put("/auth/me", { full_name: fullName, email, phone: phone || null });
      await refreshUser();
      showToast("Owner profile updated", "success");
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Profile update failed", "error");
    }
  };

  const changePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/auth/change-password", {
        current_password: currentPassword,
        new_password: newPassword,
      });
      showToast("Password changed successfully", "success");
      setCurrentPassword("");
      setNewPassword("");
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Password change failed", "error");
    }
  };

  if (loading) return <PageSkeleton />;

  return (
    <div className="space-y-6">
      {/* Business & Alert Settings */}
      <form onSubmit={saveBusinessSettings} className="fp-card p-6 space-y-4">
        <div className="flex items-center justify-between border-b border-[#E2E8F0] pb-3">
          <div>
            <h3 className="text-sm font-semibold text-[#172B4D]">Business Profile & Reminder Configuration</h3>
            <p className="text-xs text-[#64748B]">Used on PDF invoices, payment receipts, salary slips, and expiry notifications</p>
          </div>
          <button
            type="button"
            onClick={() => api.download("/settings/backup", "FleetPro_Backup.zip")}
            className="fp-btn-secondary text-xs"
          >
            <Download className="w-4 h-4 text-[#2563EB]" /> Download DB Backup
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <div>
            <label className="fp-label">Business Name</label>
            <input
              value={settings.business_name || ""}
              onChange={(e) => setSettings({ ...settings, business_name: e.target.value })}
              className="fp-input"
            />
          </div>
          <div>
            <label className="fp-label">Business Phone</label>
            <input
              value={settings.business_phone || ""}
              onChange={(e) => setSettings({ ...settings, business_phone: e.target.value })}
              className="fp-input"
            />
          </div>
          <div>
            <label className="fp-label">GSTIN (Optional)</label>
            <input
              value={settings.gst_number || ""}
              onChange={(e) => setSettings({ ...settings, gst_number: e.target.value })}
              className="fp-input"
            />
          </div>
          <div className="sm:col-span-2">
            <label className="fp-label">Business Address</label>
            <input
              value={settings.business_address || ""}
              onChange={(e) => setSettings({ ...settings, business_address: e.target.value })}
              className="fp-input"
            />
          </div>
          <div>
            <label className="fp-label">Document Reminder Days (comma-separated)</label>
            <input
              value={settings.reminder_days || "30,15,7"}
              onChange={(e) => setSettings({ ...settings, reminder_days: e.target.value })}
              className="fp-input"
              placeholder="30,15,7"
            />
          </div>
          <div>
            <label className="fp-label">Service KM Alert Threshold</label>
            <input
              type="number"
              value={settings.service_km_threshold || "500"}
              onChange={(e) => setSettings({ ...settings, service_km_threshold: e.target.value })}
              className="fp-input"
            />
          </div>
        </div>
        <div className="flex justify-end">
          <button type="submit" className="fp-btn-primary text-xs">
            <Save className="w-4 h-4" /> Save Business Settings
          </button>
        </div>
      </form>

      {/* Owner Profile & Security */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <form onSubmit={saveProfile} className="fp-card p-6 space-y-4">
          <h3 className="text-sm font-semibold text-[#172B4D] flex items-center gap-2">
            <Shield className="w-4 h-4 text-[#2563EB]" /> Owner Profile
          </h3>
          <div>
            <label className="fp-label">Full Name</label>
            <input required value={fullName} onChange={(e) => setFullName(e.target.value)} className="fp-input" />
          </div>
          <div>
            <label className="fp-label">Email</label>
            <input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} className="fp-input" />
          </div>
          <div>
            <label className="fp-label">Phone</label>
            <input value={phone} onChange={(e) => setPhone(e.target.value)} className="fp-input" />
          </div>
          <button type="submit" className="fp-btn-primary text-xs">Update Profile</button>
        </form>

        <form onSubmit={changePassword} className="fp-card p-6 space-y-4">
          <h3 className="text-sm font-semibold text-[#172B4D]">Change Password</h3>
          <div>
            <label className="fp-label">Current Password</label>
            <input required type="password" value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} className="fp-input" />
          </div>
          <div>
            <label className="fp-label">New Password (min 8 chars)</label>
            <input required minLength={8} type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className="fp-input" />
          </div>
          <button type="submit" className="fp-btn-primary text-xs">Change Password</button>
        </form>
      </div>

      {/* Audit Logs */}
      <div className="fp-card overflow-hidden">
        <div className="px-5 py-3.5 border-b border-[#E2E8F0] flex items-center gap-2">
          <History className="w-4 h-4 text-[#2563EB]" />
          <h3 className="text-sm font-semibold text-[#172B4D]">Recent System Audit Logs</h3>
        </div>
        <div className="overflow-x-auto max-h-72 overflow-y-auto">
          <table className="w-full border-collapse">
            <thead>
              <tr>
                <th className="fp-th">Timestamp</th>
                <th className="fp-th">Action</th>
                <th className="fp-th">Module</th>
                <th className="fp-th">Summary</th>
              </tr>
            </thead>
            <tbody>
              {auditLogs.map((l) => (
                <tr key={l.id} className="text-xs">
                  <td className="fp-td text-[#64748B] whitespace-nowrap">{formatDateTime(l.logged_at)}</td>
                  <td className="fp-td font-medium">{l.action}</td>
                  <td className="fp-td text-[#2563EB]">{l.entity_type}</td>
                  <td className="fp-td">{l.summary}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
