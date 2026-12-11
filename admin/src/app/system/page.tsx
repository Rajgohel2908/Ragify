"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Database, Eye, EyeOff, HardDrive, KeyRound, Save, Server, Webhook } from "lucide-react";
import { adminApi } from "@/lib/adminApi";
import { KpiCard, PageHeader } from "@/components/PageHeader";
import { PaginationBar, usePagination } from "@/components/Pagination";
import { StatusBadge } from "@/components/StatusBadge";
import { usePopup } from "@/components/PopupProvider";

const GEMINI_MODEL_PRESETS = ["gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-pro"];

export default function SystemPage() {
  const { confirm, notify } = usePopup();
  const [data, setData] = useState<any>(null);
  const [llm, setLlm] = useState<any>(null);
  const [geminiKey, setGeminiKey] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [geminiModel, setGeminiModel] = useState("gemini-3.5-flash-lite");
  const [savingLlm, setSavingLlm] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sysRes, llmRes] = await Promise.all([
        adminApi.getSystem(),
        adminApi.getLlmSettings(),
      ]);
      setData(sysRes);
      setLlm(llmRes);
      if (llmRes?.gemini_model) setGeminiModel(llmRes.gemini_model);
    } catch (e: any) {
      setError(e?.message || "Failed to load system health");
    } finally {
      setLoading(false);
    }
  }, []);

  async function saveGeminiSettings(e: React.FormEvent) {
    e.preventDefault();
    setSavingLlm(true);
    try {
      const res = await adminApi.updateLlmSettings({
        gemini_api_key: geminiKey.trim() || undefined,
        gemini_model: geminiModel.trim() || undefined,
      });
      setLlm(res);
      setGeminiKey("");
      setShowKey(false);
      notify("Platform Gemini settings saved and applied immediately.", "success");
      load();
    } catch (err: any) {
      notify(err?.message || "Failed to update Gemini settings", "error");
    } finally {
      setSavingLlm(false);
    }
  }

  async function clearDbKey() {
    const ok = await confirm({
      title: "Revert to Environment Key",
      message: "Clear the database Gemini API key override and revert to the server environment variable?",
      confirmLabel: "Use Env",
      variant: "danger",
    });
    if (!ok) return;
    setSavingLlm(true);
    try {
      const res = await adminApi.updateLlmSettings({ clear_api_key: true });
      setLlm(res);
      notify("Database Gemini key override cleared (reverted to Render env).", "info");
      load();
    } catch (err: any) {
      notify(err?.message || "Failed to clear key override", "error");
    } finally {
      setSavingLlm(false);
    }
  }

  useEffect(() => {
    load();
  }, [load]);

  const h = data?.health || {};
  const st = data?.storage || {};
  const rt = data?.runtime || {};
  const webhooks = data?.webhooks || [];
  const webhooksPg = usePagination(webhooks, 10);

  const storageSub = !st.configured
    ? "Not configured in env"
    : h.supabase_bucket
      ? `Bucket: ${st.bucket || "—"} (HTTP ${st.status_code || 200})`
      : `Bucket: ${st.bucket || "—"} (${st.error || `HTTP ${st.status_code || "err"}`})`;

  return (
    <div className="space-y-6">
      <PageHeader
        title="System Health & Runtime"
        description="PostgreSQL, pgvector, Supabase Storage bucket, runtime configuration, and webhooks."
        onRefresh={load}
        loading={loading}
      />

      {error && <div className="p-3 rounded-lg bg-crimson/10 border border-crimson/30 text-xs text-crimson">{error}</div>}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <KpiCard
          label="PostgreSQL Database"
          value={loading && !data ? "..." : h.database ? "Connected" : "Down"}
          sub={h.pg_version ? String(h.pg_version).split(" on ")[0] : "Checking..."}
          icon={Database}
        />
        <KpiCard
          label="pgvector Extension"
          value={loading && !data ? "..." : h.pgvector ? "Enabled" : "Missing"}
          sub="384-dim HNSW cosine index"
          icon={Server}
        />
        <KpiCard
          label="Supabase Storage"
          value={loading && !data ? "..." : h.supabase_bucket ? "Connected" : "Unavailable"}
          sub={storageSub}
          icon={HardDrive}
        />
      </div>

      <div className="bg-card border border-graphite rounded-card p-5 space-y-4 shadow-card">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div>
            <h3 className="font-heading font-semibold text-sm flex items-center gap-2">
              <KeyRound className="w-4 h-4 text-primary" /> Platform Gemini API Configuration
            </h3>
            <p className="text-xs text-muted mt-0.5">
              Update the default Gemini API key and model directly without redeploying Render.
            </p>
          </div>
          <div className="flex items-center gap-2 text-[11px] font-mono">
            <StatusBadge
              status={llm?.has_gemini_api_key ? "active" : "error"}
              label={llm?.has_gemini_api_key ? `Key: ${llm.gemini_api_key_hint}` : "Key Not Set"}
            />
            <span className="px-2 py-0.5 rounded-full bg-slate border border-graphite text-muted">
              Source: {llm?.source || "env"}
            </span>
          </div>
        </div>

        <form onSubmit={saveGeminiSettings} className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
          <div>
            <label className="block text-[11px] text-muted mb-1">New Gemini API Key (leave blank to keep current)</label>
            <div className="relative">
              <input
                type={showKey ? "text" : "password"}
                value={geminiKey}
                onChange={(e) => setGeminiKey(e.target.value)}
                placeholder="AIza..."
                className="w-full pl-3 pr-9 py-2 rounded-lg bg-input border border-graphite text-xs font-mono text-fg outline-none focus:border-primary"
              />
              <button
                type="button"
                onClick={() => setShowKey((v) => !v)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted hover:text-fg"
                title={showKey ? "Hide key" : "Show key"}
              >
                {showKey ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
              </button>
            </div>
          </div>
          <div>
            <label className="block text-[11px] text-muted mb-1">Default Gemini Model</label>
            <input
              type="text"
              value={geminiModel}
              onChange={(e) => setGeminiModel(e.target.value)}
              placeholder="gemini-3.5-flash-lite"
              className="w-full px-3 py-2 rounded-lg bg-input border border-graphite text-xs font-mono text-fg outline-none focus:border-primary"
            />
          </div>
          <div className="flex items-center gap-2">
            <button
              type="submit"
              disabled={savingLlm}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-primary hover:bg-primary-hover text-primary-foreground text-xs font-semibold disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              {savingLlm ? "Saving..." : "Save Settings"}
            </button>
            {llm?.source === "database" && (
              <button
                type="button"
                onClick={clearDbKey}
                disabled={savingLlm}
                className="px-3 py-2 rounded-lg border border-graphite hover:bg-elevated text-xs text-muted"
              >
                Use Env
              </button>
            )}
          </div>
        </form>

        <div className="flex flex-wrap items-center gap-2 pt-1">
          <span className="text-[11px] text-subtle">Quick presets:</span>
          {GEMINI_MODEL_PRESETS.map((preset) => (
            <button
              key={preset}
              type="button"
              onClick={() => setGeminiModel(preset)}
              className={`px-2 py-0.5 rounded text-[11px] font-mono border transition-colors ${
                geminiModel === preset
                  ? "bg-primary/15 border-primary/40 text-primary"
                  : "bg-slate border-graphite text-muted hover:text-fg"
              }`}
            >
              {preset}
            </button>
          ))}
        </div>
      </div>

      <div className="bg-card border border-graphite rounded-card p-5 space-y-3 shadow-card">
        <h3 className="font-heading font-semibold text-sm">Sanitized Runtime Configuration</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
          {Object.entries(rt).map(([k, v]) => (
            <div key={k} className="p-3 rounded-lg bg-slate border border-graphite">
              <div className="text-[11px] font-mono text-muted">{k}</div>
              <div className="font-mono text-fg mt-1 break-all">
                {Array.isArray(v) ? (v.length ? v.join(", ") : "[]") : String(v)}
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
        <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
          <Webhook className="w-4 h-4 text-primary" /> Tenant Webhooks ({webhooks.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
              <th className="py-2.5 px-4">Tenant</th>
              <th className="py-2.5 px-4">URL</th>
              <th className="py-2.5 px-4">Events</th>
              <th className="py-2.5 px-4">Created</th>
              <th className="py-2.5 px-4">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-graphite">
            {webhooksPg.pagedItems.map((w: any) => (
              <tr key={`${w.tenant_id}-${w.id}`} className="hover:bg-slate/60 transition-colors">
                <td className="py-2.5 px-4">
                  <Link href={`/tenants/${w.tenant_id}`} className="text-muted hover:text-primary font-medium">
                    {w.tenant_name}
                  </Link>
                </td>
                <td className="py-2.5 px-4 font-mono">{w.url}</td>
                <td className="py-2.5 px-4 font-mono">{(w.events || []).join(", ") || "—"}</td>
                <td className="py-2.5 px-4 font-mono text-[11px] text-subtle">
                  {w.created_at ? new Date(w.created_at).toLocaleDateString() : "—"}
                </td>
                <td className="py-2.5 px-4">
                  <StatusBadge status={w.enabled ? "active" : "paused"} label={w.enabled ? "Enabled" : "Disabled"} />
                </td>
              </tr>
            ))}
            {!loading && webhooks.length === 0 && (
              <tr>
                <td colSpan={5} className="py-8 text-center text-muted text-xs">
                  No tenant webhooks configured.
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <PaginationBar
          page={webhooksPg.page}
          totalPages={webhooksPg.totalPages}
          totalItems={webhooksPg.totalItems}
          pageSize={webhooksPg.pageSize}
          onPageChange={webhooksPg.setPage}
          onPageSizeChange={webhooksPg.setPageSize}
        />
      </div>
    </div>
  );
}
