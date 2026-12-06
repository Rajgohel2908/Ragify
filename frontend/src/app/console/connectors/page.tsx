"use client";

import React, { useState, useEffect, useMemo } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  Link2,
  Plus,
  RefreshCw,
  Database,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Copy,
  Check,
  ShieldAlert,
  Lock,
  ArrowLeft,
  Loader2,
  Clock,
  History,
  Trash2,
  Search,
  ExternalLink,
  MessageSquare,
  Table as TableIcon,
  AlertCircle,
  KeyRound,
} from "lucide-react";
import { authFetch } from "@/lib/auth";

interface SyncedSource {
  id: number;
  name: string;
  chunks_count: number;
  latest_version: number;
  total_rows?: number | null;
}

interface Connector {
  id: number;
  name: string;
  type: string;
  space_id?: number | null;
  status: string;
  schedule?: string;
  last_sync_at?: string | null;
  config: {
    host?: string;
    port?: number;
    database?: string;
    user?: string;
    sslmode?: string;
    selected_tables?: string[];
    tables?: string[];
    max_rows_per_table?: number;
  };
  secret_fingerprint?: string;
  sources?: SyncedSource[];
}

interface SyncRun {
  id: number;
  status: string;
  started_at: string;
  finished_at?: string;
  stats: {
    added: number;
    changed: number;
    removed: number;
    unchanged: number;
  };
  error?: string;
}

interface DiscoveredTable {
  schema_name?: string;
  table_name?: string;
  full_name?: string;
  name?: string;
  estimated_rows?: number;
  columns?: Array<{ name: string; data_type?: string; is_excluded?: boolean }>;
  primary_keys?: string[];
}

interface TestResult {
  success: boolean;
  message?: string;
  error?: string;
  server_version?: string;
  remediation_snippet?: string;
  remediation_sql?: string;
  discovered_tables?: DiscoveredTable[];
}

function parseConnectionStringClient(uri: string) {
  const raw = uri.trim();
  if (!raw.startsWith("postgres://") && !raw.startsWith("postgresql://")) return null;
  try {
    const normalized = raw.replace(/^postgres(ql)?:\/\//, "http://");
    const u = new URL(normalized);
    const db = u.pathname.replace(/^\/+/, "");
    const sslmode = u.searchParams.get("sslmode") || "require";
    return {
      host: u.hostname || "",
      port: u.port ? Number(u.port) : 5432,
      database: decodeURIComponent(db),
      user: decodeURIComponent(u.username || ""),
      password: decodeURIComponent(u.password || ""),
      sslmode,
    };
  } catch {
    return null;
  }
}

export default function ConnectorsPage() {
  const [connectors, setConnectors] = useState<Connector[]>([]);
  const [loading, setLoading] = useState(true);
  const [spaces, setSpaces] = useState<Array<{ id: number; name: string }>>([]);
  const [searchQuery, setSearchQuery] = useState("");

  // 3-View Navigation: Directory | Create Page | Detail Page
  const [isCreating, setIsCreating] = useState(false);
  const [selectedConnectorId, setSelectedConnectorId] = useState<number | null>(null);
  const [selectedConnector, setSelectedConnector] = useState<Connector | null>(null);
  const [historyRuns, setHistoryRuns] = useState<SyncRun[]>([]);
  const [loadingDetail, setLoadingDetail] = useState(false);

  // Create Form State
  const [inputMode, setInputMode] = useState<"uri" | "manual">("uri");
  const [connectionString, setConnectionString] = useState("");
  const [name, setName] = useState("");
  const [spaceId, setSpaceId] = useState<number | undefined>(undefined);
  const [host, setHost] = useState("");
  const [port, setPort] = useState(5432);
  const [database, setDatabase] = useState("");
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [sslmode, setSslmode] = useState("require");
  const [maxRows, setMaxRows] = useState(50000);
  const [schedule, setSchedule] = useState<"manual" | "hourly" | "daily">("manual");
  const [selectedTables, setSelectedTables] = useState<string[]>([]);
  const [tableSearch, setTableSearch] = useState("");

  // Testing & Saving
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<TestResult | null>(null);
  const [copiedSql, setCopiedSql] = useState(false);
  const [saving, setSaving] = useState(false);

  // Syncing & Deleting
  const [syncingId, setSyncingId] = useState<number | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Connector | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [toast, setToast] = useState<{ message: string; type: "success" | "error" } | null>(null);

  useEffect(() => {
    if (toast) {
      const t = setTimeout(() => setToast(null), 4500);
      return () => clearTimeout(t);
    }
  }, [toast]);

  const fetchConnectors = async () => {
    try {
      const res = await authFetch("/api/v1/connectors");
      if (res.ok) {
        const data = await res.json();
        setConnectors(Array.isArray(data) ? data : []);
      }
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  };

  const fetchSpaces = async () => {
    try {
      const res = await authFetch("/api/spaces");
      if (res.ok) {
        const data = await res.json();
        setSpaces(Array.isArray(data) ? data : []);
        if (Array.isArray(data) && data.length > 0 && !spaceId) {
          setSpaceId(data[0].id);
        }
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    fetchConnectors();
    fetchSpaces();
  }, []);

  const loadConnectorDetail = async (id: number) => {
    setLoadingDetail(true);
    try {
      const [cRes, rRes] = await Promise.all([
        authFetch(`/api/v1/connectors/${id}`),
        authFetch(`/api/v1/connectors/${id}/runs`),
      ]);
      if (cRes.ok) setSelectedConnector(await cRes.json());
      if (rRes.ok) {
        const runs = await rRes.json();
        setHistoryRuns(Array.isArray(runs) ? runs : []);
      }
    } catch {
      // ignore
    } finally {
      setLoadingDetail(false);
    }
  };

  useEffect(() => {
    if (selectedConnectorId) {
      loadConnectorDetail(selectedConnectorId);
    } else {
      setSelectedConnector(null);
      setHistoryRuns([]);
    }
  }, [selectedConnectorId]);

  const parsedUriPreview = useMemo(() => {
    if (inputMode !== "uri" || !connectionString.trim()) return null;
    return parseConnectionStringClient(connectionString);
  }, [inputMode, connectionString]);

  const resetCreateForm = () => {
    setInputMode("uri");
    setConnectionString("");
    setName("");
    setHost("");
    setPort(5432);
    setDatabase("");
    setUser("");
    setPassword("");
    setSslmode("require");
    setMaxRows(50000);
    setSchedule("manual");
    setSelectedTables([]);
    setTableSearch("");
    setTestResult(null);
  };

  const handleTestConnection = async () => {
    setTesting(true);
    setTestResult(null);

    try {
      const bodyPayload =
        inputMode === "uri"
          ? {
              type: "postgres",
              connection_string: connectionString.trim(),
              config: {},
              secret: password || undefined,
            }
          : {
              type: "postgres",
              config: {
                host: host.trim(),
                port: Number(port) || 5432,
                database: database.trim(),
                user: user.trim(),
                sslmode,
              },
              secret: password,
            };

      const res = await authFetch("/api/v1/connectors/test", {
        method: "POST",
        body: JSON.stringify(bodyPayload),
      });
      const data: TestResult = await res.json();
      setTestResult(data);

      if (data.success && Array.isArray(data.discovered_tables)) {
        const names = data.discovered_tables
          .map((t) => t.full_name || t.name || t.table_name || "")
          .filter(Boolean);
        setSelectedTables(names);
      }
    } catch (err: any) {
      setTestResult({
        success: false,
        message: "Failed to test connection: " + (err?.message || "Network error"),
      });
    } finally {
      setTesting(false);
    }
  };

  const handleSaveConnector = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setSaving(true);

    try {
      const payload =
        inputMode === "uri"
          ? {
              type: "postgres",
              name: name.trim(),
              space_id: spaceId ? Number(spaceId) : null,
              connection_string: connectionString.trim(),
              config: {
                selected_tables: selectedTables,
                max_rows_per_table: Number(maxRows) || 50000,
              },
              secret: password || undefined,
              schedule,
            }
          : {
              type: "postgres",
              name: name.trim(),
              space_id: spaceId ? Number(spaceId) : null,
              config: {
                host: host.trim(),
                port: Number(port) || 5432,
                database: database.trim(),
                user: user.trim(),
                sslmode,
                selected_tables: selectedTables,
                max_rows_per_table: Number(maxRows) || 50000,
              },
              secret: password,
              schedule,
            };

      const res = await authFetch("/api/v1/connectors", {
        method: "POST",
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to create connector");
      }

      const saved: Connector = await res.json();
      setIsCreating(false);
      resetCreateForm();
      await fetchConnectors();
      setSelectedConnectorId(saved.id);
      setToast({ message: `Connected "${saved.name}". Triggering initial sync & indexing...`, type: "success" });
      handleSyncNow(saved.id);
    } catch (err: any) {
      setToast({ message: err?.message || "Failed to save connector", type: "error" });
    } finally {
      setSaving(false);
    }
  };

  const handleSyncNow = async (connectorId: number) => {
    setSyncingId(connectorId);
    try {
      const res = await authFetch(`/api/v1/connectors/${connectorId}/sync`, {
        method: "POST",
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to trigger sync");
      }

      let tries = 0;
      const interval = setInterval(async () => {
        tries++;
        await fetchConnectors();
        if (selectedConnectorId === connectorId) {
          await loadConnectorDetail(connectorId);
        }
        if (tries >= 8) {
          clearInterval(interval);
          setSyncingId(null);
        }
      }, 2000);
    } catch (err: any) {
      setToast({ message: err?.message || "Sync failed", type: "error" });
      setSyncingId(null);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      const res = await authFetch(`/api/v1/connectors/${deleteTarget.id}`, {
        method: "DELETE",
      });
      if (!res.ok) throw new Error("Delete failed");
      if (selectedConnectorId === deleteTarget.id) {
        setSelectedConnectorId(null);
      }
      setDeleteTarget(null);
      await fetchConnectors();
      setToast({ message: `Deleted connector "${deleteTarget.name}"`, type: "success" });
    } catch (err: any) {
      setToast({ message: err?.message || "Could not delete connector", type: "error" });
    } finally {
      setDeleting(false);
    }
  };

  const filteredConnectors = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return connectors;
    return connectors.filter(
      (c) =>
        c.name.toLowerCase().includes(q) ||
        (c.config?.database || "").toLowerCase().includes(q) ||
        (c.config?.host || "").toLowerCase().includes(q)
    );
  }, [connectors, searchQuery]);

  const filteredDiscoveredTables = useMemo(() => {
    const list = testResult?.discovered_tables || [];
    const q = tableSearch.trim().toLowerCase();
    if (!q) return list;
    return list.filter((t) => {
      const n = (t.full_name || t.name || t.table_name || "").toLowerCase();
      return n.includes(q);
    });
  }, [testResult, tableSearch]);

  const ToastBanner = () =>
    toast ? (
      <div
        className={`fixed top-4 right-4 z-50 px-4 py-3 rounded-xl border shadow-xl flex items-center gap-3 text-xs ${
          toast.type === "success"
            ? "bg-card border-emerald/40 text-emerald"
            : "bg-card border-crimson/40 text-crimson"
        }`}
      >
        {toast.type === "success" ? <CheckCircle2 className="w-4 h-4" /> : <AlertCircle className="w-4 h-4" />}
        <span className="text-fg font-medium">{toast.message}</span>
      </div>
    ) : null;

  // ═══════════════════════════════════════════════════════════════════════════
  // VIEW 2: DEDICATED CONNECT DATABASE PAGE
  // ═══════════════════════════════════════════════════════════════════════════
  if (isCreating) {
    const remediationText = testResult?.remediation_sql || testResult?.remediation_snippet;

    return (
      <div className="max-w-6xl mx-auto space-y-6">
        <ToastBanner />

        {/* Breadcrumb */}
        <div className="flex items-center justify-between">
          <button
            type="button"
            onClick={() => setIsCreating(false)}
            className="inline-flex items-center gap-2 text-xs font-medium text-muted hover:text-fg transition-colors group cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5 group-hover:-translate-x-0.5 transition-transform" />
            <span>Database Connectors</span>
            <span className="text-graphite">/</span>
            <span className="text-fg font-semibold">Connect PostgreSQL</span>
          </button>

          <button
            type="button"
            onClick={() => setIsCreating(false)}
            className="text-xs text-muted hover:text-fg font-medium cursor-pointer"
          >
            Cancel
          </button>
        </div>

        <div className="border-b border-graphite pb-5">
          <h1 className="text-2xl font-heading font-bold text-fg tracking-tight">
            Connect PostgreSQL Database
          </h1>
          <p className="text-xs text-muted mt-1.5 max-w-2xl leading-relaxed">
            Paste a read-only PostgreSQL connection string to discover tables, sync rows safely, and auto-index them into your Knowledge Space.
          </p>
        </div>

        <form onSubmit={handleSaveConnector} className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Column (8 cols) */}
          <div className="lg:col-span-8 space-y-6">
            {/* Step 1: Name & Target Space */}
            <div className="p-6 rounded-2xl bg-card border border-graphite space-y-4">
              <h2 className="text-sm font-heading font-semibold text-fg flex items-center gap-2">
                <Database className="w-4 h-4 text-primary" /> 1. Connection Identity &amp; Space
              </h2>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                <div>
                  <label className="block font-medium text-fg mb-1.5">
                    Connection Name <span className="text-crimson">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Production Analytics DB"
                    className="w-full px-3.5 py-2.5 bg-input border border-graphite rounded-xl text-fg placeholder:text-faint focus:outline-none focus:border-primary"
                  />
                </div>

                <div>
                  <label className="block font-medium text-fg mb-1.5">
                    Target Knowledge Space
                  </label>
                  <select
                    value={spaceId ?? ""}
                    onChange={(e) => setSpaceId(e.target.value ? Number(e.target.value) : undefined)}
                    className="w-full px-3.5 py-2.5 bg-input border border-graphite rounded-xl text-fg focus:outline-none focus:border-primary"
                  >
                    <option value="">All Workspace (Unscoped)</option>
                    {spaces.map((sp) => (
                      <option key={sp.id} value={sp.id}>
                        {sp.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            </div>

            {/* Step 2: Credentials (URI Paste vs Manual) */}
            <div className="p-6 rounded-2xl bg-card border border-graphite space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <h2 className="text-sm font-heading font-semibold text-fg flex items-center gap-2">
                  <KeyRound className="w-4 h-4 text-primary" /> 2. Database Credentials
                </h2>

                <div className="flex items-center bg-slate border border-graphite rounded-xl p-0.5 text-xs self-start">
                  <button
                    type="button"
                    onClick={() => setInputMode("uri")}
                    className={`px-3 py-1 rounded-lg transition-colors cursor-pointer ${
                      inputMode === "uri"
                        ? "bg-primary text-primary-foreground font-semibold"
                        : "text-muted hover:text-fg"
                    }`}
                  >
                    Connection String
                  </button>
                  <button
                    type="button"
                    onClick={() => setInputMode("manual")}
                    className={`px-3 py-1 rounded-lg transition-colors cursor-pointer ${
                      inputMode === "manual"
                        ? "bg-primary text-primary-foreground font-semibold"
                        : "text-muted hover:text-fg"
                    }`}
                  >
                    Manual Fields
                  </button>
                </div>
              </div>

              {inputMode === "uri" ? (
                <div className="space-y-3 text-xs">
                  <div>
                    <label className="block font-medium text-fg mb-1.5">
                      PostgreSQL Connection String (URI)
                    </label>
                    <input
                      type="password"
                      required={inputMode === "uri"}
                      value={connectionString}
                      onChange={(e) => setConnectionString(e.target.value)}
                      placeholder="postgresql://readonly_user:password@db.example.com:5432/mydb?sslmode=require"
                      className="w-full px-3.5 py-2.5 bg-input border border-graphite rounded-xl text-fg font-mono placeholder:text-faint focus:outline-none focus:border-primary"
                    />
                    <p className="text-[11px] text-muted mt-1">
                      Encrypted immediately with AES-256-GCM. Use a read-only database user.
                    </p>
                  </div>

                  {parsedUriPreview && (
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 p-3 rounded-xl bg-slate border border-graphite text-[11px] font-mono">
                      <div>
                        <span className="text-subtle block">Host</span>
                        <span className="text-fg truncate block">{parsedUriPreview.host}</span>
                      </div>
                      <div>
                        <span className="text-subtle block">Database</span>
                        <span className="text-fg truncate block">{parsedUriPreview.database}</span>
                      </div>
                      <div>
                        <span className="text-subtle block">User</span>
                        <span className="text-fg truncate block">{parsedUriPreview.user || "—"}</span>
                      </div>
                      <div>
                        <span className="text-subtle block">SSL</span>
                        <span className="text-primary">{parsedUriPreview.sslmode}</span>
                      </div>
                    </div>
                  )}
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                  <div>
                    <label className="block font-medium text-fg mb-1">Host</label>
                    <input
                      type="text"
                      required={inputMode === "manual"}
                      value={host}
                      onChange={(e) => setHost(e.target.value)}
                      placeholder="db.example.com"
                      className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono focus:outline-none focus:border-primary"
                    />
                  </div>
                  <div>
                    <label className="block font-medium text-fg mb-1">Port</label>
                    <input
                      type="number"
                      value={port}
                      onChange={(e) => setPort(Number(e.target.value))}
                      className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono focus:outline-none focus:border-primary"
                    />
                  </div>
                  <div>
                    <label className="block font-medium text-fg mb-1">Database Name</label>
                    <input
                      type="text"
                      required={inputMode === "manual"}
                      value={database}
                      onChange={(e) => setDatabase(e.target.value)}
                      placeholder="postgres"
                      className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono focus:outline-none focus:border-primary"
                    />
                  </div>
                  <div>
                    <label className="block font-medium text-fg mb-1">SSL Mode</label>
                    <select
                      value={sslmode}
                      onChange={(e) => setSslmode(e.target.value)}
                      className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono focus:outline-none focus:border-primary"
                    >
                      <option value="require">require</option>
                      <option value="verify-full">verify-full</option>
                      <option value="disable">disable (dev only)</option>
                    </select>
                  </div>
                  <div>
                    <label className="block font-medium text-fg mb-1">Read-Only User</label>
                    <input
                      type="text"
                      required={inputMode === "manual"}
                      value={user}
                      onChange={(e) => setUser(e.target.value)}
                      placeholder="ragify_reader"
                      className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono focus:outline-none focus:border-primary"
                    />
                  </div>
                  <div>
                    <label className="block font-medium text-fg mb-1">Password</label>
                    <input
                      type="password"
                      required={inputMode === "manual"}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••"
                      className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono focus:outline-none focus:border-primary"
                    />
                  </div>
                </div>
              )}

              <div className="pt-2 flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={handleTestConnection}
                  disabled={testing || (inputMode === "uri" ? !connectionString.trim() : !host.trim() || !database.trim())}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate hover:bg-elevated border border-graphite text-xs font-semibold text-fg transition-colors cursor-pointer disabled:opacity-50"
                >
                  {testing ? <Loader2 className="w-3.5 h-3.5 animate-spin text-primary" /> : <Link2 className="w-3.5 h-3.5 text-primary" />}
                  {testing ? "Testing & Discovering Tables..." : "Test Connection & Discover Tables"}
                </button>
              </div>

              {testResult && (
                <div
                  className={`p-4 rounded-xl border text-xs space-y-2 ${
                    testResult.success
                      ? "bg-emerald/10 border-emerald/30 text-emerald"
                      : "bg-crimson/10 border-crimson/30 text-crimson"
                  }`}
                >
                  <div className="flex items-start gap-2">
                    {testResult.success ? (
                      <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
                    ) : (
                      <XCircle className="w-4 h-4 shrink-0 mt-0.5" />
                    )}
                    <div className="space-y-1 min-w-0 flex-1">
                      <p className="font-semibold">
                        {testResult.success ? "Connection Verified" : "Connection Refused"}
                      </p>
                      <p className="text-fg/90">{testResult.message || testResult.error}</p>
                      {testResult.server_version && (
                        <p className="text-[11px] font-mono text-muted truncate">{testResult.server_version}</p>
                      )}
                    </div>
                  </div>

                  {remediationText && (
                    <div className="mt-2 p-3 rounded-lg bg-obsidian border border-graphite space-y-2 text-fg">
                      <div className="flex items-center justify-between">
                        <span className="text-[11px] font-mono text-amber flex items-center gap-1">
                          <ShieldAlert className="w-3.5 h-3.5" /> Run this SQL to create a least-privilege reader role:
                        </span>
                        <button
                          type="button"
                          onClick={() => {
                            navigator.clipboard.writeText(remediationText);
                            setCopiedSql(true);
                            setTimeout(() => setCopiedSql(false), 1800);
                          }}
                          className="text-[11px] font-mono text-primary hover:underline flex items-center gap-1 cursor-pointer"
                        >
                          {copiedSql ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                          {copiedSql ? "Copied" : "Copy SQL"}
                        </button>
                      </div>
                      <pre className="text-[11px] font-mono text-muted overflow-x-auto whitespace-pre-wrap">
                        {remediationText}
                      </pre>
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Step 3: Table Picker */}
            <div className="p-6 rounded-2xl bg-card border border-graphite space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-heading font-semibold text-fg flex items-center gap-2">
                    <TableIcon className="w-4 h-4 text-primary" /> 3. Select Tables to Sync
                  </h2>
                  <p className="text-[11px] text-muted mt-0.5">
                    Sensitive columns (passwords, tokens, hashes) are automatically excluded.
                  </p>
                </div>

                {testResult?.discovered_tables && testResult.discovered_tables.length > 0 && (
                  <div className="flex items-center gap-2 text-[11px] font-mono">
                    <button
                      type="button"
                      onClick={() =>
                        setSelectedTables(
                          testResult.discovered_tables!
                            .map((t) => t.full_name || t.name || t.table_name || "")
                            .filter(Boolean)
                        )
                      }
                      className="px-2.5 py-1 rounded-lg bg-slate border border-graphite text-muted hover:text-fg cursor-pointer"
                    >
                      Select All
                    </button>
                    <button
                      type="button"
                      onClick={() => setSelectedTables([])}
                      className="px-2.5 py-1 rounded-lg bg-slate border border-graphite text-muted hover:text-fg cursor-pointer"
                    >
                      Clear
                    </button>
                  </div>
                )}
              </div>

              {!testResult?.discovered_tables ? (
                <div className="p-6 text-center rounded-xl border border-dashed border-graphite text-xs text-muted">
                  Click <strong>Test Connection &amp; Discover Tables</strong> above to inspect your database tables.
                </div>
              ) : testResult.discovered_tables.length === 0 ? (
                <div className="p-6 text-center rounded-xl border border-dashed border-graphite text-xs text-muted">
                  No readable tables found in this database.
                </div>
              ) : (
                <div className="space-y-3">
                  <div className="relative">
                    <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
                    <input
                      type="text"
                      value={tableSearch}
                      onChange={(e) => setTableSearch(e.target.value)}
                      placeholder="Filter tables..."
                      className="w-full pl-9 pr-3 py-1.5 bg-input border border-graphite rounded-xl text-xs text-fg placeholder:text-faint focus:outline-none focus:border-primary"
                    />
                  </div>

                  <div className="max-h-60 overflow-y-auto space-y-2 pr-1">
                    {filteredDiscoveredTables.map((tbl) => {
                      const tName = tbl.full_name || tbl.name || tbl.table_name || "";
                      const checked = selectedTables.includes(tName);
                      return (
                        <label
                          key={tName}
                          className={`flex items-center justify-between p-3 rounded-xl border text-xs cursor-pointer transition-colors ${
                            checked
                              ? "bg-primary-soft border-primary/40 text-fg"
                              : "bg-slate border-graphite text-muted hover:text-fg"
                          }`}
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={(e) => {
                                if (e.target.checked) {
                                  setSelectedTables([...selectedTables, tName]);
                                } else {
                                  setSelectedTables(selectedTables.filter((x) => x !== tName));
                                }
                              }}
                              className="accent-primary"
                            />
                            <span className="font-mono font-medium truncate">{tName}</span>
                          </div>
                          <span className="text-[11px] font-mono text-subtle shrink-0">
                            {tbl.estimated_rows != null ? `~${tbl.estimated_rows} rows` : `${tbl.columns?.length || 0} cols`}
                          </span>
                        </label>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* Sync Limits & Schedule */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-3 border-t border-graphite text-xs">
                <div>
                  <label className="block font-medium text-fg mb-1">Max Rows per Table</label>
                  <input
                    type="number"
                    min={100}
                    max={250000}
                    value={maxRows}
                    onChange={(e) => setMaxRows(Number(e.target.value) || 50000)}
                    className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg font-mono focus:outline-none focus:border-primary"
                  />
                </div>
                <div>
                  <label className="block font-medium text-fg mb-1">Sync Schedule</label>
                  <select
                    value={schedule}
                    onChange={(e) => setSchedule(e.target.value as "manual" | "hourly" | "daily")}
                    className="w-full px-3 py-2 bg-input border border-graphite rounded-xl text-fg focus:outline-none focus:border-primary"
                  >
                    <option value="manual">Manual Sync</option>
                    <option value="hourly">Hourly</option>
                    <option value="daily">Daily</option>
                  </select>
                </div>
              </div>
            </div>
          </div>

          {/* Right Column: Sticky Preview & Save (4 cols) */}
          <div className="lg:col-span-4 space-y-4 lg:sticky lg:top-6">
            <div className="p-5 rounded-2xl bg-card border border-graphite space-y-4">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-mono uppercase tracking-wider text-muted">
                  Connection Summary
                </span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-primary-soft text-primary border border-primary/30">
                  PostgreSQL
                </span>
              </div>

              <div className="space-y-1">
                <h3 className="font-heading font-bold text-base text-fg truncate">
                  {name.trim() || "Untitled Connection"}
                </h3>
                <p className="text-xs font-mono text-muted truncate">
                  {parsedUriPreview?.database || database || "No database set"}
                </p>
              </div>

              <div className="grid grid-cols-2 gap-2 text-center text-xs pt-2 border-t border-graphite">
                <div className="p-2.5 rounded-xl bg-slate border border-graphite">
                  <span className="text-[10px] font-mono text-subtle block">Tables</span>
                  <span className="font-heading font-bold text-fg text-sm mt-0.5 block">
                    {selectedTables.length}
                  </span>
                </div>
                <div className="p-2.5 rounded-xl bg-slate border border-graphite">
                  <span className="text-[10px] font-mono text-subtle block">Auto-Index</span>
                  <span className="font-heading font-bold text-emerald text-sm mt-0.5 block">
                    Enabled
                  </span>
                </div>
              </div>

              <div className="p-3 rounded-xl bg-slate border border-graphite text-[11px] text-muted space-y-1">
                <span className="text-fg font-medium flex items-center gap-1.5">
                  <Lock className="w-3.5 h-3.5 text-primary" /> Read-Only &amp; Encrypted
                </span>
                <p>
                  Synced rows are hashed, stored in your Knowledge Space, and automatically embedded into pgvector for AI search.
                </p>
              </div>
            </div>

            <button
              type="submit"
              disabled={saving || !name.trim() || selectedTables.length === 0}
              className="w-full py-2.5 bg-primary hover:bg-primary-hover text-primary-foreground font-semibold rounded-xl text-xs flex items-center justify-center gap-2 transition-colors disabled:opacity-50 cursor-pointer"
            >
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />}
              {saving ? "Saving & Syncing..." : `Save & Sync (${selectedTables.length} tables)`}
            </button>
          </div>
        </form>
      </div>
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // VIEW 3: DEDICATED CONNECTOR DETAIL PAGE
  // ═══════════════════════════════════════════════════════════════════════════
  if (selectedConnectorId && selectedConnector) {
    const conn = selectedConnector;
    const tableList = conn.config?.selected_tables || conn.config?.tables || [];

    return (
      <div className="max-w-6xl mx-auto space-y-6">
        <ToastBanner />

        {/* Breadcrumb */}
        <div className="flex items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => setSelectedConnectorId(null)}
            className="inline-flex items-center gap-2 text-xs font-medium text-muted hover:text-fg transition-colors group cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5 group-hover:-translate-x-0.5 transition-transform" />
            <span>Database Connectors</span>
            <span className="text-graphite">/</span>
            <span className="text-fg font-semibold">{conn.name}</span>
          </button>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => handleSyncNow(conn.id)}
              disabled={syncingId === conn.id}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-primary hover:bg-primary-hover text-primary-foreground font-semibold text-xs transition-colors cursor-pointer disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${syncingId === conn.id ? "animate-spin" : ""}`} />
              {syncingId === conn.id ? "Syncing..." : "Sync Now"}
            </button>

            <button
              type="button"
              onClick={() => setDeleteTarget(conn)}
              className="p-1.5 rounded-xl bg-card border border-graphite text-muted hover:text-crimson hover:border-crimson/40 transition-colors cursor-pointer"
              title="Delete Connector"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Hero Card */}
        <div className="p-6 rounded-2xl bg-card border border-graphite flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="flex items-center gap-3.5">
            <div className="w-11 h-11 rounded-xl bg-primary-soft border border-primary/30 flex items-center justify-center text-primary">
              <Database className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-2xl font-heading font-bold text-fg tracking-tight">{conn.name}</h1>
                <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded-full bg-emerald/10 border border-emerald/30 text-emerald">
                  {conn.status}
                </span>
              </div>
              <p className="text-xs font-mono text-muted mt-0.5">
                {conn.config?.host}:{conn.config?.port || 5432} / {conn.config?.database}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3 p-3 rounded-xl bg-slate border border-graphite min-w-[270px]">
            <div className="px-2">
              <span className="text-[10px] font-mono uppercase text-subtle block">Tables</span>
              <span className="text-lg font-heading font-bold text-fg">{tableList.length}</span>
            </div>
            <div className="px-2 border-x border-graphite">
              <span className="text-[10px] font-mono uppercase text-subtle block">Schedule</span>
              <span className="text-xs font-mono font-semibold text-primary capitalize mt-1 block">
                {conn.schedule || "manual"}
              </span>
            </div>
            <div className="px-2">
              <span className="text-[10px] font-mono uppercase text-subtle block">Last Sync</span>
              <span className="text-[11px] font-mono text-fg mt-1 block">
                {conn.last_sync_at ? new Date(conn.last_sync_at).toLocaleDateString() : "Never"}
              </span>
            </div>
          </div>
        </div>

        {/* Synced Tables & Sources */}
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-heading font-semibold text-fg">Synced Tables &amp; Knowledge Sources</h2>
              <p className="text-xs text-muted">Each synced table is versioned and indexed for Workspace Chat and Assistants.</p>
            </div>
            <Link
              href="/ask"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate border border-graphite text-xs text-fg hover:border-primary/40"
            >
              <MessageSquare className="w-3.5 h-3.5 text-primary" />
              Chat with Data
            </Link>
          </div>

          {!conn.sources || conn.sources.length === 0 ? (
            <div className="p-8 text-center rounded-2xl bg-card border border-dashed border-graphite text-xs text-muted">
              No synced tables yet. Click <strong>Sync Now</strong> above to pull rows and build the search index.
            </div>
          ) : (
            <div className="rounded-2xl border border-graphite bg-card overflow-hidden divide-y divide-graphite">
              {conn.sources.map((src) => (
                <div key={src.id} className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="p-2 rounded-lg bg-slate border border-graphite text-primary shrink-0">
                      <TableIcon className="w-4 h-4" />
                    </div>
                    <div className="min-w-0">
                      <span className="font-semibold text-fg block truncate">{src.name}</span>
                      <span className="text-[11px] font-mono text-muted">
                        v{src.latest_version} {src.total_rows != null ? `• ${src.total_rows} rows` : ""}
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center gap-3 shrink-0">
                    <span className="px-2.5 py-0.5 rounded-full bg-emerald/10 border border-emerald/30 text-emerald font-mono text-[11px]">
                      {src.chunks_count} vectors
                    </span>
                    <Link
                      href={`/sources/${src.id}`}
                      className="inline-flex items-center gap-1 text-primary hover:underline font-medium"
                    >
                      Inspect <ExternalLink className="w-3 h-3" />
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Inline Sync Run History */}
        <div className="space-y-3">
          <h2 className="text-base font-heading font-semibold text-fg flex items-center gap-2">
            <History className="w-4 h-4 text-primary" /> Sync Run History
          </h2>

          {loadingDetail ? (
            <div className="p-8 text-center text-muted text-xs">Loading sync history...</div>
          ) : historyRuns.length === 0 ? (
            <div className="p-8 text-center rounded-2xl bg-card border border-graphite text-xs text-muted">
              No sync runs recorded yet.
            </div>
          ) : (
            <div className="rounded-2xl border border-graphite bg-card overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate border-b border-graphite text-[11px] font-mono uppercase text-muted">
                  <tr>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5">Started</th>
                    <th className="px-4 py-2.5">Added</th>
                    <th className="px-4 py-2.5">Changed</th>
                    <th className="px-4 py-2.5">Removed</th>
                    <th className="px-4 py-2.5">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-graphite">
                  {historyRuns.map((r) => (
                    <tr key={r.id} className="hover:bg-slate/50">
                      <td className="px-4 py-2.5">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-mono uppercase ${
                            r.status === "success"
                              ? "bg-emerald/10 text-emerald border border-emerald/30"
                              : r.status === "failed"
                              ? "bg-crimson/10 text-crimson border border-crimson/30"
                              : "bg-amber/10 text-amber border border-amber/30"
                          }`}
                        >
                          {r.status}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 font-mono text-muted">
                        {new Date(r.started_at).toLocaleString()}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-emerald">+{r.stats?.added ?? 0}</td>
                      <td className="px-4 py-2.5 font-mono text-amber">~{r.stats?.changed ?? 0}</td>
                      <td className="px-4 py-2.5 font-mono text-crimson">-{r.stats?.removed ?? 0}</td>
                      <td className="px-4 py-2.5 text-muted truncate max-w-xs">{r.error || "Completed cleanly"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Custom Delete Modal */}
        {renderDeleteModal()}
      </div>
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // VIEW 1: CONNECTORS DIRECTORY
  // ═══════════════════════════════════════════════════════════════════════════
  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <ToastBanner />

      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-heading font-bold text-fg tracking-tight">
            Database Connectors
          </h1>
          <p className="text-xs text-muted mt-1">
            Sync read-only PostgreSQL tables into Knowledge Spaces with automatic vector indexing.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            resetCreateForm();
            setIsCreating(true);
          }}
          className="inline-flex items-center gap-1.5 px-4 py-2 bg-primary hover:bg-primary-hover text-primary-foreground font-semibold rounded-xl text-xs transition-colors self-start sm:self-auto cursor-pointer"
        >
          <Plus className="w-4 h-4" />
          Connect Database
        </button>
      </div>

      {/* Search Bar */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-3">
        <div className="relative w-full sm:w-72">
          <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <input
            type="text"
            placeholder="Search connectors..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-3 py-2 bg-card border border-graphite rounded-xl text-xs text-fg placeholder:text-faint focus:outline-none focus:border-primary"
          />
        </div>
        <div className="text-xs font-mono text-muted self-end sm:self-auto">
          {connectors.length} Connection{connectors.length !== 1 ? "s" : ""}
        </div>
      </div>

      {loading ? (
        <div className="p-16 text-center flex flex-col items-center gap-2 text-xs text-muted">
          <Loader2 className="w-6 h-6 animate-spin text-primary" />
          <span>Loading connectors...</span>
        </div>
      ) : connectors.length === 0 ? (
        <div className="p-16 text-center rounded-2xl bg-card border border-dashed border-graphite space-y-4">
          <div className="w-14 h-14 rounded-2xl bg-slate border border-graphite mx-auto flex items-center justify-center text-muted">
            <Database className="w-7 h-7" />
          </div>
          <div className="space-y-1">
            <h3 className="text-base font-heading font-semibold text-fg">
              No Databases Connected
            </h3>
            <p className="text-xs text-muted max-w-sm mx-auto">
              Paste a PostgreSQL connection string to sync tables into your AI knowledge base.
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              resetCreateForm();
              setIsCreating(true);
            }}
            className="inline-flex items-center gap-1.5 px-4 py-2 bg-primary hover:bg-primary-hover text-primary-foreground font-semibold rounded-xl text-xs cursor-pointer"
          >
            <Plus className="w-4 h-4" />
            Connect PostgreSQL
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filteredConnectors.map((c) => {
            const tblCount = (c.config?.selected_tables || c.config?.tables || []).length;
            return (
              <div
                key={c.id}
                onClick={() => setSelectedConnectorId(c.id)}
                className="p-5 rounded-2xl bg-card border border-graphite hover:border-primary/40 transition-all cursor-pointer flex flex-col justify-between group space-y-4"
              >
                <div>
                  <div className="flex items-start justify-between gap-2 mb-2">
                    <div className="flex items-center gap-2.5 min-w-0">
                      <div className="w-8 h-8 rounded-lg bg-slate border border-graphite flex items-center justify-center text-primary shrink-0">
                        <Database className="w-4 h-4" />
                      </div>
                      <div className="min-w-0">
                        <h3 className="text-sm font-heading font-semibold text-fg truncate">
                          {c.name}
                        </h3>
                        <span className="text-[10px] font-mono text-muted truncate block">
                          {c.config?.database || "postgres"}
                        </span>
                      </div>
                    </div>

                    <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-emerald/10 border border-emerald/30 text-emerald shrink-0">
                      {c.status}
                    </span>
                  </div>

                  <p className="text-xs font-mono text-subtle truncate mt-2">
                    {c.config?.host}:{c.config?.port || 5432}
                  </p>
                </div>

                <div className="pt-3 border-t border-graphite flex items-center justify-between text-xs">
                  <span className="text-[11px] font-mono text-muted flex items-center gap-1">
                    <Clock className="w-3 h-3" />
                    {tblCount} table{tblCount !== 1 ? "s" : ""}
                  </span>

                  <span className="text-xs font-semibold text-primary group-hover:translate-x-0.5 transition-transform">
                    Open Connector &rarr;
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {renderDeleteModal()}
    </div>
  );

  function renderDeleteModal() {
    if (!deleteTarget) return null;
    return (
      <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
        <motion.div
          initial={{ opacity: 0, scale: 0.95 }}
          animate={{ opacity: 1, scale: 1 }}
          className="bg-card border border-graphite rounded-2xl w-full max-w-sm p-6 space-y-4 shadow-2xl text-center"
        >
          <div className="w-12 h-12 rounded-2xl bg-crimson/10 border border-crimson/30 flex items-center justify-center text-crimson mx-auto">
            <Trash2 className="w-6 h-6" />
          </div>
          <div className="space-y-1">
            <h3 className="text-sm font-heading font-semibold text-fg">Delete Database Connector?</h3>
            <p className="text-xs text-muted leading-relaxed">
              Remove <span className="text-fg font-medium">&ldquo;{deleteTarget.name}&rdquo;</span>? Synced snapshots already in your workspace will remain intact.
            </p>
          </div>
          <div className="flex items-center justify-center gap-2.5 pt-2">
            <button
              type="button"
              onClick={() => setDeleteTarget(null)}
              className="px-4 py-2 bg-slate border border-graphite rounded-xl text-xs text-muted hover:text-fg cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={handleConfirmDelete}
              disabled={deleting}
              className="px-4 py-2 bg-crimson text-white font-semibold rounded-xl text-xs hover:bg-crimson/80 flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
            >
              {deleting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Delete
            </button>
          </div>
        </motion.div>
      </div>
    );
  }
}
