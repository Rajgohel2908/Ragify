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
        alert("Update failed: " + (err.detail || "Unknown error"));
      }
    } catch (e: any) {
      alert("Error: " + e.message);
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
        alert("Failed to create metric: " + (err.detail || "Unknown error"));
      }
    } catch (e: any) {
      alert("Error creating metric: " + e.message);
    } finally {
      setCreatingMetric(false);
    }
  };

  return (
    <div className="space-y-8">
        {/* Header */}
        <div className="border-b border-[#1E1E22] pb-6">
          <div className="flex items-center gap-2">
            <h1 className="font-heading font-bold text-2xl text-white tracking-tight">
              Data Access & Semantics
            </h1>
            <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-medium bg-[#131316] text-[#C8F432] border border-[#1E1E22]">
              Row-Level Enforced
            </span>
          </div>
          <p className="text-xs text-[#71717A] mt-1">
            Configure access classes (Public, User-Scoped, Private) on tables and define natural language metrics with English & Hinglish synonym mapping.
          </p>
        </div>

        {/* Section 1: Tables & Access Policies */}
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="font-heading font-semibold text-base text-white">
                Table Access Policies
              </h2>
              <p className="text-xs text-[#71717A]">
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
            <div className="py-12 flex flex-col items-center justify-center gap-2 text-xs text-[#71717A] font-mono">
              <Loader2 className="w-5 h-5 animate-spin text-[#C8F432]" />
              <span>Loading access catalog...</span>
            </div>
          ) : tables.length === 0 ? (
            <div className="p-8 rounded-2xl bg-[#131316] border border-dashed border-[#1E1E22] text-center text-xs text-[#71717A]">
              No tables found in this workspace. Import external tables via Connectors or upload structured files in Sources.
            </div>
          ) : (
            <div className="border border-[#1E1E22] rounded-2xl overflow-hidden bg-[#131316]">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#1E1E22] bg-[#0E0E10] text-[#71717A] font-mono text-[10px] uppercase tracking-wider">
                    <th className="py-3 px-4">Table Name</th>
                    <th className="py-3 px-4">Access Class</th>
                    <th className="py-3 px-4">Row Owner Column</th>
                    <th className="py-3 px-4">Columns</th>
                    <th className="py-3 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1E1E22]">
                  {tables.map((table) => {
                    const currentEdit = editStates[table.id] || { access_class: table.access_class, owner_key_column: table.owner_key_column };
                    const isUserScoped = currentEdit.access_class === "user_scoped";

                    return (
                      <tr key={table.id} className="hover:bg-[#1A1A1E]/40 transition-colors">
                        <td className="py-3.5 px-4">
                          <div className="font-semibold text-white flex items-center gap-2">
                            <Database className="w-3.5 h-3.5 text-[#C8F432]" />
                            <span>{table.table_name}</span>
                          </div>
                          {table.description && (
                            <div className="text-[10px] text-[#71717A] mt-0.5">{table.description}</div>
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
                            className="px-2.5 py-1 rounded-lg bg-[#1A1A1E] border border-[#2A2A30] text-xs text-white focus:outline-none focus:border-[#C8F432]"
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
                              className="px-2.5 py-1 rounded-lg bg-[#1A1A1E] border border-emerald-500/30 text-xs text-white focus:outline-none focus:border-[#C8F432]"
                            >
                              <option value="">Select column...</option>
                              {table.columns.map((c) => (
                                <option key={c.id} value={c.column_name}>
                                  {c.column_name} ({c.data_type})
                                </option>
                              ))}
                            </select>
                          ) : (
                            <span className="text-[10px] text-[#71717A] font-mono italic">
                              N/A ({currentEdit.access_class})
                            </span>
                          )}
                        </td>

                        <td className="py-3.5 px-4">
                          <div className="flex flex-wrap gap-1 max-w-xs">
                            {table.columns.slice(0, 3).map((c) => (
                              <span
                                key={c.id}
                                className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-[#1A1A1E] text-[#A1A1AA]"
                              >
                                {c.column_name}
                              </span>
                            ))}
                            {table.columns.length > 3 && (
                              <span className="text-[10px] font-mono text-[#71717A]">
                                +{table.columns.length - 3} more
                              </span>
                            )}
                          </div>
                        </td>

                        <td className="py-3.5 px-4 text-right">
                          <button
                            onClick={() => handleUpdateTable(table.id)}
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#1A1A1E] hover:bg-[#24242A] text-xs font-semibold text-white transition-colors border border-[#2A2A30]"
                          >
                            {savedTableId === table.id ? (
                              <>
                                <Check className="w-3.5 h-3.5 text-[#C8F432]" />
                                <span className="text-[#C8F432]">Saved</span>
                              </>
                            ) : (
                              <>
                                <Save className="w-3.5 h-3.5 text-[#71717A]" />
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
        <div className="space-y-4 pt-4 border-t border-[#1E1E22]">
          <div>
            <h2 className="font-heading font-semibold text-base text-white">
              Semantic Metrics
            </h2>
            <p className="text-xs text-[#71717A]">
              Predefined calculations that visitors and end users can ask about using natural language (e.g. &quot;total spend&quot;, &quot;kul kharcha&quot;, &quot;order count&quot;).
            </p>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Create Metric Form */}
            <div className="p-5 rounded-2xl bg-[#131316] border border-[#1E1E22] space-y-4 h-fit">
              <div className="flex items-center gap-2 text-xs font-semibold text-white">
                <Calculator className="w-4 h-4 text-[#C8F432]" />
                <span>Create Metric</span>
              </div>

              <form onSubmit={handleCreateMetric} className="space-y-3">
                <div className="space-y-1">
                  <label className="text-xs text-[#A1A1AA]">Metric Name</label>
                  <input
                    type="text"
                    placeholder="e.g. total_spend"
                    value={metricName}
                    onChange={(e) => setMetricName(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-[#1A1A1E] border border-[#2A2A30] text-xs text-white focus:outline-none focus:border-[#C8F432]"
                  />
                </div>

                <div className="space-y-1">
                  <label className="text-xs text-[#A1A1AA]">Target Table</label>
                  <select
                    value={metricTableId || ""}
                    onChange={(e) => setMetricTableId(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-xl bg-[#1A1A1E] border border-[#2A2A30] text-xs text-white focus:outline-none focus:border-[#C8F432]"
                  >
                    {tables.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.table_name}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1">
                  <label className="text-xs text-[#A1A1AA]">Formula</label>
                  <input
                    type="text"
                    placeholder="e.g. SUM(amount) or COUNT(id)"
                    value={metricFormula}
                    onChange={(e) => setMetricFormula(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-[#1A1A1E] border border-[#2A2A30] text-xs text-white font-mono focus:outline-none focus:border-[#C8F432]"
                  />
                </div>

                <div className="space-y-1">
                  <label className="text-xs text-[#A1A1AA]">Access Class</label>
                  <select
                    value={metricAccessClass}
                    onChange={(e) => setMetricAccessClass(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-[#1A1A1E] border border-[#2A2A30] text-xs text-white focus:outline-none focus:border-[#C8F432]"
                  >
                    <option value="user_scoped">User-Scoped (filtered by owner)</option>
                    <option value="public">Public</option>
                    <option value="private">Private (Staff Only)</option>
                  </select>
                </div>

                <div className="space-y-1">
                  <label className="text-xs text-[#A1A1AA]">Description</label>
                  <input
                    type="text"
                    placeholder="e.g. Total customer spend across orders"
                    value={metricDesc}
                    onChange={(e) => setMetricDesc(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-[#1A1A1E] border border-[#2A2A30] text-xs text-white focus:outline-none focus:border-[#C8F432]"
                  />
                </div>

                <button
                  type="submit"
                  disabled={creatingMetric || !metricName || !metricFormula}
                  className="w-full mt-2 py-2 px-4 rounded-xl bg-[#C8F432] text-black font-semibold text-xs hover:bg-[#d8fc52] transition-colors disabled:opacity-50 flex items-center justify-center gap-1.5"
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
                <div className="p-8 rounded-2xl bg-[#131316] border border-dashed border-[#1E1E22] text-center text-xs text-[#71717A]">
                  No metrics created yet. Add metrics like SUM(amount) or COUNT(id) to enable deterministic answers.
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {metrics.map((m) => (
                    <div
                      key={m.id}
                      className="p-4 rounded-2xl bg-[#131316] border border-[#1E1E22] space-y-2 hover:border-[#2A2A30] transition-colors"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-xs text-white font-mono">{m.name}</span>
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

                      <div className="p-2 rounded-lg bg-[#0E0E10] border border-[#1E1E22] font-mono text-[11px] text-[#C8F432]">
                        {m.formula}
                      </div>

                      {m.description && (
                        <p className="text-[11px] text-[#71717A] leading-relaxed">{m.description}</p>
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
