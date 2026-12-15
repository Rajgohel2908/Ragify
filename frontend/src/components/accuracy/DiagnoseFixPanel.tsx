"use client";

import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Layers,
  Play,
  RefreshCw,
  Sliders,
  X,
} from "lucide-react";
import {
  api,
  DoctorFindingItem,
  DoctorReportItem,
  EvalRunItem,
} from "@/lib/api";

interface DiagnoseFixPanelProps {
  runs: EvalRunItem[];
  onGoToRunCheck: () => void;
  onNotify: (type: "success" | "error" | "info", msg: string) => void;
}

const EVIDENCE_LABEL: Record<string, { label: string; style: string }> = {
  observed: {
    label: "Observed in Run",
    style: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  },
  counterfactual: {
    label: "Threshold Simulation",
    style: "bg-primary/15 text-primary border-primary/30",
  },
  measured_effect: {
    label: "Verified Gain",
    style: "bg-emerald/15 text-emerald border-emerald/30",
  },
  hypothesis: {
    label: "Heuristic",
    style: "bg-amber/15 text-amber border-amber/30",
  },
};

const STATUS_LABEL: Record<string, { label: string; style: string }> = {
  open: { label: "Needs Review", style: "bg-slate text-muted border-graphite" },
  approved: { label: "Approved", style: "bg-emerald/15 text-emerald border-emerald/30" },
  applied: { label: "Applied — Ready to Verify", style: "bg-primary/15 text-primary border-primary/30" },
  rejected: { label: "Dismissed", style: "bg-crimson/15 text-crimson border-crimson/30" },
  verified_gain: { label: "Verified Improvement", style: "bg-emerald/15 text-emerald border-emerald/40" },
  verified_improved: { label: "Verified Improvement", style: "bg-emerald/15 text-emerald border-emerald/40" },
  verified_inconclusive_small_n: { label: "Inconclusive (Small Sample)", style: "bg-slate text-muted border-graphite" },
  verified_no_change: { label: "No Change Measured", style: "bg-slate text-muted border-graphite" },
  verified_regression: { label: "Regression Detected", style: "bg-crimson/15 text-crimson border-crimson/40" },
};

export default function DiagnoseFixPanel({
  runs,
  onGoToRunCheck,
  onNotify,
}: DiagnoseFixPanelProps) {
  const [selectedRunIds, setSelectedRunIds] = useState<number[]>([]);
  const [reports, setReports] = useState<DoctorReportItem[]>([]);
  const [activeReport, setActiveReport] = useState<DoctorReportItem | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [analyzing, setAnalyzing] = useState<boolean>(false);
  const [actionLoadingId, setActionLoadingId] = useState<number | null>(null);
  const [showNotFired, setShowNotFired] = useState<boolean>(false);
  const [rejectModalFindingId, setRejectModalFindingId] = useState<number | null>(null);
  const [rejectionNote, setRejectionNote] = useState<string>("");

  useEffect(() => {
    let active = true;
    async function loadReports() {
      setLoading(true);
      try {
        const repList = await api.getDoctorReports();
        if (!active) return;
        setReports(repList);
        if (repList.length > 0) {
          const full = await api.getDoctorReport(repList[0].id);
          if (active) setActiveReport(full);
        }
      } catch (err: any) {
        if (active) onNotify("error", err?.message || "Failed to load diagnostic reports");
      } finally {
        if (active) setLoading(false);
      }
    }
    loadReports();
    return () => {
      active = false;
    };
  }, [onNotify]);

  useEffect(() => {
    if (selectedRunIds.length === 0 && runs.length > 0) {
      const completed = runs.filter((r) => r.status === "completed");
      const firstId = completed[0]?.id ?? runs[0]?.id;
      if (firstId) setSelectedRunIds([firstId]);
    }
  }, [runs, selectedRunIds.length]);

  async function handleAnalyze() {
    if (selectedRunIds.length === 0) return;
    setAnalyzing(true);
    onNotify("info", "Analyzing selected accuracy runs for retrieval and threshold issues...");
    try {
      const rep = await api.createDoctorReport(selectedRunIds);
      setActiveReport(rep);
      const repList = await api.getDoctorReports();
      setReports(repList);
      onNotify(
        "success",
        `Diagnostic complete: ${rep.findings?.length || 0} issue(s) found.`
      );
    } catch (err: any) {
      onNotify("error", err?.message || "Diagnostic run failed");
    } finally {
      setAnalyzing(false);
    }
  }

  async function handleSelectReport(reportId: number) {
    try {
      const rep = await api.getDoctorReport(reportId);
      setActiveReport(rep);
    } catch (err: any) {
      onNotify("error", err?.message || "Failed to load report");
    }
  }

  function updateFindingInState(updated: DoctorFindingItem) {
    if (!activeReport?.findings) return;
    setActiveReport({
      ...activeReport,
      findings: activeReport.findings.map((f: any) =>
        f.id === updated.id ? updated : f
      ),
    });
  }

  async function handleApprove(findingId: number) {
    setActionLoadingId(findingId);
    try {
      const updated = await api.approveDoctorFinding(findingId);
      updateFindingInState(updated);
      onNotify("success", `Fix #${findingId} approved. Next: apply it to your pipeline.`);
    } catch (err: any) {
      onNotify("error", err?.message || "Failed to approve fix");
    } finally {
      setActionLoadingId(null);
    }
  }

  async function handleRejectConfirm() {
    if (!rejectModalFindingId) return;
    setActionLoadingId(rejectModalFindingId);
    try {
      const updated = await api.rejectDoctorFinding(rejectModalFindingId, rejectionNote);
      updateFindingInState(updated);
      onNotify("info", `Fix #${rejectModalFindingId} dismissed.`);
      setRejectModalFindingId(null);
      setRejectionNote("");
    } catch (err: any) {
      onNotify("error", err?.message || "Failed to dismiss fix");
    } finally {
      setActionLoadingId(null);
    }
  }

  async function handleApply(findingId: number) {
    setActionLoadingId(findingId);
    try {
      const res = await api.applyDoctorFinding(findingId);
      updateFindingInState(res.finding);
      onNotify(
        "success",
        `Applied configuration #${res.pipeline_config.id}. Click Verify Improvement to re-test.`
      );
    } catch (err: any) {
      onNotify("error", err?.message || "Failed to apply fix");
    } finally {
      setActionLoadingId(null);
    }
  }

  async function handleVerify(findingId: number) {
    setActionLoadingId(findingId);
    onNotify("info", "Re-running benchmark against the patched configuration...");
    try {
      const res = await api.verifyDoctorFinding(findingId);
      updateFindingInState(res.finding);
      onNotify(
        "success",
        `Verification finished (Run #${res.verification_run.id}): ${
          STATUS_LABEL[res.finding.status]?.label || res.finding.status
        }.`
      );
    } catch (err: any) {
      onNotify("error", err?.message || "Verification run failed");
    } finally {
      setActionLoadingId(null);
    }
  }

  const notFiredReasons = activeReport?.summary?.not_fired_reasons || {};
  const notFiredCount = Object.keys(notFiredReasons).length;

  return (
    <div className="space-y-6">
      {/* Run Selector & Trigger Card */}
      <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-graphite pb-4">
          <div>
            <h2 className="text-base font-heading font-semibold text-fg">
              Diagnose Accuracy Issues
            </h2>
            <p className="text-xs text-muted mt-1">
              Inspect completed runs for threshold mismatches, missed chunks, or routing errors and generate verified configuration fixes.
            </p>
          </div>

          {reports.length > 0 && (
            <div className="flex items-center gap-2">
              <span className="text-xs text-muted">Saved report</span>
              <select
                value={activeReport?.id || ""}
                onChange={(e) => handleSelectReport(Number(e.target.value))}
                className="bg-slate border border-graphite rounded-lg px-3 py-1.5 text-xs text-fg focus:outline-none focus:border-primary"
              >
                {reports.map((rep) => (
                  <option key={rep.id} value={rep.id}>
                    Report #{rep.id} ({rep.findings_count || rep.summary?.findings_count || 0} findings)
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        {runs.length === 0 ? (
          <div className="flex flex-wrap items-center justify-between gap-4 p-4 rounded-xl bg-slate/50 border border-graphite">
            <div className="text-xs text-muted">
              No accuracy check runs yet. Run at least one check so RAG Doctor has retrieval signals to analyze.
            </div>
            <button
              type="button"
              onClick={onGoToRunCheck}
              className="px-4 py-2 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover transition-colors inline-flex items-center gap-2"
            >
              <Play className="w-3.5 h-3.5" />
              <span>Run Accuracy Check</span>
            </button>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2.5">
            {runs.slice(0, 12).map((r) => {
              const isSelected = selectedRunIds.includes(r.id);
              return (
                <button
                  type="button"
                  key={r.id}
                  onClick={() =>
                    setSelectedRunIds(
                      isSelected
                        ? selectedRunIds.filter((id) => id !== r.id)
                        : [...selectedRunIds, r.id]
                    )
                  }
                  className={`px-3 py-2 rounded-xl text-xs border flex items-center gap-2 transition-colors ${
                    isSelected
                      ? "bg-primary/15 text-fg border-primary/50 font-medium"
                      : "bg-slate border-graphite text-muted hover:text-fg"
                  }`}
                >
                  <span
                    className={`w-2 h-2 rounded-full ${
                      isSelected ? "bg-primary" : "bg-subtle"
                    }`}
                  />
                  <span>{r.name || `Run #${r.id}`}</span>
                  <span className="font-mono text-[11px] text-subtle">
                    {r.variant?.strategy || "auto"}
                  </span>
                </button>
              );
            })}

            <button
              type="button"
              onClick={handleAnalyze}
              disabled={analyzing || selectedRunIds.length === 0}
              className="ml-auto px-4 py-2 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover transition-colors disabled:opacity-50 inline-flex items-center gap-2"
            >
              {analyzing ? (
                <RefreshCw className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Activity className="w-3.5 h-3.5" />
              )}
              <span>
                {analyzing
                  ? "Analyzing..."
                  : `Diagnose (${selectedRunIds.length} run${selectedRunIds.length === 1 ? "" : "s"})`}
              </span>
            </button>
          </div>
        )}
      </div>

      {/* Loading / Empty State */}
      {loading && (
        <div className="p-12 rounded-2xl bg-carbon border border-graphite flex items-center justify-center gap-2 text-xs text-muted">
          <RefreshCw className="w-4 h-4 animate-spin text-primary" />
          <span>Loading diagnostic reports...</span>
        </div>
      )}

      {!loading && !activeReport && runs.length > 0 && (
        <div className="p-10 rounded-2xl bg-carbon border border-graphite text-center space-y-2">
          <Activity className="w-7 h-7 text-primary mx-auto opacity-80" />
          <div className="text-sm font-heading font-semibold text-fg">
            Select runs above to start diagnosis
          </div>
          <p className="text-xs text-muted max-w-md mx-auto">
            RAG Doctor checks rules D1–D9 across your retrieval scores, chunk sizing, routing accuracy, and refusal thresholds.
          </p>
        </div>
      )}

      {/* Active Diagnostic Findings */}
      {activeReport && activeReport.findings && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-heading font-semibold text-fg">
              Findings ({activeReport.findings.length})
            </h3>
            <span className="text-xs text-muted font-mono tabular-nums">
              Runs analyzed: {(activeReport.run_ids || []).join(", ")}
            </span>
          </div>

          {activeReport.findings.length === 0 ? (
            <div className="p-10 rounded-2xl bg-carbon border border-graphite text-center space-y-2">
              <CheckCircle2 className="w-7 h-7 text-emerald mx-auto" />
              <div className="text-sm font-heading font-semibold text-fg">
                No issues detected
              </div>
              <p className="text-xs text-muted">
                All evaluated diagnostic rules satisfied their thresholds on the selected runs.
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              {activeReport.findings.map((f: any) => {
                const isLoading = actionLoadingId === f.id;
                const hasCounterfactual = !!f.counterfactual?.sweep_table;
                const sweep = f.counterfactual?.sweep_table || [];
                const optT = f.counterfactual?.optimal_threshold;
                const ev = EVIDENCE_LABEL[f.evidence_level] || {
                  label: f.evidence_level,
                  style: "bg-slate text-muted border-graphite",
                };
                const st = STATUS_LABEL[f.status] || {
                  label: f.status,
                  style: "bg-slate text-muted border-graphite",
                };

                return (
                  <div
                    key={f.id}
                    className="p-6 rounded-2xl bg-carbon border border-graphite space-y-5"
                  >
                    {/* Header */}
                    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-graphite pb-4">
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <span
                            className={`px-2 py-0.5 rounded-md text-[11px] font-medium border ${
                              f.severity === "critical"
                                ? "bg-crimson/15 text-crimson border-crimson/30"
                                : f.severity === "warning"
                                ? "bg-amber/15 text-amber border-amber/30"
                                : "bg-primary/15 text-primary border-primary/30"
                            }`}
                          >
                            {f.severity}
                          </span>
                          <span className="font-mono text-xs text-muted">
                            {f.rule_id}
                          </span>
                        </div>
                        <h4 className="text-base font-heading font-semibold text-fg">
                          {f.title}
                        </h4>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`px-2.5 py-1 rounded-lg text-[11px] font-medium border ${ev.style}`}
                        >
                          {ev.label}
                        </span>
                        <span
                          className={`px-2.5 py-1 rounded-lg text-[11px] font-medium border ${st.style}`}
                        >
                          {st.label}
                        </span>
                      </div>
                    </div>

                    {/* Diagnosis & Impact */}
                    <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                      <div className="lg:col-span-2 p-4 rounded-xl bg-slate/50 border border-graphite space-y-1.5">
                        <div className="text-xs font-medium text-muted">
                          What happened
                        </div>
                        <p className="text-sm text-fg leading-relaxed">
                          {f.diagnosis}
                        </p>
                      </div>

                      <div className="p-4 rounded-xl bg-slate/50 border border-graphite space-y-2">
                        <div className="text-xs font-medium text-muted">
                          Expected impact
                        </div>
                        <p className="text-xs text-fg/90 leading-relaxed">
                          {f.expected_effect}
                        </p>
                        <div className="pt-2 border-t border-graphite text-[11px] text-muted">
                          Cost note: {f.cost_note || "No extra indexing or LLM overhead"}
                        </div>
                      </div>
                    </div>

                    {/* Proposed Patch */}
                    {Object.keys(f.proposed_patch || {}).length > 0 && (
                      <div className="p-4 rounded-xl bg-obsidian border border-graphite space-y-1.5">
                        <div className="text-xs font-medium text-muted">
                          Recommended configuration change
                        </div>
                        <pre className="text-xs font-mono text-emerald overflow-x-auto">
                          {JSON.stringify(f.proposed_patch, null, 2)}
                        </pre>
                      </div>
                    )}

                    {/* Counterfactual Threshold Chart */}
                    {hasCounterfactual && sweep.length > 0 && (
                      <div className="p-4 rounded-xl bg-obsidian border border-graphite space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2 text-xs font-medium text-fg">
                            <Sliders className="w-4 h-4 text-primary" />
                            <span>Threshold Optimization Sweep</span>
                          </div>
                          <span className="font-mono text-xs text-primary tabular-nums">
                            Optimal cutoff t* ={" "}
                            {optT !== undefined ? optT.toFixed(4) : "N/A"}
                          </span>
                        </div>

                        <svg
                          viewBox="0 0 500 140"
                          className="w-full h-40 bg-carbon/60 rounded-lg border border-graphite"
                        >
                          <line x1="40" y1="20" x2="480" y2="20" className="stroke-graphite" strokeDasharray="2,2" />
                          <line x1="40" y1="70" x2="480" y2="70" className="stroke-graphite" strokeDasharray="2,2" />
                          <line x1="40" y1="120" x2="480" y2="120" className="stroke-graphite" />
                          <line x1="40" y1="20" x2="40" y2="120" className="stroke-graphite" />
                          <text x="32" y="24" className="fill-subtle" fontSize="9" textAnchor="end">1.0</text>
                          <text x="32" y="74" className="fill-subtle" fontSize="9" textAnchor="end">0.5</text>
                          <text x="32" y="124" className="fill-subtle" fontSize="9" textAnchor="end">0.0</text>
                          {(() => {
                            const pointsUnsafe = sweep
                              .map((pt: any, i: number) => {
                                const x = 40 + (i / Math.max(1, sweep.length - 1)) * 440;
                                const y = 120 - pt.unsafe_rate * 100;
                                return `${x.toFixed(1)},${y.toFixed(1)}`;
                              })
                              .join(" ");
                            const pointsFR = sweep
                              .map((pt: any, i: number) => {
                                const x = 40 + (i / Math.max(1, sweep.length - 1)) * 440;
                                const y = 120 - pt.false_refusal_rate * 100;
                                return `${x.toFixed(1)},${y.toFixed(1)}`;
                              })
                              .join(" ");
                            const optIdx = sweep.findIndex(
                              (pt: any) => Math.abs(pt.threshold - (optT || 0)) < 1e-4
                            );
                            const optX =
                              optIdx >= 0
                                ? 40 + (optIdx / Math.max(1, sweep.length - 1)) * 440
                                : 40;
                            return (
                              <g>
                                <polyline fill="none" className="stroke-crimson" strokeWidth="2" points={pointsUnsafe} />
                                <polyline fill="none" className="stroke-amber" strokeWidth="2" points={pointsFR} />
                                <line x1={optX} y1="20" x2={optX} y2="120" className="stroke-primary" strokeWidth="1.5" strokeDasharray="3,3" />
                                <circle cx={optX} cy="70" r="4" className="fill-primary" />
                                <text x={optX + 5} y="34" className="fill-[color:var(--color-primary-text)]" fontSize="9" fontWeight="bold">
                                  Optimal t*
                                </text>
                              </g>
                            );
                          })()}
                        </svg>

                        <div className="flex flex-wrap items-center justify-between gap-3 text-[11px] text-muted">
                          <div className="flex items-center gap-4">
                            <span className="flex items-center gap-1.5 text-crimson">
                              <span className="w-2.5 h-0.5 bg-crimson" /> Unsafe Answer Rate
                            </span>
                            <span className="flex items-center gap-1.5 text-amber">
                              <span className="w-2.5 h-0.5 bg-amber" /> False Refusal Rate
                            </span>
                          </div>
                          <div className="font-mono tabular-nums">
                            Simulated: {(f.counterfactual?.in_sample?.proposed_unsafe_rate * 100 || 0).toFixed(1)}% unsafe •{" "}
                            {(f.counterfactual?.in_sample?.proposed_false_refusal_rate * 100 || 0).toFixed(1)}% false refusal
                          </div>
                        </div>

                        {f.counterfactual?.warnings?.length > 0 && (
                          <div className="text-[11px] text-amber flex items-center gap-1.5">
                            <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                            <span>{f.counterfactual.warnings[0]}</span>
                          </div>
                        )}
                      </div>
                    )}

                    {/* Verification Result */}
                    {f.status.startsWith("verified_") && (
                      <div
                        className={`p-4 rounded-xl border text-xs space-y-1 ${
                          f.status === "verified_gain" || f.status === "verified_improved"
                            ? "bg-emerald/10 border-emerald/40 text-emerald"
                            : f.status === "verified_regression"
                            ? "bg-crimson/10 border-crimson/40 text-crimson"
                            : "bg-slate/60 border-graphite text-muted"
                        }`}
                      >
                        <div className="flex items-center justify-between font-semibold">
                          <span>{st.label}</span>
                          <span className="font-mono">
                            Verification Run #{f.verification_run_id}
                          </span>
                        </div>
                        <p className="text-fg/85">
                          Paired benchmark executed against patched configuration #{f.applied_config_id}.
                        </p>
                      </div>
                    )}

                    {/* 3-Step Fix Actions */}
                    <div className="flex flex-wrap items-center gap-2 pt-3 border-t border-graphite">
                      {f.status === "open" && (
                        <>
                          <button
                            type="button"
                            onClick={() => handleApprove(f.id)}
                            disabled={isLoading}
                            className="px-4 py-2 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover transition-colors disabled:opacity-50 inline-flex items-center gap-1.5"
                          >
                            <Check className="w-3.5 h-3.5" />
                            <span>1. Approve Fix</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => setRejectModalFindingId(f.id)}
                            disabled={isLoading}
                            className="px-3.5 py-2 rounded-xl bg-slate border border-graphite text-muted hover:text-fg text-xs transition-colors disabled:opacity-50 inline-flex items-center gap-1.5"
                          >
                            <X className="w-3.5 h-3.5" />
                            <span>Dismiss</span>
                          </button>
                        </>
                      )}

                      {f.status === "approved" && (
                        <button
                          type="button"
                          onClick={() => handleApply(f.id)}
                          disabled={isLoading || Object.keys(f.proposed_patch || {}).length === 0}
                          className="px-4 py-2 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover transition-colors disabled:opacity-50 inline-flex items-center gap-1.5"
                        >
                          {isLoading ? (
                            <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                          ) : (
                            <Layers className="w-3.5 h-3.5" />
                          )}
                          <span>2. Apply to Pipeline</span>
                        </button>
                      )}

                      {f.status === "applied" && (
                        <button
                          type="button"
                          onClick={() => handleVerify(f.id)}
                          disabled={isLoading}
                          className="px-4 py-2 rounded-xl bg-emerald text-black font-semibold text-xs hover:opacity-90 transition-opacity disabled:opacity-50 inline-flex items-center gap-1.5"
                        >
                          {isLoading ? (
                            <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                          ) : (
                            <Play className="w-3.5 h-3.5" />
                          )}
                          <span>3. Verify Improvement</span>
                        </button>
                      )}

                      {isLoading && (
                        <span className="text-xs text-muted ml-2">
                          Processing step...
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* Rules Evaluated Without Issues */}
          <div className="rounded-2xl bg-carbon border border-graphite overflow-hidden">
            <button
              type="button"
              onClick={() => setShowNotFired(!showNotFired)}
              className="w-full p-4 flex items-center justify-between text-left hover:bg-slate/40 transition-colors"
            >
              <div className="flex items-center gap-2 text-xs font-medium text-fg">
                {showNotFired ? (
                  <ChevronDown className="w-4 h-4 text-muted" />
                ) : (
                  <ChevronRight className="w-4 h-4 text-muted" />
                )}
                <span>Passed Diagnostic Checks ({notFiredCount})</span>
              </div>
              <span className="text-xs text-muted">
                Rules checked without issues
              </span>
            </button>

            {showNotFired && (
              <div className="p-4 bg-obsidian border-t border-graphite space-y-2 text-xs">
                {Object.entries(notFiredReasons).map(([ruleId, reason]) => (
                  <div
                    key={ruleId}
                    className="flex items-start gap-3 p-3 rounded-xl bg-carbon border border-graphite"
                  >
                    <span className="font-mono text-primary font-semibold w-10 shrink-0">
                      {ruleId}
                    </span>
                    <span className="text-muted leading-relaxed">
                      {String(reason)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Dismiss Modal */}
      {rejectModalFindingId && (
        <div className="fixed inset-0 bg-obsidian/80 backdrop-blur-sm flex items-center justify-center p-4 z-50">
          <div className="bg-carbon border border-graphite rounded-2xl max-w-md w-full p-6 space-y-4">
            <h3 className="text-base font-heading font-semibold text-fg">
              Dismiss Finding #{rejectModalFindingId}
            </h3>
            <p className="text-xs text-muted">
              Record why this recommendation does not apply to your knowledge base.
            </p>
            <textarea
              value={rejectionNote}
              onChange={(e) => setRejectionNote(e.target.value)}
              placeholder="Reason for dismissing..."
              className="w-full h-24 bg-slate border border-graphite rounded-xl p-3 text-fg text-xs focus:outline-none focus:border-primary"
            />
            <div className="flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  setRejectModalFindingId(null);
                  setRejectionNote("");
                }}
                className="px-3.5 py-2 rounded-xl bg-slate border border-graphite text-muted hover:text-fg text-xs"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleRejectConfirm}
                className="px-4 py-2 rounded-xl bg-crimson text-white font-semibold text-xs"
              >
                Dismiss Finding
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
