"use client";

import React, { useState, useEffect } from "react";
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
  Layers,
  ArrowRight,
  ArrowLeft,
  Loader2,
  Clock,
  History,
  Trash2,
} from "lucide-react";
import { authFetch } from "@/lib/auth";

interface Connector {
  id: number;
  name: string;
  type: string;
  space_id?: number;
  status: string;
  schedule?: string;
  last_sync_at?: string;
  config: {
    host?: string;
    port?: number;
    database?: string;
    tables?: string[];
    max_rows_per_table?: number;
  };
  secret_fingerprint?: string;
  secret_last4?: string;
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

interface TestResult {
  success: boolean;
  message?: string;
  error?: string;
  remediation_sql?: string;
  discovered_tables?: Array<{
    name: string;
    columns: string[];
    primary_key?: string[];
  }>;
}

export default function ConnectorsPage() {
  const [connectors, setConnectors] = useState<Connector[]>([]);
  const [loading, setLoading] = useState(true);
  const [spaces, setSpaces] = useState<Array<{ id: number; name: string }>>([]);

  // Wizard state
  const [wizardOpen, setWizardOpen] = useState(false);
  const [wizardStep, setWizardStep] = useState(1);
  const [connectorType, setConnectorType] = useState("postgres");
  const [name, setName] = useState("");
  const [spaceId, setSpaceId] = useState<number | undefined>(undefined);
  const [host, setHost] = useState("localhost");
  const [port, setPort] = useState(5432);
  const [database, setDatabase] = useState("");
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [sslmode, setSslmode] = useState("require");
  const [caCert, setCaCert] = useState("");
  const [maxRows, setMaxRows] = useState(50000);
  const [selectedTables, setSelectedTables] = useState<string[]>([]);

  // Testing & Remediation state
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<TestResult | null>(null);
  const [copiedSql, setCopiedSql] = useState(false);
  const [saving, setSaving] = useState(false);

  // Syncing state
  const [syncingId, setSyncingId] = useState<number | null>(null);
  const [historyModalOpen, setHistoryModalOpen] = useState(false);
  const [historyRuns, setHistoryRuns] = useState<SyncRun[]>([]);
  const [activeConnectorName, setActiveConnectorName] = useState("");

  const fetchConnectors = async () => {
    try {
      const res = await authFetch("/api/v1/connectors");
      if (res.ok) {
        const data = await res.json();
        setConnectors(data);
      }
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  const fetchSpaces = async () => {
    try {
      const res = await authFetch("/api/spaces");
      if (res.ok) {
        const data = await res.json();
        setSpaces(data);
        if (data.length > 0 && !spaceId) {
          setSpaceId(data[0].id);
        }
      }
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    fetchConnectors();
    fetchSpaces();
  }, []);

  const handleTestConnection = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await authFetch("/api/v1/connectors/test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          type: connectorType,
          config: {
            host,
            port: Number(port),
            database,
            user,
            sslmode,
            ca_cert: caCert || null,
          },
          secret: password,
        }),
      });
      const data = await res.json();
      setTestResult(data);
      if (data.success && data.discovered_tables) {
        setSelectedTables(data.discovered_tables.map((t: any) => t.name));
      }
    } catch (err: any) {
      setTestResult({
        success: false,
        error: "Failed to communicate with test endpoint: " + err.message,
      });
    } finally {
      setTesting(false);
    }
  };

  const handleSaveConnector = async () => {
    setSaving(true);
    try {
      const res = await authFetch("/api/v1/connectors", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          type: connectorType,
          name,
          space_id: spaceId ? Number(spaceId) : null,
          config: {
            host,
            port: Number(port),
            database,
            user,
            sslmode,
            ca_cert: caCert || null,
            tables: selectedTables,
            max_rows_per_table: Number(maxRows),
          },
          secret: password,
        }),
      });

      if (res.ok) {
        const saved = await res.json();
        setWizardOpen(false);
        resetWizard();
        fetchConnectors();
        // Trigger initial sync
        handleSyncNow(saved.id);
      } else {
        const err = await res.json();
        alert("Failed to save connector: " + (err.detail || "Unknown error"));
      }
    } catch (e: any) {
      alert("Error saving connector: " + e.message);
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
      if (res.ok) {
        // Poll for completion
        let tries = 0;
        const interval = setInterval(async () => {
          tries++;
          await fetchConnectors();
          if (tries >= 10) {
            clearInterval(interval);
            setSyncingId(null);
          }
        }, 2000);
      } else {
        const err = await res.json();
        alert("Sync error: " + (err.detail || "Failed to trigger sync"));
        setSyncingId(null);
      }
    } catch (e: any) {
      alert("Sync error: " + e.message);
      setSyncingId(null);
    }
  };

  const handleViewHistory = async (conn: Connector) => {
    setActiveConnectorName(conn.name);
    try {
      const res = await authFetch(`/api/v1/connectors/${conn.id}/runs`);
      if (res.ok) {
        const data = await res.json();
        setHistoryRuns(data);
        setHistoryModalOpen(true);
      }
    } catch (e) {
      console.error(e);
    }
  };

  const handleDeleteConnector = async (id: number) => {
    if (!confirm("Are you sure you want to delete this connector?")) return;
    try {
      const res = await authFetch(`/api/v1/connectors/${id}`, { method: "DELETE" });
      if (res.ok) {
        fetchConnectors();
      }
    } catch (e) {
      console.error(e);
    }
  };

  const resetWizard = () => {
    setWizardStep(1);
    setName("");
    setHost("localhost");
    setPort(5432);
    setDatabase("");
    setUser("");
    setPassword("");
    setTestResult(null);
    setSelectedTables([]);
  };

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedSql(true);
    setTimeout(() => setCopiedSql(false), 3000);
  };

  return (
    <div className="space-y-6">
        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[#1E1E22] pb-6">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="font-heading font-bold text-2xl text-white tracking-tight">
                External Connectors
              </h1>
              <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-medium bg-[#131316] text-[#C8F432] border border-[#1E1E22]">
                Vault Encrypted
              </span>
            </div>
            <p className="text-xs text-[#71717A] mt-1">
              Connect external databases with AES-256-GCM envelope encryption, read-only privilege enforcement, and immutable snapshot versioning.
            </p>
          </div>

          <button
            onClick={() => {
              resetWizard();
              setWizardOpen(true);
            }}
            className="flex items-center gap-2 px-3.5 py-2 rounded-xl bg-[#C8F432] hover:bg-[#d8fc52] text-black font-semibold text-xs transition-colors shrink-0"
          >
            <Plus className="w-4 h-4" />
            <span>New Connector</span>
          </button>
        </div>

        {/* Connectors List */}
        {loading ? (
          <div className="py-24 flex flex-col items-center justify-center gap-2 text-xs text-[#71717A] font-mono">
            <Loader2 className="w-5 h-5 animate-spin text-[#C8F432]" />
            <span>Loading connectors...</span>
          </div>
        ) : connectors.length === 0 ? (
          <div className="border border-dashed border-[#1E1E22] rounded-2xl p-12 text-center bg-[#131316]/30">
            <div className="w-12 h-12 rounded-2xl bg-[#131316] border border-[#1E1E22] flex items-center justify-center mx-auto text-[#C8F432] mb-3">
              <Database className="w-6 h-6" />
            </div>
            <h3 className="font-medium text-sm text-white mb-1">No connectors created</h3>
            <p className="text-xs text-[#71717A] max-w-sm mx-auto mb-5">
              Connect PostgreSQL snapshot databases to ingest tables into your Locus Knowledge Spaces with zero plaintext credentials stored.
            </p>
            <button
              onClick={() => {
                resetWizard();
                setWizardOpen(true);
              }}
              className="px-3 py-1.5 rounded-xl bg-[#C8F432] text-black font-semibold text-xs hover:bg-[#d8fc52] transition-colors"
            >
              + Create First Connector
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4">
            {connectors.map((conn) => (
              <div
                key={conn.id}
                className="p-5 rounded-2xl bg-[#131316] border border-[#1E1E22] hover:border-[#2A2A30] transition-colors flex flex-col md:flex-row md:items-center justify-between gap-4"
              >
                <div className="space-y-2">
                  <div className="flex items-center gap-3">
                    <span className="font-semibold text-sm text-white">{conn.name}</span>
                    <span className="px-2 py-0.5 rounded-md text-[10px] font-mono bg-[#1E1E22] text-[#A1A1AA] uppercase">
                      {conn.type}
                    </span>
                    <span
                      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-mono ${
                        conn.status === "running" || syncingId === conn.id
                          ? "bg-blue-500/10 text-blue-400 border border-blue-500/20"
                          : conn.status === "error"
                          ? "bg-red-500/10 text-red-400 border border-red-500/20"
                          : "bg-emerald-500/10 text-emerald-400 border border-emerald-500/20"
                      }`}
                    >
                      <span className="w-1.5 h-1.5 rounded-full bg-current" />
                      {syncingId === conn.id ? "syncing..." : conn.status}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#71717A] font-mono">
                    <span>Host: {conn.config.host}:{conn.config.port}</span>
                    <span>Database: {conn.config.database}</span>
                    <span>Tables: {conn.config.tables?.length || 0}</span>
                    {conn.last_sync_at ? (
                      <span className="flex items-center gap-1">
                        <Clock className="w-3 h-3" />
                        Last sync: {new Date(conn.last_sync_at).toLocaleString()}
                      </span>
                    ) : (
                      <span>Never synced</span>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-2 self-end md:self-center shrink-0">
                  <button
                    onClick={() => handleViewHistory(conn)}
                    className="p-2 rounded-xl bg-[#1A1A1E] hover:bg-[#24242A] text-[#FAFAFA] text-xs font-mono flex items-center gap-1.5 transition-colors border border-[#2A2A30]"
                    title="View Sync History"
                  >
                    <History className="w-3.5 h-3.5 text-[#A1A1AA]" />
                    <span>History</span>
                  </button>

                  <button
                    disabled={syncingId === conn.id}
                    onClick={() => handleSyncNow(conn.id)}
                    className="px-3 py-2 rounded-xl bg-[#1A1A1E] hover:bg-[#24242A] text-[#C8F432] text-xs font-semibold flex items-center gap-1.5 transition-colors border border-[#2A2A30] disabled:opacity-50"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${syncingId === conn.id ? "animate-spin" : ""}`} />
                    <span>Sync Now</span>
                  </button>

                  <button
                    onClick={() => handleDeleteConnector(conn.id)}
                    className="p-2 rounded-xl bg-[#1A1A1E] hover:bg-red-500/10 text-[#71717A] hover:text-red-400 transition-colors border border-[#2A2A30]"
                    title="Delete Connector"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* New Connector Wizard Modal */}
        {wizardOpen && (
          <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto">
            <div className="bg-[#131316] border border-[#1E1E22] rounded-3xl max-w-xl w-full p-6 space-y-6 shadow-2xl my-8">
              {/* Wizard Step Bar */}
              <div className="flex items-center justify-between border-b border-[#1E1E22] pb-4">
                <div>
                  <div className="text-[10px] font-mono uppercase tracking-wider text-[#C8F432]">
                    Step {wizardStep} of 4
                  </div>
                  <h2 className="font-heading font-bold text-lg text-white">
                    {wizardStep === 1 && "Choose Connector Type"}
                    {wizardStep === 2 && "Database Credentials"}
                    {wizardStep === 3 && "Privilege Check & Discovery"}
                    {wizardStep === 4 && "Select Tables & Max Rows"}
                  </h2>
                </div>
                <button
                  onClick={() => setWizardOpen(false)}
                  className="p-1 rounded-lg text-[#71717A] hover:text-white hover:bg-white/10"
                >
                  ✕
                </button>
              </div>

              {/* Step 1: Type Selection */}
              {wizardStep === 1 && (
                <div className="space-y-4">
                  <div className="grid grid-cols-1 gap-3">
                    <div
                      onClick={() => setConnectorType("postgres")}
                      className={`p-4 rounded-2xl border cursor-pointer transition-all ${
                        connectorType === "postgres"
                          ? "bg-[#1A1A1E] border-[#C8F432]"
                          : "bg-[#131316] border-[#1E1E22] opacity-70"
                      }`}
                    >
                      <Database className="w-6 h-6 text-[#C8F432] mb-2" />
                      <div className="font-semibold text-xs text-white">PostgreSQL</div>
                      <div className="text-[10px] text-[#71717A] mt-0.5">
                        Read-only snapshot sync with least-privilege check &amp; vault-encrypted password
                      </div>
                    </div>
                  </div>

                  <div className="pt-4 flex justify-end">
                    <button
                      onClick={() => setWizardStep(2)}
                      className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#C8F432] text-black font-semibold text-xs hover:bg-[#d8fc52]"
                    >
                      <span>Continue</span>
                      <ArrowRight className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              )}

              {/* Step 2: Connection Details */}
              {wizardStep === 2 && (
                <div className="space-y-4">
                  <div className="space-y-1">
                    <label className="text-xs font-medium text-white/90">Connector Name</label>
                    <input
                      type="text"
                      placeholder="e.g. Analytics Replica"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      className="w-full px-3 py-2 rounded-xl bg-[#1A1A1E] border border-[#2A2A30] text-xs text-white focus:outline-none focus:border-[#C8F432]"
                    />
                  </div>

                  <div className="space-y-1">
                    <label className="text-xs font-medium text-white/90">Knowledge Space</label>
                    <select
                      value={spaceId || ""}
                      onChange={(e) => setSpaceId(Number(e.target.value))}
                      className="w-full px-3 py-2 rounded-xl bg-[#1A1A1E] border border-[#2A2A30] text-xs text-white focus:outline-none focus:border-[#C8F432]"
                    >
                      <option value="">No Space (Tenant-wide default)</option>
                      {spaces.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="grid grid-cols-3 gap-3">
                    <div className="col-span-2 space-y-1">
                      <label className="text-xs font-medium text-white/90">Host / Hostname</label>
                      <input
                        type="text"
                        value={host}
                        onChange={(e) => setHost(e.target.value)}
                        className="w-full px-3 py-2 rounded-xl bg-[#1A1A1E] border border-[#2A2A30] text-xs text-white focus:outline-none focus:border-[#C8F432]"
                      />
                    </div>
                    <div className="space-y-1">
                      <label className="text-xs font-medium text-white/90">Port</label>
                      <input
                        type="number"
                        value={port}
                        onChange={(e) => setPort(Number(e.target.value))}
                        className="w-full px-3 py-2 rounded-xl bg-[#1A1A1E] border border-[#2A2A30] text-xs text-white focus:outline-none focus:border-[#C8F432]"
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div className="space-y-1">
                      <label className="text-xs font-medium text-white/90">Database Name</label>
                      <input
                        type="text"
                        placeholder="mydb"
                        value={database}
                        onChange={(e) => setDatabase(e.target.value)}
                        className="w-full px-3 py-2 rounded-xl bg-[#1A1A1E] border border-[#2A2A30] text-xs text-white focus:outline-none focus:border-[#C8F432]"
                      />
                    </div>
                    <div className="space-y-1">
                      <label className="text-xs font-medium text-white/90">SSL Mode</label>
                      <select
                        value={sslmode}
                        onChange={(e) => setSslmode(e.target.value)}
                        className="w-full px-3 py-2 rounded-xl bg-[#1A1A1E] border border-[#2A2A30] text-xs text-white focus:outline-none focus:border-[#C8F432]"
                      >
                        <option value="require">require (default)</option>
                        <option value="verify-full">verify-full</option>
                        <option value="prefer">prefer</option>
                        <option value="disable">disable (dev only)</option>
                      </select>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div className="space-y-1">
                      <label className="text-xs font-medium text-white/90">Read-Only Username</label>
                      <input
                        type="text"
                        placeholder="locus_reader"
                        value={user}
                        onChange={(e) => setUser(e.target.value)}
                        className="w-full px-3 py-2 rounded-xl bg-[#1A1A1E] border border-[#2A2A30] text-xs text-white focus:outline-none focus:border-[#C8F432]"
                      />
                    </div>
                    <div className="space-y-1">
                      <label className="text-xs font-medium text-white/90">Password</label>
                      <input
                        type="password"
                        placeholder="••••••••••••"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        className="w-full px-3 py-2 rounded-xl bg-[#1A1A1E] border border-[#2A2A30] text-xs text-white focus:outline-none focus:border-[#C8F432]"
                      />
                    </div>
                  </div>

                  <div className="pt-4 flex items-center justify-between">
                    <button
                      onClick={() => setWizardStep(1)}
                      className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white/5 text-white/70 hover:text-white text-xs"
                    >
                      <ArrowLeft className="w-4 h-4" />
                      <span>Back</span>
                    </button>
                    <button
                      disabled={!name || !host || !database || !user || !password}
                      onClick={() => {
                        setWizardStep(3);
                        handleTestConnection();
                      }}
                      className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#C8F432] text-black font-semibold text-xs hover:bg-[#d8fc52] disabled:opacity-50"
                    >
                      <span>Test & Verify</span>
                      <ArrowRight className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              )}

              {/* Step 3: Test Connection & Privilege Check */}
              {wizardStep === 3 && (
                <div className="space-y-4">
                  {testing ? (
                    <div className="py-12 flex flex-col items-center justify-center gap-3 text-center">
                      <Loader2 className="w-8 h-8 animate-spin text-[#C8F432]" />
                      <div className="text-xs text-white font-medium">
                        Connecting to {host}:{port} and inspecting database role privileges...
                      </div>
                      <div className="text-[10px] text-[#71717A] font-mono">
                        Validating read-only constraints and table catalog
                      </div>
                    </div>
                  ) : testResult ? (
                    <div className="space-y-4">
                      {testResult.success ? (
                        <div className="p-4 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 space-y-2">
                          <div className="flex items-center gap-2 font-medium text-xs">
                            <CheckCircle2 className="w-4 h-4 shrink-0" />
                            <span>Connection Verified: Least-Privilege Role Confirmed</span>
                          </div>
                          <p className="text-[11px] text-emerald-400/80">
                            Found {testResult.discovered_tables?.length || 0} accessible tables in public schema with primary key discovery.
                          </p>
                        </div>
                      ) : (
                        <div className="space-y-3">
                          <div className="p-4 rounded-2xl bg-red-500/10 border border-red-500/20 text-red-400 space-y-2">
                            <div className="flex items-center gap-2 font-medium text-xs">
                              <ShieldAlert className="w-4 h-4 shrink-0" />
                              <span>Connection Refused: Dangerous Privileges Detected</span>
                            </div>
                            <p className="text-[11px] text-red-400/90 leading-relaxed font-mono">
                              {testResult.error || testResult.message}
                            </p>
                          </div>

                          {testResult.remediation_sql && (
                            <div className="space-y-2">
                              <div className="flex items-center justify-between text-xs text-white/90">
                                <span className="font-medium">Required Remediation SQL:</span>
                                <button
                                  onClick={() => copyToClipboard(testResult.remediation_sql!)}
                                  className="flex items-center gap-1 text-[11px] text-[#C8F432] hover:underline font-mono"
                                >
                                  {copiedSql ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                                  <span>{copiedSql ? "Copied" : "Copy SQL"}</span>
                                </button>
                              </div>
                              <pre className="p-3 rounded-xl bg-[#080808] border border-[#2A2A30] text-[10px] font-mono text-[#FAFAFA] overflow-x-auto whitespace-pre-wrap">
                                {testResult.remediation_sql}
                              </pre>
                            </div>
                          )}
                        </div>
                      )}

                      <div className="pt-4 flex items-center justify-between">
                        <button
                          onClick={() => setWizardStep(2)}
                          className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white/5 text-white/70 hover:text-white text-xs"
                        >
                          <ArrowLeft className="w-4 h-4" />
                          <span>Edit Config</span>
                        </button>
                        {testResult.success ? (
                          <button
                            onClick={() => setWizardStep(4)}
                            className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#C8F432] text-black font-semibold text-xs hover:bg-[#d8fc52]"
                          >
                            <span>Configure Tables</span>
                            <ArrowRight className="w-4 h-4" />
                          </button>
                        ) : (
                          <button
                            onClick={handleTestConnection}
                            className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white/10 hover:bg-white/20 text-white text-xs font-semibold"
                          >
                            <RefreshCw className="w-3.5 h-3.5" />
                            <span>Retry Check</span>
                          </button>
                        )}
                      </div>
                    </div>
                  ) : null}
                </div>
              )}

              {/* Step 4: Table Selection & Row Cap */}
              {wizardStep === 4 && (
                <div className="space-y-4">
                  <div className="space-y-1">
                    <label className="text-xs font-medium text-white/90">Maximum Rows Per Table</label>
                    <input
                      type="number"
                      value={maxRows}
                      onChange={(e) => setMaxRows(Number(e.target.value))}
                      className="w-full px-3 py-2 rounded-xl bg-[#1A1A1E] border border-[#2A2A30] text-xs text-white focus:outline-none focus:border-[#C8F432]"
                    />
                    <p className="text-[10px] text-[#71717A]">Protects against runaway queries during snapshot imports.</p>
                  </div>

                  <div className="space-y-2">
                    <label className="text-xs font-medium text-white/90">Tables to Sync</label>
                    <div className="max-h-56 overflow-y-auto space-y-1.5 border border-[#1E1E22] rounded-xl p-2 bg-[#0E0E10]">
                      {testResult?.discovered_tables?.map((t) => {
                        const isChecked = selectedTables.includes(t.name);
                        return (
                          <label
                            key={t.name}
                            className="flex items-center justify-between p-2 rounded-lg bg-[#131316] hover:bg-[#1A1A1E] cursor-pointer text-xs transition-colors"
                          >
                            <div className="flex items-center gap-2">
                              <input
                                type="checkbox"
                                checked={isChecked}
                                onChange={(e) => {
                                  if (e.target.checked) {
                                    setSelectedTables([...selectedTables, t.name]);
                                  } else {
                                    setSelectedTables(selectedTables.filter((x) => x !== t.name));
                                  }
                                }}
                                className="rounded text-[#C8F432] focus:ring-0"
                              />
                              <span className="font-semibold text-white">{t.name}</span>
                            </div>
                            <span className="text-[10px] text-[#71717A] font-mono">
                              {t.columns.length} columns (sensitive excluded)
                            </span>
                          </label>
                        );
                      })}
                    </div>
                  </div>

                  <div className="p-3 rounded-xl bg-[#1A1A1E] border border-[#2A2A30] flex items-center gap-2 text-xs text-[#A1A1AA]">
                    <Lock className="w-4 h-4 text-[#C8F432] shrink-0" />
                    <span>Credentials will be encrypted with AES-256-GCM envelope vault key.</span>
                  </div>

                  <div className="pt-4 flex items-center justify-between">
                    <button
                      onClick={() => setWizardStep(3)}
                      className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white/5 text-white/70 hover:text-white text-xs"
                    >
                      <ArrowLeft className="w-4 h-4" />
                      <span>Back</span>
                    </button>
                    <button
                      disabled={saving || selectedTables.length === 0}
                      onClick={handleSaveConnector}
                      className="flex items-center gap-1.5 px-5 py-2 rounded-xl bg-[#C8F432] text-black font-semibold text-xs hover:bg-[#d8fc52] disabled:opacity-50"
                    >
                      {saving ? (
                        <>
                          <Loader2 className="w-4 h-4 animate-spin" />
                          <span>Saving & Initial Sync...</span>
                        </>
                      ) : (
                        <span>Save & Trigger Sync</span>
                      )}
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {/* Sync History Modal */}
        {historyModalOpen && (
          <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
            <div className="bg-[#131316] border border-[#1E1E22] rounded-3xl max-w-2xl w-full p-6 space-y-4 shadow-2xl">
              <div className="flex items-center justify-between border-b border-[#1E1E22] pb-3">
                <div>
                  <h3 className="font-heading font-bold text-base text-white">
                    Sync History: {activeConnectorName}
                  </h3>
                  <p className="text-xs text-[#71717A]">Past synchronizations, status, and versioning diffs.</p>
                </div>
                <button
                  onClick={() => setHistoryModalOpen(false)}
                  className="p-1 rounded-lg text-[#71717A] hover:text-white hover:bg-white/10"
                >
                  ✕
                </button>
              </div>

              {historyRuns.length === 0 ? (
                <div className="py-12 text-center text-xs text-[#71717A] font-mono">
                  No sync runs recorded yet.
                </div>
              ) : (
                <div className="max-h-80 overflow-y-auto space-y-2">
                  {historyRuns.map((run) => (
                    <div
                      key={run.id}
                      className="p-3 rounded-xl bg-[#1A1A1E] border border-[#2A2A30] flex items-center justify-between text-xs"
                    >
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="font-mono font-semibold text-white">Run #{run.id}</span>
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-mono ${
                              run.status === "completed"
                                ? "bg-emerald-500/10 text-emerald-400"
                                : run.status === "failed"
                                ? "bg-red-500/10 text-red-400"
                                : "bg-blue-500/10 text-blue-400"
                            }`}
                          >
                            {run.status}
                          </span>
                        </div>
                        <div className="text-[10px] text-[#71717A] font-mono">
                          Started: {new Date(run.started_at).toLocaleString()}
                        </div>
                      </div>

                      <div className="flex items-center gap-3 font-mono text-[11px]">
                        <span className="text-emerald-400">+{run.stats?.added || 0}</span>
                        <span className="text-amber-400">~{run.stats?.changed || 0}</span>
                        <span className="text-red-400">-{run.stats?.removed || 0}</span>
                        <span className="text-[#71717A]">={run.stats?.unchanged || 0}</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
  );
}
