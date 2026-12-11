"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Activity, Gauge, KeyRound, Plug, Search, ShieldAlert, UserX } from "lucide-react";
import { adminApi } from "@/lib/adminApi";
import { KpiCard, PageHeader } from "@/components/PageHeader";
import { PaginationBar, usePagination } from "@/components/Pagination";
import { ChartCard, DualLineChart } from "@/components/Charts";
import { usePopup } from "@/components/PopupProvider";

export default function AuditPage() {
  const { confirm, notify } = usePopup();
  const [data, setData] = useState<any>(null);
  const [limit, setLimit] = useState<number>(120);
  const [search, setSearch] = useState("");
  const [eventFilter, setEventFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await adminApi.getAudit(limit));
    } catch (e: any) {
      setError(e?.message || "Failed to load audit logs");
    } finally {
      setLoading(false);
    }
  }, [limit]);

  useEffect(() => {
    load();
  }, [load]);

  const q = search.trim().toLowerCase();

  const authEvents = useMemo(() => {
    const list = data?.auth_events || [];
    return list.filter((e: any) => {
      const ev = (e.event || "").toLowerCase();
      if (eventFilter === "failures" && !ev.includes("fail") && !ev.includes("lock")) return false;
      if (eventFilter === "logins" && !ev.includes("login")) return false;
      if (eventFilter === "mfa" && !ev.includes("mfa") && !ev.includes("totp") && !ev.includes("password")) return false;
      if (!q) return true;
      return (
        ev.includes(q) ||
        (e.ip || "").toLowerCase().includes(q) ||
        String(e.user_id ?? "").includes(q) ||
        String(e.tenant_id ?? "").includes(q) ||
        JSON.stringify(e.details || {}).toLowerCase().includes(q)
      );
    });
  }, [data, q, eventFilter]);

  const activeSessions = useMemo(() => {
    const list = data?.active_sessions || [];
    if (!q) return list;
    return list.filter(
      (s: any) =>
        (s.user_email || "").toLowerCase().includes(q) ||
        (s.ip || "").toLowerCase().includes(q) ||
        String(s.user_id ?? "").includes(q)
    );
  }, [data, q]);

  const rateLimitEvents = useMemo(() => {
    const list = data?.rate_limit_events || [];
    if (!q) return list;
    return list.filter((rl: any) => (rl.bucket_key || "").toLowerCase().includes(q));
  }, [data, q]);

  const connectorAudits = useMemo(() => {
    const list = data?.connector_audits || [];
    if (!q) return list;
    return list.filter(
      (ca: any) =>
        (ca.event || "").toLowerCase().includes(q) ||
        (ca.tenant_name || "").toLowerCase().includes(q)
    );
  }, [data, q]);

  const failureCount = useMemo(() => {
    return (data?.auth_events || []).filter((e: any) => {
      const ev = (e.event || "").toLowerCase();
      return ev.includes("fail") || ev.includes("lock");
    }).length;
  }, [data]);

  const sessionsPg = usePagination(activeSessions, 10);
  const eventsPg = usePagination(authEvents, 10);
  const rateLimitsPg = usePagination(rateLimitEvents, 10);
  const auditsPg = usePagination(connectorAudits, 10);

  async function revokeSessionOwner(s: any) {
    const ok = await confirm({
      title: "Revoke User Sessions",
      message: `Revoke all active sessions for "${s.user_email}" (user #${s.user_id})? They will be signed out immediately.`,
      confirmLabel: "Revoke All",
      variant: "danger",
    });
    if (!ok) return;
    try {
      const res = await adminApi.revokeUserSessions(s.user_id);
      notify(`Revoked ${res.revoked ?? 0} session(s) for ${s.user_email}.`, "success");
      load();
    } catch (e: any) {
      notify(e?.message || "Failed to revoke sessions", "error");
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Security & Audit Logs"
        description="Authentication events, failed login spikes, rate-limit events, and active sessions."
        onRefresh={load}
        loading={loading}
      />

      {error && <div className="p-3 rounded-lg bg-crimson/10 border border-crimson/30 text-xs text-crimson">{error}</div>}

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          label="Auth Events"
          value={loading && !data ? "..." : authEvents.length}
          sub={`${failureCount} failures / lockouts`}
          icon={ShieldAlert}
        />
        <KpiCard
          label="Active Sessions"
          value={loading && !data ? "..." : activeSessions.length}
          sub="Non-expired user sessions"
          icon={KeyRound}
        />
        <KpiCard
          label="Rate Limit Hits"
          value={loading && !data ? "..." : rateLimitEvents.length}
          sub="Recent bucket windows"
          icon={Gauge}
        />
        <KpiCard
          label="Connector Audits"
          value={loading && !data ? "..." : connectorAudits.length}
          sub="Cross-tenant audit trail"
          icon={Plug}
        />
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-3.5 h-3.5 text-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search events, emails, IPs, bucket keys, or user IDs..."
            className="w-full pl-9 pr-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none focus:border-primary"
          />
        </div>
        <select
          value={eventFilter}
          onChange={(e) => setEventFilter(e.target.value)}
          className="px-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none"
        >
          <option value="">All Auth Events</option>
          <option value="logins">Logins</option>
          <option value="failures">Failures & Lockouts</option>
          <option value="mfa">MFA & Password</option>
        </select>
        <select
          value={limit}
          onChange={(e) => setLimit(Number(e.target.value))}
          className="px-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none font-mono"
        >
          <option value={50}>50 events</option>
          <option value={120}>120 events</option>
          <option value={200}>200 events</option>
          <option value={300}>300 events</option>
        </select>
      </div>

      <ChartCard title="Authentication Activity (14 Days)" subtitle="Successful logins vs failed/locked attempts">
        <DualLineChart
          data={data?.security_timeseries || []}
          lines={[
            { key: "logins", name: "Logins", color: "#22C55E" },
            { key: "failures", name: "Failures / Lockouts", color: "#EF4444" },
          ]}
        />
      </ChartCard>

      {/* Active Sessions */}
      <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
        <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
          <KeyRound className="w-4 h-4 text-primary" /> Active Sessions ({activeSessions.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
              <th className="py-2.5 px-4">User</th>
              <th className="py-2.5 px-4">Tenant</th>
              <th className="py-2.5 px-4">IP</th>
              <th className="py-2.5 px-4">Last Seen</th>
              <th className="py-2.5 px-4">Expires</th>
              <th className="py-2.5 px-4 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-graphite">
            {sessionsPg.pagedItems.map((s: any) => (
              <tr key={s.id} className="hover:bg-slate/60 transition-colors">
                <td className="py-2.5 px-4">
                  <div className="font-mono text-fg">{s.user_email}</div>
                  <div className="text-[11px] font-mono text-subtle">user #{s.user_id} · session #{s.id}</div>
                </td>
                <td className="py-2.5 px-4 font-mono">
                  {s.tenant_id ? (
                    <Link href={`/tenants/${s.tenant_id}`} className="text-muted hover:text-primary">
                      #{s.tenant_id}
                    </Link>
                  ) : (
                    "—"
                  )}
                </td>
                <td className="py-2.5 px-4 font-mono text-muted">{s.ip || "—"}</td>
                <td className="py-2.5 px-4 font-mono text-[11px] text-subtle">
                  {s.last_seen_at ? new Date(s.last_seen_at).toLocaleString() : "—"}
                </td>
                <td className="py-2.5 px-4 font-mono text-[11px] text-subtle">
                  {s.expires_at ? new Date(s.expires_at).toLocaleString() : "—"}
                </td>
                <td className="py-2.5 px-4 text-right">
                  <button
                    onClick={() => revokeSessionOwner(s)}
                    className="px-2.5 py-1 rounded border border-graphite hover:border-crimson text-crimson text-[11px] inline-flex items-center gap-1"
                  >
                    <UserX className="w-3 h-3" /> Revoke
                  </button>
                </td>
              </tr>
            ))}
            {!loading && activeSessions.length === 0 && (
              <tr>
                <td colSpan={6} className="py-8 text-center text-muted text-xs">
                  No active sessions found.
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <PaginationBar
          page={sessionsPg.page}
          totalPages={sessionsPg.totalPages}
          totalItems={sessionsPg.totalItems}
          pageSize={sessionsPg.pageSize}
          onPageChange={sessionsPg.setPage}
          onPageSizeChange={sessionsPg.setPageSize}
        />
      </div>

      {/* Recent Auth Events */}
      <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
        <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
          <Activity className="w-4 h-4 text-primary" /> Recent Auth Events ({authEvents.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
              <th className="py-2.5 px-4">Timestamp</th>
              <th className="py-2.5 px-4">Event</th>
              <th className="py-2.5 px-4">User ID</th>
              <th className="py-2.5 px-4">Tenant</th>
              <th className="py-2.5 px-4">IP</th>
              <th className="py-2.5 px-4">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-graphite font-mono">
            {eventsPg.pagedItems.map((e: any) => {
              const ev = (e.event || "").toLowerCase();
              const isDanger = ev.includes("fail") || ev.includes("lock");
              const isSuccess = ev.includes("login") || ev.includes("success");
              const pillClass = isDanger
                ? "bg-crimson/15 text-crimson border-crimson/30"
                : isSuccess
                  ? "bg-emerald/15 text-emerald border-emerald/30"
                  : "bg-slate text-fg border-graphite";
              const detailsStr = e.details && Object.keys(e.details).length > 0 ? JSON.stringify(e.details) : "—";
              return (
                <tr key={e.id} className="hover:bg-slate/60 transition-colors">
                  <td className="py-2 px-4 text-muted whitespace-nowrap text-[11px]">
                    {e.ts ? new Date(e.ts).toLocaleString() : "—"}
                  </td>
                  <td className="py-2 px-4">
                    <span className={`px-2 py-0.5 rounded border text-[11px] ${pillClass}`}>
                      {e.event}
                    </span>
                  </td>
                  <td className="py-2 px-4">{e.user_id ?? "—"}</td>
                  <td className="py-2 px-4">
                    {e.tenant_id ? (
                      <Link href={`/tenants/${e.tenant_id}`} className="text-muted hover:text-primary">
                        #{e.tenant_id}
                      </Link>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="py-2 px-4 text-muted">{e.ip || "—"}</td>
                  <td className="py-2 px-4 text-subtle truncate max-w-xs text-[11px]" title={detailsStr}>
                    {detailsStr}
                  </td>
                </tr>
              );
            })}
            {!loading && authEvents.length === 0 && (
              <tr>
                <td colSpan={6} className="py-8 text-center text-muted font-sans text-xs">
                  No auth events match the current filters.
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <PaginationBar
          page={eventsPg.page}
          totalPages={eventsPg.totalPages}
          totalItems={eventsPg.totalItems}
          pageSize={eventsPg.pageSize}
          onPageChange={eventsPg.setPage}
          onPageSizeChange={eventsPg.setPageSize}
        />
      </div>

      {/* Rate Limits & Connector Audits */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
          <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
            <Gauge className="w-4 h-4 text-primary" /> Rate Limit Events ({rateLimitEvents.length})
          </div>
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
                <th className="py-2.5 px-4">Bucket Key</th>
                <th className="py-2.5 px-4">Window</th>
                <th className="py-2.5 px-4 text-right">Requests</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-graphite font-mono">
              {rateLimitsPg.pagedItems.map((rl: any) => (
                <tr key={rl.id} className="hover:bg-slate/60">
                  <td className="py-2 px-4 truncate max-w-[220px]" title={rl.bucket_key}>{rl.bucket_key}</td>
                  <td className="py-2 px-4 text-subtle text-[11px]">
                    {rl.window_minute ? new Date(rl.window_minute).toLocaleString() : "—"}
                  </td>
                  <td className="py-2 px-4 text-right">{rl.request_count}</td>
                </tr>
              ))}
              {!loading && rateLimitEvents.length === 0 && (
                <tr>
                  <td colSpan={3} className="py-6 text-center text-muted font-sans text-xs">
                    No rate limit events recorded.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
          <PaginationBar
            page={rateLimitsPg.page}
            totalPages={rateLimitsPg.totalPages}
            totalItems={rateLimitsPg.totalItems}
            pageSize={rateLimitsPg.pageSize}
            onPageChange={rateLimitsPg.setPage}
            onPageSizeChange={rateLimitsPg.setPageSize}
          />
        </div>

        <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
          <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
            <Plug className="w-4 h-4 text-primary" /> Connector Audits ({connectorAudits.length})
          </div>
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
                <th className="py-2.5 px-4">Tenant</th>
                <th className="py-2.5 px-4">Connector</th>
                <th className="py-2.5 px-4">Event</th>
                <th className="py-2.5 px-4">Time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-graphite">
              {auditsPg.pagedItems.map((ca: any) => (
                <tr key={`${ca.tenant_id}-${ca.id}`} className="hover:bg-slate/60">
                  <td className="py-2 px-4">
                    <Link href={`/tenants/${ca.tenant_id}`} className="text-muted hover:text-primary font-medium">
                      {ca.tenant_name}
                    </Link>
                  </td>
                  <td className="py-2 px-4 font-mono">#{ca.connector_id}</td>
                  <td className="py-2 px-4 font-mono">{ca.event}</td>
                  <td className="py-2 px-4 font-mono text-[11px] text-subtle">
                    {ca.ts ? new Date(ca.ts).toLocaleString() : "—"}
                  </td>
                </tr>
              ))}
              {!loading && connectorAudits.length === 0 && (
                <tr>
                  <td colSpan={4} className="py-6 text-center text-muted text-xs">
                    No connector audit events recorded.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
          <PaginationBar
            page={auditsPg.page}
            totalPages={auditsPg.totalPages}
            totalItems={auditsPg.totalItems}
            pageSize={auditsPg.pageSize}
            onPageChange={auditsPg.setPage}
            onPageSizeChange={auditsPg.setPageSize}
          />
        </div>
      </div>
    </div>
  );
}
