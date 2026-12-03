import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Lock, Mail, Truck, KeyRound, ShieldCheck, AlertTriangle, RefreshCw } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { api, ApiError } from "../lib/api";

export function LoginPage() {
  const { needsSetup, backendError, login, setupOwner, retryConnection } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [mode, setMode] = useState<"login" | "forgot" | "reset">("login");
  const [submitting, setSubmitting] = useState(false);

  // Login form
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [rememberMe, setRememberMe] = useState(true);

  // Setup form (only shown if no owner exists yet)
  const [setupName, setSetupName] = useState("Fleet Owner");
  const [setupUsername, setSetupUsername] = useState("admin");
  const [setupEmail, setSetupEmail] = useState("owner@fleetpro.in");
  const [setupPhone, setSetupPhone] = useState("");
  const [setupPassword, setSetupPassword] = useState("");

  // Forgot/Reset
  const [forgotIdentifier, setForgotIdentifier] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [devTokenNotice, setDevTokenNotice] = useState<string | null>(null);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await login(identifier, password, rememberMe);
      showToast("Welcome back to FleetPro!", "success");
      navigate("/");
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Login failed", "error");
    } finally {
      setSubmitting(false);
    }
  };

  const handleSetup = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await setupOwner({
        full_name: setupName,
        username: setupUsername,
        email: setupEmail,
        phone: setupPhone || undefined,
        password: setupPassword,
      });
      showToast("Owner account initialized successfully!", "success");
      navigate("/");
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Setup failed", "error");
    } finally {
      setSubmitting(false);
    }
  };

  const handleForgot = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await api.post<{ message: string; dev_reset_token?: string }>(
        "/auth/forgot-password",
        { identifier: forgotIdentifier }
      );
      showToast(res.message, "info");
      if (res.dev_reset_token) {
        setDevTokenNotice(res.dev_reset_token);
        setResetToken(res.dev_reset_token);
      }
      setMode("reset");
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Request failed", "error");
    } finally {
      setSubmitting(false);
    }
  };

  const handleReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await api.post("/auth/reset-password", { token: resetToken, new_password: newPassword });
      showToast("Password reset! Please sign in with your new password.", "success");
      setDevTokenNotice(null);
      setMode("login");
    } catch (err) {
      showToast(err instanceof ApiError ? err.message : "Reset failed", "error");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F8FAFC] flex items-center justify-center p-4">
      <div className="w-full max-w-md">
        <div className="text-center mb-6">
          <div className="inline-flex items-center justify-center w-12 h-12 rounded-xl bg-[#2563EB] text-white shadow-sm mb-3">
            <Truck className="w-6 h-6" />
          </div>
          <h1 className="text-2xl font-bold text-[#172B4D] tracking-tight">FleetPro</h1>
          <p className="text-sm text-[#64748B] mt-1">
            Vehicle Fleet & Business Management System
          </p>
        </div>

        <div className="fp-card p-6 sm:p-8">
          {backendError ? (
            <div className="space-y-4">
              <div className="flex items-start gap-3 p-4 rounded-lg bg-red-50 border border-red-200 text-xs text-[#DC2626]">
                <AlertTriangle className="w-5 h-5 shrink-0 mt-0.5" />
                <div className="space-y-1">
                  <p className="font-semibold text-sm">Backend / Database Not Connected</p>
                  <p>{backendError}</p>
                </div>
              </div>
              <button
                type="button"
                onClick={retryConnection}
                className="fp-btn-primary w-full py-2.5"
              >
                <RefreshCw className="w-4 h-4" /> Retry Connection
              </button>
            </div>
          ) : needsSetup ? (
            <form onSubmit={handleSetup} className="space-y-4">
              <div className="flex items-center gap-2 p-3 rounded-lg bg-[#EFF6FF] border border-blue-200 text-xs text-[#174EA6]">
                <ShieldCheck className="w-4 h-4 shrink-0" />
                <span>
                  First-time setup: initialize the single Owner Administrator account. Public registration is disabled.
                </span>
              </div>
              <div>
                <label className="fp-label">Owner Full Name</label>
                <input
                  required
                  value={setupName}
                  onChange={(e) => setSetupName(e.target.value)}
                  className="fp-input"
                  placeholder="Rajesh Kumar"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="fp-label">Username</label>
                  <input
                    required
                    value={setupUsername}
                    onChange={(e) => setSetupUsername(e.target.value)}
                    className="fp-input"
                    placeholder="admin"
                  />
                </div>
                <div>
                  <label className="fp-label">Phone (Optional)</label>
                  <input
                    value={setupPhone}
                    onChange={(e) => setSetupPhone(e.target.value)}
                    className="fp-input"
                    placeholder="+91 9876543210"
                  />
                </div>
              </div>
              <div>
                <label className="fp-label">Owner Email</label>
                <input
                  required
                  type="email"
                  value={setupEmail}
                  onChange={(e) => setSetupEmail(e.target.value)}
                  className="fp-input"
                  placeholder="owner@fleetpro.in"
                />
              </div>
              <div>
                <label className="fp-label">Password (min 8 characters)</label>
                <input
                  required
                  type="password"
                  minLength={8}
                  value={setupPassword}
                  onChange={(e) => setSetupPassword(e.target.value)}
                  className="fp-input"
                  placeholder="Create a strong password"
                />
              </div>
              <button type="submit" disabled={submitting} className="fp-btn-primary w-full py-2.5">
                {submitting ? "Initializing..." : "Initialize Owner Account"}
              </button>
            </form>
          ) : mode === "login" ? (
            <form onSubmit={handleLogin} className="space-y-4">
              <div>
                <h2 className="text-lg font-semibold text-[#172B4D]">Owner Sign In</h2>
                <p className="text-xs text-[#64748B] mt-0.5">
                  Sign in with your administrator username or email.
                </p>
              </div>
              <div>
                <label className="fp-label">Email or Username</label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-[#94A3B8] absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    required
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                    className="fp-input pl-9"
                    placeholder="admin or owner@fleetpro.in"
                  />
                </div>
              </div>
              <div>
                <label className="fp-label">Password</label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-[#94A3B8] absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    required
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="fp-input pl-9"
                    placeholder="••••••••"
                  />
                </div>
              </div>
              <div className="flex items-center justify-between text-xs">
                <label className="flex items-center gap-2 text-[#475569] cursor-pointer">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                    className="rounded border-[#CBD5E1] text-[#2563EB] focus:ring-[#2563EB]"
                  />
                  Remember me (30 days)
                </label>
                <button
                  type="button"
                  onClick={() => setMode("forgot")}
                  className="text-[#2563EB] hover:text-[#174EA6] font-medium"
                >
                  Forgot password?
                </button>
              </div>
              <button type="submit" disabled={submitting} className="fp-btn-primary w-full py-2.5">
                {submitting ? "Signing in..." : "Sign In"}
              </button>
            </form>
          ) : mode === "forgot" ? (
            <form onSubmit={handleForgot} className="space-y-4">
              <div>
                <h2 className="text-lg font-semibold text-[#172B4D]">Forgot Password</h2>
                <p className="text-xs text-[#64748B] mt-0.5">
                  Enter your owner email or username to generate a reset token.
                </p>
              </div>
              <div>
                <label className="fp-label">Email or Username</label>
                <input
                  required
                  value={forgotIdentifier}
                  onChange={(e) => setForgotIdentifier(e.target.value)}
                  className="fp-input"
                  placeholder="admin or owner@fleetpro.in"
                />
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setMode("login")}
                  className="fp-btn-secondary flex-1"
                >
                  Back
                </button>
                <button type="submit" disabled={submitting} className="fp-btn-primary flex-1">
                  {submitting ? "Generating..." : "Generate Token"}
                </button>
              </div>
            </form>
          ) : (
            <form onSubmit={handleReset} className="space-y-4">
              <div>
                <h2 className="text-lg font-semibold text-[#172B4D]">Reset Password</h2>
                <p className="text-xs text-[#64748B] mt-0.5">
                  Enter your reset token and choose a new password.
                </p>
              </div>
              {devTokenNotice && (
                <div className="p-3 rounded-lg bg-[#EFF6FF] border border-blue-200 text-xs text-[#174EA6] break-all">
                  <strong>Development Reset Token:</strong> {devTokenNotice}
                </div>
              )}
              <div>
                <label className="fp-label">Reset Token</label>
                <div className="relative">
                  <KeyRound className="w-4 h-4 text-[#94A3B8] absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    required
                    value={resetToken}
                    onChange={(e) => setResetToken(e.target.value)}
                    className="fp-input pl-9"
                  />
                </div>
              </div>
              <div>
                <label className="fp-label">New Password (min 8 chars)</label>
                <input
                  required
                  type="password"
                  minLength={8}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="fp-input"
                />
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setMode("login")}
                  className="fp-btn-secondary flex-1"
                >
                  Back
                </button>
                <button type="submit" disabled={submitting} className="fp-btn-primary flex-1">
                  {submitting ? "Resetting..." : "Reset Password"}
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
