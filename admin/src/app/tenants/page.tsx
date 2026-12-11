"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Building2, Database, MessageSquareText, Plus, Search, Trash2, Users } from "lucide-react";
import { adminApi } from "@/lib/adminApi";
import { KpiCard, PageHeader } from "@/components/PageHeader";
import { PaginationBar, usePagination } from "@/components/Pagination";
import { StatusBadge } from "@/components/StatusBadge";
import { usePopup } from "@/components/PopupProvider";

const PLAN_DEFAULT_LIMITS: Record<string, Record<string, number>> = {
  free: { max_users: 10, max_assistants: 5, max_spaces: 10, max_documents: 1000 },
  pro: { max_users: 50, max_assistants: 25, max_spaces: 50, max_documents: 10000 },
  enterprise: { max_users: 500, max_assistants: 100, max_spaces: 200, max_documents: 100000 },
};

function QuotaBar({ used, max }: { used: number; max?: number }) {
  if (!max || max <= 0) {
    return <span className="font-mono text-fg">{used} / ∞</span>;
  }
  const pct = Math.min(100, Math.round((used / max) * 100));
  const barColor = pct >= 100 ? "bg-crimson" : pct >= 80 ? "bg-amber" : "bg-primary";
  return (
    <div className="space-y-1 min-w-[90px]">
      <div className="flex items-center justify-between text-[11px] font-mono">
        <span className="text-fg">{used} / {max}</span>
        <span className="text-subtle">{pct}%</span>
      </div>
      <div className="h-1.5 rounded-full bg-slate overflow-hidden">
        <div className={`h-full rounded-full ${barColor}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export default function TenantsPage() {
  const { confirm, notify } = usePopup();
  const [tenants, setTenants] = useState<any[]>([]);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [planFilter, setPlanFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState("");
  const [newSlug, setNewSlug] = useState("");
  const [newPlan, setNewPlan] = useState("free");
  const [creating, setCreating] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminApi.getTenants(search, statusFilter);
      setTenants(res.tenants || []);
    } catch (e: any) {
      setError(e?.message || "Failed to load tenants");
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter]);

  useEffect(() => {
    load();
  }, [load]);

  const filteredTenants = useMemo(() => {
    if (!planFilter) return tenants;
    return tenants.filter((t) => (t.plan || "").toLowerCase() === planFilter);
  }, [tenants, planFilter]);

  const tenantsPg = usePagination(filteredTenants, 10);

  const summary = useMemo(() => {
    const active = filteredTenants.filter((t) => t.status === "active").length;
    const suspended = filteredTenants.length - active;
    const totalUsers = filteredTenants.reduce((acc, t) => acc + (t.usage?.users ?? 0), 0);
    const totalDocs = filteredTenants.reduce((acc, t) => acc + (t.usage?.documents ?? 0), 0);
    const totalQueries = filteredTenants.reduce((acc, t) => acc + (t.usage?.queries ?? 0), 0);
    return { active, suspended, totalUsers, totalDocs, totalQueries };
  }, [filteredTenants]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setCreating(true);
    setError(null);
    try {
      const created = await adminApi.createTenant({
        name: newName.trim(),
        slug: newSlug.trim() || undefined,
        plan: newPlan,
        limits: PLAN_DEFAULT_LIMITS[newPlan] || PLAN_DEFAULT_LIMITS.free,
      });
      notify(`Tenant "${created.name}" created on ${created.plan} plan.`, "success");
      setNewName("");
      setNewSlug("");
      setNewPlan("free");
      setShowCreate(false);
      load();
    } catch (err: any) {
      const msg = err?.message || "Failed to create tenant";
      setError(msg);
      notify(msg, "error");
    } finally {
      setCreating(false);
    }
  }

  async function toggleStatus(t: any) {
    const next = t.status === "active" ? "suspended" : "active";
    if (next === "suspended") {
      const ok = await confirm({
        title: "Suspend Tenant",
        message: `Suspend "${t.name}" (#${t.id})? Users in this workspace will be blocked from querying until reactivated.`,
        confirmLabel: "Suspend",
        variant: "danger",
      });
      if (!ok) return;
    }
    try {
      await adminApi.patchTenant(t.id, { status: next });
      notify(`Tenant "${t.name}" is now ${next}.`, "success");
      load();
    } catch (err: any) {
      const msg = err?.message || "Failed to update tenant status";
      setError(msg);
      notify(msg, "error");
    }
  }

  async function handleDelete(t: any) {
    const ok = await confirm({
      title: "Delete Tenant",
      message: `Delete tenant "${t.name}" (id=${t.id})? This cascades all tenant data and cannot be undone.`,
      confirmLabel: "Delete Tenant",
      variant: "danger",
    });
    if (!ok) return;
    try {
      await adminApi.deleteTenant(t.id);
      notify(`Tenant "${t.name}" deleted.`, "success");
      load();
    } catch (err: any) {
      const msg = err?.message || "Delete failed";
      setError(msg);
      notify(msg, "error");
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Tenants & Quotas"
        description="Manage workspace tenants, subscription plans, resource quotas, and account status."
        onRefresh={load}
        loading={loading}
        actions={
          <button
            onClick={() => setShowCreate((v) => !v)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary hover:bg-primary-hover text-primary-foreground text-xs font-semibold transition-colors"
          >
            <Plus className="w-3.5 h-3.5" />
            New Tenant
          </button>
        }
      />

      {error && <div className="p-3 rounded-lg bg-crimson/10 border border-crimson/30 text-xs text-crimson">{error}</div>}

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          label="Visible Tenants"
          value={loading && tenants.length === 0 ? "..." : filteredTenants.length}
          sub={`${summary.active} active · ${summary.suspended} suspended`}
          icon={Building2}
        />
        <KpiCard
          label="Workspace Members"
          value={loading && tenants.length === 0 ? "..." : summary.totalUsers}
          sub="Across listed tenants"
          icon={Users}
        />
        <KpiCard
          label="Indexed Documents"
          value={loading && tenants.length === 0 ? "..." : summary.totalDocs}
          sub="Across listed tenants"
          icon={Database}
        />
        <KpiCard
          label="Total Queries"
          value={loading && tenants.length === 0 ? "..." : summary.totalQueries}
          sub="Cumulative workspace queries"
          icon={MessageSquareText}
        />
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-3.5 h-3.5 text-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by tenant name or slug..."
            className="w-full pl-9 pr-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none focus:border-primary"
          />
        </div>
        <select
          value={planFilter}
          onChange={(e) => setPlanFilter(e.target.value)}
          className="px-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none"
        >
          <option value="">All Plans</option>
          <option value="free">free</option>
          <option value="pro">pro</option>
          <option value="enterprise">enterprise</option>
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none"
        >
          <option value="">All Statuses</option>
          <option value="active">Active</option>
          <option value="suspended">Suspended</option>
        </select>
      </div>

      {showCreate && (
        <form onSubmit={handleCreate} className="bg-card border border-primary/40 rounded-card p-4 flex flex-wrap items-end gap-3">
          <div className="flex-1 min-w-[180px]">
            <label className="block text-[11px] text-muted mb-1">Tenant Name *</label>
            <input
              required
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Acme Corp"
              className="w-full px-3 py-1.5 rounded-lg bg-input border border-graphite text-xs text-fg outline-none focus:border-primary"
            />
          </div>
          <div className="min-w-[160px]">
            <label className="block text-[11px] text-muted mb-1">Slug (optional)</label>
            <input
              value={newSlug}
              onChange={(e) => setNewSlug(e.target.value)}
              placeholder="acme-corp"
              className="w-full px-3 py-1.5 rounded-lg bg-input border border-graphite text-xs font-mono text-fg outline-none focus:border-primary"
            />
          </div>
          <div>
            <label className="block text-[11px] text-muted mb-1">Plan</label>
            <select
              value={newPlan}
              onChange={(e) => setNewPlan(e.target.value)}
              className="px-3 py-1.5 rounded-lg bg-input border border-graphite text-xs text-fg outline-none"
            >
              <option value="free">free (10 users / 1k docs)</option>
              <option value="pro">pro (50 users / 10k docs)</option>
              <option value="enterprise">enterprise (500 users / 100k docs)</option>
            </select>
          </div>
          <button
            type="submit"
            disabled={creating}
            className="px-4 py-1.5 rounded-lg bg-primary hover:bg-primary-hover disabled:opacity-60 text-primary-foreground text-xs font-semibold"
          >
            {creating ? "Creating..." : "Create"}
          </button>
          <button
            type="button"
            onClick={() => setShowCreate(false)}
            className="px-3 py-1.5 rounded-lg border border-graphite text-xs text-muted hover:text-fg"
          >
            Cancel
          </button>
        </form>
      )}

      <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
              <th className="py-3 px-4">Tenant</th>
              <th className="py-3 px-4">Plan</th>
              <th className="py-3 px-4">Status</th>
              <th className="py-3 px-4">Users</th>
              <th className="py-3 px-4">Docs / Sources</th>
              <th className="py-3 px-4">Assistants</th>
              <th className="py-3 px-4">Queries</th>
              <th className="py-3 px-4 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-graphite text-xs">
            {tenantsPg.pagedItems.map((t) => (
              <tr key={t.id} className="hover:bg-slate/60 transition-colors">
                <td className="py-3 px-4">
                  <Link href={`/tenants/${t.id}`} className="font-semibold text-fg hover:text-primary">
                    {t.name}
                  </Link>
                  <div className="text-[11px] font-mono text-subtle">{t.slug} · #{t.id}</div>
                </td>
                <td className="py-3 px-4">
                  <span className="px-2 py-0.5 rounded bg-slate border border-graphite font-mono text-[11px] text-fg">
                    {t.plan}
                  </span>
                </td>
                <td className="py-3 px-4"><StatusBadge status={t.status} /></td>
                <td className="py-3 px-4">
                  <QuotaBar used={t.usage?.users ?? 0} max={t.limits?.max_users} />
                </td>
                <td className="py-3 px-4 font-mono">
                  {t.usage?.documents ?? 0} <span className="text-subtle">({t.usage?.sources ?? 0} src)</span>
                </td>
                <td className="py-3 px-4">
                  <QuotaBar used={t.usage?.assistants ?? 0} max={t.limits?.max_assistants} />
                </td>
                <td className="py-3 px-4 font-mono">{t.usage?.queries ?? 0}</td>
                <td className="py-3 px-4 text-right space-x-2 whitespace-nowrap">
                  <Link href={`/tenants/${t.id}`} className="px-2.5 py-1 rounded border border-graphite hover:bg-elevated text-[11px]">
                    Inspect
                  </Link>
                  <button
                    onClick={() => toggleStatus(t)}
                    className="px-2.5 py-1 rounded border border-graphite hover:bg-elevated text-[11px]"
                  >
                    {t.status === "active" ? "Suspend" : "Activate"}
                  </button>
                  {t.id !== 1 && (
                    <button
                      onClick={() => handleDelete(t)}
                      className="p-1 rounded border border-graphite hover:border-crimson text-crimson align-middle"
                      title="Delete tenant"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {!loading && filteredTenants.length === 0 && (
              <tr>
                <td colSpan={8} className="py-8 text-center text-muted text-xs">
                  No tenants match the current filters.
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <PaginationBar
          page={tenantsPg.page}
          totalPages={tenantsPg.totalPages}
          totalItems={tenantsPg.totalItems}
          pageSize={tenantsPg.pageSize}
          onPageChange={tenantsPg.setPage}
          onPageSizeChange={tenantsPg.setPageSize}
        />
      </div>
    </div>
  );
}
