"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Bot, Code2, Database, FolderKanban, MessageSquareText, Save, Users } from "lucide-react";
import { adminApi } from "@/lib/adminApi";
import { KpiCard, PageHeader } from "@/components/PageHeader";
import { PaginationBar, usePagination } from "@/components/Pagination";
import { StatusBadge } from "@/components/StatusBadge";
import { usePopup } from "@/components/PopupProvider";

const PLAN_PRESETS: Record<string, { max_users: number; max_assistants: number; max_spaces: number; max_documents: number }> = {
  free: { max_users: 10, max_assistants: 5, max_spaces: 10, max_documents: 1000 },
  pro: { max_users: 50, max_assistants: 25, max_spaces: 50, max_documents: 10000 },
  enterprise: { max_users: 500, max_assistants: 100, max_spaces: 200, max_documents: 100000 },
};

export default function TenantDetailPage() {
  const params = useParams();
  const tenantId = Number(params?.id);
  const { confirm, notify } = usePopup();

  const [data, setData] = useState<any>(null);
  const [name, setName] = useState("");
  const [plan, setPlan] = useState("free");
  const [maxUsers, setMaxUsers] = useState(10);
  const [maxAssistants, setMaxAssistants] = useState(5);
  const [maxSpaces, setMaxSpaces] = useState(10);
  const [maxDocuments, setMaxDocuments] = useState(1000);
  const [showRawJson, setShowRawJson] = useState(false);
  const [limitsText, setLimitsText] = useState("{}");
  const [activeTab, setActiveTab] = useState<"members" | "spaces" | "assistants" | "sources">("members");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const syncFieldsFromLimits = useCallback((lim: Record<string, any>) => {
    setMaxUsers(Number(lim?.max_users ?? 10));
    setMaxAssistants(Number(lim?.max_assistants ?? 5));
    setMaxSpaces(Number(lim?.max_spaces ?? 10));
    setMaxDocuments(Number(lim?.max_documents ?? 1000));
    setLimitsText(JSON.stringify(lim || {}, null, 2));
  }, []);

  const load = useCallback(async () => {
    if (!tenantId) return;
    setLoading(true);
    try {
      const res = await adminApi.getTenantDetail(tenantId);
      setData(res);
      setName(res.tenant.name || "");
      setPlan(res.tenant.plan || "free");
      syncFieldsFromLimits(res.tenant.limits || {});
    } catch (err: any) {
      notify(err?.message || "Failed to load tenant details", "error");
    } finally {
      setLoading(false);
    }
  }, [tenantId, notify, syncFieldsFromLimits]);

  useEffect(() => {
    load();
  }, [load]);

  function applyPlanPreset(nextPlan: string) {
    setPlan(nextPlan);
    const preset = PLAN_PRESETS[nextPlan];
    if (preset) {
      const merged = { ...(data?.tenant?.limits || {}), ...preset };
      syncFieldsFromLimits(merged);
    }
  }

  async function saveQuota(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      let limitsPayload: Record<string, any>;
      if (showRawJson) {
        limitsPayload = JSON.parse(limitsText);
      } else {
        limitsPayload = {
          ...(data?.tenant?.limits || {}),
          max_users: Number(maxUsers) || 10,
          max_assistants: Number(maxAssistants) || 5,
          max_spaces: Number(maxSpaces) || 10,
          max_documents: Number(maxDocuments) || 1000,
        };
      }
      await adminApi.patchTenant(tenantId, {
        name: name.trim() || undefined,
        plan,
        limits: limitsPayload,
      });
      notify("Tenant settings & quotas updated.", "success");
      load();
    } catch (err: any) {
      notify(err?.message || "Invalid JSON or update failed.", "error");
    } finally {
      setSaving(false);
    }
  }

  async function toggleStatus() {
    if (!t) return;
    const next = t.status === "active" ? "suspended" : "active";
    if (next === "suspended") {
      const ok = await confirm({
        title: "Suspend Tenant",
        message: `Suspend "${t.name}" (#${t.id})? Users will be blocked from querying until reactivated.`,
        confirmLabel: "Suspend",
        variant: "danger",
      });
      if (!ok) return;
    }
    try {
      await adminApi.patchTenant(tenantId, { status: next });
      notify(`Tenant "${t.name}" is now ${next}.`, "success");
      load();
    } catch (err: any) {
      notify(err?.message || "Status update failed", "error");
    }
  }

  const t = data?.tenant;
  const usage = data?.usage || {};
  const limits = t?.limits || {};

  const quotaBars = [
    { label: "Users", used: usage.users || 0, max: limits.max_users || 10 },
    { label: "Assistants", used: usage.assistants || 0, max: limits.max_assistants || 5 },
    { label: "Spaces", used: usage.spaces || 0, max: limits.max_spaces || 10 },
    { label: "Documents", used: usage.documents || 0, max: limits.max_documents || 1000 },
  ];

  const members = data?.members || [];
  const spaces = data?.spaces || [];
  const assistants = data?.assistants || [];
  const sources = data?.sources || [];

  const membersPg = usePagination(members, 10);
  const spacesPg = usePagination(spaces, 10);
  const assistantsPg = usePagination(assistants, 10);
  const sourcesPg = usePagination(sources, 10);

  return (
    <div className="space-y-6">
      <Link href="/tenants" className="inline-flex items-center gap-1.5 text-xs text-muted hover:text-fg">
        <ArrowLeft className="w-3.5 h-3.5" /> Back to Tenants
      </Link>

      <PageHeader
        title={t ? `${t.name} (#${t.id})` : "Tenant Detail"}
        description={
          t
            ? `Slug: ${t.slug} · Plan: ${t.plan}${t.created_at ? ` · Created ${new Date(t.created_at).toLocaleDateString()}` : ""}`
            : "Loading tenant..."
        }
        onRefresh={load}
        loading={loading}
        actions={
          t && (
            <div className="flex items-center gap-2">
              <StatusBadge status={t.status} />
              <button
                onClick={toggleStatus}
                className="px-3 py-1.5 rounded-lg border border-graphite hover:bg-elevated text-xs font-medium text-fg"
              >
                {t.status === "active" ? "Suspend" : "Activate"}
              </button>
            </div>
          )
        }
      />

      {/* Usage KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          label="Members"
          value={loading && !data ? "..." : (usage.users ?? 0)}
          sub={`Limit: ${limits.max_users ?? "∞"}`}
          icon={Users}
        />
        <KpiCard
          label="Knowledge Base"
          value={loading && !data ? "..." : (usage.sources ?? 0)}
          sub={`${usage.documents ?? 0} docs · ${usage.chunks ?? 0} chunks`}
          icon={Database}
        />
        <KpiCard
          label="Spaces & Bots"
          value={loading && !data ? "..." : (usage.spaces ?? 0)}
          sub={`${usage.assistants ?? 0} assistants`}
          icon={FolderKanban}
        />
        <KpiCard
          label="Total Queries"
          value={loading && !data ? "..." : (usage.queries ?? 0)}
          sub="Workspace query count"
          icon={MessageSquareText}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-card border border-graphite rounded-card p-5 space-y-4">
          <h3 className="font-heading font-semibold text-sm">Quota Utilization</h3>
          <div className="space-y-3">
            {quotaBars.map((q) => {
              const pct = Math.min(100, Math.round((q.used / Math.max(1, q.max)) * 100));
              const barColor = pct >= 100 ? "bg-crimson" : pct >= 80 ? "bg-amber" : "bg-primary";
              return (
                <div key={q.label} className="space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="text-muted">{q.label}</span>
                    <span className="font-mono text-fg">{q.used} / {q.max} ({pct}%)</span>
                  </div>
                  <div className="h-2 rounded-full bg-slate overflow-hidden">
                    <div className={`h-full rounded-full ${barColor}`} style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <form onSubmit={saveQuota} className="bg-card border border-graphite rounded-card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-heading font-semibold text-sm">Plan & Limits Editor</h3>
            <button
              type="button"
              onClick={() => {
                if (!showRawJson) {
                  setLimitsText(
                    JSON.stringify(
                      {
                        ...(data?.tenant?.limits || {}),
                        max_users: Number(maxUsers) || 10,
                        max_assistants: Number(maxAssistants) || 5,
                        max_spaces: Number(maxSpaces) || 10,
                        max_documents: Number(maxDocuments) || 1000,
                      },
                      null,
                      2
                    )
                  );
                }
                setShowRawJson((v) => !v);
              }}
              className="inline-flex items-center gap-1 text-[11px] font-mono text-muted hover:text-fg"
            >
              <Code2 className="w-3.5 h-3.5" />
              {showRawJson ? "Structured Inputs" : "Edit JSON"}
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-muted mb-1">Workspace Name</label>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-input border border-graphite text-xs text-fg outline-none focus:border-primary"
              />
            </div>
            <div>
              <label className="block text-xs text-muted mb-1">Plan (auto-fills defaults)</label>
              <select
                value={plan}
                onChange={(e) => applyPlanPreset(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-input border border-graphite text-xs text-fg outline-none focus:border-primary"
              >
                <option value="free">free</option>
                <option value="pro">pro</option>
                <option value="enterprise">enterprise</option>
              </select>
            </div>
          </div>

          {showRawJson ? (
            <div>
              <label className="block text-xs text-muted mb-1">Limits (JSON)</label>
              <textarea
                rows={5}
                value={limitsText}
                onChange={(e) => setLimitsText(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-input border border-graphite text-xs font-mono text-fg outline-none focus:border-primary"
              />
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] text-muted mb-1">Max Users</label>
                <input
                  type="number"
                  min={1}
                  value={maxUsers}
                  onChange={(e) => setMaxUsers(Number(e.target.value))}
                  className="w-full px-3 py-1.5 rounded-lg bg-input border border-graphite text-xs font-mono text-fg outline-none focus:border-primary"
                />
              </div>
              <div>
                <label className="block text-[11px] text-muted mb-1">Max Assistants</label>
                <input
                  type="number"
                  min={1}
                  value={maxAssistants}
                  onChange={(e) => setMaxAssistants(Number(e.target.value))}
                  className="w-full px-3 py-1.5 rounded-lg bg-input border border-graphite text-xs font-mono text-fg outline-none focus:border-primary"
                />
              </div>
              <div>
                <label className="block text-[11px] text-muted mb-1">Max Spaces</label>
                <input
                  type="number"
                  min={1}
                  value={maxSpaces}
                  onChange={(e) => setMaxSpaces(Number(e.target.value))}
                  className="w-full px-3 py-1.5 rounded-lg bg-input border border-graphite text-xs font-mono text-fg outline-none focus:border-primary"
                />
              </div>
              <div>
                <label className="block text-[11px] text-muted mb-1">Max Documents</label>
                <input
                  type="number"
                  min={1}
                  value={maxDocuments}
                  onChange={(e) => setMaxDocuments(Number(e.target.value))}
                  className="w-full px-3 py-1.5 rounded-lg bg-input border border-graphite text-xs font-mono text-fg outline-none focus:border-primary"
                />
              </div>
            </div>
          )}

          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-primary hover:bg-primary-hover disabled:opacity-60 text-primary-foreground text-xs font-semibold"
          >
            <Save className="w-3.5 h-3.5" /> {saving ? "Saving..." : "Save Changes"}
          </button>
        </form>
      </div>

      {/* Resource Breakdown Tabs */}
      <div className="bg-card border border-graphite rounded-card p-5 space-y-4">
        <div className="flex flex-wrap items-center gap-2 border-b border-graphite pb-3">
          {(
            [
              { key: "members", label: `Members (${members.length})`, icon: Users },
              { key: "spaces", label: `Spaces (${spaces.length})`, icon: FolderKanban },
              { key: "assistants", label: `Assistants (${assistants.length})`, icon: Bot },
              { key: "sources", label: `Recent Sources (${sources.length})`, icon: Database },
            ] as const
          ).map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              type="button"
              onClick={() => setActiveTab(key)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                activeTab === key
                  ? "bg-primary/15 text-primary border border-primary/40"
                  : "text-muted hover:text-fg border border-transparent hover:bg-slate/60"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {label}
            </button>
          ))}
        </div>

        {activeTab === "members" && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-graphite text-[11px] font-mono text-muted">
                  <th className="py-2 pr-4">Email</th>
                  <th className="py-2 pr-4">Name</th>
                  <th className="py-2 pr-4">Role</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-graphite">
                {membersPg.pagedItems.map((m: any) => (
                  <tr key={m.user_id}>
                    <td className="py-2 pr-4 font-mono">{m.email}</td>
                    <td className="py-2 pr-4">{m.display_name}</td>
                    <td className="py-2 pr-4 font-mono">{m.role}</td>
                    <td className="py-2"><StatusBadge status={m.status} /></td>
                  </tr>
                ))}
                {members.length === 0 && (
                  <tr>
                    <td colSpan={4} className="py-6 text-center text-muted">No members in this workspace.</td>
                  </tr>
                )}
              </tbody>
            </table>
            <PaginationBar
              page={membersPg.page}
              totalPages={membersPg.totalPages}
              totalItems={membersPg.totalItems}
              pageSize={membersPg.pageSize}
              onPageChange={membersPg.setPage}
              onPageSizeChange={membersPg.setPageSize}
            />
          </div>
        )}

        {activeTab === "spaces" && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-graphite text-[11px] font-mono text-muted">
                  <th className="py-2 pr-4">ID</th>
                  <th className="py-2 pr-4">Name</th>
                  <th className="py-2 pr-4">Slug</th>
                  <th className="py-2">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-graphite">
                {spacesPg.pagedItems.map((s: any) => (
                  <tr key={s.id}>
                    <td className="py-2 pr-4 font-mono text-subtle">#{s.id}</td>
                    <td className="py-2 pr-4 font-medium">{s.name}</td>
                    <td className="py-2 pr-4 font-mono text-muted">{s.slug}</td>
                    <td className="py-2 font-mono text-subtle">
                      {s.created_at ? new Date(s.created_at).toLocaleDateString() : "—"}
                    </td>
                  </tr>
                ))}
                {spaces.length === 0 && (
                  <tr>
                    <td colSpan={4} className="py-6 text-center text-muted">No spaces created.</td>
                  </tr>
                )}
              </tbody>
            </table>
            <PaginationBar
              page={spacesPg.page}
              totalPages={spacesPg.totalPages}
              totalItems={spacesPg.totalItems}
              pageSize={spacesPg.pageSize}
              onPageChange={spacesPg.setPage}
              onPageSizeChange={spacesPg.setPageSize}
            />
          </div>
        )}

        {activeTab === "assistants" && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-graphite text-[11px] font-mono text-muted">
                  <th className="py-2 pr-4">Name</th>
                  <th className="py-2 pr-4">Slug</th>
                  <th className="py-2 pr-4">Model</th>
                  <th className="py-2">Visibility</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-graphite">
                {assistantsPg.pagedItems.map((a: any) => (
                  <tr key={a.id}>
                    <td className="py-2 pr-4 font-medium">{a.name}</td>
                    <td className="py-2 pr-4 font-mono text-muted">{a.slug}</td>
                    <td className="py-2 pr-4 font-mono">{a.model || "default"}</td>
                    <td className="py-2">
                      <StatusBadge status={a.is_public ? "active" : "suspended"} label={a.is_public ? "Public" : "Private"} />
                    </td>
                  </tr>
                ))}
                {assistants.length === 0 && (
                  <tr>
                    <td colSpan={4} className="py-6 text-center text-muted">No assistants configured.</td>
                  </tr>
                )}
              </tbody>
            </table>
            <PaginationBar
              page={assistantsPg.page}
              totalPages={assistantsPg.totalPages}
              totalItems={assistantsPg.totalItems}
              pageSize={assistantsPg.pageSize}
              onPageChange={assistantsPg.setPage}
              onPageSizeChange={assistantsPg.setPageSize}
            />
          </div>
        )}

        {activeTab === "sources" && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-graphite text-[11px] font-mono text-muted">
                  <th className="py-2 pr-4">ID</th>
                  <th className="py-2 pr-4">Name</th>
                  <th className="py-2 pr-4">Type</th>
                  <th className="py-2">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-graphite">
                {sourcesPg.pagedItems.map((src: any) => (
                  <tr key={src.id}>
                    <td className="py-2 pr-4 font-mono text-subtle">#{src.id}</td>
                    <td className="py-2 pr-4 font-medium">{src.name}</td>
                    <td className="py-2 pr-4 font-mono">{src.source_type}</td>
                    <td className="py-2 font-mono text-subtle">
                      {src.created_at ? new Date(src.created_at).toLocaleDateString() : "—"}
                    </td>
                  </tr>
                ))}
                {sources.length === 0 && (
                  <tr>
                    <td colSpan={4} className="py-6 text-center text-muted">No sources ingested.</td>
                  </tr>
                )}
              </tbody>
            </table>
            <PaginationBar
              page={sourcesPg.page}
              totalPages={sourcesPg.totalPages}
              totalItems={sourcesPg.totalItems}
              pageSize={sourcesPg.pageSize}
              onPageChange={sourcesPg.setPage}
              onPageSizeChange={sourcesPg.setPageSize}
            />
          </div>
        )}
      </div>
    </div>
  );
}
