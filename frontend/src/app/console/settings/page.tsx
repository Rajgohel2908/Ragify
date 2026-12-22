"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Cpu,
  KeyRound,
  Loader2,
  LogOut,
  Palette,
  RefreshCw,
  Settings2,
  Shield,
  Trash2,
  UserPlus,
  Users,
  Webhook,
} from "lucide-react";
import ThemeSwitcher from "@/components/ThemeSwitcher";
import {
  authFetch,
  AuthMeResponse,
  formatApiError,
  getMe,
  logoutAll,
} from "@/lib/auth";
import { usePopup } from "@/components/PopupProvider";

type SettingsTab = "general" | "models" | "usage" | "team" | "appearance" | "webhooks";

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

interface UsagePayload {
  documents: {
    used_documents: number;
    max_documents: number | null;
    is_unlimited: boolean;
  };
  assistants: { used: number; max: number };
  spaces: { used: number; max: number };
  members: { used: number; max: number };
  storage_bytes: number;
  queries_30d: number;
}

interface LLMSettingsForm {
  provider: string;
  model: string;
  base_url: string;
  api_key: string;
  has_api_key: boolean;
  api_key_hint: string;
}

interface WebhookItem {
  id: number;
  url: string;
  events: string[];
  enabled: boolean;
  created_at?: string;
}

const MODEL_PRESETS: Record<string, string[]> = {
  gemini: ["gemini-3.5-flash-lite", "gemini-3.5-pro", "gemini-2.5-flash"],
  openai: ["gpt-4o-mini", "gpt-4o", "o4-mini"],
  anthropic: ["claude-3-5-sonnet-latest", "claude-3-5-haiku-latest"],
  ollama: ["ollama/llama3.1", "ollama/qwen2.5", "ollama/mistral"],
};

function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return "0 MB";
  const mb = bytes / (1024 * 1024);
  if (mb < 0.1) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${mb.toFixed(1)} MB`;
}

export default function SettingsPage() {
  const router = useRouter();
  const { notify, confirm } = usePopup();

  const [activeTab, setActiveTab] = useState<SettingsTab>("general");
  const [authData, setAuthData] = useState<AuthMeResponse | null>(null);
  const [loading, setLoading] = useState(true);

  // General & Account state
  const [wsName, setWsName] = useState("");
  const [wsSlug, setWsSlug] = useState("");
  const [savingWs, setSavingWs] = useState(false);

  const [displayName, setDisplayName] = useState("");
  const [savingProfile, setSavingProfile] = useState(false);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [savingPassword, setSavingPassword] = useState(false);

  // 2FA TOTP state
  const [mfaSetupSecret, setMfaSetupSecret] = useState("");
  const [mfaSetupUri, setMfaSetupUri] = useState("");
  const [mfaVerifyCode, setMfaVerifyCode] = useState("");
  const [mfaRecoveryCodes, setMfaRecoveryCodes] = useState<string[]>([]);
  const [mfaDisablePassword, setMfaDisablePassword] = useState("");
  const [mfaDisableCode, setMfaDisableCode] = useState("");
  const [mfaWorking, setMfaWorking] = useState(false);

  // AI & Models (BYO LLM)
  const [llmScope, setLlmScope] = useState<"personal" | "workspace">("personal");
  const [personalLlm, setPersonalLlm] = useState<LLMSettingsForm>({
    provider: "gemini",
    model: "gemini-3.5-flash-lite",
    base_url: "",
    api_key: "",
    has_api_key: false,
    api_key_hint: "",
  });
  const [workspaceLlm, setWorkspaceLlm] = useState<LLMSettingsForm>({
    provider: "gemini",
    model: "gemini-3.5-flash-lite",
    base_url: "",
    api_key: "",
    has_api_key: false,
    api_key_hint: "",
  });
  const [workspaceAllowDiagrams, setWorkspaceAllowDiagrams] = useState(true);
  const [savingLlm, setSavingLlm] = useState(false);
  const [testingLlm, setTestingLlm] = useState(false);
  const [llmTestResult, setLlmTestResult] = useState<{ ok: boolean; text: string } | null>(null);

  // Usage state
  const [usage, setUsage] = useState<UsagePayload | null>(null);

  // Team & Invites state
  const [members, setMembers] = useState<MemberItem[]>([]);
  const [invites, setInvites] = useState<InviteItem[]>([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("member");
  const [inviting, setInviting] = useState(false);

  // Chat Preferences state
  const [responseStyle, setResponseStyle] = useState("balanced");
  const [autoExpandCitations, setAutoExpandCitations] = useState(false);
  const [savingPrefs, setSavingPrefs] = useState(false);

  // Webhooks & Danger Zone state
  const [webhooks, setWebhooks] = useState<WebhookItem[]>([]);
  const [newWebhookUrl, setNewWebhookUrl] = useState("");
  const [savingWebhook, setSavingWebhook] = useState(false);
  const [confirmSlug, setConfirmSlug] = useState("");
  const [deleting, setDeleting] = useState(false);

  const loadData = async () => {
    try {
      const me = await getMe();
      setAuthData(me);
      if (me) {
        setDisplayName(me.user.display_name || "");
        const prefs = (me.user as any).chat_preferences || {};
        setResponseStyle(prefs.response_style || "balanced");
        setAutoExpandCitations(Boolean(prefs.auto_expand_citations));
        if (me.tenant) {
          setWsName(me.tenant.name || "");
          setWsSlug(me.tenant.slug || "");
        }
      }

      const personalRes = await authFetch("/api/v1/auth/me/llm-settings");
      if (personalRes.ok) {
        const pData = await personalRes.json();
        if (pData.llm) {
          setPersonalLlm({
            provider: pData.llm.provider || "gemini",
            model: pData.llm.model || "gemini-3.5-flash-lite",
            base_url: pData.llm.base_url || "",
            api_key: "",
            has_api_key: Boolean(pData.llm.has_api_key),
            api_key_hint: pData.llm.api_key_hint || "",
          });
        }
      }

      if (me?.tenant?.id) {
        const tid = me.tenant.id;
        const canAdmin = me.role === "owner" || me.role === "admin";
        const [memRes, invRes, usageRes, wsLlmRes, hooksRes] = await Promise.all([
          authFetch(`/api/tenants/${tid}/members`),
          canAdmin ? authFetch(`/api/tenants/${tid}/invites`) : Promise.resolve(null),
          authFetch(`/api/tenants/${tid}/usage`),
          authFetch(`/api/tenants/${tid}/llm-settings`),
          canAdmin ? authFetch(`/api/tenants/${tid}/webhooks`) : Promise.resolve(null),
        ]);
        if (memRes.ok) setMembers(await memRes.json());
        if (invRes && invRes.ok) setInvites(await invRes.json());
        if (usageRes.ok) setUsage(await usageRes.json());
        if (wsLlmRes.ok) {
          const wData = await wsLlmRes.json();
          if (wData.llm) {
            setWorkspaceLlm({
              provider: wData.llm.provider || "gemini",
              model: wData.llm.model || "gemini-3.5-flash-lite",
              base_url: wData.llm.base_url || "",
              api_key: "",
              has_api_key: Boolean(wData.llm.has_api_key),
              api_key_hint: wData.llm.api_key_hint || "",
            });
          }
          setWorkspaceAllowDiagrams(wData.allow_diagrams ?? true);
        }
        if (hooksRes && hooksRes.ok) setWebhooks(await hooksRes.json());
      }
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (typeof window !== "undefined") {
      const tab = new URLSearchParams(window.location.search).get("tab") as SettingsTab | null;
      if (tab && ["general", "models", "usage", "team", "appearance", "webhooks"].includes(tab)) {
        setActiveTab(tab);
      }
    }
    loadData();
  }, []);

  const isOwner = authData?.role === "owner";
  const isAdminOrOwner = authData?.role === "owner" || authData?.role === "admin";

  const handleSaveWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!authData?.tenant?.id) return;
    setSavingWs(true);
    try {
      const res = await authFetch(`/api/tenants/${authData.tenant.id}`, {
        method: "PATCH",
        body: JSON.stringify({ name: wsName.trim(), slug: wsSlug.trim() }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(formatApiError(data.detail, "Failed to update workspace."));
      notify("Workspace details updated.", "success");
      loadData();
    } catch (err: any) {
      notify(err.message || "Update failed.", "error");
    } finally {
      setSavingWs(false);
    }
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingProfile(true);
    try {
      const res = await authFetch("/api/v1/auth/me", {
        method: "PATCH",
        body: JSON.stringify({ display_name: displayName.trim() }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(formatApiError(data.detail, "Failed to update profile."));
      notify("Profile updated.", "success");
      loadData();
    } catch (err: any) {
      notify(err.message || "Update failed.", "error");
    } finally {
      setSavingProfile(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingPassword(true);
    try {
      const res = await authFetch("/api/v1/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(formatApiError(data.detail, "Password update failed."));
      setCurrentPassword("");
      setNewPassword("");
      notify("Password updated successfully.", "success");
    } catch (err: any) {
      notify(err.message || "Password update failed.", "error");
    } finally {
      setSavingPassword(false);
    }
  };

  const handleStartMfaSetup = async () => {
    setMfaWorking(true);
    try {
      const res = await authFetch("/api/v1/auth/mfa/setup", { method: "POST" });
      const data = await res.json();
      if (!res.ok) throw new Error(formatApiError(data.detail, "Failed to initialize 2FA."));
      setMfaSetupSecret(data.secret);
      setMfaSetupUri(data.provisioning_uri || "");
      setMfaRecoveryCodes([]);
    } catch (err: any) {
      notify(err.message || "2FA setup error.", "error");
    } finally {
      setMfaWorking(false);
    }
  };

  const handleVerifyMfaSetup = async (e: React.FormEvent) => {
    e.preventDefault();
    setMfaWorking(true);
    try {
      const res = await authFetch("/api/v1/auth/mfa/verify", {
        method: "POST",
        body: JSON.stringify({ secret: mfaSetupSecret, code: mfaVerifyCode.trim() }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(formatApiError(data.detail, "Invalid TOTP code."));
      setMfaRecoveryCodes(data.recovery_codes || []);
      setMfaSetupSecret("");
      setMfaSetupUri("");
      setMfaVerifyCode("");
      notify("Two-factor authentication enabled.", "success");
      loadData();
    } catch (err: any) {
      notify(err.message || "Verification failed.", "error");
    } finally {
      setMfaWorking(false);
    }
  };

  const handleDisableMfa = async (e: React.FormEvent) => {
    e.preventDefault();
    setMfaWorking(true);
    try {
      const res = await authFetch("/api/v1/auth/mfa/disable", {
        method: "POST",
        body: JSON.stringify({ password: mfaDisablePassword, code: mfaDisableCode.trim() }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(formatApiError(data.detail, "Failed to disable 2FA."));
      setMfaDisablePassword("");
      setMfaDisableCode("");
      notify("Two-factor authentication disabled.", "success");
      loadData();
    } catch (err: any) {
      notify(err.message || "Failed to disable 2FA.", "error");
    } finally {
      setMfaWorking(false);
    }
  };

  const activeLlm = llmScope === "personal" ? personalLlm : workspaceLlm;
  const setActiveLlm = llmScope === "personal" ? setPersonalLlm : setWorkspaceLlm;

  const handleSaveLlm = async (e: React.FormEvent, clearKey = false) => {
    e.preventDefault();
    setSavingLlm(true);
    setLlmTestResult(null);
    try {
      const endpoint =
        llmScope === "personal"
          ? "/api/v1/auth/me/llm-settings"
          : `/api/tenants/${authData?.tenant?.id}/llm-settings`;
      const payload: Record<string, any> = {
        provider: activeLlm.provider,
        model: activeLlm.model.trim(),
        base_url: activeLlm.base_url.trim(),
        clear_api_key: clearKey,
      };
      if (!clearKey && activeLlm.api_key.trim()) {
        payload.api_key = activeLlm.api_key.trim();
      }
      if (llmScope === "workspace") {
        payload.allow_diagrams = workspaceAllowDiagrams;
      }
      const res = await authFetch(endpoint, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(formatApiError(data.detail, "Failed to save LLM settings."));
      notify(clearKey ? "Saved API key cleared." : "LLM settings saved.", "success");
      loadData();
    } catch (err: any) {
      notify(err.message || "Failed to save LLM settings.", "error");
    } finally {
      setSavingLlm(false);
    }
  };

  const handleTestLlm = async () => {
    setTestingLlm(true);
    setLlmTestResult(null);
    try {
      const endpoint =
        llmScope === "personal"
          ? "/api/v1/auth/me/llm-settings/test"
          : `/api/tenants/${authData?.tenant?.id}/llm-settings/test`;
      const res = await authFetch(endpoint, {
        method: "POST",
        body: JSON.stringify({
          provider: activeLlm.provider,
          model: activeLlm.model.trim() || undefined,
          api_key: activeLlm.api_key.trim() || undefined,
          base_url: activeLlm.base_url.trim() || undefined,
          use_saved_key: !activeLlm.api_key.trim() && activeLlm.has_api_key,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(formatApiError(data.detail, "Connection test failed."));
      setLlmTestResult({
        ok: true,
        text: `Connected to ${data.provider} (${data.model}) in ${data.latency_ms} ms.`,
      });
    } catch (err: any) {
      setLlmTestResult({ ok: false, text: err.message || "Connection test failed." });
    } finally {
      setTestingLlm(false);
    }
  };

  const handleSendInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!authData?.tenant?.id) return;
    setInviting(true);
    try {
      const res = await authFetch(`/api/tenants/${authData.tenant.id}/invites`, {
        method: "POST",
        body: JSON.stringify({ email: inviteEmail, role: inviteRole }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(formatApiError(data.detail, "Failed to send invitation."));
      setInviteEmail("");
      notify("Invitation sent.", "success");
      loadData();
    } catch (err: any) {
      notify(err.message || "Invite failed.", "error");
    } finally {
      setInviting(false);
    }
  };

  const handleChangeMemberRole = async (userId: number, nextRole: string) => {
    if (!authData?.tenant?.id) return;
    try {
      const res = await authFetch(`/api/tenants/${authData.tenant.id}/members/${userId}`, {
        method: "PATCH",
        body: JSON.stringify({ role: nextRole }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(formatApiError(data.detail, "Failed to update role."));
      notify("Member role updated.", "success");
      loadData();
    } catch (err: any) {
      notify(err.message || "Failed to update role.", "error");
    }
  };

  const handleRemoveMember = async (m: MemberItem) => {
    if (!authData?.tenant?.id) return;
    const ok = await confirm({
      title: "Remove Member",
      message: `Remove ${m.email} from this workspace?`,
      confirmLabel: "Remove",
      variant: "danger",
    });
    if (!ok) return;
    try {
      const res = await authFetch(`/api/tenants/${authData.tenant.id}/members/${m.user_id}`, {
        method: "DELETE",
      });
      const data = await res.json();
      if (!res.ok) throw new Error(formatApiError(data.detail, "Failed to remove member."));
      notify("Member removed.", "success");
      loadData();
    } catch (err: any) {
      notify(err.message || "Removal failed.", "error");
    }
  };

  const handleRevokeInvite = async (invId: number) => {
    if (!authData?.tenant?.id) return;
    try {
      const res = await authFetch(`/api/tenants/${authData.tenant.id}/invites/${invId}`, {
        method: "DELETE",
      });
      if (!res.ok) throw new Error("Failed to revoke invitation.");
      notify("Invitation revoked.", "success");
      loadData();
    } catch (err: any) {
      notify(err.message || "Failed to revoke.", "error");
    }
  };

  const handleResendInvite = async (invId: number) => {
    if (!authData?.tenant?.id) return;
    try {
      const res = await authFetch(`/api/tenants/${authData.tenant.id}/invites/${invId}/resend`, {
        method: "POST",
      });
      if (!res.ok) throw new Error("Failed to resend invitation.");
      notify("Invitation re-sent.", "success");
      loadData();
    } catch (err: any) {
      notify(err.message || "Failed to resend.", "error");
    }
  };

  const handleSavePreferences = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingPrefs(true);
    try {
      const res = await authFetch("/api/v1/auth/me", {
        method: "PATCH",
        body: JSON.stringify({
          chat_preferences: {
            response_style: responseStyle,
            auto_expand_citations: autoExpandCitations,
          },
        }),
      });
      if (!res.ok) throw new Error("Failed to save preferences.");
      notify("Chat preferences saved.", "success");
    } catch (err: any) {
      notify(err.message || "Save failed.", "error");
    } finally {
      setSavingPrefs(false);
    }
  };

  const handleAddWebhook = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!authData?.tenant?.id || !newWebhookUrl.trim()) return;
    setSavingWebhook(true);
    try {
      const res = await authFetch(`/api/tenants/${authData.tenant.id}/webhooks`, {
        method: "POST",
        body: JSON.stringify({ url: newWebhookUrl.trim(), events: ["*"] }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(formatApiError(data.detail, "Invalid webhook URL."));
      setNewWebhookUrl("");
      notify("Webhook added.", "success");
      loadData();
    } catch (err: any) {
      notify(err.message || "Failed to add webhook.", "error");
    } finally {
      setSavingWebhook(false);
    }
  };

  const handleDeleteWebhook = async (id: number) => {
    if (!authData?.tenant?.id) return;
    try {
      const res = await authFetch(`/api/tenants/${authData.tenant.id}/webhooks/${id}`, {
        method: "DELETE",
      });
      if (!res.ok) throw new Error("Failed to remove webhook.");
      notify("Webhook removed.", "success");
      loadData();
    } catch (err: any) {
      notify(err.message || "Delete failed.", "error");
    }
  };

  const handleDeleteWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!authData?.tenant) return;
    if (confirmSlug !== authData.tenant.slug) {
      notify("Slug does not match workspace slug.", "error");
      return;
    }
    setDeleting(true);
    try {
      const res = await authFetch(`/api/tenants/${authData.tenant.id}`, { method: "DELETE" });
      if (res.ok) {
        router.push("/login");
      } else {
        const data = await res.json();
        notify(formatApiError(data.detail, "Unable to delete workspace."), "error");
        setDeleting(false);
      }
    } catch {
      notify("Network error.", "error");
      setDeleting(false);
    }
  };

  if (loading) {
    return (
      <div className="p-12 text-center text-primary flex justify-center">
        <Loader2 className="w-6 h-6 animate-spin" />
      </div>
    );
  }

  const tabs: Array<{ id: SettingsTab; label: string; icon: React.ComponentType<any> }> = [
    { id: "general", label: "General & Security", icon: Settings2 },
    { id: "models", label: "AI & Models", icon: Cpu },
    { id: "usage", label: "Usage & Limits", icon: BarChart3 },
    { id: "team", label: "Team & Access", icon: Users },
    { id: "appearance", label: "Appearance", icon: Palette },
    { id: "webhooks", label: "Webhooks & Danger", icon: Webhook },
  ];

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div>
        <h1 className="text-xl font-heading font-bold text-fg tracking-tight">
          Workspace Settings
        </h1>
        <p className="text-xs text-muted mt-1">
          Configure workspace details, custom LLM providers, account security, usage limits, and team access.
        </p>
      </div>

      {/* Horizontal Tab Bar */}
      <div className="flex overflow-x-auto gap-1.5 border-b border-graphite pb-3">
        {tabs.map((t) => {
          const Icon = t.icon;
          const active = activeTab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id)}
              className={`shrink-0 inline-flex items-center gap-1.5 h-9 px-3 rounded-lg text-xs font-medium transition-colors cursor-pointer ${
                active
                  ? "bg-primary/15 text-primary border border-primary/40 font-semibold"
                  : "bg-carbon text-muted border border-graphite hover:text-fg"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{t.label}</span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: GENERAL & ACCOUNT SECURITY */}
      {activeTab === "general" && (
        <div className="space-y-6">
          {isAdminOrOwner && (
            <form onSubmit={handleSaveWorkspace} className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4 shadow-card">
              <h2 className="text-sm font-heading font-semibold text-fg border-b border-graphite pb-3">
                Workspace Details
              </h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                <div>
                  <label className="block font-medium text-fg mb-1">Workspace Name</label>
                  <input
                    type="text"
                    required
                    value={wsName}
                    onChange={(e) => setWsName(e.target.value)}
                    className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg focus:border-primary outline-none"
                  />
                </div>
                <div>
                  <label className="block font-medium text-fg mb-1">Workspace Slug</label>
                  <input
                    type="text"
                    required
                    value={wsSlug}
                    onChange={(e) => setWsSlug(e.target.value)}
                    className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono focus:border-primary outline-none"
                  />
                </div>
              </div>
              <button
                type="submit"
                disabled={savingWs}
                className="px-4 py-2 rounded-xl bg-primary text-primary-foreground text-xs font-semibold hover:bg-primary-hover disabled:opacity-50 inline-flex items-center gap-1.5"
              >
                {savingWs && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                Save Workspace
              </button>
            </form>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <form onSubmit={handleSaveProfile} className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4 shadow-card text-xs">
              <h2 className="text-sm font-heading font-semibold text-fg border-b border-graphite pb-3">
                Your Profile
              </h2>
              <div>
                <label className="block font-medium text-fg mb-1">Email</label>
                <input
                  type="text"
                  disabled
                  value={authData?.user?.email || ""}
                  className="w-full px-3 py-2 bg-slate border border-graphite rounded-xl text-muted font-mono"
                />
              </div>
              <div>
                <label className="block font-medium text-fg mb-1">Display Name</label>
                <input
                  type="text"
                  required
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg focus:border-primary outline-none"
                />
              </div>
              <button
                type="submit"
                disabled={savingProfile}
                className="px-4 py-2 rounded-xl bg-primary text-primary-foreground font-semibold hover:bg-primary-hover disabled:opacity-50 inline-flex items-center gap-1.5"
              >
                {savingProfile && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                Update Profile
              </button>
            </form>

            <form onSubmit={handleChangePassword} className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4 shadow-card text-xs">
              <h2 className="text-sm font-heading font-semibold text-fg border-b border-graphite pb-3 flex items-center gap-2">
                <KeyRound className="w-4 h-4 text-primary" /> Change Password
              </h2>
              <div>
                <label className="block font-medium text-fg mb-1">Current Password</label>
                <input
                  type="password"
                  required
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg focus:border-primary outline-none"
                />
              </div>
              <div>
                <label className="block font-medium text-fg mb-1">New Password</label>
                <input
                  type="password"
                  required
                  minLength={10}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="Min 10 characters, strong passphrase"
                  className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg focus:border-primary outline-none"
                />
              </div>
              <button
                type="submit"
                disabled={savingPassword}
                className="px-4 py-2 rounded-xl bg-slate border border-graphite hover:border-primary/50 text-fg font-semibold disabled:opacity-50 inline-flex items-center gap-1.5"
              >
                {savingPassword && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                Update Password
              </button>
            </form>
          </div>

          {/* 2FA TOTP & Session Security */}
          <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4 shadow-card text-xs">
            <div className="flex items-center justify-between border-b border-graphite pb-3">
              <div className="flex items-center gap-2">
                <Shield className="w-4 h-4 text-primary" />
                <h2 className="text-sm font-heading font-semibold text-fg">
                  Two-Factor Authentication (2FA) &amp; Sessions
                </h2>
              </div>
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-mono border ${
                  authData?.user?.mfa_enabled
                    ? "bg-emerald/10 border-emerald/30 text-emerald"
                    : "bg-slate border-graphite text-muted"
                }`}
              >
                {authData?.user?.mfa_enabled ? "Enabled" : "Not Enabled"}
              </span>
            </div>

            {authData?.user?.mfa_enabled ? (
              <form onSubmit={handleDisableMfa} className="space-y-3 max-w-md">
                <p className="text-muted">
                  Enter your password and a current authenticator code to disable 2FA.
                </p>
                <div className="flex flex-col sm:flex-row gap-2">
                  <input
                    type="password"
                    required
                    value={mfaDisablePassword}
                    onChange={(e) => setMfaDisablePassword(e.target.value)}
                    placeholder="Password"
                    className="flex-1 px-3 py-2 bg-input border border-graphite rounded-xl text-fg outline-none"
                  />
                  <input
                    type="text"
                    required
                    value={mfaDisableCode}
                    onChange={(e) => setMfaDisableCode(e.target.value)}
                    placeholder="6-digit code"
                    className="w-36 px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono outline-none"
                  />
                </div>
                <button
                  type="submit"
                  disabled={mfaWorking}
                  className="px-4 py-2 rounded-xl bg-red-600/90 text-white font-semibold hover:bg-red-700 disabled:opacity-50"
                >
                  Disable 2FA
                </button>
              </form>
            ) : mfaSetupSecret ? (
              <form onSubmit={handleVerifyMfaSetup} className="space-y-3 max-w-lg">
                <p className="text-muted">
                  Add this secret key to Google Authenticator / 1Password / Authy, then verify with a 6-digit code:
                </p>
                <div className="p-3 rounded-xl bg-slate border border-graphite font-mono text-fg select-all break-all">
                  {mfaSetupSecret}
                </div>
                {mfaSetupUri && (
                  <div className="text-[11px] text-muted break-all font-mono">
                    URI: {mfaSetupUri}
                  </div>
                )}
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    required
                    value={mfaVerifyCode}
                    onChange={(e) => setMfaVerifyCode(e.target.value)}
                    placeholder="Enter 6-digit TOTP code"
                    className="w-48 px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono outline-none"
                  />
                  <button
                    type="submit"
                    disabled={mfaWorking}
                    className="px-4 py-2 rounded-xl bg-primary text-primary-foreground font-semibold"
                  >
                    Verify &amp; Enable
                  </button>
                </div>
              </form>
            ) : (
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-muted">
                  Protect your account with an authenticator app (TOTP).
                </p>
                <button
                  type="button"
                  onClick={handleStartMfaSetup}
                  disabled={mfaWorking}
                  className="px-4 py-2 rounded-xl bg-primary text-primary-foreground font-semibold"
                >
                  Enable Two-Factor Auth
                </button>
              </div>
            )}

            {mfaRecoveryCodes.length > 0 && (
              <div className="p-4 rounded-xl bg-slate border border-emerald/40 space-y-2">
                <div className="font-semibold text-emerald">
                  Save these one-time recovery codes in a safe place:
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 font-mono text-[11px] text-fg">
                  {mfaRecoveryCodes.map((c) => (
                    <span key={c} className="px-2 py-1 rounded bg-carbon border border-graphite text-center">
                      {c}
                    </span>
                  ))}
                </div>
              </div>
            )}

            <div className="pt-3 border-t border-graphite flex items-center justify-between">
              <span className="text-muted">Sign out of all active browser sessions on other devices.</span>
              <button
                type="button"
                onClick={async () => {
                  await logoutAll();
                  router.push("/login");
                }}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate border border-graphite text-red-400 hover:border-red-500/40"
              >
                <LogOut className="w-3.5 h-3.5" />
                Sign Out Everywhere
              </button>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: AI & MODELS (BYO LLM) */}
      {activeTab === "models" && (
        <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-5 shadow-card text-xs">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-graphite pb-4">
            <div>
              <h2 className="text-sm font-heading font-semibold text-fg flex items-center gap-2">
                <Cpu className="w-4 h-4 text-primary" /> Custom LLM &amp; Model Configuration
              </h2>
              <p className="text-muted mt-0.5">
                Use your own OpenAI, Anthropic, Gemini, or self-hosted Ollama key in Workspace Chat. Embeddings stay local so no re-indexing is needed.
              </p>
            </div>

            {isAdminOrOwner && (
              <div className="inline-flex rounded-xl bg-slate border border-graphite p-1 shrink-0">
                <button
                  type="button"
                  onClick={() => {
                    setLlmScope("personal");
                    setLlmTestResult(null);
                  }}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium cursor-pointer ${
                    llmScope === "personal" ? "bg-primary text-primary-foreground" : "text-muted hover:text-fg"
                  }`}
                >
                  My Personal Key
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setLlmScope("workspace");
                    setLlmTestResult(null);
                  }}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium cursor-pointer ${
                    llmScope === "workspace" ? "bg-primary text-primary-foreground" : "text-muted hover:text-fg"
                  }`}
                >
                  Workspace Default
                </button>
              </div>
            )}
          </div>

          <form onSubmit={(e) => handleSaveLlm(e, false)} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block font-medium text-fg mb-1">Provider</label>
                <select
                  value={activeLlm.provider}
                  onChange={(e) => {
                    const p = e.target.value;
                    const firstModel = MODEL_PRESETS[p]?.[0] || "";
                    setActiveLlm((prev) => ({ ...prev, provider: p, model: firstModel }));
                  }}
                  className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg outline-none focus:border-primary"
                >
                  <option value="gemini">Google Gemini</option>
                  <option value="openai">OpenAI (or Compatible)</option>
                  <option value="anthropic">Anthropic Claude</option>
                  <option value="ollama">Ollama (Self-Hosted)</option>
                </select>
              </div>

              <div>
                <label className="block font-medium text-fg mb-1">Model Name</label>
                <input
                  type="text"
                  list="ragify-model-presets"
                  value={activeLlm.model}
                  onChange={(e) => setActiveLlm((prev) => ({ ...prev, model: e.target.value }))}
                  placeholder="e.g. gpt-4o-mini or gemini-3.5-flash-lite"
                  className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono outline-none focus:border-primary"
                />
                <datalist id="ragify-model-presets">
                  {(MODEL_PRESETS[activeLlm.provider] || []).map((m) => (
                    <option key={m} value={m} />
                  ))}
                </datalist>
              </div>
            </div>

            {activeLlm.provider !== "ollama" && (
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="font-medium text-fg">
                    API Key {activeLlm.has_api_key ? `(Saved: ${activeLlm.api_key_hint})` : ""}
                  </label>
                  {activeLlm.has_api_key && (
                    <button
                      type="button"
                      onClick={(e) => handleSaveLlm(e, true)}
                      className="text-[11px] text-red-400 hover:underline cursor-pointer"
                    >
                      Clear Saved Key
                    </button>
                  )}
                </div>
                <input
                  type="password"
                  value={activeLlm.api_key}
                  onChange={(e) => setActiveLlm((prev) => ({ ...prev, api_key: e.target.value }))}
                  placeholder={activeLlm.has_api_key ? "Leave blank to keep saved key" : "Paste your API key (stored encrypted)"}
                  className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono outline-none focus:border-primary"
                />
              </div>
            )}

            <div>
              <label className="block font-medium text-fg mb-1">
                {activeLlm.provider === "ollama" ? "Ollama Base URL *" : "Custom Base URL (optional)"}
              </label>
              <input
                type="url"
                value={activeLlm.base_url}
                onChange={(e) => setActiveLlm((prev) => ({ ...prev, base_url: e.target.value }))}
                placeholder={activeLlm.provider === "ollama" ? "http://localhost:11434" : "https://api.openai.com/v1"}
                className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono outline-none focus:border-primary"
              />
            </div>

            {llmScope === "workspace" && (
              <label className="flex items-center justify-between p-3.5 rounded-xl bg-slate border border-graphite cursor-pointer">
                <div>
                  <span className="font-medium text-fg block">Allow Visual Mermaid Diagrams by Default</span>
                  <span className="text-[11px] text-muted">Assistants can still override this setting individually</span>
                </div>
                <input
                  type="checkbox"
                  checked={workspaceAllowDiagrams}
                  onChange={(e) => setWorkspaceAllowDiagrams(e.target.checked)}
                  className="w-4 h-4 accent-primary"
                />
              </label>
            )}

            {llmTestResult && (
              <div
                className={`p-3 rounded-xl border ${
                  llmTestResult.ok
                    ? "bg-emerald/10 border-emerald/40 text-emerald"
                    : "bg-red-950/40 border-red-800 text-red-300"
                }`}
              >
                {llmTestResult.text}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <button
                type="button"
                onClick={handleTestLlm}
                disabled={testingLlm}
                className="px-4 py-2 rounded-xl bg-slate border border-graphite hover:border-primary/50 text-fg font-semibold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
              >
                {testingLlm && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                Test Connection
              </button>
              <button
                type="submit"
                disabled={savingLlm}
                className="px-4 py-2 rounded-xl bg-primary text-primary-foreground font-semibold hover:bg-primary-hover inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
              >
                {savingLlm && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                Save Settings
              </button>
            </div>
          </form>
        </div>
      )}

      {/* TAB 3: USAGE & LIMITS */}
      {activeTab === "usage" && (
        <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-5 shadow-card text-xs">
          <div className="border-b border-graphite pb-3">
            <h2 className="text-sm font-heading font-semibold text-fg flex items-center gap-2">
              <BarChart3 className="w-4 h-4 text-primary" /> Workspace Usage &amp; Resource Limits
            </h2>
          </div>

          {!usage ? (
            <div className="text-muted py-4">Unable to load usage statistics.</div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {[
                {
                  label: "Documents",
                  used: usage.documents.used_documents,
                  max: usage.documents.is_unlimited ? null : usage.documents.max_documents,
                },
                {
                  label: "Assistants",
                  used: usage.assistants.used,
                  max: usage.assistants.max,
                },
                {
                  label: "Knowledge Spaces",
                  used: usage.spaces.used,
                  max: usage.spaces.max,
                },
                {
                  label: "Team Members",
                  used: usage.members.used,
                  max: usage.members.max,
                },
              ].map((item) => {
                const pct =
                  item.max && item.max > 0 ? Math.min(100, Math.round((item.used / item.max) * 100)) : 0;
                return (
                  <div key={item.label} className="p-4 rounded-xl bg-slate border border-graphite space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-fg">{item.label}</span>
                      <span className="font-mono text-primary font-semibold">
                        {item.max === null ? `${item.used} / Unlimited` : `${item.used} / ${item.max}`}
                      </span>
                    </div>
                    {item.max !== null && (
                      <div className="h-2 rounded-full bg-carbon overflow-hidden">
                        <div
                          className={`h-full rounded-full ${pct >= 100 ? "bg-red-500" : "bg-primary"}`}
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    )}
                  </div>
                );
              })}

              <div className="p-4 rounded-xl bg-slate border border-graphite flex items-center justify-between">
                <span className="font-medium text-fg">Uploaded Storage</span>
                <span className="font-mono text-fg font-semibold">{formatBytes(usage.storage_bytes)}</span>
              </div>
              <div className="p-4 rounded-xl bg-slate border border-graphite flex items-center justify-between">
                <span className="font-medium text-fg">Queries (Last 30 Days)</span>
                <span className="font-mono text-fg font-semibold">{usage.queries_30d}</span>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 4: TEAM & ACCESS */}
      {activeTab === "team" && (
        <div className="space-y-6 text-xs">
          <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4 shadow-card">
            <h2 className="text-sm font-heading font-semibold text-fg border-b border-graphite pb-3">
              Team Members ({members.length})
            </h2>
            <div className="divide-y divide-graphite">
              {members.map((m) => {
                const isSelf = authData?.user?.id === m.user_id;
                return (
                  <div key={m.user_id} className="py-3 flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <span className="font-medium text-fg block">
                        {m.display_name || m.email} {isSelf ? "(You)" : ""}
                      </span>
                      <span className="text-[11px] text-subtle">{m.email}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      {isAdminOrOwner && !isSelf ? (
                        <>
                          <select
                            value={m.role}
                            onChange={(e) => handleChangeMemberRole(m.user_id, e.target.value)}
                            className="px-2.5 py-1 bg-input border border-graphite rounded-lg text-[11px] text-fg outline-none"
                          >
                            {isOwner && <option value="owner">Owner</option>}
                            <option value="admin">Admin</option>
                            <option value="member">Member</option>
                            <option value="viewer">Viewer</option>
                          </select>
                          <button
                            type="button"
                            onClick={() => handleRemoveMember(m)}
                            className="p-1.5 rounded-lg bg-slate border border-graphite text-muted hover:text-red-400"
                            title="Remove member"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </>
                      ) : (
                        <span className="px-2 py-0.5 rounded text-[10px] uppercase font-mono bg-slate border border-graphite text-muted">
                          {m.role}
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {isAdminOrOwner && (
            <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4 shadow-card">
              <div className="flex items-center gap-2 border-b border-graphite pb-3">
                <UserPlus className="w-4 h-4 text-primary" />
                <h2 className="text-sm font-heading font-semibold text-fg">Invite Team Member</h2>
              </div>
              <form onSubmit={handleSendInvite} className="flex flex-col sm:flex-row gap-3">
                <input
                  type="email"
                  required
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  placeholder="colleague@company.com"
                  className="flex-1 px-3 py-2 bg-input border border-graphite rounded-xl text-fg placeholder-faint focus:border-primary outline-none"
                />
                <select
                  value={inviteRole}
                  onChange={(e) => setInviteRole(e.target.value)}
                  className="px-3 py-2 bg-input border border-graphite rounded-xl text-fg focus:border-primary outline-none"
                >
                  <option value="member">Member</option>
                  <option value="admin">Admin</option>
                  <option value="viewer">Viewer</option>
                </select>
                <button
                  type="submit"
                  disabled={inviting || !inviteEmail.trim()}
                  className="px-4 py-2 bg-primary text-primary-foreground font-semibold rounded-xl hover:bg-primary-hover flex items-center justify-center gap-1.5 disabled:opacity-50"
                >
                  {inviting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                  Send Invite
                </button>
              </form>

              {invites.length > 0 && (
                <div className="pt-3 border-t border-graphite space-y-2">
                  <div className="font-semibold text-fg">Pending Invitations ({invites.length})</div>
                  {invites.map((inv) => (
                    <div key={inv.id} className="flex flex-wrap items-center justify-between gap-2 p-2.5 rounded-xl bg-slate border border-graphite">
                      <div>
                        <span className="font-medium text-fg">{inv.email}</span>
                        <span className="ml-2 text-[10px] font-mono uppercase text-primary">{inv.role}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => handleResendInvite(inv.id)}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-carbon border border-graphite text-fg hover:border-primary/50"
                        >
                          <RefreshCw className="w-3 h-3" /> Resend
                        </button>
                        <button
                          type="button"
                          onClick={() => handleRevokeInvite(inv.id)}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-carbon border border-graphite text-red-400 hover:border-red-500/50"
                        >
                          Revoke
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* TAB 5: APPEARANCE & PREFERENCES */}
      {activeTab === "appearance" && (
        <div className="space-y-6 text-xs">
          <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4 shadow-card">
            <div className="flex items-center gap-2 border-b border-graphite pb-3">
              <Palette className="w-4 h-4 text-primary" />
              <h2 className="text-sm font-heading font-semibold text-fg">Theme</h2>
            </div>
            <p className="text-muted">Choose Light, Dark, or System to follow your device setting.</p>
            <div className="max-w-md">
              <ThemeSwitcher variant="full" />
            </div>
          </div>

          <form onSubmit={handleSavePreferences} className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4 shadow-card">
            <h2 className="text-sm font-heading font-semibold text-fg border-b border-graphite pb-3">
              Chat Preferences
            </h2>
            <div>
              <label className="block font-medium text-fg mb-1">Response Detail Style</label>
              <select
                value={responseStyle}
                onChange={(e) => setResponseStyle(e.target.value)}
                className="w-full sm:w-64 px-3 py-2 bg-input border border-graphite rounded-xl text-fg outline-none focus:border-primary"
              >
                <option value="balanced">Balanced (Default)</option>
                <option value="concise">Concise</option>
                <option value="detailed">Detailed</option>
              </select>
            </div>
            <label className="flex items-center justify-between p-3 rounded-xl bg-slate border border-graphite cursor-pointer max-w-md">
              <span className="text-fg">Auto-expand evidence drawer details when inspecting citations</span>
              <input
                type="checkbox"
                checked={autoExpandCitations}
                onChange={(e) => setAutoExpandCitations(e.target.checked)}
                className="w-4 h-4 accent-primary"
              />
            </label>
            <button
              type="submit"
              disabled={savingPrefs}
              className="px-4 py-2 rounded-xl bg-primary text-primary-foreground font-semibold inline-flex items-center gap-1.5"
            >
              {savingPrefs && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Save Preferences
            </button>
          </form>
        </div>
      )}

      {/* TAB 6: WEBHOOKS & DANGER ZONE */}
      {activeTab === "webhooks" && (
        <div className="space-y-6 text-xs">
          {isAdminOrOwner && (
            <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4 shadow-card">
              <div className="flex items-center gap-2 border-b border-graphite pb-3">
                <Webhook className="w-4 h-4 text-primary" />
                <h2 className="text-sm font-heading font-semibold text-fg">Workspace Webhooks</h2>
              </div>
              <form onSubmit={handleAddWebhook} className="flex flex-col sm:flex-row gap-2">
                <input
                  type="url"
                  required
                  value={newWebhookUrl}
                  onChange={(e) => setNewWebhookUrl(e.target.value)}
                  placeholder="https://your-server.com/webhooks/ragify"
                  className="flex-1 px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono outline-none focus:border-primary"
                />
                <button
                  type="submit"
                  disabled={savingWebhook}
                  className="px-4 py-2 rounded-xl bg-primary text-primary-foreground font-semibold"
                >
                  Add Webhook
                </button>
              </form>
              {webhooks.length === 0 ? (
                <p className="text-muted">No webhooks configured yet.</p>
              ) : (
                <div className="space-y-2">
                  {webhooks.map((w) => (
                    <div key={w.id} className="flex items-center justify-between p-3 rounded-xl bg-slate border border-graphite">
                      <span className="font-mono text-fg truncate mr-3">{w.url}</span>
                      <button
                        type="button"
                        onClick={() => handleDeleteWebhook(w.id)}
                        className="text-red-400 hover:underline shrink-0"
                      >
                        Remove
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {isOwner && (
            <div className="p-6 rounded-2xl bg-red-950/20 border border-red-900/40 space-y-4">
              <div className="flex items-center gap-2 text-red-400">
                <AlertTriangle className="w-4 h-4" />
                <h2 className="text-sm font-heading font-semibold">Delete Workspace</h2>
              </div>
              <p className="text-muted leading-relaxed">
                Deleting this workspace permanently removes all knowledge spaces, assistants, API keys, and indexed data. This action cannot be reversed.
              </p>
              <form onSubmit={handleDeleteWorkspace} className="space-y-3 pt-1">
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
                    className="w-full sm:w-80 px-3 py-2 bg-input border border-red-900/60 rounded-xl text-fg font-mono focus:border-red-500 outline-none"
                  />
                </div>
                <button
                  type="submit"
                  disabled={deleting || confirmSlug !== authData?.tenant?.slug}
                  className="px-4 py-2 bg-red-600 text-white font-semibold rounded-xl hover:bg-red-700 transition-colors flex items-center gap-1.5 disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  {deleting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                  Delete This Workspace
                </button>
              </form>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
