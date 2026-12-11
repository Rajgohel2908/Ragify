"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowUpRight,
  Bot,
  Building2,
  CheckCircle2,
  Database,
  MessageSquareText,
  Radio,
  ThumbsUp,
  Users,
} from "lucide-react";
import { adminApi } from "@/lib/adminApi";
import { KpiCard, PageHeader } from "@/components/PageHeader";
import { PaginationBar, usePagination } from "@/components/Pagination";
import { StatusBadge } from "@/components/StatusBadge";
import {
  ChartCard,
  QueriesLatencyChart,
  RouteDonutChart,
  StackedBarTrendChart,
} from "@/components/Charts";

export default function AdminOverviewPage() {
  const [days, setDays] = useState(30);
  const [tenantId, setTenantId] = useState<number | undefined>(undefined);
  const [autoRefresh, setAutoRefresh] = useState(false);
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminApi.getOverview(days, tenantId);
      setData(res);
    } catch (e: any) {
      setError(e?.message || "Failed to load overview");
    } finally {
      setLoading(false);
    }
  }, [days, tenantId]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!autoRefresh) return;
    const id = setInterval(load, 30000);
    return () => clearInterval(id);
  }, [autoRefresh, load]);

  const kpis = data?.kpis || {};
  const alerts: any[] = data?.recent_alerts || [];
  const topTenants: any[] = data?.top_tenants || [];
  const tenantsFilter: any[] = data?.tenants_filter || [];
  const topTenantsPg = usePagination(topTenants, 5);
  const alertsPg = usePagination(data?.recent_alerts || [], 5);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Platform Overview"
        description="Cross-tenant telemetry, query performance, ingestion volume, and operational health."
        onRefresh={load}
        loading={loading}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={tenantId ?? ""}
              onChange={(e) => setTenantId(e.target.value ? Number(e.target.value) : undefined)}
              className="px-3 py-1.5 rounded-lg border border-graphite bg-card text-xs text-fg outline-none"
            >
              <option value="">All Tenants</option>
              {tenantsFilter.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>

            <select
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className="px-3 py-1.5 rounded-lg border border-graphite bg-card text-xs text-fg outline-none"
            >
              <option value={7}>Last 7 days</option>
              <option value={14}>Last 14 days</option>
              <option value={30}>Last 30 days</option>
              <option value={90}>Last 90 days</option>
            </select>

            <button
              type="button"
              onClick={() => setAutoRefresh((v) => !v)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs transition-colors ${
                autoRefresh
                  ? "border-emerald/40 bg-emerald/10 text-emerald"
                  : "border-graphite bg-card text-muted hover:text-fg"
              }`}
              title="Toggle 30s live polling"
            >
              <Radio className={`w-3.5 h-3.5 ${autoRefresh ? "animate-pulse" : ""}`} />
              {autoRefresh ? "Live 30s" : "Live Off"}
            </button>
          </div>
        }
      />

      {error && (
        <div className="p-3 rounded-lg bg-crimson/10 border border-crimson/30 text-xs text-crimson">
          {error}
        </div>
      )}

      {(kpis.llm_errors > 0 || alerts.length > 0) && (
        <div className="p-3.5 rounded-card bg-amber/10 border border-amber/30 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-2 text-amber">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>
              <strong>Attention:</strong>{" "}
              {kpis.llm_errors > 0 ? `${kpis.llm_errors} LLM error(s) recorded` : ""}{" "}
              {kpis.llm_errors > 0 && alerts.length > 0 ? "· " : ""}
              {alerts.length > 0 ? `${alerts.length} failed pipeline/sync run(s)` : ""}
            </span>
          </div>
          <div className="flex items-center gap-3 font-mono text-[11px]">
            {kpis.llm_errors > 0 && (
              <Link href="/system" className="text-primary hover:underline">
                Check LLM Settings →
              </Link>
            )}
            <Link href="/queries" className="text-fg hover:underline">
              Inspect Queries →
            </Link>
          </div>
        </div>
      )}

      {/* KPI Grid */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
        <KpiCard
          label="Tenants"
          value={loading && !data ? "..." : (kpis.total_tenants ?? 0)}
          sub={`${kpis.active_tenants ?? 0} active workspaces`}
          icon={Building2}
          href="/tenants"
        />
        <KpiCard
          label="Users"
          value={loading && !data ? "..." : (kpis.total_users ?? 0)}
          sub={`${kpis.active_users ?? 0} active accounts`}
          icon={Users}
          href="/users"
        />
        <KpiCard
          label="Knowledge Base"
          value={loading && !data ? "..." : (kpis.total_sources ?? 0)}
          sub={`${kpis.total_documents ?? 0} docs · ${kpis.total_chunks ?? 0} chunks`}
          icon={Database}
          href="/knowledge"
        />
        <KpiCard
          label="Total Queries"
          value={loading && !data ? "..." : (kpis.total_queries ?? 0)}
          sub={`${kpis.queries_24h ?? 0} in last 24h`}
          icon={MessageSquareText}
          href="/queries"
        />
        <KpiCard
          label="Latency (Avg / p95)"
          value={loading && !data ? "..." : `${kpis.avg_latency_ms ?? 0} ms`}
          sub={`p95: ${kpis.p95_latency_ms ?? 0} ms · Refusal: ${kpis.refusal_rate ?? 0}%`}
          icon={Bot}
          href="/queries"
        />
        <KpiCard
          label="CSAT & Health"
          value={loading && !data ? "..." : `${kpis.csat_rate ?? 100}%`}
          sub={`${kpis.total_assistants ?? 0} bots · ${kpis.llm_errors ?? 0} LLM errs`}
          icon={ThumbsUp}
          href="/queries"
        />
      </div>

      {/* Charts Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <ChartCard
          title="Queries & Average Latency"
          subtitle={`Daily query volume vs end-to-end latency (${days}d)`}
        >
          <QueriesLatencyChart data={data?.queries_timeseries || []} />
        </ChartCard>

        <ChartCard
          title="Query Route Distribution"
          subtitle="Structured, exact, complex, and semantic routing split"
        >
          <RouteDonutChart data={data?.route_distribution || []} />
        </ChartCard>

        <ChartCard
          title="Ingestion Volume"
          subtitle={`Sources and documents ingested per day (${days}d)`}
        >
          <StackedBarTrendChart
            data={data?.ingestion_timeseries || []}
            bars={[
              { key: "sources", name: "Sources", color: "#8F2948" },
              { key: "documents", name: "Documents", color: "#D98BA1" },
            ]}
          />
        </ChartCard>

        <ChartCard
          title="User Feedback Sentiment"
          subtitle={`Thumbs up vs thumbs down responses (${days}d)`}
        >
          <StackedBarTrendChart
            data={data?.feedback_timeseries || []}
            bars={[
              { key: "up", name: "Positive", color: "#22C55E" },
              { key: "down", name: "Negative", color: "#EF4444" },
            ]}
          />
        </ChartCard>
      </div>

      {/* Operational Tables */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-card border border-graphite rounded-card overflow-hidden shadow-card">
          <div className="px-5 py-3.5 border-b border-graphite flex items-center justify-between">
            <h3 className="font-heading font-semibold text-sm text-fg">Top Active Workspaces</h3>
            <Link href="/tenants" className="text-[11px] font-mono text-primary hover:underline flex items-center gap-1">
              Manage All <ArrowUpRight className="w-3 h-3" />
            </Link>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-graphite text-[11px] font-mono text-muted">
                  <th className="py-2.5 px-4">Workspace</th>
                  <th className="py-2.5 px-4">Plan</th>
                  <th className="py-2.5 px-4">Sources</th>
                  <th className="py-2.5 px-4">Queries</th>
                  <th className="py-2.5 px-4">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-graphite">
                {topTenantsPg.pagedItems.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-6 text-center text-muted">
                      No workspaces found.
                    </td>
                  </tr>
                ) : (
                  topTenantsPg.pagedItems.map((t) => (
                    <tr key={t.id} className="hover:bg-slate/60">
                      <td className="py-2.5 px-4 font-semibold">
                        <Link href={`/tenants/${t.id}`} className="hover:text-primary">
                          {t.name}
                        </Link>
                      </td>
                      <td className="py-2.5 px-4 font-mono">{t.plan}</td>
                      <td className="py-2.5 px-4 font-mono">{t.sources}</td>
                      <td className="py-2.5 px-4 font-mono">{t.queries}</td>
                      <td className="py-2.5 px-4">
                        <StatusBadge status={t.status} />
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          <PaginationBar
            page={topTenantsPg.page}
            totalPages={topTenantsPg.totalPages}
            totalItems={topTenantsPg.totalItems}
            pageSize={topTenantsPg.pageSize}
            onPageChange={topTenantsPg.setPage}
            onPageSizeChange={topTenantsPg.setPageSize}
            pageSizeOptions={[5, 10, 25]}
          />
        </div>

        <div className="bg-card border border-graphite rounded-card overflow-hidden shadow-card">
          <div className="px-5 py-3.5 border-b border-graphite flex items-center justify-between">
            <h3 className="font-heading font-semibold text-sm text-fg">Recent Operational Alerts</h3>
            <Link href="/audit" className="text-[11px] font-mono text-primary hover:underline flex items-center gap-1">
              Audit Logs <ArrowUpRight className="w-3 h-3" />
            </Link>
          </div>
          <div className="p-4 space-y-2.5">
            {alertsPg.pagedItems.length === 0 ? (
              <div className="py-8 text-center text-xs text-muted flex flex-col items-center gap-2">
                <CheckCircle2 className="w-6 h-6 text-emerald" />
                <span>All indexing and connector sync pipelines are healthy.</span>
              </div>
            ) : (
              alertsPg.pagedItems.map((a: any, idx: number) => (
                <Link
                  key={idx}
                  href={a.href || "/"}
                  className="block p-3 rounded-lg bg-slate border border-graphite hover:border-primary/40 transition-colors"
                >
                  <div className="flex items-center justify-between text-[11px] font-mono">
                    <span className="text-crimson uppercase">{a.type}</span>
                    <span className="text-subtle">{a.tenant_name}</span>
                  </div>
                  <p className="text-xs text-fg mt-1 truncate">{a.message}</p>
                </Link>
              ))
            )}
          </div>
          <PaginationBar
            page={alertsPg.page}
            totalPages={alertsPg.totalPages}
            totalItems={alertsPg.totalItems}
            pageSize={alertsPg.pageSize}
            onPageChange={alertsPg.setPage}
            onPageSizeChange={alertsPg.setPageSize}
            pageSizeOptions={[5, 10, 25]}
          />
        </div>
      </div>
    </div>
  );
}
