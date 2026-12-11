"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Bot, FolderKanban, KeyRound, MessageSquareText, Search } from "lucide-react";
import { adminApi } from "@/lib/adminApi";
import { KpiCard, PageHeader } from "@/components/PageHeader";
import { PaginationBar, usePagination } from "@/components/Pagination";
import { StatusBadge } from "@/components/StatusBadge";
import { CategoryBarChart, ChartCard } from "@/components/Charts";
import { usePopup } from "@/components/PopupProvider";

export default function AssistantsPage() {
  const { confirm, notify } = usePopup();
  const [data, setData] = useState<any>(null);
  const [tenants, setTenants] = useState<any[]>([]);
  const [tenantId, setTenantId] = useState<string>("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const tid = tenantId ? Number(tenantId) : undefined;
      const [res, tRes] = await Promise.all([
        adminApi.getAssistants(tid),
        tenants.length === 0 ? adminApi.getTenants() : Promise.resolve(null),
      ]);
      setData(res);
      if (tRes?.tenants) {
        setTenants(tRes.tenants);
      }
    } catch (e: any) {
      setError(e?.message || "Failed to load assistants");
    } finally {
      setLoading(false);
    }
  }, [tenantId, tenants.length]);

  useEffect(() => {
    load();
  }, [load]);

  const q = search.trim().toLowerCase();

  const assistants = useMemo(() => {
    const list = data?.assistants || [];
    if (!q) return list;
    return list.filter(
      (a: any) =>
        (a.name || "").toLowerCase().includes(q) ||
        (a.slug || "").toLowerCase().includes(q) ||
        (a.model || "").toLowerCase().includes(q) ||
        (a.tenant_name || "").toLowerCase().includes(q)
    );
  }, [data, q]);

  const spaces = useMemo(() => {
    const list = data?.spaces || [];
    if (!q) return list;
    return list.filter(
      (s: any) =>
        (s.name || "").toLowerCase().includes(q) ||
        (s.slug || "").toLowerCase().includes(q) ||
        (s.tenant_name || "").toLowerCase().includes(q)
    );
  }, [data, q]);

  const apiKeys = useMemo(() => {
    const list = data?.api_keys || [];
    if (!q) return list;
    return list.filter(
      (k: any) =>
        (k.name || "").toLowerCase().includes(q) ||
        (k.key_prefix || "").toLowerCase().includes(q) ||
        (k.kind || "").toLowerCase().includes(q) ||
        (k.tenant_name || "").toLowerCase().includes(q)
    );
  }, [data, q]);

  const assistantsPg = usePagination(assistants, 10);
  const spacesPg = usePagination(spaces, 10);
  const keysPg = usePagination(apiKeys, 10);

  const summary = useMemo(() => {
    const publicBots = assistants.filter((a: any) => a.is_public).length;
    const activeKeys = apiKeys.filter((k: any) => !k.revoked_at).length;
    const revokedKeys = apiKeys.length - activeKeys;
    const totalQueries = (data?.traffic_by_tenant || []).reduce((acc: number, r: any) => acc + (r.queries || 0), 0);
    return { publicBots, privateBots: assistants.length - publicBots, activeKeys, revokedKeys, totalQueries };
  }, [assistants, apiKeys, data]);

  async function revokeKey(k: any) {
    const ok = await confirm({
      title: "Revoke API Key",
      message: `Revoke API key "${k.name}" (${k.key_prefix}...)? Any integrations using this key will immediately fail.`,
      confirmLabel: "Revoke Key",
      variant: "danger",
    });
    if (!ok) return;
    try {
      await adminApi.revokeApiKey(k.id, k.tenant_id);
      notify(`API key "${k.name}" revoked.`, "success");
      load();
    } catch (e: any) {
      notify(e?.message || "Failed to revoke API key", "error");
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Assistants, Spaces & API Keys"
        description="Global inventory of AI assistants, knowledge spaces, and API key governance."
        onRefresh={load}
        loading={loading}
      />

      {error && <div className="p-3 rounded-lg bg-crimson/10 border border-crimson/30 text-xs text-crimson">{error}</div>}

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          label="Assistants"
          value={loading && !data ? "..." : assistants.length}
          sub={`${summary.publicBots} public · ${summary.privateBots} private`}
          icon={Bot}
        />
        <KpiCard
          label="Knowledge Spaces"
          value={loading && !data ? "..." : spaces.length}
          sub="Scoped document collections"
          icon={FolderKanban}
        />
        <KpiCard
          label="Active API Keys"
          value={loading && !data ? "..." : summary.activeKeys}
          sub={`${summary.revokedKeys} revoked`}
          icon={KeyRound}
        />
        <KpiCard
          label="Assistant Queries"
          value={loading && !data ? "..." : summary.totalQueries}
          sub="Routed through assistants"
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
            placeholder="Search assistants, spaces, API keys, or prefixes..."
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
      </div>

      <ChartCard title="Assistant Queries by Tenant" subtitle="Cross-tenant assistant traffic distribution">
        <CategoryBarChart data={data?.traffic_by_tenant || []} xKey="tenant" yKey="queries" name="Assistant Queries" />
      </ChartCard>

      {/* Assistants Table */}
      <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
        <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
          <Bot className="w-4 h-4 text-primary" /> Assistants ({assistants.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
              <th className="py-2.5 px-4">Name</th>
              <th className="py-2.5 px-4">Tenant</th>
              <th className="py-2.5 px-4">Model</th>
              <th className="py-2.5 px-4">Strategy</th>
              <th className="py-2.5 px-4">Visibility</th>
              <th className="py-2.5 px-4">Limits (RPM / RPD)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-graphite">
            {assistantsPg.pagedItems.map((a: any) => (
              <tr key={`${a.tenant_id}-${a.id}`} className="hover:bg-slate/60 transition-colors">
                <td className="py-2.5 px-4">
                  <div className="font-semibold text-fg">{a.name}</div>
                  <div className="text-[11px] font-mono text-subtle">{a.slug}</div>
                </td>
                <td className="py-2.5 px-4">
                  <Link href={`/tenants/${a.tenant_id}`} className="text-muted hover:text-primary font-medium">
                    {a.tenant_name}
                  </Link>
                </td>
                <td className="py-2.5 px-4 font-mono">{a.model || "default"}</td>
                <td className="py-2.5 px-4 font-mono">{a.strategy}</td>
                <td className="py-2.5 px-4">
                  <StatusBadge status={a.is_public ? "active" : "paused"} label={a.is_public ? "Public" : "Private"} />
                </td>
                <td className="py-2.5 px-4 font-mono">{a.rate_limit_rpm} / {a.rate_limit_rpd}</td>
              </tr>
            ))}
            {!loading && assistants.length === 0 && (
              <tr>
                <td colSpan={6} className="py-8 text-center text-muted text-xs">
                  No assistants found.
                </td>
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

      {/* Spaces Table */}
      <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
        <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
          <FolderKanban className="w-4 h-4 text-primary" /> Knowledge Spaces ({spaces.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
              <th className="py-2.5 px-4">ID</th>
              <th className="py-2.5 px-4">Space Name</th>
              <th className="py-2.5 px-4">Slug</th>
              <th className="py-2.5 px-4">Tenant</th>
              <th className="py-2.5 px-4">Created</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-graphite">
            {spacesPg.pagedItems.map((s: any) => (
              <tr key={`${s.tenant_id}-${s.id}`} className="hover:bg-slate/60 transition-colors">
                <td className="py-2.5 px-4 font-mono text-subtle">#{s.id}</td>
                <td className="py-2.5 px-4 font-semibold text-fg">{s.name}</td>
                <td className="py-2.5 px-4 font-mono text-muted">{s.slug}</td>
                <td className="py-2.5 px-4">
                  <Link href={`/tenants/${s.tenant_id}`} className="text-muted hover:text-primary font-medium">
                    {s.tenant_name}
                  </Link>
                </td>
                <td className="py-2.5 px-4 font-mono text-[11px] text-subtle">
                  {s.created_at ? new Date(s.created_at).toLocaleDateString() : "—"}
                </td>
              </tr>
            ))}
            {!loading && spaces.length === 0 && (
              <tr>
                <td colSpan={5} className="py-8 text-center text-muted text-xs">
                  No knowledge spaces found.
                </td>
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

      {/* API Keys Table */}
      <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
        <div className="px-4 py-3 border-b border-graphite font-heading font-semibold text-sm flex items-center gap-2">
          <KeyRound className="w-4 h-4 text-primary" /> API Keys ({apiKeys.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
              <th className="py-2.5 px-4">Name</th>
              <th className="py-2.5 px-4">Tenant</th>
              <th className="py-2.5 px-4">Prefix</th>
              <th className="py-2.5 px-4">Kind</th>
              <th className="py-2.5 px-4">RPM</th>
              <th className="py-2.5 px-4">Last Used</th>
              <th className="py-2.5 px-4">Status</th>
              <th className="py-2.5 px-4 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-graphite">
            {keysPg.pagedItems.map((k: any) => (
              <tr key={`${k.tenant_id}-${k.id}`} className="hover:bg-slate/60 transition-colors">
                <td className="py-2.5 px-4 font-semibold text-fg">{k.name}</td>
                <td className="py-2.5 px-4">
                  <Link href={`/tenants/${k.tenant_id}`} className="text-muted hover:text-primary font-medium">
                    {k.tenant_name}
                  </Link>
                </td>
                <td className="py-2.5 px-4 font-mono">{k.key_prefix}...</td>
                <td className="py-2.5 px-4 font-mono uppercase">{k.kind}</td>
                <td className="py-2.5 px-4 font-mono">{k.rate_limit_rpm ?? "—"}</td>
                <td className="py-2.5 px-4 font-mono text-[11px] text-subtle">
                  {k.last_used_at ? new Date(k.last_used_at).toLocaleString() : "Never"}
                </td>
                <td className="py-2.5 px-4"><StatusBadge status={k.revoked_at ? "revoked" : "active"} /></td>
                <td className="py-2.5 px-4 text-right">
                  {!k.revoked_at && (
                    <button
                      onClick={() => revokeKey(k)}
                      className="px-2.5 py-1 rounded border border-graphite hover:border-crimson text-crimson text-[11px]"
                    >
                      Revoke
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {!loading && apiKeys.length === 0 && (
              <tr>
                <td colSpan={8} className="py-8 text-center text-muted text-xs">
                  No API keys found.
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
