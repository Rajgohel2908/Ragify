"use client";

import React, { useState, useEffect } from "react";
import {
  ShieldCheck,
  Lock,
  Users,
  Globe,
  Database,
  Plus,
  Save,
  Check,
  AlertCircle,
  Loader2,
  Calculator,
  ChevronRight,
  Filter,
} from "lucide-react";
import { authFetch } from "@/lib/auth";
import { usePopup } from "@/components/PopupProvider";

interface SemanticColumn {
  id: number;
  column_name: string;
  data_type: string;
  synonyms: string[];
  is_dimension: boolean;
  is_measure: boolean;
  description?: string;
}

interface SemanticTable {
  id: number;
  source_id?: number;
  table_name: string;
  access_class: string;
  owner_key_column?: string;
  description?: string;
  columns: SemanticColumn[];
}

interface Metric {
  id: number;
  name: string;
  formula: string;
  table_id?: number;
  access_class: string;
  filters: Record<string, any>;
  description?: string;
  created_at?: string;
}

export default function AccessPage() {
  const { notify } = usePopup();
  const [tables, setTables] = useState<SemanticTable[]>([]);
  const [metrics, setMetrics] = useState<Metric[]>([]);
  const [loading, setLoading] = useState(true);

  // Table edit state
  const [editStates, setEditStates] = useState<Record<number, { access_class: string; owner_key_column?: string }>>({});
  const [savedTableId, setSavedTableId] = useState<number | null>(null);

  // New metric form state
  const [metricName, setMetricName] = useState("");
  const [metricFormula, setMetricFormula] = useState("SUM(amount)");
  const [metricTableId, setMetricTableId] = useState<number | undefined>(undefined);
  const [metricAccessClass, setMetricAccessClass] = useState("user_scoped");
  const [metricDesc, setMetricDesc] = useState("");
  const [creatingMetric, setCreatingMetric] = useState(false);

  const fetchData = async () => {
    try {
      const [tRes, mRes] = await Promise.all([
        authFetch("/console/access/tables"),
        authFetch("/console/access/metrics"),
      ]);

      if (tRes.ok) {
        const tData = await tRes.json();
        setTables(tData);
        // Initialize edit states
        const initialEdits: Record<number, any> = {};
        tData.forEach((t: SemanticTable) => {
          initialEdits[t.id] = {
            access_class: t.access_class,
            owner_key_column: t.owner_key_column || (t.columns[0]?.column_name || ""),
          };
        });
        setEditStates(initialEdits);
        if (tData.length > 0 && !metricTableId) {
          setMetricTableId(tData[0].id);
        }
      }

      if (mRes.ok) {
        const mData = await mRes.json();
        setMetrics(mData);
      }
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const handleUpdateTable = async (tableId: number) => {
    const edit = editStates[tableId];
    if (!edit) return;

    try {
      const res = await authFetch(`/console/access/tables/${tableId}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          access_class: edit.access_class,
          owner_key_column: edit.access_class === "user_scoped" ? edit.owner_key_column : null,
        }),
      });

      if (res.ok) {
        setSavedTableId(tableId);
        setTimeout(() => setSavedTableId(null), 2500);
        fetchData();
      } else {
        const err = await res.json();
        notify("Update failed: " + (err.detail || "Unknown error"), "error");
      }
    } catch (e: any) {
      notify("Error: " + e.message, "error");
    }
  };

  const handleCreateMetric = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!metricName || !metricFormula) return;
    setCreatingMetric(true);
    try {
      const res = await authFetch("/console/access/metrics", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: metricName,
          formula: metricFormula,
          table_id: metricTableId ? Number(metricTableId) : null,
          access_class: metricAccessClass,
          description: metricDesc || null,
        }),
      });

      if (res.ok) {
        setMetricName("");
        setMetricDesc("");
        fetchData();
      } else {
        const err = await res.json();
        notify("Failed to create metric: " + (err.detail || "Unknown error"), "error");
      }
    } catch (e: any) {
      notify("Error creating metric: " + e.message, "error");
    } finally {
      setCreatingMetric(false);
    }
  };

  return (
    <div className="space-y-8">
        {/* Header */}
        <div className="border-b border-graphite pb-6">
          <div className="flex items-center gap-2">
            <h1 className="font-heading font-bold text-2xl text-fg tracking-tight">
              Data Access & Semantics
            </h1>
            <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-medium bg-slate text-primary border border-graphite">
              Row-Level Enforced
            </span>
          </div>
          <p className="text-xs text-subtle mt-1">
            Configure access classes (Public, User-Scoped, Private) on tables and define natural language metrics with English & Hinglish synonym mapping.
          </p>
        </div>

        {/* Section 1: Tables & Access Policies */}
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-heading font-semibold text-base text-fg">
                Table Access Policies
              </h2>
              <p className="text-xs text-subtle">
                Controls whether anonymous visitors, signed-in end users, or staff can reach each table.
              </p>
            </div>
            <div className="flex items-center gap-2 text-[10px] font-mono">
              <span className="flex items-center gap-1 text-sky-400">
                <Globe className="w-3 h-3" /> Public
              </span>
              <span className="flex items-center gap-1 text-emerald-400">
                <Users className="w-3 h-3" /> User-Scoped
              </span>
              <span className="flex items-center gap-1 text-amber-400">
                <Lock className="w-3 h-3" /> Private (Staff Only)
              </span>
            </div>
          </div>

          {loading ? (
            <div className="py-12 flex flex-col items-center justify-center gap-2 text-xs text-subtle font-mono">
              <Loader2 className="w-5 h-5 animate-spin text-primary" />
              <span>Loading access catalog...</span>
            </div>
          ) : tables.length === 0 ? (
            <div className="p-8 rounded-2xl bg-slate border border-dashed border-graphite text-center text-xs text-subtle">
              No tables found in this workspace. Import external tables via Connectors or upload structured files in Sources.
            </div>
          ) : (
            <div className="border border-graphite rounded-2xl overflow-hidden bg-slate">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-graphite bg-carbon text-subtle font-mono text-[10px] uppercase tracking-wider">
                    <th className="py-3 px-4">Table Name</th>
                    <th className="py-3 px-4">Access Class</th>
                    <th className="py-3 px-4">Row Owner Column</th>
                    <th className="py-3 px-4">Columns</th>
                    <th className="py-3 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-graphite">
                  {tables.map((table) => {
                    const currentEdit = editStates[table.id] || { access_class: table.access_class, owner_key_column: table.owner_key_column };
                    const isUserScoped = currentEdit.access_class === "user_scoped";

                    return (
                      <tr key={table.id} className="hover:bg-elevated/40 transition-colors">
                        <td className="py-3.5 px-4">
                          <div className="font-semibold text-fg flex items-center gap-2">
                            <Database className="w-3.5 h-3.5 text-primary" />
                            <span>{table.table_name}</span>
                          </div>
                          {table.description && (
                            <div className="text-[10px] text-subtle mt-0.5">{table.description}</div>
                          )}
                        </td>

                        <td className="py-3.5 px-4">
                          <select
                            value={currentEdit.access_class}
                            onChange={(e) =>
                              setEditStates({
                                ...editStates,
                                [table.id]: { ...currentEdit, access_class: e.target.value },
                              })
                            }
                            className="px-2.5 py-1 rounded-lg bg-elevated border border-steel text-xs text-fg focus:outline-none focus:border-primary"
                          >
                            <option value="private">Private (Staff Only)</option>
                            <option value="user_scoped">User-Scoped (owner_key)</option>
                            <option value="public">Public (Open)</option>
                          </select>
                        </td>

                        <td className="py-3.5 px-4">
                          {isUserScoped ? (
                            <select
                              value={currentEdit.owner_key_column || ""}
                              onChange={(e) =>
                                setEditStates({
                                  ...editStates,
                                  [table.id]: { ...currentEdit, owner_key_column: e.target.value },
                                })
                              }
                              className="px-2.5 py-1 rounded-lg bg-elevated border border-emerald-500/30 text-xs text-fg focus:outline-none focus:border-primary"
                            >
                              <option value="">Select column...</option>
                              {table.columns.map((c) => (
                                <option key={c.id} value={c.column_name}>
                                  {c.column_name} ({c.data_type})
                                </option>
                              ))}
                            </select>
                          ) : (
                            <span className="text-[10px] text-subtle font-mono italic">
                              N/A ({currentEdit.access_class})
                            </span>
                          )}
                        </td>

                        <td className="py-3.5 px-4">
                          <div className="flex flex-wrap gap-1 max-w-xs">
                            {table.columns.slice(0, 3).map((c) => (
                              <span
                                key={c.id}
                                className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-elevated text-muted"
                              >
                                {c.column_name}
                              </span>
                            ))}
                            {table.columns.length > 3 && (
                              <span className="text-[10px] font-mono text-subtle">
                                +{table.columns.length - 3} more
                              </span>
                            )}
                          </div>
                        </td>

                        <td className="py-3.5 px-4 text-right">
                          <button
                            onClick={() => handleUpdateTable(table.id)}
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-elevated hover:bg-elevated text-xs font-semibold text-fg transition-colors border border-steel"
                          >
                            {savedTableId === table.id ? (
                              <>
                                <Check className="w-3.5 h-3.5 text-primary" />
                                <span className="text-primary">Saved</span>
                              </>
                            ) : (
                              <>
                                <Save className="w-3.5 h-3.5 text-subtle" />
                                <span>Save</span>
                              </>
                            )}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Section 2: Metrics Builder & Catalog */}
        <div className="space-y-4 pt-4 border-t border-graphite">
          <div>
            <h2 className="font-heading font-semibold text-base text-fg">
              Semantic Metrics
            </h2>
            <p className="text-xs text-subtle">
              Predefined calculations that visitors and end users can ask about using natural language (e.g. &quot;total spend&quot;, &quot;kul kharcha&quot;, &quot;order count&quot;).
            </p>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Create Metric Form */}
            <div className="p-5 rounded-2xl bg-slate border border-graphite space-y-4 h-fit">
              <div className="flex items-center gap-2 text-xs font-semibold text-fg">
                <Calculator className="w-4 h-4 text-primary" />
                <span>Create Metric</span>
              </div>

              <form onSubmit={handleCreateMetric} className="space-y-3">
                <div className="space-y-1">
                  <label className="text-xs text-muted">Metric Name</label>
                  <input
                    type="text"
                    placeholder="e.g. total_spend"
                    value={metricName}
                    onChange={(e) => setMetricName(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-elevated border border-steel text-xs text-fg focus:outline-none focus:border-primary"
                  />
                </div>

                <div className="space-y-1">
                  <label className="text-xs text-muted">Target Table</label>
                  <select
                    value={metricTableId || ""}
                    onChange={(e) => setMetricTableId(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-xl bg-elevated border border-steel text-xs text-fg focus:outline-none focus:border-primary"
                  >
                    {tables.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.table_name}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1">
                  <label className="text-xs text-muted">Formula</label>
                  <input
                    type="text"
                    placeholder="e.g. SUM(amount) or COUNT(id)"
                    value={metricFormula}
                    onChange={(e) => setMetricFormula(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-elevated border border-steel text-xs text-fg font-mono focus:outline-none focus:border-primary"
                  />
                </div>

                <div className="space-y-1">
                  <label className="text-xs text-muted">Access Class</label>
                  <select
                    value={metricAccessClass}
                    onChange={(e) => setMetricAccessClass(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-elevated border border-steel text-xs text-fg focus:outline-none focus:border-primary"
                  >
                    <option value="user_scoped">User-Scoped (filtered by owner)</option>
                    <option value="public">Public</option>
                    <option value="private">Private (Staff Only)</option>
                  </select>
                </div>

                <div className="space-y-1">
                  <label className="text-xs text-muted">Description</label>
                  <input
                    type="text"
                    placeholder="e.g. Total customer spend across orders"
                    value={metricDesc}
                    onChange={(e) => setMetricDesc(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-elevated border border-steel text-xs text-fg focus:outline-none focus:border-primary"
                  />
                </div>

                <button
                  type="submit"
                  disabled={creatingMetric || !metricName || !metricFormula}
                  className="w-full mt-2 py-2 px-4 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover transition-colors disabled:opacity-50 flex items-center justify-center gap-1.5"
                >
                  {creatingMetric ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <>
                      <Plus className="w-4 h-4" />
                      <span>Save Metric</span>
                    </>
                  )}
                </button>
              </form>
            </div>

            {/* Existing Metrics Grid */}
            <div className="lg:col-span-2 space-y-3">
              {metrics.length === 0 ? (
                <div className="p-8 rounded-2xl bg-slate border border-dashed border-graphite text-center text-xs text-subtle">
                  No metrics created yet. Add metrics like SUM(amount) or COUNT(id) to enable deterministic answers.
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {metrics.map((m) => (
                    <div
                      key={m.id}
                      className="p-4 rounded-2xl bg-slate border border-graphite space-y-2 hover:border-steel transition-colors"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-xs text-fg font-mono">{m.name}</span>
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-mono ${
                            m.access_class === "public"
                              ? "bg-sky-500/10 text-sky-400"
                              : m.access_class === "user_scoped"
                              ? "bg-emerald-500/10 text-emerald-400"
                              : "bg-amber-500/10 text-amber-400"
                          }`}
                        >
                          {m.access_class}
                        </span>
                      </div>

                      <div className="p-2 rounded-lg bg-carbon border border-graphite font-mono text-[11px] text-primary">
                        {m.formula}
                      </div>

                      {m.description && (
                        <p className="text-[11px] text-subtle leading-relaxed">{m.description}</p>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
  );
}
