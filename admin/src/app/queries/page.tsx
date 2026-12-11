"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Clock, FlaskConical, MessageSquareText, Search, Stethoscope, ThumbsUp } from "lucide-react";
import { adminApi } from "@/lib/adminApi";
import { KpiCard, PageHeader } from "@/components/PageHeader";
import { PaginationBar, usePagination } from "@/components/Pagination";
import { StatusBadge } from "@/components/StatusBadge";
import { CategoryBarChart, ChartCard, RouteDonutChart } from "@/components/Charts";

export default function QueriesPage() {
  const [data, setData] = useState<any>(null);
  const [tenants, setTenants] = useState<any[]>([]);
  const [tenantId, setTenantId] = useState<string>("");
  const [limit, setLimit] = useState<number>(60);
  const [search, setSearch] = useState("");
  const [routeFilter, setRouteFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const tid = tenantId ? Number(tenantId) : undefined;
      const [res, tRes] = await Promise.all([
        adminApi.getQueries(limit, tid),
        tenants.length === 0 ? adminApi.getTenants() : Promise.resolve(null),
      ]);
      setData(res);
      if (tRes?.tenants) {
        setTenants(tRes.tenants);
      }
    } catch (e: any) {
      setError(e?.message || "Failed to load queries");
    } finally {
      setLoading(false);
    }
  }, [limit, tenantId, tenants.length]);

  useEffect(() => {
    load();
  }, [load]);

  const qText = search.trim().toLowerCase();

  const queries = useMemo(() => {
    const list = data?.queries || [];
    return list.filter((q: any) => {
      if (routeFilter && (q.route || "").toLowerCase() !== routeFilter) return false;
      if (statusFilter && (q.status || "").toLowerCase() !== statusFilter) return false;
      if (!qText) return true;
      return (
        (q.question || "").toLowerCase().includes(qText) ||
        (q.tenant_name || "").toLowerCase().includes(qText) ||
        (q.route || "").toLowerCase().includes(qText) ||
        (q.answer_type || "").toLowerCase().includes(qText)
      );
    });
  }, [data, qText, routeFilter, statusFilter]);

  const feedback = useMemo(() => {
    const list = data?.feedback || [];
    if (!qText) return list;
    return list.filter(
      (f: any) =>
        (f.tenant_name || "").toLowerCase().includes(qText) ||
        (f.reason || "").toLowerCase().includes(qText) ||
        (f.comment || "").toLowerCase().includes(qText)
    );
  }, [data, qText]);

  const evalRuns = data?.eval_runs || [];
  const doctorReports = data?.doctor_reports || [];

  const queriesPg = usePagination(queries, 10);
  const feedbackPg = usePagination(feedback, 10);
  const evalPg = usePagination(evalRuns, 10);
  const doctorPg = usePagination(doctorReports, 10);

  const summary = useMemo(() => {
    const latencies = queries
      .map((q: any) => Number(q.latency_ms))
      .filter((v: number) => Number.isFinite(v) && v > 0)
      .sort((a: number, b: number) => a - b);
    const avgLatency =
      latencies.length > 0 ? Math.round(latencies.reduce((a: number, b: number) => a + b, 0) / latencies.length) : 0;
    const p95Latency =
      latencies.length > 0 ? Math.round(latencies[Math.min(latencies.length - 1, Math.floor(latencies.length * 0.95))]) : 0;

    const upCount = feedback.filter((f: any) => f.rating === "up" || f.rating === "positive").length;
    const csat = feedback.length > 0 ? Math.round((upCount / feedback.length) * 100) : 100;

    const routeCounts: Record<string, number> = {};
    for (const q of queries) {
      const r = q.route || "semantic";
      routeCounts[r] = (routeCounts[r] || 0) + 1;
    }
    const routeBreakdown = Object.entries(routeCounts).map(([route, count]) => ({ route, count }));

    return { avgLatency, p95Latency, csat, upCount, routeBreakdown };
  }, [queries, feedback]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Queries, Feedback & Quality"
        description="Live query log, end-user feedback, evaluation runs, and RAG Doctor reports."
        onRefresh={load}
        loading={loading}
      />

      {error && <div className="p-3 rounded-lg bg-crimson/10 border border-crimson/30 text-xs text-crimson">{error}</div>}

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          label="Queries Loaded"
          value={loading && !data ? "..." : queries.length}
          sub={`Showing up to ${limit} latest`}
          icon={MessageSquareText}
        />
        <KpiCard
          label="Latency (Avg / p95)"
          value={loading && !data ? "..." : `${summary.avgLatency} ms`}
          sub={`p95: ${summary.p95Latency} ms`}
          icon={Clock}
        />
        <KpiCard
          label="User CSAT"
          value={loading && !data ? "..." : `${summary.csat}%`}
          sub={`${summary.upCount} positive of ${feedback.length} ratings`}
          icon={ThumbsUp}
        />
        <KpiCard
          label="Eval & Doctor"
          value={loading && !data ? "..." : evalRuns.length}
          sub={`${doctorReports.length} doctor reports`}
          icon={FlaskConical}
        />
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-3.5 h-3.5 text-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search questions, feedback comments, or tenants..."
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
          value={routeFilter}
          onChange={(e) => setRouteFilter(e.target.value)}
          className="px-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none"
        >
          <option value="">All Routes</option>
          <option value="semantic">semantic</option>
          <option value="structured">structured</option>
          <option value="exact">exact</option>
          <option value="complex">complex</option>
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none"
        >
          <option value="">All Statuses</option>
          <option value="completed">completed</option>
          <option value="insufficient_evidence">insufficient_evidence</option>
          <option value="llm_error">llm_error</option>
          <option value="failed">failed</option>
        </select>
        <select
          value={limit}
          onChange={(e) => setLimit(Number(e.target.value))}
          className="px-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none font-mono"
        >
          <option value={50}>50 rows</option>
          <option value={100}>100 rows</option>
          <option value={200}>200 rows</option>
        </select>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <ChartCard title="Answer Type Distribution" subtitle="Generated vs structured vs insufficient_evidence responses">
          <CategoryBarChart data={data?.answer_type_breakdown || []} xKey="type" yKey="count" name="Queries" />
        </ChartCard>
        <ChartCard title="Query Route Split" subtitle="Filtered query routing distribution">
          <RouteDonutChart data={summary.routeBreakdown} />
        </ChartCard>
      </div>

      {/* Recent Queries Table */}
      <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
        <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
          <MessageSquareText className="w-4 h-4 text-primary" /> Recent Queries ({queries.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
              <th className="py-2.5 px-4">Tenant</th>
              <th className="py-2.5 px-4">Question</th>
              <th className="py-2.5 px-4">Route</th>
              <th className="py-2.5 px-4">Answer Type</th>
              <th className="py-2.5 px-4">Status</th>
              <th className="py-2.5 px-4">Latency</th>
              <th className="py-2.5 px-4">Time</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-graphite">
            {queriesPg.pagedItems.map((q: any) => (
              <tr key={`${q.tenant_id}-${q.id}`} className="hover:bg-slate/60 transition-colors">
                <td className="py-2.5 px-4 whitespace-nowrap">
                  <Link href={`/tenants/${q.tenant_id}`} className="text-muted hover:text-primary font-medium">
                    {q.tenant_name}
                  </Link>
                </td>
                <td className="py-2.5 px-4 max-w-md truncate" title={q.question}>
                  {q.question}
                </td>
                <td className="py-2.5 px-4 font-mono">{q.route}</td>
                <td className="py-2.5 px-4 font-mono text-muted">{q.answer_type || "—"}</td>
                <td className="py-2.5 px-4"><StatusBadge status={q.status} /></td>
                <td className="py-2.5 px-4 font-mono whitespace-nowrap">
                  {q.latency_ms ? `${Math.round(q.latency_ms)} ms` : "—"}
                </td>
                <td className="py-2.5 px-4 font-mono text-[11px] text-subtle whitespace-nowrap">
                  {q.created_at ? new Date(q.created_at).toLocaleString() : "—"}
                </td>
              </tr>
            ))}
            {!loading && queries.length === 0 && (
              <tr>
                <td colSpan={7} className="py-8 text-center text-muted text-xs">
                  No queries match the current filters.
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <PaginationBar
          page={queriesPg.page}
          totalPages={queriesPg.totalPages}
          totalItems={queriesPg.totalItems}
          pageSize={queriesPg.pageSize}
          onPageChange={queriesPg.setPage}
          onPageSizeChange={queriesPg.setPageSize}
        />
      </div>

      {/* User Feedback Table */}
      <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
        <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
          <ThumbsUp className="w-4 h-4 text-primary" /> User Feedback ({feedback.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
              <th className="py-2.5 px-4">Tenant</th>
              <th className="py-2.5 px-4">Query</th>
              <th className="py-2.5 px-4">Rating</th>
              <th className="py-2.5 px-4">Reason</th>
              <th className="py-2.5 px-4">Comment</th>
              <th className="py-2.5 px-4">Time</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-graphite">
            {feedbackPg.pagedItems.map((f: any) => (
              <tr key={`${f.tenant_id}-${f.id}`} className="hover:bg-slate/60 transition-colors">
                <td className="py-2.5 px-4 whitespace-nowrap">
                  <Link href={`/tenants/${f.tenant_id}`} className="text-muted hover:text-primary font-medium">
                    {f.tenant_name}
                  </Link>
                </td>
                <td className="py-2.5 px-4 font-mono text-subtle">#{f.query_id}</td>
                <td className="py-2.5 px-4"><StatusBadge status={f.rating} /></td>
                <td className="py-2.5 px-4 font-mono">{f.reason || "—"}</td>
                <td className="py-2.5 px-4">{f.comment || "—"}</td>
                <td className="py-2.5 px-4 font-mono text-[11px] text-subtle whitespace-nowrap">
                  {f.created_at ? new Date(f.created_at).toLocaleString() : "—"}
                </td>
              </tr>
            ))}
            {!loading && feedback.length === 0 && (
              <tr>
                <td colSpan={6} className="py-8 text-center text-muted text-xs">
                  No user feedback recorded yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <PaginationBar
          page={feedbackPg.page}
          totalPages={feedbackPg.totalPages}
          totalItems={feedbackPg.totalItems}
          pageSize={feedbackPg.pageSize}
          onPageChange={feedbackPg.setPage}
          onPageSizeChange={feedbackPg.setPageSize}
        />
      </div>

      {/* Eval Runs & Doctor Reports */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
          <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
            <FlaskConical className="w-4 h-4 text-primary" /> Eval Runs ({evalRuns.length})
          </div>
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
                <th className="py-2.5 px-4">Run</th>
                <th className="py-2.5 px-4">Tenant</th>
                <th className="py-2.5 px-4">Strategy</th>
                <th className="py-2.5 px-4">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-graphite">
              {evalPg.pagedItems.map((er: any) => (
                <tr key={`${er.tenant_id}-${er.id}`} className="hover:bg-slate/60 transition-colors">
                  <td className="py-2.5 px-4 font-mono">#{er.id} (suite #{er.suite_id})</td>
                  <td className="py-2.5 px-4 text-muted">{er.tenant_name}</td>
                  <td className="py-2.5 px-4 font-mono">{er.strategy || "—"}</td>
                  <td className="py-2.5 px-4"><StatusBadge status={er.status} /></td>
                </tr>
              ))}
              {!loading && evalRuns.length === 0 && (
                <tr>
                  <td colSpan={4} className="py-6 text-center text-muted text-xs">
                    No evaluation runs yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
          <PaginationBar
            page={evalPg.page}
            totalPages={evalPg.totalPages}
            totalItems={evalPg.totalItems}
            pageSize={evalPg.pageSize}
            onPageChange={evalPg.setPage}
            onPageSizeChange={evalPg.setPageSize}
          />
        </div>

        <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
          <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
            <Stethoscope className="w-4 h-4 text-primary" /> RAG Doctor Reports ({doctorReports.length})
          </div>
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
                <th className="py-2.5 px-4">Report</th>
                <th className="py-2.5 px-4">Tenant</th>
                <th className="py-2.5 px-4">Eval Run</th>
                <th className="py-2.5 px-4">Created</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-graphite">
              {doctorPg.pagedItems.map((dr: any) => (
                <tr key={`${dr.tenant_id}-${dr.id}`} className="hover:bg-slate/60 transition-colors">
                  <td className="py-2.5 px-4 font-mono">#{dr.id}</td>
                  <td className="py-2.5 px-4 text-muted">{dr.tenant_name}</td>
                  <td className="py-2.5 px-4 font-mono">#{dr.eval_run_id}</td>
                  <td className="py-2.5 px-4 font-mono text-[11px] text-subtle">
                    {dr.created_at ? new Date(dr.created_at).toLocaleString() : "—"}
                  </td>
                </tr>
              ))}
              {!loading && doctorReports.length === 0 && (
                <tr>
                  <td colSpan={4} className="py-6 text-center text-muted text-xs">
                    No RAG Doctor reports yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
          <PaginationBar
            page={doctorPg.page}
            totalPages={doctorPg.totalPages}
            totalItems={doctorPg.totalItems}
            pageSize={doctorPg.pageSize}
            onPageChange={doctorPg.setPage}
            onPageSizeChange={doctorPg.setPageSize}
          />
        </div>
      </div>
    </div>
  );
}
