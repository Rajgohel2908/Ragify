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
} from "lucide-react";
import { authFetch } from "@/lib/auth";
import { usePopup } from "@/components/PopupProvider";

interface KeyItem {
  id: number;
  name: string;
  key_prefix: string;
  kind: "pk" | "sk";
  allowed_origins: string[];
  rate_limit_rpm: number;
  created_at: string;
  last_used_at: string | null;
  revoked: boolean;
}

type PageView = "list" | "create" | "revealed";

export default function ApiKeysPage() {
  const { confirm, notify } = usePopup();
  const [keys, setKeys] = useState<KeyItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [view, setView] = useState<PageView>("list");
  const [copied, setCopied] = useState(false);
  const [copiedSnippet, setCopiedSnippet] = useState<string | null>(null);

  // Create form state
  const [name, setName] = useState("");
  const [kind, setKind] = useState<"pk" | "sk">("pk");
  const [allowedOrigins, setAllowedOrigins] = useState("https://example.com");
  const [rateLimitRpm, setRateLimitRpm] = useState(60);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // One-time revealed key
  const [revealedKey, setRevealedKey] = useState<string | null>(null);
  const [revealedKind, setRevealedKind] = useState<"pk" | "sk">("pk");

  const loadKeys = async () => {
    setError(null);
    try {
      const res = await authFetch("/api/api-keys");
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        setError(data.detail || `Failed to load API keys (${res.status})`);
        return;
      }
      setKeys(await res.json());
    } catch (err: any) {
      setError(err?.message || "Network error loading API keys");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadKeys();
  }, []);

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
      setRevealedKey(data.raw_key);
      setRevealedKind(kind);
      setName("");
      setView("revealed");
      loadKeys();
    } catch (err: any) {
      setError(err?.message || "Network error connecting to service");
    } finally {
      setCreating(false);
    }
  };

  const handleRevoke = async (keyId: number) => {
    const ok = await confirm({
      title: "Revoke API Key",
      message: "Are you sure you want to revoke this API key? Any applications using it will lose access immediately.",
      confirmLabel: "Revoke Key",
      variant: "danger",
    });
    if (!ok) return;
    setError(null);
    try {
      const res = await authFetch(`/api/api-keys/${keyId}`, { method: "DELETE" });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        const msg = data.detail || `Failed to revoke API key (${res.status})`;
        setError(msg);
        notify(msg, "error");
        return;
      }
      notify("API key revoked successfully.", "success");
      loadKeys();
    } catch (err: any) {
      const msg = err?.message || "Network error revoking API key";
      setError(msg);
      notify(msg, "error");
    }
  };

  const copyKey = () => {
    if (revealedKey) {
      navigator.clipboard.writeText(revealedKey);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const copySnippet = (id: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedSnippet(id);
    setTimeout(() => setCopiedSnippet(null), 2000);
  };

  const activeCount = keys.filter((k) => !k.revoked).length;
  const pkCount = keys.filter((k) => !k.revoked && k.kind === "pk").length;
  const skCount = keys.filter((k) => !k.revoked && k.kind === "sk").length;

  const origin =
    typeof window !== "undefined" ? window.location.origin : "https://your-ragify-domain.com";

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
          className="inline-flex items-center gap-1.5 text-xs text-muted hover:text-fg transition-colors"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Back to API Keys
        </button>

        <div>
          <h1 className="text-xl font-heading font-bold text-fg tracking-tight">
            Create API Key
          </h1>
          <p className="text-xs text-muted mt-1">
            Generate a publishable client key (origin-restricted) or a secret server key (bearer-authenticated).
          </p>
        </div>

        <form
          onSubmit={handleCreate}
          className="bg-carbon border border-graphite rounded-2xl p-6 space-y-5 shadow-card text-xs"
        >
          {error && (
            <div className="p-3 rounded-lg bg-red-950/40 border border-red-800/50 flex items-start gap-2 text-red-300">
              <AlertCircle className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <div>
            <label className="block font-medium text-muted mb-1.5">Key Label</label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Next.js Production Client"
              className="w-full px-3.5 py-2.5 bg-input border border-graphite rounded-xl text-fg placeholder-faint focus:border-primary outline-none"
            />
          </div>

          <div>
            <label className="block font-medium text-muted mb-1.5">Key Type</label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => setKind("pk")}
                className={`p-4 rounded-xl border text-left transition-colors ${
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
                  Client-side widgets. Exchanges via <code className="font-mono">/api/v1/session</code> with origin check.
                </div>
              </button>
              <button
                type="button"
                onClick={() => setKind("sk")}
                className={`p-4 rounded-xl border text-left transition-colors ${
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
              <label className="block font-medium text-muted mb-1.5">
                Allowed Origins (comma separated)
              </label>
              <input
                type="text"
                required
                value={allowedOrigins}
                onChange={(e) => setAllowedOrigins(e.target.value)}
                placeholder="https://company.com, https://app.company.com"
                className="w-full px-3.5 py-2.5 bg-input border border-graphite rounded-xl text-fg placeholder-faint focus:border-primary outline-none font-mono"
              />
            </div>
          )}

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
              className="w-full max-w-xs px-3.5 py-2.5 bg-input border border-graphite rounded-xl text-fg focus:border-primary outline-none font-mono"
            />
          </div>

          <div className="flex items-center justify-end gap-2 pt-4 border-t border-graphite">
            <button
              type="button"
              onClick={() => setView("list")}
              className="px-4 py-2 bg-slate border border-graphite rounded-xl text-fg hover:bg-graphite"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={creating || !name.trim()}
              className="px-5 py-2 bg-primary text-primary-foreground font-semibold rounded-xl hover:bg-primary-hover flex items-center gap-1.5 disabled:opacity-50"
            >
              {creating && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Generate Key
            </button>
          </div>
        </form>
      </div>
    );
  }

  // ── Page View: One-time Revealed Key & Quickstart ─────────────────────────
  if (view === "revealed" && revealedKey) {
    const skSnippet = `curl -X POST "${origin}/api/v1/chat" \\
  -H "Authorization: Bearer ${revealedKey}" \\
  -H "Content-Type: application/json" \\
  -d '{"assistant_slug":"your-assistant","question":"Hello"}'`;

    const pkSnippet = `// 1. Exchange publishable key for short-lived session token
const s = await fetch("${origin}/api/v1/session", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ publishable_key: "${revealedKey}" })
}).then(r => r.json());

// 2. Call /api/v1/chat with session_token
const res = await fetch("${origin}/api/v1/chat", {
  method: "POST",
  headers: {
    "Authorization": \`Bearer \${s.session_token}\`,
    "Content-Type": "application/json"
  },
  body: JSON.stringify({ assistant_slug: "your-assistant", question: "Hello" })
});`;

    const snippet = revealedKind === "sk" ? skSnippet : pkSnippet;

    return (
      <div className="max-w-3xl mx-auto space-y-6">
        <div className="bg-carbon border border-graphite rounded-2xl p-6 space-y-5 shadow-card">
          <div className="flex items-center gap-2 text-primary">
            <ShieldCheck className="w-5 h-5" />
            <h2 className="text-base font-heading font-semibold text-fg">
              API Key Generated
            </h2>
          </div>

          <div className="p-3.5 bg-amber-950/40 border border-amber-800/50 rounded-xl text-xs text-amber-300">
            <p className="font-semibold mb-1">Save this key now</p>
            <p className="text-[11px] text-amber-200/90 leading-relaxed">
              For your security, only a SHA-256 hash is stored in the database. This raw key will never be shown again.
            </p>
          </div>

          <div className="p-3.5 bg-slate border border-graphite rounded-xl flex items-center justify-between font-mono text-xs text-primary break-all">
            <span>{revealedKey}</span>
            <button
              onClick={copyKey}
              className="ml-3 shrink-0 p-2 rounded-lg bg-graphite text-fg hover:text-primary transition-colors"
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
                className="text-[11px] font-mono text-primary hover:underline"
              >
                {copiedSnippet === "revealed" ? "Copied!" : "Copy snippet"}
              </button>
            </div>
            <pre className="p-3.5 rounded-xl bg-input border border-graphite text-[11px] font-mono text-fg overflow-x-auto">
              {snippet}
            </pre>
          </div>

          <button
            onClick={() => {
              setRevealedKey(null);
              setView("list");
            }}
            className="w-full py-2.5 bg-primary text-primary-foreground font-semibold rounded-xl text-xs hover:bg-primary-hover transition-colors"
          >
            I have saved this key safely — Back to API Keys
          </button>
        </div>
      </div>
    );
  }

  // ── Page View: API Keys Directory ─────────────────────────────────────────
  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-xl font-heading font-bold text-fg tracking-tight">
            API Keys
          </h1>
          <p className="text-xs text-muted mt-1">
            Publishable client-side tokens and secret server-side credentials with atomic rate limiting.
          </p>
        </div>

        <button
          onClick={() => {
            setError(null);
            setRevealedKey(null);
            setView("create");
          }}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-primary text-primary-foreground font-semibold rounded-xl text-xs hover:bg-primary-hover transition-colors"
        >
          <Plus className="w-3.5 h-3.5" />
          Create API Key
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-red-950/40 border border-red-800/50 flex items-start gap-2 text-xs text-red-300">
          <AlertCircle className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {/* Summary Strip */}
      <div className="grid grid-cols-3 gap-4">
        <div className="bg-carbon border border-graphite rounded-2xl p-4">
          <div className="text-[11px] font-mono text-subtle uppercase">Active Keys</div>
          <div className="text-2xl font-heading font-bold text-fg mt-1">{activeCount}</div>
        </div>
        <div className="bg-carbon border border-graphite rounded-2xl p-4">
          <div className="text-[11px] font-mono text-subtle uppercase">Publishable (pk)</div>
          <div className="text-2xl font-heading font-bold text-fg mt-1">{pkCount}</div>
        </div>
        <div className="bg-carbon border border-graphite rounded-2xl p-4">
          <div className="text-[11px] font-mono text-subtle uppercase">Secret (sk)</div>
          <div className="text-2xl font-heading font-bold text-fg mt-1">{skCount}</div>
        </div>
      </div>

      {/* Keys Table */}
      {loading ? (
        <div className="p-12 text-center text-primary flex justify-center">
          <Loader2 className="w-6 h-6 animate-spin" />
        </div>
      ) : keys.length === 0 ? (
        <div className="p-12 text-center rounded-2xl bg-carbon border border-graphite space-y-3">
          <Key className="w-10 h-10 text-faint mx-auto" />
          <h3 className="text-sm font-heading font-medium text-fg">No API keys created</h3>
          <p className="text-xs text-subtle max-w-sm mx-auto">
            Generate an API key to authenticate requests against the public chat API or embed assistants.
          </p>
        </div>
      ) : (
        <div className="bg-carbon border border-graphite rounded-2xl overflow-hidden shadow-card">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate border-b border-graphite text-muted font-mono text-[11px]">
                <tr>
                  <th className="py-3 px-4">Name</th>
                  <th className="py-3 px-4">Prefix</th>
                  <th className="py-3 px-4">Kind</th>
                  <th className="py-3 px-4">Allowed Origins</th>
                  <th className="py-3 px-4">RPM Limit</th>
                  <th className="py-3 px-4">Created</th>
                  <th className="py-3 px-4">Last Used</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-graphite">
                {keys.map((k) => (
                  <tr key={k.id} className="hover:bg-slate/50 transition-colors">
                    <td className="py-3.5 px-4 font-medium text-fg">
                      {k.name}
                      {k.revoked && (
                        <span className="ml-2 px-1.5 py-0.5 rounded bg-red-950/50 border border-red-800/40 text-[10px] text-red-400">
                          Revoked
                        </span>
                      )}
                    </td>
                    <td className="py-3.5 px-4 font-mono text-primary">
                      {k.key_prefix}••••
                    </td>
                    <td className="py-3.5 px-4">
                      <span className="px-2 py-0.5 rounded text-[10px] uppercase font-mono bg-slate border border-graphite text-fg">
                        {k.kind}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 font-mono text-[11px] text-subtle max-w-[220px] truncate">
                      {k.kind === "pk"
                        ? k.allowed_origins?.length
                          ? k.allowed_origins.join(", ")
                          : "Any"
                        : "Server-side"}
                    </td>
                    <td className="py-3.5 px-4 font-mono text-muted">
                      {k.rate_limit_rpm} rpm
                    </td>
                    <td className="py-3.5 px-4 text-subtle">
                      {k.created_at ? new Date(k.created_at).toLocaleDateString() : "—"}
                    </td>
                    <td className="py-3.5 px-4 text-subtle">
                      {k.last_used_at ? new Date(k.last_used_at).toLocaleDateString() : "Never"}
                    </td>
                    <td className="py-3.5 px-4 text-right">
                      {!k.revoked && (
                        <button
                          onClick={() => handleRevoke(k.id)}
                          className="text-subtle hover:text-red-400 transition-colors p-1"
                          title="Revoke key"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
