"use client";

import React, { useState } from "react";
import { Lock, ShieldCheck } from "lucide-react";
import { RagifyAdminLogo } from "@/components/RagifyLogo";
import { ThemeSwitcher } from "@/components/ThemeSwitcher";
import { fetchCurrentAdmin, loginAdmin } from "@/lib/auth";

export default function AdminLoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totp, setTotp] = useState("");
  const [needsMfa, setNeedsMfa] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await loginAdmin(email, password, needsMfa ? totp : undefined);
      if (res?.mfa_required) {
        setNeedsMfa(true);
        setLoading(false);
        return;
      }
      const me = await fetchCurrentAdmin();
      if (!me || !me.is_platform_admin) {
        setError("Access denied: this account is not a Platform Administrator.");
        setLoading(false);
        return;
      }
      window.location.href = "/";
    } catch (err: any) {
      setError(err?.message || "Sign-in failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-obsidian flex flex-col justify-between p-6">
      <div className="flex items-center justify-between max-w-5xl w-full mx-auto">
        <RagifyAdminLogo />
        <ThemeSwitcher />
      </div>

      <div className="max-w-md w-full mx-auto bg-card border border-graphite rounded-card p-7 shadow-card space-y-6">
        <div className="space-y-1.5">
          <div className="inline-flex items-center gap-1.5 text-[11px] font-mono text-primary bg-primary/10 border border-primary/25 px-2.5 py-0.5 rounded-full">
            <ShieldCheck className="w-3.5 h-3.5" />
            Platform Administrator
          </div>
          <h1 className="font-heading font-bold text-xl text-fg">Sign in to Ragify Admin</h1>
          <p className="text-xs text-muted">Authenticate with a platform administrator account to manage tenants, telemetry, and security.</p>
        </div>

        {error && (
          <div className="p-3 rounded-lg bg-crimson/10 border border-crimson/30 text-xs text-crimson">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <label className="block text-xs font-medium text-muted">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="admin@yourdomain.com"
              className="w-full px-3 py-2 rounded-lg bg-input border border-graphite focus:border-primary outline-none text-sm text-fg"
            />
          </div>

          <div className="space-y-1.5">
            <label className="block text-xs font-medium text-muted">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••••••"
              className="w-full px-3 py-2 rounded-lg bg-input border border-graphite focus:border-primary outline-none text-sm text-fg"
            />
          </div>

          {needsMfa && (
            <div className="space-y-1.5">
              <label className="block text-xs font-medium text-muted">MFA TOTP Code</label>
              <input
                type="text"
                required
                value={totp}
                onChange={(e) => setTotp(e.target.value)}
                placeholder="6-digit code"
                className="w-full px-3 py-2 rounded-lg bg-input border border-graphite focus:border-primary outline-none text-sm text-fg font-mono"
              />
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 rounded-lg bg-primary hover:bg-primary-hover text-primary-foreground text-xs font-semibold flex items-center justify-center gap-2 transition-colors disabled:opacity-50"
          >
            <Lock className="w-3.5 h-3.5" />
            {loading ? "Signing in..." : "Sign In"}
          </button>
        </form>
      </div>

      <div className="text-center text-[11px] font-mono text-subtle">
        Ragify Platform Control Plane · Wine Burgundy Edition
      </div>
    </div>
  );
}
