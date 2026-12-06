"use client";

import React, { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { Users, UserPlus, Trash2, AlertTriangle, Loader2, CheckCircle2, ShieldAlert, Palette } from "lucide-react";
import ThemeSwitcher from "@/components/ThemeSwitcher";
import { authFetch, getMe, AuthMeResponse, formatApiError } from "@/lib/auth";

interface MemberItem {
  user_id: number;
  email: string;
  display_name?: string;
  role: string;
}

interface InviteItem {
  id: number;
  email: string;
  role: string;
  expires_at: string;
}

export default function SettingsPage() {
  const router = useRouter();
  const [authData, setAuthData] = useState<AuthMeResponse | null>(null);
  const [members, setMembers] = useState<MemberItem[]>([]);
  const [invites, setInvites] = useState<InviteItem[]>([]);
  const [loading, setLoading] = useState(true);

  // Invite state
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("member");
  const [inviting, setInviting] = useState(false);
  const [inviteMsg, setInviteMsg] = useState<string | null>(null);

  // Delete workspace state
  const [confirmSlug, setConfirmSlug] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const loadData = async () => {
    try {
      const me = await getMe();
      setAuthData(me);
      if (me?.tenant?.id) {
        const [memRes, invRes] = await Promise.all([
          authFetch(`/api/tenants/${me.tenant.id}/members`),
          authFetch(`/api/tenants/${me.tenant.id}/invites`),
        ]);
        if (memRes.ok) setMembers(await memRes.json());
        if (invRes.ok) setInvites(await invRes.json());
      }
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleSendInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!authData?.tenant?.id) return;
    setInviting(true);
    setInviteMsg(null);

    try {
      const res = await authFetch(`/api/tenants/${authData.tenant.id}/invites`, {
        method: "POST",
        body: JSON.stringify({ email: inviteEmail, role: inviteRole }),
      });
      if (res.ok) {
        setInviteMsg("Invitation sent successfully!");
        setInviteEmail("");
        loadData();
      } else {
        const data = await res.json();
        setInviteMsg(formatApiError(data.detail, "Failed to send invitation."));
      }
    } catch {
      setInviteMsg("Network error sending invitation.");
    } finally {
      setInviting(false);
    }
  };

  const handleDeleteWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!authData?.tenant) return;
    if (confirmSlug !== authData.tenant.slug) {
      setDeleteError("Slug does not match workspace slug.");
      return;
    }
    setDeleting(true);

    try {
      const res = await authFetch(`/api/tenants/${authData.tenant.id}`, {
        method: "DELETE",
      });
      if (res.ok) {
        router.push("/login");
      } else {
        const data = await res.json();
        setDeleteError(formatApiError(data.detail, "Unable to delete workspace."));
        setDeleting(false);
      }
    } catch {
      setDeleteError("Network error.");
      setDeleting(false);
    }
  };

  const isOwner = authData?.role === "owner";

  if (loading) {
    return (
      <div className="p-12 text-center text-primary flex justify-center">
        <Loader2 className="w-6 h-6 animate-spin" />
      </div>
    );
  }

  return (
    <div className="max-w-4xl mx-auto space-y-8">
      <div>
        <h1 className="text-xl font-heading font-bold text-fg tracking-tight">
          Workspace Settings
        </h1>
        <p className="text-xs text-muted mt-1">
          Manage workspace members, role permissions, and workspace lifecycle.
        </p>
      </div>

      {/* 1. Members List */}
      <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4 shadow-card">
        <div className="flex items-center justify-between border-b border-graphite pb-3">
          <div className="flex items-center gap-2">
            <Users className="w-4 h-4 text-primary" />
            <h2 className="text-sm font-heading font-semibold text-fg">
              Team Members ({members.length})
            </h2>
          </div>
        </div>

        <div className="divide-y divide-graphite text-xs">
          {members.map((m) => (
            <div key={m.user_id} className="py-3 flex items-center justify-between">
              <div>
                <span className="font-medium text-fg block">
                  {m.display_name || m.email}
                </span>
                <span className="text-[11px] text-subtle">{m.email}</span>
              </div>
              <div className="flex items-center gap-3">
                <span className="px-2 py-0.5 rounded text-[10px] uppercase font-mono bg-slate border border-graphite text-muted">
                  {m.role}
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* 2. Invite Team Member */}
      {isOwner && (
        <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4 shadow-card">
          <div className="flex items-center gap-2 border-b border-graphite pb-3">
            <UserPlus className="w-4 h-4 text-primary" />
            <h2 className="text-sm font-heading font-semibold text-fg">
              Invite Team Member
            </h2>
          </div>

          {inviteMsg && (
            <div className="p-3 rounded-lg bg-slate border border-graphite text-xs text-primary flex items-center gap-2">
              <CheckCircle2 className="w-3.5 h-3.5" />
              <span>{inviteMsg}</span>
            </div>
          )}

          <form onSubmit={handleSendInvite} className="flex flex-col sm:flex-row gap-3">
            <input
              type="email"
              required
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              placeholder="colleague@company.com"
              className="flex-1 px-3 py-2 bg-input border border-graphite rounded-xl text-xs text-fg placeholder-faint focus:border-primary outline-none"
            />
            <select
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value)}
              className="px-3 py-2 bg-input border border-graphite rounded-xl text-xs text-fg focus:border-primary outline-none"
            >
              <option value="member">Member</option>
              <option value="admin">Admin</option>
              <option value="viewer">Viewer</option>
            </select>
            <button
              type="submit"
              disabled={inviting || !inviteEmail.trim()}
              className="px-4 py-2 bg-primary text-primary-foreground font-semibold rounded-xl text-xs hover:bg-primary-hover transition-colors flex items-center justify-center gap-1.5 disabled:opacity-50"
            >
              {inviting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Send Invite
            </button>
          </form>
        </div>
      )}

      {/* Appearance (personal preference, saved on this device) */}
      <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4 shadow-card">
        <div className="flex items-center gap-2 border-b border-graphite pb-3">
          <Palette className="w-4 h-4 text-primary" />
          <h2 className="text-sm font-heading font-semibold text-fg">
            Appearance
          </h2>
        </div>
        <p className="text-xs text-muted">
          Choose Light, Dark, or System to follow your device setting.
        </p>
        <div className="max-w-md">
          <ThemeSwitcher variant="full" />
        </div>
      </div>

      {/* 3. Delete Workspace Section (Owner only) */}
      {isOwner && (
        <div className="p-6 rounded-2xl bg-red-950/20 border border-red-900/40 space-y-4">
          <div className="flex items-center gap-2 text-red-400">
            <AlertTriangle className="w-4 h-4" />
            <h2 className="text-sm font-heading font-semibold">
              Delete Workspace
            </h2>
          </div>
          <p className="text-xs text-muted leading-relaxed">
            Deleting this workspace permanently removes all associated knowledge spaces, assistants, API keys, and indexed data. This action cannot be reversed.
          </p>

          {deleteError && (
            <div className="p-3 rounded-lg bg-red-950/60 border border-red-800 text-xs text-red-300">
              {deleteError}
            </div>
          )}

          <form onSubmit={handleDeleteWorkspace} className="space-y-3 pt-2">
            <div>
              <label className="block text-[11px] text-muted mb-1">
                Type workspace slug <code className="text-fg font-mono font-bold">{authData?.tenant?.slug}</code> to confirm:
              </label>
              <input
                type="text"
                required
                value={confirmSlug}
                onChange={(e) => setConfirmSlug(e.target.value)}
                placeholder={authData?.tenant?.slug}
                className="w-full sm:w-80 px-3 py-2 bg-input border border-red-900/60 rounded-xl text-xs text-fg font-mono focus:border-red-500 outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={deleting || confirmSlug !== authData?.tenant?.slug}
              className="px-4 py-2 bg-red-600 text-white font-semibold rounded-xl text-xs hover:bg-red-700 transition-colors flex items-center gap-1.5 disabled:opacity-40 disabled:cursor-not-allowed"
            >
              {deleting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Delete This Workspace
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
