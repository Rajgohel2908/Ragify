"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Activity, Database, FileText, Layers, Search } from "lucide-react";
import { adminApi } from "@/lib/adminApi";
import { KpiCard, PageHeader } from "@/components/PageHeader";
import { PaginationBar, usePagination } from "@/components/Pagination";
import { StatusBadge } from "@/components/StatusBadge";
import { CategoryBarChart, ChartCard } from "@/components/Charts";

function formatDuration(start?: string | null, end?: string | null): string {
  if (!start || !end) return "—";
  const ms = new Date(end).getTime() - new Date(start).getTime();
  if (!Number.isFinite(ms) || ms < 0) return "—";
  if (ms < 1000) return `${ms} ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

export default function KnowledgePage() {
  const [data, setData] = useState<any>(null);
  const [tenants, setTenants] = useState<any[]>([]);
  const [tenantId, setTenantId] = useState<string>("");
  const [search, setSearch] = useState("");
  const [runStatus, setRunStatus] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const tid = tenantId ? Number(tenantId) : undefined;
      const [res, tRes] = await Promise.all([
        adminApi.getKnowledge(tid),
        tenants.length === 0 ? adminApi.getTenants() : Promise.resolve(null),
      ]);
      setData(res);
      if (tRes?.tenants) {
        setTenants(tRes.tenants);
      }
    } catch (e: any) {
      setError(e?.message || "Failed to load knowledge monitor");
    } finally {
      setLoading(false);
    }
  }, [tenantId, tenants.length]);

  useEffect(() => {
    load();
  }, [load]);

  const q = search.trim().toLowerCase();

  const sources = useMemo(() => {
    const list = data?.sources || [];
    if (!q) return list;
    return list.filter(
      (s: any) =>
        (s.name || "").toLowerCase().includes(q) ||
        (s.source_type || "").toLowerCase().includes(q) ||
        (s.tenant_name || "").toLowerCase().includes(q)
    );
  }, [data, q]);

  const indexRuns = useMemo(() => {
    const list = data?.index_runs || [];
    return list.filter((r: any) => {
      if (runStatus && (r.status || "").toLowerCase() !== runStatus) return false;
      if (!q) return true;
      return (
        String(r.id).includes(q) ||
        String(r.source_id).includes(q) ||
        (r.embed_model || "").toLowerCase().includes(q) ||
        (r.tenant_name || "").toLowerCase().includes(q) ||
        (r.error || "").toLowerCase().includes(q)
      );
    });
  }, [data, q, runStatus]);

  const summary = useMemo(() => {
    const totalDocs = sources.reduce((acc: number, s: any) => acc + (s.documents || 0), 0);
    const totalChunks = sources.reduce((acc: number, s: any) => acc + (s.chunks || 0), 0);
    const allRuns = data?.index_runs || [];
    const failedRuns = allRuns.filter((r: any) => r.status === "failed").length;
    const completedRuns = allRuns.filter((r: any) => r.status === "completed").length;
    const healthPct = allRuns.length > 0 ? Math.round((completedRuns / allRuns.length) * 100) : 100;
    return { totalDocs, totalChunks, failedRuns, healthPct, totalRuns: allRuns.length };
  }, [sources, data]);

  const sourcesPg = usePagination(sources, 10);
  const runsPg = usePagination(indexRuns, 10);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Knowledge & Indexing Monitor"
        description="Cross-tenant sources, document/chunk counts, and vector index run health."
        onRefresh={load}
        loading={loading}
      />

      {error && <div className="p-3 rounded-lg bg-crimson/10 border border-crimson/30 text-xs text-crimson">{error}</div>}

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          label="Sources"
          value={loading && !data ? "..." : sources.length}
          sub={`${(data?.format_breakdown || []).length} source types`}
          icon={Database}
        />
        <KpiCard
          label="Documents"
          value={loading && !data ? "..." : summary.totalDocs}
          sub="Across listed sources"
          icon={FileText}
        />
        <KpiCard
          label="Vector Chunks"
          value={loading && !data ? "..." : summary.totalChunks}
          sub="Indexed embeddings"
          icon={Layers}
        />
        <KpiCard
          label="Index Run Health"
          value={loading && !data ? "..." : `${summary.healthPct}%`}
          sub={`${summary.totalRuns} runs · ${summary.failedRuns} failed`}
          icon={Activity}
        />
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-3.5 h-3.5 text-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search sources, embed models, run IDs, or errors..."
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
          value={runStatus}
          onChange={(e) => setRunStatus(e.target.value)}
          className="px-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none"
        >
          <option value="">All Run Statuses</option>
          <option value="completed">Completed</option>
          <option value="running">Running</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <ChartCard title="Sources by Type" subtitle="File vs web vs database ingestion distribution">
          <CategoryBarChart data={data?.format_breakdown || []} xKey="format" yKey="count" name="Sources" />
        </ChartCard>
        <ChartCard title="Index Runs by Status" subtitle="Completed vs running vs failed index runs">
          <CategoryBarChart data={data?.run_status_breakdown || []} xKey="status" yKey="count" name="Index Runs" color="#C05272" />
        </ChartCard>
      </div>

      {/* Sources Table */}
      <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
        <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
          <Database className="w-4 h-4 text-primary" /> Sources ({sources.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
              <th className="py-2.5 px-4">ID</th>
              <th className="py-2.5 px-4">Name</th>
              <th className="py-2.5 px-4">Type</th>
              <th className="py-2.5 px-4">Tenant</th>
              <th className="py-2.5 px-4">Docs</th>
              <th className="py-2.5 px-4">Chunks</th>
              <th className="py-2.5 px-4">Created</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-graphite">
            {sourcesPg.pagedItems.map((s: any) => (
              <tr key={`${s.tenant_id}-${s.id}`} className="hover:bg-slate/60 transition-colors">
                <td className="py-2.5 px-4 font-mono text-subtle">#{s.id}</td>
                <td className="py-2.5 px-4 font-semibold text-fg">{s.name}</td>
                <td className="py-2.5 px-4">
                  <span className="px-2 py-0.5 rounded bg-slate border border-graphite font-mono text-[11px]">
                    {s.source_type}
                  </span>
                </td>
                <td className="py-2.5 px-4">
                  <Link href={`/tenants/${s.tenant_id}`} className="text-muted hover:text-primary font-medium">
                    {s.tenant_name}
                  </Link>
                </td>
                <td className="py-2.5 px-4 font-mono">{s.documents}</td>
                <td className="py-2.5 px-4 font-mono">{s.chunks}</td>
                <td className="py-2.5 px-4 font-mono text-[11px] text-subtle">
                  {s.created_at ? new Date(s.created_at).toLocaleDateString() : "—"}
                </td>
              </tr>
            ))}
            {!loading && sources.length === 0 && (
              <tr>
                <td colSpan={7} className="py-8 text-center text-muted text-xs">
                  No sources match the current filters.
                </td>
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

      {/* Recent Index Runs Table */}
      <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
        <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
          <Activity className="w-4 h-4 text-primary" /> Recent Index Runs ({indexRuns.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
              <th className="py-2.5 px-4">Run</th>
              <th className="py-2.5 px-4">Tenant</th>
              <th className="py-2.5 px-4">Embed Model</th>
              <th className="py-2.5 px-4">Chunks</th>
              <th className="py-2.5 px-4">Duration</th>
              <th className="py-2.5 px-4">Status</th>
              <th className="py-2.5 px-4">Error</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-graphite">
            {runsPg.pagedItems.map((r: any) => (
              <tr key={`${r.tenant_id}-${r.id}`} className="hover:bg-slate/60 transition-colors">
                <td className="py-2.5 px-4 font-mono">#{r.id} (src #{r.source_id})</td>
                <td className="py-2.5 px-4">
                  <Link href={`/tenants/${r.tenant_id}`} className="text-muted hover:text-primary font-medium">
                    {r.tenant_name}
                  </Link>
                </td>
                <td className="py-2.5 px-4 font-mono">{r.embed_model}</td>
                <td className="py-2.5 px-4 font-mono">{r.chunk_count}</td>
                <td className="py-2.5 px-4 font-mono text-[11px] text-subtle">
                  {formatDuration(r.created_at, r.finished_at)}
                </td>
                <td className="py-2.5 px-4"><StatusBadge status={r.status} /></td>
                <td className="py-2.5 px-4 font-mono text-crimson truncate max-w-xs" title={r.error || ""}>
                  {r.error || "—"}
                </td>
              </tr>
            ))}
            {!loading && indexRuns.length === 0 && (
              <tr>
                <td colSpan={7} className="py-8 text-center text-muted text-xs">
                  No index runs match the current filters.
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <PaginationBar
          page={runsPg.page}
          totalPages={runsPg.totalPages}
          totalItems={runsPg.totalItems}
          pageSize={runsPg.pageSize}
          onPageChange={runsPg.setPage}
          onPageSizeChange={runsPg.setPageSize}
        />
      </div>
    </div>
  );
}
