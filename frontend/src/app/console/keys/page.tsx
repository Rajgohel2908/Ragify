"use client";

import React, { useState, useEffect } from "react";
import {
  Key,
  Plus,
  Copy,
  Check,
  Trash2,
  AlertCircle,
  ShieldCheck,
  Loader2,
  ArrowLeft,
  Terminal,
  Globe,
  Lock,
  Layers,
  Sliders,
  Edit3,
} from "lucide-react";
import { authFetch } from "@/lib/auth";
import { usePopup } from "@/components/PopupProvider";
import Sheet from "@/components/ui/Sheet";
import Button from "@/components/ui/Button";

interface PersonaConfig {
  assistant_name?: string;
  tone: "professional" | "friendly" | "concise" | "custom";
  custom_instructions?: string;
  response_language?: string;
  allow_client_overrides: boolean;
}

interface KeyItem {
  id: number;
  name: string;
  key_prefix: string;
  kind: "pk" | "sk";
  allowed_origins: string[];
  allowed_space_ids?: number[];
  allowed_spaces?: Array<{ id: number; name: string }>;
  default_assistant_id?: number | null;
  default_assistant?: { id: number; name: string; slug: string } | null;
  persona_config?: PersonaConfig;
  rate_limit_rpm: number;
  created_at: string;
  last_used_at: string | null;
  revoked: boolean;
}

interface SpaceOption {
  id: number;
  name: string;
}

interface AssistantOption {
  id: number;
  name: string;
  slug: string;
}

type PageView = "list" | "create" | "revealed";

const DEFAULT_PERSONA: PersonaConfig = {
  assistant_name: "",
  tone: "professional",
  custom_instructions: "",
  response_language: "auto",
  allow_client_overrides: false,
};

export default function ApiKeysPage() {
  const { confirm, notify } = usePopup();
  const [keys, setKeys] = useState<KeyItem[]>([]);
  const [spaces, setSpaces] = useState<SpaceOption[]>([]);
  const [assistants, setAssistants] = useState<AssistantOption[]>([]);
  const [loading, setLoading] = useState(true);
  const [view, setView] = useState<PageView>("list");
  const [copied, setCopied] = useState(false);
  const [copiedSnippet, setCopiedSnippet] = useState<string | null>(null);

  // Create form state
  const [name, setName] = useState("");
  const [kind, setKind] = useState<"pk" | "sk">("pk");
  const [allowedOrigins, setAllowedOrigins] = useState("https://ragify.rajgohel.tech");
  const [selectedSpaceIds, setSelectedSpaceIds] = useState<number[]>([]);
  const [defaultAssistantId, setDefaultAssistantId] = useState<number | "">("");
  const [persona, setPersona] = useState<PersonaConfig>(DEFAULT_PERSONA);
  const [rateLimitRpm, setRateLimitRpm] = useState(60);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // One-time revealed key
  const [revealedKey, setRevealedKey] = useState<string | null>(null);
  const [revealedKind, setRevealedKind] = useState<"pk" | "sk">("pk");
  const [revealedSlug, setRevealedSlug] = useState<string | null>(null);
  const [revealedHasSpaces, setRevealedHasSpaces] = useState(false);

  // Edit existing key sheet
  const [editingKey, setEditingKey] = useState<KeyItem | null>(null);
  const [editOrigins, setEditOrigins] = useState("");
  const [editSpaceIds, setEditSpaceIds] = useState<number[]>([]);
  const [editAssistantId, setEditAssistantId] = useState<number | "">("");
  const [editPersona, setEditPersona] = useState<PersonaConfig>(DEFAULT_PERSONA);
  const [savingEdit, setSavingEdit] = useState(false);

  const loadData = async () => {
    setError(null);
    try {
      const [kRes, spRes, asstRes] = await Promise.all([
        authFetch("/api/api-keys"),
        authFetch("/api/spaces"),
        authFetch("/api/assistants"),
      ]);
      if (!kRes.ok) {
        const data = await kRes.json().catch(() => ({}));
        setError(data.detail || `Failed to load API keys (${kRes.status})`);
        return;
      }
      setKeys(await kRes.json());
      if (spRes.ok) {
        const sp = await spRes.json();
        setSpaces(Array.isArray(sp) ? sp : []);
      }
      if (asstRes.ok) {
        const asst = await asstRes.json();
        setAssistants(Array.isArray(asst) ? asst : []);
      }
    } catch (err: any) {
      setError(err?.message || "Network error loading API keys");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const toggleSpace = (id: number, list: number[], setter: (v: number[]) => void) => {
    setter(list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setCreating(true);

    try {
      const originsArray = allowedOrigins
        .split(",")
        .map((o) => o.trim())
        .filter(Boolean);

      const res = await authFetch("/api/api-keys", {
        method: "POST",
        body: JSON.stringify({
          name,
          kind,
          allowed_origins: kind === "pk" ? originsArray : [],
          allowed_space_ids: selectedSpaceIds,
          default_assistant_id: defaultAssistantId === "" ? null : Number(defaultAssistantId),
          persona_config: {
            assistant_name: persona.assistant_name?.trim() || undefined,
            tone: persona.tone,
            custom_instructions: persona.custom_instructions?.trim() || undefined,
            response_language: persona.response_language?.trim() || "auto",
            allow_client_overrides: persona.allow_client_overrides,
          },
          rate_limit_rpm: rateLimitRpm,
        }),
      });

      if (!res.ok) {
        let msg = "Failed to create API key";
        try {
          const data = await res.json();
          msg = data.detail || msg;
        } catch {
          msg = `Server returned ${res.status}: ${res.statusText || "Internal Error"}`;
        }
        setError(msg);
        return;
      }

      const data = await res.json();
      const chosenAsst =
        defaultAssistantId !== ""
          ? assistants.find((a) => a.id === Number(defaultAssistantId))?.slug || null
          : null;
      setRevealedKey(data.raw_key);
      setRevealedKind(kind);
      setRevealedSlug(chosenAsst);
      setRevealedHasSpaces(selectedSpaceIds.length > 0 || chosenAsst !== null);
      setName("");
      setSelectedSpaceIds([]);
      setDefaultAssistantId("");
      setPersona(DEFAULT_PERSONA);
      setView("revealed");
      loadData();
    } catch (err: any) {
      setError(err?.message || "Network error connecting to service");
    } finally {
      setCreating(false);
    }
  };

  const openEditSheet = (k: KeyItem) => {
    setEditingKey(k);
    setEditOrigins((k.allowed_origins || []).join(", "));
    setEditSpaceIds(k.allowed_space_ids || []);
    setEditAssistantId(k.default_assistant_id ?? "");
    setEditPersona({
      ...DEFAULT_PERSONA,
      ...(k.persona_config || {}),
    });
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingKey) return;
    setSavingEdit(true);
    try {
      const originsArray = editOrigins
        .split(",")
        .map((o) => o.trim())
        .filter(Boolean);

      const res = await authFetch(`/api/api-keys/${editingKey.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          allowed_origins: editingKey.kind === "pk" ? originsArray : undefined,
          allowed_space_ids: editSpaceIds,
          default_assistant_id: editAssistantId === "" ? null : Number(editAssistantId),
          persona_config: {
            assistant_name: editPersona.assistant_name?.trim() || undefined,
            tone: editPersona.tone,
            custom_instructions: editPersona.custom_instructions?.trim() || undefined,
            response_language: editPersona.response_language?.trim() || "auto",
            allow_client_overrides: editPersona.allow_client_overrides,
          },
        }),
      });
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        throw new Error(d.detail || "Failed to update API key");
      }
      notify("API key settings updated.", "success");
      setEditingKey(null);
      loadData();
    } catch (err: any) {
      notify(err.message || "Update failed", "error");
    } finally {
      setSavingEdit(false);
    }
  };

  const handleRevoke = async (id: number) => {
    const ok = await confirm({
      title: "Revoke API Key?",
      message: "Revoking this key will immediately reject all requests using it. This cannot be undone.",
      confirmLabel: "Revoke Key",
      variant: "danger",
    });
    if (!ok) return;
    try {
      const res = await authFetch(`/api/api-keys/${id}`, { method: "DELETE" });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        notify(data.detail || "Failed to revoke API key.", "error");
        return;
      }
      notify("API key revoked.", "success");
      loadData();
    } catch (err: any) {
      notify(err?.message || "Failed to revoke API key.", "error");
    }
  };

  const copyKey = () => {
    if (!revealedKey) return;
    navigator.clipboard.writeText(revealedKey);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const copySnippet = (id: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedSnippet(id);
    setTimeout(() => setCopiedSnippet(null), 2000);
  };

  const activeCount = keys.filter((k) => !k.revoked).length;
  const pkCount = keys.filter((k) => !k.revoked && k.kind === "pk").length;
  const skCount = keys.filter((k) => !k.revoked && k.kind === "sk").length;

  const origin = (
    process.env.NEXT_PUBLIC_SITE_URL ||
    (typeof window !== "undefined" &&
    !/^(localhost|127\.0\.0\.1|10\.|192\.168\.)/.test(window.location.hostname)
      ? window.location.origin
      : "https://ragify.rajgohel.tech")
  ).replace(/\/+$/, "");

  // ── Page View: Create API Key ─────────────────────────────────────────────
  if (view === "create") {
    return (
      <div className="max-w-3xl mx-auto space-y-6">
        <button
          type="button"
          onClick={() => {
            setError(null);
            setView("list");
          }}
          className="inline-flex items-center gap-1.5 text-xs text-muted hover:text-fg transition-colors cursor-pointer"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Back to API Keys
        </button>

        <div>
          <h1 className="text-xl font-heading font-semibold text-fg tracking-tight">
            Create API Key
          </h1>
          <p className="text-xs text-muted mt-1">
            Scope access to specific Knowledge Spaces and customize how answers sound on your website.
          </p>
        </div>

        <form
          onSubmit={handleCreate}
          className="bg-card border border-graphite rounded-[14px] p-6 space-y-6 text-xs"
        >
          {error && (
            <div className="p-3 rounded-[10px] bg-crimson/10 border border-crimson/30 flex items-start gap-2 text-crimson">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <div>
            <label className="block font-medium text-fg mb-1.5">Key Label</label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Company Website Bot"
              className="w-full h-10 px-3.5 bg-input border border-graphite rounded-[10px] text-[16px] sm:text-xs text-fg placeholder-faint focus:border-primary outline-none"
            />
          </div>

          <div>
            <label className="block font-medium text-fg mb-1.5">Key Type</label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => setKind("pk")}
                className={`p-4 rounded-[10px] border text-left transition-colors cursor-pointer ${
                  kind === "pk"
                    ? "bg-primary/10 border-primary text-fg"
                    : "bg-slate border-graphite text-muted hover:text-fg"
                }`}
              >
                <div className="flex items-center gap-2 font-semibold text-fg">
                  <Globe className="w-4 h-4 text-primary" />
                  Publishable (pk)
                </div>
                <div className="text-[11px] text-subtle mt-1">
                  Client-side websites. Exchanges via <code className="font-mono">/api/v1/session</code> with origin check.
                </div>
              </button>
              <button
                type="button"
                onClick={() => setKind("sk")}
                className={`p-4 rounded-[10px] border text-left transition-colors cursor-pointer ${
                  kind === "sk"
                    ? "bg-primary/10 border-primary text-fg"
                    : "bg-slate border-graphite text-muted hover:text-fg"
                }`}
              >
                <div className="flex items-center gap-2 font-semibold text-fg">
                  <Lock className="w-4 h-4 text-primary" />
                  Secret (sk)
                </div>
                <div className="text-[11px] text-subtle mt-1">
                  Server-side backends. Calls <code className="font-mono">/api/v1/chat</code> directly via Bearer token.
                </div>
              </button>
            </div>
          </div>

          {kind === "pk" && (
            <div>
              <label className="block font-medium text-fg mb-1.5">
                Allowed Origins (comma separated)
              </label>
              <input
                type="text"
                required
                value={allowedOrigins}
                onChange={(e) => setAllowedOrigins(e.target.value)}
                placeholder="https://company.com, https://app.company.com"
                className="w-full h-10 px-3.5 bg-input border border-graphite rounded-[10px] text-[16px] sm:text-xs text-fg placeholder-faint focus:border-primary outline-none font-mono"
              />
            </div>
          )}

          {/* Knowledge Spaces Scoping */}
          <div className="pt-4 border-t border-graphite space-y-3">
            <div className="flex items-center gap-2 text-fg font-semibold">
              <Layers className="w-4 h-4 text-primary" />
              <span>Knowledge Spaces Access</span>
            </div>
            <p className="text-[11px] text-muted">
              Select which Knowledge Spaces this key can retrieve from. Leave empty to inherit from the chosen assistant.
            </p>
            {spaces.length === 0 ? (
              <div className="p-3 rounded-[10px] bg-slate border border-graphite text-subtle">
                No Knowledge Spaces created yet.
              </div>
            ) : (
              <div className="flex flex-wrap gap-2">
                {spaces.map((sp) => {
                  const selected = selectedSpaceIds.includes(sp.id);
                  return (
                    <button
                      key={sp.id}
                      type="button"
                      onClick={() => toggleSpace(sp.id, selectedSpaceIds, setSelectedSpaceIds)}
                      className={`px-3 py-1.5 rounded-full border text-xs font-medium transition-colors cursor-pointer ${
                        selected
                          ? "bg-primary/15 border-primary text-primary"
                          : "bg-slate border-graphite text-muted hover:text-fg"
                      }`}
                    >
                      {selected ? "✓ " : ""}{sp.name}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {/* Default Assistant + Website Personalization */}
          <div className="pt-4 border-t border-graphite space-y-4">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div className="flex items-center gap-2 text-fg font-semibold">
                <Sliders className="w-4 h-4 text-primary" />
                <span>Website Assistant Personalization</span>
              </div>
              <span className="text-[11px] text-subtle">
                No diagrams &bull; Chat sharing disabled
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
              <div>
                <label className="block font-medium text-muted mb-1">
                  Bind Assistant (Optional)
                </label>
                <select
                  value={defaultAssistantId}
                  onChange={(e) => setDefaultAssistantId(e.target.value ? Number(e.target.value) : "")}
                  className="w-full h-10 px-3 bg-input border border-graphite rounded-[10px] text-xs text-fg focus:border-primary outline-none"
                >
                  <option value="">Key-only (use selected spaces)</option>
                  {assistants.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name} ({a.slug})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block font-medium text-muted mb-1">
                  Assistant Display Name
                </label>
                <input
                  type="text"
                  value={persona.assistant_name || ""}
                  onChange={(e) => setPersona({ ...persona, assistant_name: e.target.value })}
                  placeholder="e.g. Acme Help Bot"
                  className="w-full h-10 px-3.5 bg-input border border-graphite rounded-[10px] text-[16px] sm:text-xs text-fg placeholder-faint focus:border-primary outline-none"
                />
              </div>

              <div>
                <label className="block font-medium text-muted mb-1">Tone</label>
                <select
                  value={persona.tone}
                  onChange={(e) =>
                    setPersona({ ...persona, tone: e.target.value as PersonaConfig["tone"] })
                  }
                  className="w-full h-10 px-3 bg-input border border-graphite rounded-[10px] text-xs text-fg focus:border-primary outline-none"
                >
                  <option value="professional">Professional</option>
                  <option value="friendly">Friendly</option>
                  <option value="concise">Concise</option>
                  <option value="custom">Custom</option>
                </select>
              </div>

              <div>
                <label className="block font-medium text-muted mb-1">Response Language</label>
                <input
                  type="text"
                  value={persona.response_language || "auto"}
                  onChange={(e) => setPersona({ ...persona, response_language: e.target.value })}
                  placeholder="auto, English, Hindi, Hinglish..."
                  className="w-full h-10 px-3.5 bg-input border border-graphite rounded-[10px] text-[16px] sm:text-xs text-fg placeholder-faint focus:border-primary outline-none"
                />
              </div>
            </div>

            <div>
              <label className="block font-medium text-muted mb-1">
                Custom Brand / Style Instructions
              </label>
              <textarea
                rows={3}
                value={persona.custom_instructions || ""}
                onChange={(e) => setPersona({ ...persona, custom_instructions: e.target.value })}
                placeholder="e.g. Answer in 2-3 short bullet points using our brand voice. Always cite sources."
                className="w-full p-3 bg-input border border-graphite rounded-[10px] text-[16px] sm:text-xs text-fg placeholder-faint focus:border-primary outline-none"
              />
            </div>

            <label className="flex items-center gap-2.5 text-xs text-fg cursor-pointer select-none">
              <input
                type="checkbox"
                checked={persona.allow_client_overrides}
                onChange={(e) =>
                  setPersona({ ...persona, allow_client_overrides: e.target.checked })
                }
                className="rounded border-graphite"
              />
              <span>
                Allow client website requests to pass per-request <code className="font-mono text-primary">personalization</code> (tone/language/style)
              </span>
            </label>
          </div>

          <div>
            <label className="block font-medium text-muted mb-1.5">
              Rate Limit (Requests Per Minute)
            </label>
            <input
              type="number"
              min={1}
              max={1000}
              value={rateLimitRpm}
              onChange={(e) => setRateLimitRpm(Number(e.target.value))}
              className="w-full max-w-xs h-10 px-3.5 bg-input border border-graphite rounded-[10px] text-fg focus:border-primary outline-none font-mono"
            />
          </div>

          <div className="flex items-center justify-end gap-2 pt-4 border-t border-graphite">
            <Button variant="secondary" onClick={() => setView("list")}>
              Cancel
            </Button>
            <Button
              type="submit"
              variant="primary"
              loading={creating}
              disabled={!name.trim()}
            >
              Generate Key
            </Button>
          </div>
        </form>
      </div>
    );
  }

  // ── Page View: One-time Revealed Key & Quickstart ─────────────────────────
  if (view === "revealed" && revealedKey) {
    const bodyExample = revealedSlug
      ? `{ assistant_slug: "${revealedSlug}", message: "Hello" }`
      : revealedHasSpaces
      ? `{ message: "Hello" }`
      : `{ assistant_slug: "your-assistant", message: "Hello" }`;

    const curlBody = revealedSlug
      ? `{"assistant_slug":"${revealedSlug}","message":"Hello"}`
      : revealedHasSpaces
      ? `{"message":"Hello"}`
      : `{"assistant_slug":"your-assistant","message":"Hello"}`;

    const skSnippet = `curl -X POST "${origin}/api/v1/chat" \\
  -H "Authorization: Bearer ${revealedKey}" \\
  -H "Content-Type: application/json" \\
  -d '${curlBody}'`;

    const pkSnippet = `// 1. Exchange publishable key for short-lived session token
const s = await fetch("${origin}/api/v1/session", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ publishable_key: "${revealedKey}" })
}).then(r => r.json());

// 2. Call /api/v1/chat with session_token (diagrams & sharing disabled)
const res = await fetch("${origin}/api/v1/chat", {
  method: "POST",
  headers: {
    "Authorization": \`Bearer \${s.session_token}\`,
    "Content-Type": "application/json"
  },
  body: JSON.stringify(${bodyExample})
});`;

    const snippet = revealedKind === "sk" ? skSnippet : pkSnippet;

    return (
      <div className="max-w-3xl mx-auto space-y-6">
        <div className="bg-card border border-graphite rounded-[14px] p-6 space-y-5">
          <div className="flex items-center gap-2 text-primary">
            <ShieldCheck className="w-5 h-5" />
            <h2 className="text-base font-heading font-semibold text-fg">
              API Key Generated
            </h2>
          </div>

          <div className="p-3.5 bg-amber/10 border border-amber/30 rounded-[10px] text-xs text-amber">
            <p className="font-semibold mb-1">Save this key now</p>
            <p className="text-[11px] leading-relaxed">
              For your security, only a SHA-256 hash is stored in the database. This raw key will never be shown again.
            </p>
          </div>

          <div className="p-3.5 bg-slate border border-graphite rounded-[10px] flex items-center justify-between font-mono text-xs text-primary break-all">
            <span>{revealedKey}</span>
            <button
              type="button"
              onClick={copyKey}
              className="ml-3 shrink-0 p-2 rounded-[10px] bg-graphite text-fg hover:text-primary transition-colors cursor-pointer"
              title="Copy API key"
            >
              {copied ? <Check className="w-4 h-4 text-primary" /> : <Copy className="w-4 h-4" />}
            </button>
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-muted flex items-center gap-1.5">
                <Terminal className="w-3.5 h-3.5 text-primary" />
                {revealedKind === "sk" ? "Server-Side Usage (cURL)" : "Client-Side Usage (Fetch)"}
              </span>
              <button
                type="button"
                onClick={() => copySnippet("revealed", snippet)}
                className="text-[11px] font-mono text-primary hover:underline cursor-pointer"
              >
                {copiedSnippet === "revealed" ? "Copied!" : "Copy snippet"}
              </button>
            </div>
            <pre className="p-3.5 rounded-[10px] bg-input border border-graphite text-[11px] font-mono text-fg overflow-x-auto">
              {snippet}
            </pre>
          </div>

          <Button
            variant="primary"
            className="w-full"
            onClick={() => {
              setRevealedKey(null);
              setView("list");
            }}
          >
            I have saved this key safely — Back to API Keys
          </Button>
        </div>
      </div>
    );
  }

  // ── Page View: API Keys Directory ─────────────────────────────────────────
  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-xl font-heading font-semibold text-fg tracking-tight">
            API Keys
          </h1>
          <p className="text-xs text-muted mt-1">
            Scoped API keys with Knowledge Space limits and personalized website behavior (no diagrams, no chat sharing).
          </p>
        </div>

        <Button
          variant="primary"
          onClick={() => {
            setError(null);
            setRevealedKey(null);
            setView("create");
          }}
        >
          <Plus className="w-3.5 h-3.5" />
          Create API Key
        </Button>
      </div>

      {error && (
        <div className="p-3 rounded-[10px] bg-crimson/10 border border-crimson/30 flex items-start gap-2 text-xs text-crimson">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {/* Summary Strip */}
      <div className="grid grid-cols-3 gap-4">
        <div className="bg-card border border-graphite rounded-[14px] p-4">
          <div className="text-[11px] font-mono text-subtle">Active Keys</div>
          <div className="text-2xl font-heading font-semibold text-fg mt-1 tabular-nums">{activeCount}</div>
        </div>
        <div className="bg-card border border-graphite rounded-[14px] p-4">
          <div className="text-[11px] font-mono text-subtle">Publishable (pk)</div>
          <div className="text-2xl font-heading font-semibold text-fg mt-1 tabular-nums">{pkCount}</div>
        </div>
        <div className="bg-card border border-graphite rounded-[14px] p-4">
          <div className="text-[11px] font-mono text-subtle">Secret (sk)</div>
          <div className="text-2xl font-heading font-semibold text-fg mt-1 tabular-nums">{skCount}</div>
        </div>
      </div>

      {/* Keys Table */}
      {loading ? (
        <div className="p-12 text-center text-primary flex justify-center">
          <Loader2 className="w-6 h-6 animate-spin" />
        </div>
      ) : keys.length === 0 ? (
        <div className="p-12 text-center rounded-[14px] bg-card border border-graphite space-y-3">
          <Key className="w-10 h-10 text-faint mx-auto" />
          <h3 className="text-sm font-heading font-medium text-fg">No API keys created</h3>
          <p className="text-xs text-subtle max-w-sm mx-auto">
            Generate an API key to authenticate requests against the public chat API or embed assistants.
          </p>
        </div>
      ) : (
        <div className="bg-card border border-graphite rounded-[14px] overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate border-b border-graphite text-muted text-[11px]">
                <tr>
                  <th className="py-3 px-4 font-medium">Name</th>
                  <th className="py-3 px-4 font-medium">Prefix</th>
                  <th className="py-3 px-4 font-medium">Spaces &amp; Persona</th>
                  <th className="py-3 px-4 font-medium">Allowed Origins</th>
                  <th className="py-3 px-4 font-medium">RPM</th>
                  <th className="py-3 px-4 font-medium">Last Used</th>
                  <th className="py-3 px-4 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-graphite">
                {keys.map((k) => (
                  <tr key={k.id} className="hover:bg-slate/50 transition-colors">
                    <td className="py-3.5 px-4 font-medium text-fg">
                      <div>{k.name}</div>
                      <span className="inline-block mt-1 px-1.5 py-0.5 rounded text-[10px] uppercase font-mono bg-slate border border-graphite text-muted">
                        {k.kind}
                      </span>
                      {k.revoked && (
                        <span className="ml-1.5 px-1.5 py-0.5 rounded bg-crimson/10 border border-crimson/30 text-[10px] text-crimson">
                          Revoked
                        </span>
                      )}
                    </td>
                    <td className="py-3.5 px-4 font-mono text-primary">
                      {k.key_prefix}••••
                    </td>
                    <td className="py-3.5 px-4 space-y-1">
                      <div className="flex flex-wrap gap-1">
                        {k.allowed_spaces && k.allowed_spaces.length > 0 ? (
                          k.allowed_spaces.map((sp) => (
                            <span
                              key={sp.id}
                              className="px-2 py-0.5 rounded-full bg-primary/10 text-primary text-[10px] font-medium"
                            >
                              {sp.name}
                            </span>
                          ))
                        ) : (
                          <span className="text-[11px] text-subtle">
                            {k.default_assistant ? `Via ${k.default_assistant.name}` : "Assistant spaces"}
                          </span>
                        )}
                      </div>
                      {k.persona_config?.tone && (
                        <div className="text-[10px] text-muted">
                          Tone: {k.persona_config.tone}
                          {k.persona_config.assistant_name ? ` • ${k.persona_config.assistant_name}` : ""}
                        </div>
                      )}
                    </td>
                    <td className="py-3.5 px-4 font-mono text-[11px] text-subtle max-w-[200px] truncate">
                      {k.kind === "pk"
                        ? k.allowed_origins?.length
                          ? k.allowed_origins.join(", ")
                          : "Any"
                        : "Server-side"}
                    </td>
                    <td className="py-3.5 px-4 font-mono text-muted tabular-nums">
                      {k.rate_limit_rpm}
                    </td>
                    <td className="py-3.5 px-4 text-subtle">
                      {k.last_used_at ? new Date(k.last_used_at).toLocaleDateString() : "Never"}
                    </td>
                    <td className="py-3.5 px-4 text-right">
                      {!k.revoked && (
                        <div className="inline-flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => openEditSheet(k)}
                            className="w-8 h-8 inline-flex items-center justify-center rounded-[10px] text-muted hover:text-primary hover:bg-slate transition-colors cursor-pointer"
                            title="Edit spaces & personalization"
                            aria-label="Edit spaces & personalization"
                          >
                            <Edit3 className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleRevoke(k.id)}
                            className="w-8 h-8 inline-flex items-center justify-center rounded-[10px] text-subtle hover:text-crimson hover:bg-crimson/10 transition-colors cursor-pointer"
                            title="Revoke key"
                            aria-label="Revoke key"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Edit Spaces & Personalization Sheet */}
      <Sheet
        open={Boolean(editingKey)}
        onClose={() => setEditingKey(null)}
        title={editingKey ? `Configure ${editingKey.name}` : "Configure Key"}
        description="Update allowed Knowledge Spaces and website personalization (no diagrams, no sharing)."
      >
        {editingKey && (
          <form onSubmit={handleSaveEdit} className="space-y-5 text-xs">
            {editingKey.kind === "pk" && (
              <div>
                <label className="block font-medium text-fg mb-1.5">
                  Allowed Origins (comma separated)
                </label>
                <input
                  type="text"
                  value={editOrigins}
                  onChange={(e) => setEditOrigins(e.target.value)}
                  className="w-full h-10 px-3 bg-input border border-graphite rounded-[10px] font-mono text-fg focus:border-primary outline-none"
                />
              </div>
            )}

            <div>
              <label className="block font-medium text-fg mb-1.5">Knowledge Spaces</label>
              <div className="flex flex-wrap gap-2">
                {spaces.map((sp) => {
                  const selected = editSpaceIds.includes(sp.id);
                  return (
                    <button
                      key={sp.id}
                      type="button"
                      onClick={() => toggleSpace(sp.id, editSpaceIds, setEditSpaceIds)}
                      className={`px-3 py-1.5 rounded-full border text-xs font-medium transition-colors cursor-pointer ${
                        selected
                          ? "bg-primary/15 border-primary text-primary"
                          : "bg-slate border-graphite text-muted hover:text-fg"
                      }`}
                    >
                      {selected ? "✓ " : ""}{sp.name}
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <label className="block font-medium text-fg mb-1.5">
                Bind Assistant (Optional)
              </label>
              <select
                value={editAssistantId}
                onChange={(e) => setEditAssistantId(e.target.value ? Number(e.target.value) : "")}
                className="w-full h-10 px-3 bg-input border border-graphite rounded-[10px] text-fg focus:border-primary outline-none"
              >
                <option value="">Key-only (use selected spaces)</option>
                {assistants.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} ({a.slug})
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block font-medium text-muted mb-1">Display Name</label>
                <input
                  type="text"
                  value={editPersona.assistant_name || ""}
                  onChange={(e) =>
                    setEditPersona({ ...editPersona, assistant_name: e.target.value })
                  }
                  className="w-full h-10 px-3 bg-input border border-graphite rounded-[10px] text-fg focus:border-primary outline-none"
                />
              </div>
              <div>
                <label className="block font-medium text-muted mb-1">Tone</label>
                <select
                  value={editPersona.tone}
                  onChange={(e) =>
                    setEditPersona({
                      ...editPersona,
                      tone: e.target.value as PersonaConfig["tone"],
                    })
                  }
                  className="w-full h-10 px-3 bg-input border border-graphite rounded-[10px] text-fg focus:border-primary outline-none"
                >
                  <option value="professional">Professional</option>
                  <option value="friendly">Friendly</option>
                  <option value="concise">Concise</option>
                  <option value="custom">Custom</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block font-medium text-muted mb-1">Response Language</label>
              <input
                type="text"
                value={editPersona.response_language || "auto"}
                onChange={(e) =>
                  setEditPersona({ ...editPersona, response_language: e.target.value })
                }
                className="w-full h-10 px-3 bg-input border border-graphite rounded-[10px] text-fg focus:border-primary outline-none"
              />
            </div>

            <div>
              <label className="block font-medium text-muted mb-1">Custom Instructions</label>
              <textarea
                rows={3}
                value={editPersona.custom_instructions || ""}
                onChange={(e) =>
                  setEditPersona({ ...editPersona, custom_instructions: e.target.value })
                }
                className="w-full p-3 bg-input border border-graphite rounded-[10px] text-fg focus:border-primary outline-none"
              />
            </div>

            <label className="flex items-center gap-2 text-xs text-fg cursor-pointer">
              <input
                type="checkbox"
                checked={editPersona.allow_client_overrides}
                onChange={(e) =>
                  setEditPersona({
                    ...editPersona,
                    allow_client_overrides: e.target.checked,
                  })
                }
              />
              <span>Allow client website per-request personalization</span>
            </label>

            <div className="flex justify-end gap-2 pt-3 border-t border-graphite">
              <Button variant="secondary" onClick={() => setEditingKey(null)}>
                Cancel
              </Button>
              <Button type="submit" variant="primary" loading={savingEdit}>
                Save Changes
              </Button>
            </div>
          </form>
        )}
      </Sheet>
    </div>
  );
}
