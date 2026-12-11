"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { KeyRound, Search, Shield, ShieldCheck, UserCheck, Users, UserX } from "lucide-react";
import { adminApi } from "@/lib/adminApi";
import { KpiCard, PageHeader } from "@/components/PageHeader";
import { PaginationBar, usePagination } from "@/components/Pagination";
import { StatusBadge } from "@/components/StatusBadge";
import { CategoryBarChart, ChartCard } from "@/components/Charts";
import { usePopup } from "@/components/PopupProvider";

export default function UsersPage() {
  const { confirm, notify } = usePopup();
  const [data, setData] = useState<any>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [mfaFilter, setMfaFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await adminApi.getUsers(search));
    } catch (e: any) {
      setError(e?.message || "Failed to load users");
    } finally {
      setLoading(false);
    }
  }, [search]);

  useEffect(() => {
    load();
  }, [load]);

  const users = data?.users || [];

  const filteredUsers = useMemo(() => {
    return users.filter((u: any) => {
      if (statusFilter && u.status !== statusFilter) return false;
      if (roleFilter === "admin" && !u.is_platform_admin) return false;
      if (roleFilter === "standard" && u.is_platform_admin) return false;
      if (mfaFilter === "enabled" && !u.mfa_enabled) return false;
      if (mfaFilter === "off" && u.mfa_enabled) return false;
      return true;
    });
  }, [users, statusFilter, roleFilter, mfaFilter]);

  const usersPg = usePagination(filteredUsers, 10);

  const summary = useMemo(() => {
    const active = filteredUsers.filter((u: any) => u.status === "active").length;
    const suspended = filteredUsers.length - active;
    const admins = filteredUsers.filter((u: any) => u.is_platform_admin).length;
    const mfaEnabled = filteredUsers.filter((u: any) => u.mfa_enabled).length;
    const mfaPct = filteredUsers.length > 0 ? Math.round((mfaEnabled / filteredUsers.length) * 100) : 0;
    const totalSessions = filteredUsers.reduce((acc: number, u: any) => acc + (u.active_sessions || 0), 0);
    return { active, suspended, admins, mfaEnabled, mfaPct, totalSessions };
  }, [filteredUsers]);

  async function toggleAdmin(u: any) {
    const nextAdmin = !u.is_platform_admin;
    const ok = await confirm({
      title: nextAdmin ? "Grant Platform Admin" : "Revoke Platform Admin",
      message: nextAdmin
        ? `Grant full platform admin privileges to "${u.display_name}" (${u.email})?`
        : `Remove platform admin privileges from "${u.display_name}" (${u.email})?`,
      confirmLabel: nextAdmin ? "Make Admin" : "Demote",
      variant: nextAdmin ? "primary" : "danger",
    });
    if (!ok) return;
    try {
      await adminApi.patchUser(u.id, { is_platform_admin: nextAdmin });
      notify(
        nextAdmin ? `${u.email} is now a Platform Admin.` : `${u.email} demoted to standard user.`,
        "success"
      );
      load();
    } catch (e: any) {
      const msg = e?.message || "Failed to update role";
      setError(msg);
      notify(msg, "error");
    }
  }

  async function toggleStatus(u: any) {
    const next = u.status === "active" ? "suspended" : "active";
    if (next === "suspended") {
      const ok = await confirm({
        title: "Suspend User",
        message: `Suspend "${u.display_name}" (${u.email})? They will be blocked from signing in.`,
        confirmLabel: "Suspend",
        variant: "danger",
      });
      if (!ok) return;
    }
    try {
      await adminApi.patchUser(u.id, { status: next });
      notify(`User ${u.email} is now ${next}.`, "success");
      load();
    } catch (e: any) {
      const msg = e?.message || "Failed to update status";
      setError(msg);
      notify(msg, "error");
    }
  }

  async function revokeSessions(u: any) {
    const ok = await confirm({
      title: "Revoke Active Sessions",
      message: `Revoke all active sessions (${u.active_sessions || 0}) for "${u.email}"? They will be signed out everywhere.`,
      confirmLabel: "Revoke Sessions",
      variant: "danger",
    });
    if (!ok) return;
    try {
      const res = await adminApi.revokeUserSessions(u.id);
      notify(`Revoked ${res.revoked ?? 0} session(s) for ${u.email}.`, "success");
      load();
    } catch (e: any) {
      const msg = e?.message || "Failed to revoke sessions";
      setError(msg);
      notify(msg, "error");
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Users & Access"
        description="Cross-tenant user accounts, MFA enrollment, platform admin privileges, and session revocation."
        onRefresh={load}
        loading={loading}
      />

      {error && <div className="p-3 rounded-lg bg-crimson/10 border border-crimson/30 text-xs text-crimson">{error}</div>}

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          label="Visible Users"
          value={loading && !data ? "..." : filteredUsers.length}
          sub={`${summary.active} active · ${summary.suspended} suspended`}
          icon={Users}
        />
        <KpiCard
          label="Platform Admins"
          value={loading && !data ? "..." : summary.admins}
          sub="Full control-plane access"
          icon={ShieldCheck}
        />
        <KpiCard
          label="MFA Enrolled"
          value={loading && !data ? "..." : `${summary.mfaPct}%`}
          sub={`${summary.mfaEnabled} of ${filteredUsers.length} users`}
          icon={KeyRound}
        />
        <KpiCard
          label="Active Sessions"
          value={loading && !data ? "..." : summary.totalSessions}
          sub="Live auth sessions"
          icon={UserCheck}
        />
      </div>

      <ChartCard title="User Signups (Last 30 Days)" subtitle="New user registrations across all workspaces">
        <CategoryBarChart data={data?.signups_timeseries || []} xKey="date" yKey="signups" name="Signups" />
      </ChartCard>

      {/* Filters */}
      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-3.5 h-3.5 text-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search users by email or display name..."
            className="w-full pl-9 pr-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none focus:border-primary"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="px-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none"
        >
          <option value="">All Statuses</option>
          <option value="active">Active</option>
          <option value="suspended">Suspended</option>
        </select>
        <select
          value={roleFilter}
          onChange={(e) => setRoleFilter(e.target.value)}
          className="px-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none"
        >
          <option value="">All Roles</option>
          <option value="admin">Platform Admins</option>
          <option value="standard">Standard Users</option>
        </select>
        <select
          value={mfaFilter}
          onChange={(e) => setMfaFilter(e.target.value)}
          className="px-3 py-2 rounded-lg bg-card border border-graphite text-xs text-fg outline-none"
        >
          <option value="">All MFA</option>
          <option value="enabled">MFA Enabled</option>
          <option value="off">MFA Off</option>
        </select>
      </div>

      <div className="bg-card border border-graphite rounded-card overflow-x-auto shadow-card">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-graphite text-[11px] font-mono uppercase text-muted">
              <th className="py-3 px-4">User</th>
              <th className="py-3 px-4">Status</th>
              <th className="py-3 px-4">MFA</th>
              <th className="py-3 px-4">Sessions</th>
              <th className="py-3 px-4">Last Login</th>
              <th className="py-3 px-4">Tenants</th>
              <th className="py-3 px-4 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-graphite text-xs">
            {usersPg.pagedItems.map((u: any) => (
              <tr key={u.id} className="hover:bg-slate/60 transition-colors">
                <td className="py-3 px-4">
                  <div className="font-semibold text-fg flex items-center gap-2">
                    {u.display_name}
                    {u.is_platform_admin && (
                      <span className="px-1.5 py-0.5 text-[10px] font-mono rounded bg-primary/15 text-primary border border-primary/30">
                        ADMIN
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] font-mono text-subtle flex items-center gap-2">
                    <span>{u.email}</span>
                    {!u.email_verified && (
                      <span className="text-[10px] text-amber">unverified</span>
                    )}
                  </div>
                </td>
                <td className="py-3 px-4"><StatusBadge status={u.status} /></td>
                <td className="py-3 px-4 font-mono">
                  <span className={u.mfa_enabled ? "text-emerald" : "text-subtle"}>
                    {u.mfa_enabled ? "Enabled" : "Off"}
                  </span>
                </td>
                <td className="py-3 px-4 font-mono">{u.active_sessions}</td>
                <td className="py-3 px-4 font-mono text-[11px] text-subtle">
                  {u.last_login_at ? new Date(u.last_login_at).toLocaleString() : "Never"}
                </td>
                <td className="py-3 px-4">
                  {(u.tenants || []).map((t: any) => (
                    <Link
                      key={t.tenant_id}
                      href={`/tenants/${t.tenant_id}`}
                      className="inline-block mr-1 mb-1 px-2 py-0.5 rounded bg-slate border border-graphite hover:border-primary/50 text-[10px] font-mono text-fg transition-colors"
                    >
                      {t.tenant_name} ({t.role})
                    </Link>
                  ))}
                  {(!u.tenants || u.tenants.length === 0) && (
                    <span className="text-[11px] text-subtle">No workspaces</span>
                  )}
                </td>
                <td className="py-3 px-4 text-right space-x-2 whitespace-nowrap">
                  <button
                    onClick={() => toggleAdmin(u)}
                    className="px-2 py-1 rounded border border-graphite hover:bg-elevated text-[11px] inline-flex items-center gap-1"
                  >
                    <Shield className="w-3 h-3" /> {u.is_platform_admin ? "Demote" : "Make Admin"}
                  </button>
                  <button
                    onClick={() => toggleStatus(u)}
                    className="px-2 py-1 rounded border border-graphite hover:bg-elevated text-[11px]"
                  >
                    {u.status === "active" ? "Suspend" : "Activate"}
                  </button>
                  <button
                    onClick={() => revokeSessions(u)}
                    className="px-2 py-1 rounded border border-graphite hover:border-crimson text-crimson text-[11px] inline-flex items-center gap-1"
                  >
                    <UserX className="w-3 h-3" /> Revoke
                  </button>
                </td>
              </tr>
            ))}
            {!loading && filteredUsers.length === 0 && (
              <tr>
                <td colSpan={7} className="py-8 text-center text-muted text-xs">
                  No users match the current filters.
                </td>
              </tr>
            )}
          </tbody>
        </table>
        <PaginationBar
          page={usersPg.page}
          totalPages={usersPg.totalPages}
          totalItems={usersPg.totalItems}
          pageSize={usersPg.pageSize}
          onPageChange={usersPg.setPage}
          onPageSizeChange={usersPg.setPageSize}
        />
      </div>
    </div>
  );
}
