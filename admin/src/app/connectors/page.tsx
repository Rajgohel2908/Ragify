"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Activity, CheckCircle2, KeyRound, Plug, Search } from "lucide-react";
import { adminApi } from "@/lib/adminApi";
import { KpiCard, PageHeader } from "@/components/PageHeader";
import { PaginationBar, usePagination } from "@/components/Pagination";
import { StatusBadge } from "@/components/StatusBadge";
import { ChartCard, StackedBarTrendChart } from "@/components/Charts";

function formatDuration(start?: string | null, end?: string | null): string {
  if (!start || !end) return "—";
  const ms = new Date(end).getTime() - new Date(start).getTime();
  if (!Number.isFinite(ms) || ms < 0) return "—";
  if (ms < 1000) return `${ms} ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

export default function ConnectorsPage() {
  const [data, setData] = useState<any>(null);
  const [tenants, setTenants] = useState<any[]>([]);
  const [tenantId, setTenantId] = useState<string>("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const tid = tenantId ? Number(tenantId) : undefined;
      const [res, tRes] = await Promise.all([
        adminApi.getConnectors(tid),
        tenants.length === 0 ? adminApi.getTenants() : Promise.resolve(null),
      ]);
      setData(res);
      if (tRes?.tenants) {
        setTenants(tRes.tenants);
      }
    } catch (e: any) {
      setError(e?.message || "Failed to load connectors");
    } finally {
      setLoading(false);
    }
  }, [tenantId, tenants.length]);

  useEffect(() => {
    load();
  }, [load]);

  const q = search.trim().toLowerCase();

  const connectors = useMemo(() => {
    const list = data?.connectors || [];
    return list.filter((c: any) => {
      if (statusFilter && (c.status || "").toLowerCase() !== statusFilter) return false;
      if (!q) return true;
      return (
        (c.name || "").toLowerCase().includes(q) ||
        (c.type || "").toLowerCase().includes(q) ||
        (c.tenant_name || "").toLowerCase().includes(q) ||
        (c.key_id || "").toLowerCase().includes(q)
      );
    });
  }, [data, q, statusFilter]);

  const syncRuns = useMemo(() => {
    const list = data?.sync_runs || [];
    if (!q) return list;
    return list.filter(
      (sr: any) =>
        String(sr.id).includes(q) ||
        String(sr.connector_id).includes(q) ||
        (sr.tenant_name || "").toLowerCase().includes(q) ||
        (sr.error || "").toLowerCase().includes(q)
    );
  }, [data, q]);

  const tenantKeys = useMemo(() => {
    const list = data?.tenant_keys || [];
    if (!q) return list;
    return list.filter(
      (tk: any) =>
        (tk.tenant_name || "").toLowerCase().includes(q) ||
        (tk.master_key_id || "").toLowerCase().includes(q)
    );
  }, [data, q]);

  const summary = useMemo(() => {
    const activeConnectors = connectors.filter((c: any) => c.status === "active").length;
    const successRuns = syncRuns.filter((sr: any) => sr.status === "success").length;
    const failedRuns = syncRuns.filter((sr: any) => sr.status === "failed").length;
    const healthPct = syncRuns.length > 0 ? Math.round((successRuns / syncRuns.length) * 100) : 100;
    return { activeConnectors, successRuns, failedRuns, healthPct };
  }, [connectors, syncRuns]);

  const connectorsPg = usePagination(connectors, 10);
  const syncsPg = usePagination(syncRuns, 10);
  const keysPg = usePagination(tenantKeys, 10);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Connectors & Syncs"
        description="External data connectors, sync execution history, and envelope-encrypted tenant keys."
        onRefresh={load}
        loading={loading}
      />

      {error && <div className="p-3 rounded-lg bg-crimson/10 border border-crimson/30 text-xs text-crimson">{error}</div>}

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          label="Connectors"
          value={loading && !data ? "..." : connectors.length}
          sub={`${summary.activeConnectors} active`}
          icon={Plug}
        />
        <KpiCard
          label="Sync Runs"
          value={loading && !data ? "..." : syncRuns.length}
          sub={`${summary.successRuns} success · ${summary.failedRuns} failed`}
          icon={Activity}
        />
        <KpiCard
          label="Sync Health"
          value={loading && !data ? "..." : `${summary.healthPct}%`}
          sub="Execution success rate"
          icon={CheckCircle2}
        />
        <KpiCard
          label="Tenant Vault Keys"
          value={loading && !data ? "..." : tenantKeys.length}
          sub="Envelope-encrypted DEKs"
          icon={KeyRound}
        />
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-3.5 h-3.5 text-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search connectors, types, master keys, or sync errors..."
            className="w-full pl-9 pr-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none focus:border-primary"
          />
        </div>
        <select
          value={tenantId}
          onChange={(e) => setTenantId(e.target.value)}
          className="px-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none"
        >
          <option value="">All Tenants</option>
          {tenants.map((t: any) => (
            <option key={t.id} value={String(t.id)}>
              {t.name} (#{t.id})
            </option>
          ))}
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none"
        >
          <option value="">All Statuses</option>
          <option value="active">Active</option>
          <option value="paused">Paused</option>
          <option value="error">Error</option>
        </select>
      </div>

      <ChartCard title="Sync Runs (Last 14 Days)" subtitle="Successful vs failed connector sync executions">
        <StackedBarTrendChart
          data={data?.sync_timeseries || []}
          bars={[
            { key: "success", name: "Success", color: "#22C55E" },
            { key: "failed", name: "Failed", color: "#EF4444" },
          ]}
        />
      </ChartCard>

      {/* Connectors Table */}
      <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
        <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
          <Plug className="w-4 h-4 text-primary" /> Connectors ({connectors.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
              <th className="py-2.5 px-4">Name</th>
              <th className="py-2.5 px-4">Tenant</th>
              <th className="py-2.5 px-4">Type</th>
              <th className="py-2.5 px-4">Schedule</th>
              <th className="py-2.5 px-4">Master Key</th>
              <th className="py-2.5 px-4">Last Sync</th>
              <th className="py-2.5 px-4">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-graphite">
            {connectorsPg.pagedItems.map((c: any) => (
              <tr key={`${c.tenant_id}-${c.id}`} className="hover:bg-slate/60 transition-colors">
                <td className="py-2.5 px-4 font-semibold text-fg">{c.name}</td>
                <td className="py-2.5 px-4">
                  <Link href={`/tenants/${c.tenant_id}`} className="text-muted hover:text-primary font-medium">
                    {c.tenant_name}
                  </Link>
                </td>
                <td className="py-2.5 px-4 font-mono">{c.type}</td>
                <td className="py-2.5 px-4 font-mono">{c.schedule || "manual"}</td>
                <td className="py-2.5 px-4 font-mono text-subtle">{c.key_id || "—"}</td>
                <td className="py-2.5 px-4 font-mono text-[11px] text-subtle">
                  {c.last_sync_at ? new Date(c.last_sync_at).toLocaleString() : "Never"}
                </td>
                <td className="py-2.5 px-4"><StatusBadge status={c.status} /></td>
              </tr>
            ))}
            {!loading && connectors.length === 0 && (
              <tr>
                <td colSpan={7} className="py-8 text-center text-muted text-xs">
                  No connectors configured.
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <PaginationBar
          page={connectorsPg.page}
          totalPages={connectorsPg.totalPages}
          totalItems={connectorsPg.totalItems}
          pageSize={connectorsPg.pageSize}
          onPageChange={connectorsPg.setPage}
          onPageSizeChange={connectorsPg.setPageSize}
        />
      </div>

      {/* Sync Execution History */}
      <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
        <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
          <Activity className="w-4 h-4 text-primary" /> Sync Execution History ({syncRuns.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
              <th className="py-2.5 px-4">Run</th>
              <th className="py-2.5 px-4">Tenant</th>
              <th className="py-2.5 px-4">Started</th>
              <th className="py-2.5 px-4">Duration</th>
              <th className="py-2.5 px-4">Stats</th>
              <th className="py-2.5 px-4">Status</th>
              <th className="py-2.5 px-4">Error</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-graphite">
            {syncsPg.pagedItems.map((sr: any) => (
              <tr key={`${sr.tenant_id}-${sr.id}`} className="hover:bg-slate/60 transition-colors">
                <td className="py-2.5 px-4 font-mono">#{sr.id} (conn #{sr.connector_id})</td>
                <td className="py-2.5 px-4">
                  <Link href={`/tenants/${sr.tenant_id}`} className="text-muted hover:text-primary font-medium">
                    {sr.tenant_name}
                  </Link>
                </td>
                <td className="py-2.5 px-4 font-mono text-[11px] text-subtle">
                  {sr.started_at ? new Date(sr.started_at).toLocaleString() : "—"}
                </td>
                <td className="py-2.5 px-4 font-mono text-[11px] text-subtle">
                  {formatDuration(sr.started_at, sr.finished_at)}
                </td>
                <td className="py-2.5 px-4 font-mono text-[11px] text-muted truncate max-w-xs">
                  {sr.stats ? JSON.stringify(sr.stats) : "—"}
                </td>
                <td className="py-2.5 px-4"><StatusBadge status={sr.status} /></td>
                <td className="py-2.5 px-4 font-mono text-crimson truncate max-w-xs" title={sr.error || ""}>
                  {sr.error || "—"}
                </td>
              </tr>
            ))}
            {!loading && syncRuns.length === 0 && (
              <tr>
                <td colSpan={7} className="py-8 text-center text-muted text-xs">
                  No sync runs recorded yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <PaginationBar
          page={syncsPg.page}
          totalPages={syncsPg.totalPages}
          totalItems={syncsPg.totalItems}
          pageSize={syncsPg.pageSize}
          onPageChange={syncsPg.setPage}
          onPageSizeChange={syncsPg.setPageSize}
        />
      </div>

      {/* Tenant Vault Keys */}
      <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
        <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
          <KeyRound className="w-4 h-4 text-primary" /> Tenant Vault Keys ({tenantKeys.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
              <th className="py-2.5 px-4">Key ID</th>
              <th className="py-2.5 px-4">Tenant</th>
              <th className="py-2.5 px-4">Master Key ID</th>
              <th className="py-2.5 px-4">Created</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-graphite">
            {keysPg.pagedItems.map((tk: any) => (
              <tr key={`${tk.tenant_id}-${tk.id}`} className="hover:bg-slate/60 transition-colors">
                <td className="py-2.5 px-4 font-mono text-subtle">#{tk.id}</td>
                <td className="py-2.5 px-4">
                  <Link href={`/tenants/${tk.tenant_id}`} className="text-muted hover:text-primary font-medium">
                    {tk.tenant_name}
                  </Link>
                </td>
                <td className="py-2.5 px-4 font-mono">{tk.master_key_id}</td>
                <td className="py-2.5 px-4 font-mono text-[11px] text-subtle">
                  {tk.created_at ? new Date(tk.created_at).toLocaleString() : "—"}
                </td>
              </tr>
            ))}
            {!loading && tenantKeys.length === 0 && (
              <tr>
                <td colSpan={4} className="py-8 text-center text-muted text-xs">
                  No tenant vault keys provisioned yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <PaginationBar
          page={keysPg.page}
          totalPages={keysPg.totalPages}
          totalItems={keysPg.totalItems}
          pageSize={keysPg.pageSize}
          onPageChange={keysPg.setPage}
          onPageSizeChange={keysPg.setPageSize}
        />
      </div>
    </div>
  );
}
