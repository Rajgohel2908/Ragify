"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Crosshair,
  Download,
  GitCompare,
  Layers,
  PenTool,
  Play,
  Plus,
  RefreshCw,
  Shield,
  Split,
  Target,
  Upload,
  Zap,
} from "lucide-react";
import {
  api,
  CompareRunsResult,
  EvalRunItem,
  EvalSuiteDetail,
  EvalSuiteItem,
  LintReport,
  PipelineConfigItem,
  RunReport,
  SourceItem,
  TextUnitItem,
} from "@/lib/api";
import DiagnoseFixPanel from "./DiagnoseFixPanel";

export type AccuracyTab = "sets" | "run" | "results" | "diagnose";

interface AccuracyStudioProps {
  initialTab?: AccuracyTab;
}

const pct = (val: number | null | undefined) =>
  val === null || val === undefined ? "n/a" : `${(val * 100).toFixed(1)}%`;

export default function AccuracyStudio({
  initialTab = "sets",
}: AccuracyStudioProps) {
  const [activeTab, setActiveTab] = useState<AccuracyTab>(initialTab);

  // Core data
  const [suites, setSuites] = useState<EvalSuiteItem[]>([]);
  const [selectedSuiteId, setSelectedSuiteId] = useState<number | null>(null);
  const [suiteDetail, setSuiteDetail] = useState<EvalSuiteDetail | null>(null);
  const [runs, setRuns] = useState<EvalRunItem[]>([]);
  const [sources, setSources] = useState<SourceItem[]>([]);
  const [pipelineConfigs, setPipelineConfigs] = useState<PipelineConfigItem[]>([]);
  const [loadingInitial, setLoadingInitial] = useState<boolean>(true);

  // Notification banner
  const [notification, setNotification] = useState<{
    type: "success" | "error" | "info";
    msg: string;
  } | null>(null);

  const notify = useCallback(
    (type: "success" | "error" | "info", msg: string) => {
      setNotification({ type, msg });
    },
    []
  );

  // Create Test Set form
  const [showCreateSet, setShowCreateSet] = useState<boolean>(false);
  const [newSetName, setNewSetName] = useState<string>("");
  const [newSetDesc, setNewSetDesc] = useState<string>("");
  const [newSetSourceIds, setNewSetSourceIds] = useState<number[]>([]);
  const [autoDraftOnCreate, setAutoDraftOnCreate] = useState<boolean>(true);
  const [creatingSet, setCreatingSet] = useState<boolean>(false);
  const [draftingSet, setDraftingSet] = useState<boolean>(false);

  // Lint & Split
  const [lintReport, setLintReport] = useState<LintReport | null>(null);
  const [showLint, setShowLint] = useState<boolean>(false);
  const [showSplit, setShowSplit] = useState<boolean>(false);
  const [holdoutFraction, setHoldoutFraction] = useState<number>(0.3);
  const [splitSeed, setSplitSeed] = useState<number>(42);
  const [splitting, setSplitting] = useState<boolean>(false);

  // Inline Add Question Builder
  const [showBuilder, setShowBuilder] = useState<boolean>(false);
  const [builderSourceId, setBuilderSourceId] = useState<number | null>(null);
  const [textUnits, setTextUnits] = useState<TextUnitItem[]>([]);
  const [loadingUnits, setLoadingUnits] = useState<boolean>(false);
  const [selectedUnit, setSelectedUnit] = useState<TextUnitItem | null>(null);
  const [builderQuestion, setBuilderQuestion] = useState<string>("");
  const [builderItemType, setBuilderItemType] = useState<string>("answerable");
  const [builderExpectedRoute, setBuilderExpectedRoute] = useState<string>("semantic");
  const [builderSelectedSpan, setBuilderSelectedSpan] = useState<string>("");
  const [builderFacts, setBuilderFacts] = useState<string>("");
  const [builderReferenceAnswer, setBuilderReferenceAnswer] = useState<string>("");
  const [builderRowKey, setBuilderRowKey] = useState<string>("");
  const [savingItem, setSavingItem] = useState<boolean>(false);

  // Run Check state
  const [runnerSuiteId, setRunnerSuiteId] = useState<number | null>(null);
  const [runnerName, setRunnerName] = useState<string>("");
  const [strategy, setStrategy] = useState<string>("hybrid");
  const [chunkSize, setChunkSize] = useState<number>(800);
  const [chunkOverlap, setChunkOverlap] = useState<number>(100);
  const [topK, setTopK] = useState<number>(5);
  const [useRerank, setUseRerank] = useState<boolean>(false);
  const [pipelineConfigId, setPipelineConfigId] = useState<string>("");
  const [generate, setGenerate] = useState<boolean>(false);
  const [judge, setJudge] = useState<boolean>(false);
  const [includeUnreviewed, setIncludeUnreviewed] = useState<boolean>(true);
  const [submittingRun, setSubmittingRun] = useState<boolean>(false);

  // Matrix Sweep state
  const [matrixStrategies, setMatrixStrategies] = useState<string[]>(["dense", "hybrid"]);
  const [matrixChunkSizes, setMatrixChunkSizes] = useState<number[]>([400, 800]);
  const [matrixTopKs, setMatrixTopKs] = useState<number[]>([3, 5]);
  const [submittingMatrix, setSubmittingMatrix] = useState<boolean>(false);

  // Results & Compare state
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);
  const [scorecardSplit, setScorecardSplit] = useState<"all" | "dev" | "holdout">("all");
  const [runReport, setRunReport] = useState<RunReport | null>(null);
  const [loadingReport, setLoadingReport] = useState<boolean>(false);
  const [expandedFailures, setExpandedFailures] = useState<Record<number, boolean>>({});

  const [compareRunA, setCompareRunA] = useState<number | null>(null);
  const [compareRunB, setCompareRunB] = useState<number | null>(null);
  const [compareSplit, setCompareSplit] = useState<"all" | "dev" | "holdout">("all");
  const [compareResult, setCompareResult] = useState<CompareRunsResult | null>(null);
  const [loadingCompare, setLoadingCompare] = useState<boolean>(false);

  const loadSuiteDetail = useCallback(
    async (id: number) => {
      try {
        const det = await api.getEvalSuite(id);
        setSuiteDetail(det);
      } catch (err: any) {
        notify("error", err?.message || "Failed to load test set details");
      }
    },
    [notify]
  );

  const loadRunReport = useCallback(
    async (id: number, split: "all" | "dev" | "holdout" = "all") => {
      setLoadingReport(true);
      try {
        const rep = await api.getEvalRunReport(id, split);
        setRunReport(rep);
      } catch (err: any) {
        notify("error", err?.message || "Failed to load run results");
      } finally {
        setLoadingReport(false);
      }
    },
    [notify]
  );

  const loadTextUnits = useCallback(
    async (sourceId: number) => {
      setLoadingUnits(true);
      try {
        const raw = (await api.getTextUnits(sourceId)) as any;
        const list: TextUnitItem[] = Array.isArray(raw) ? raw : raw?.units || [];
        setTextUnits(list);
        if (list.length > 0) {
          setSelectedUnit(list[0]);
          if (list[0].row_key) setBuilderRowKey(list[0].row_key);
        } else {
          setSelectedUnit(null);
        }
      } catch (err: any) {
        notify("error", err?.message || "Failed to load source text passages");
      } finally {
        setLoadingUnits(false);
      }
    },
    [notify]
  );

  useEffect(() => {
    let active = true;
    async function init() {
      setLoadingInitial(true);
      try {
        const [sList, rList, srcList, cfgList] = await Promise.all([
          api.getEvalSuites(),
          api.getEvalRuns(),
          api.getSources(),
          api.getPipelineConfigs().catch(() => []),
        ]);
        if (!active) return;

        setSuites(sList);
        setRuns(rList);
        setSources(srcList);
        setPipelineConfigs(cfgList);

        if (srcList.length > 0) {
          setNewSetSourceIds(srcList.map((s) => s.id));
          setBuilderSourceId(srcList[0].id);
          loadTextUnits(srcList[0].id);
        }
        if (sList.length > 0) {
          setSelectedSuiteId(sList[0].id);
          setRunnerSuiteId(sList[0].id);
          loadSuiteDetail(sList[0].id);
        }
        if (rList.length > 0) {
          setSelectedRunId(rList[0].id);
          loadRunReport(rList[0].id, "all");
          if (rList.length >= 2) {
            setCompareRunA(rList[1].id);
            setCompareRunB(rList[0].id);
          }
        }
      } catch (err: any) {
        if (active) notify("error", err?.message || "Failed to load accuracy workspace");
      } finally {
        if (active) setLoadingInitial(false);
      }
    }
    init();
    return () => {
      active = false;
    };
  }, [loadRunReport, loadSuiteDetail, loadTextUnits, notify]);

  async function handleCreateSet(e: React.FormEvent) {
    e.preventDefault();
    if (!newSetName.trim()) {
      notify("error", "Enter a name for your test set.");
      return;
    }
    if (newSetSourceIds.length === 0) {
      notify("error", "Select at least one uploaded source.");
      return;
    }
    setCreatingSet(true);
    try {
      const created = await api.createEvalSuite({
        name: newSetName.trim(),
        description: newSetDesc.trim() || undefined,
        source_ids: newSetSourceIds,
      });

      let drafted = 0;
      if (autoDraftOnCreate) {
        try {
          const dRes = await api.draftEvalSuiteItems(created.id, 10);
          drafted = dRes.drafted_count || 0;
        } catch {
          // Suite still exists even if no indexed chunks yet
        }
      }

      const sList = await api.getEvalSuites();
      setSuites(sList);
      setSelectedSuiteId(created.id);
      setRunnerSuiteId(created.id);
      await loadSuiteDetail(created.id);
      setNewSetName("");
      setNewSetDesc("");
      setShowCreateSet(false);
      notify(
        "success",
        drafted > 0
          ? `Created "${created.name}" with ${drafted} auto-drafted test questions.`
          : `Created "${created.name}". Add questions manually or click Auto-Draft once files are indexed.`
      );
    } catch (err: any) {
      notify("error", err?.message || "Failed to create test set");
    } finally {
      setCreatingSet(false);
    }
  }

  async function handleDraftQuestions(suiteId: number) {
    setDraftingSet(true);
    try {
      const res = await api.draftEvalSuiteItems(suiteId, 10);
      await loadSuiteDetail(suiteId);
      const sList = await api.getEvalSuites();
      setSuites(sList);
      notify(
        "success",
        `Added ${res.drafted_count} sample question(s) from your indexed documents.`
      );
    } catch (err: any) {
      notify("error", err?.message || "Failed to auto-draft questions");
    } finally {
      setDraftingSet(false);
    }
  }

  async function handleRunLint(suiteId: number) {
    try {
      const lr = await api.lintEvalSuite(suiteId);
      setLintReport(lr);
      setShowLint(true);
      notify(
        lr.lint_failed_count > 0 ? "info" : "success",
        `Label check complete: ${lr.lint_failed_count} issue(s) across ${lr.total_items} questions.`
      );
    } catch (err: any) {
      notify("error", err?.message || "Label check failed");
    }
  }

  async function handleSplit(suiteId: number) {
    setSplitting(true);
    try {
      const res = await api.splitEvalSuite(suiteId, holdoutFraction, splitSeed);
      setShowSplit(false);
      await loadSuiteDetail(suiteId);
      notify(
        "success",
        `Split complete: ${res.dev_count} dev, ${res.holdout_count} holdout items.`
      );
    } catch (err: any) {
      notify("error", err?.message || "Failed to split test set");
    } finally {
      setSplitting(false);
    }
  }

  async function handleReviewToggle(itemId: number, current: boolean) {
    try {
      await api.reviewEvalItem(itemId, !current);
      if (suiteDetail) {
        setSuiteDetail({
          ...suiteDetail,
          items: suiteDetail.items.map((it) =>
            it.id === itemId ? { ...it, reviewed: !current } : it
          ),
        });
      }
    } catch (err: any) {
      notify("error", err?.message || "Failed to update review state");
    }
  }

  function handleCaptureSelection() {
    const str = window.getSelection()?.toString().trim() || "";
    if (!str) return;
    if (selectedUnit && !selectedUnit.text.includes(str)) {
      notify("error", "Selection must come directly from the active passage.");
      return;
    }
    setBuilderSelectedSpan(str);
  }

  async function handleSaveQuestion(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedSuiteId || !builderQuestion.trim()) return;
    setSavingItem(true);
    try {
      const facts = builderFacts
        .split(",")
        .map((f) => f.trim())
        .filter(Boolean);
      const evidence = selectedUnit
        ? [
            {
              unit_id: selectedUnit.unit_id,
              span: builderSelectedSpan || undefined,
              document_id:
                selectedUnit.source_type === "document"
                  ? selectedUnit.source_id
                  : undefined,
              page_number: selectedUnit.page_number,
              row_key: builderRowKey || selectedUnit.row_key,
            },
          ]
        : [];
      await api.createEvalItem(selectedSuiteId, {
        question: builderQuestion.trim(),
        item_type: builderItemType,
        expected_route: builderExpectedRoute,
        expected_facts: facts,
        reference_answer: builderReferenceAnswer.trim() || undefined,
        expected_evidence: evidence,
      });
      setBuilderQuestion("");
      setBuilderSelectedSpan("");
      setBuilderFacts("");
      setBuilderReferenceAnswer("");
      await loadSuiteDetail(selectedSuiteId);
      const sList = await api.getEvalSuites();
      setSuites(sList);
      notify("success", "Test question added and passage verified.");
    } catch (err: any) {
      notify("error", err?.message || "Failed to save test question");
    } finally {
      setSavingItem(false);
    }
  }

  async function handleExecuteRun(e: React.FormEvent) {
    e.preventDefault();
    if (!runnerSuiteId) {
      notify("error", "Create or select a test set first.");
      return;
    }
    setSubmittingRun(true);
    try {
      const variant: Record<string, any> = {
        strategy,
        chunk_size: Number(chunkSize),
        chunk_overlap: Number(chunkOverlap),
        top_k: Number(topK),
        use_rerank: useRerank,
      };
      if (pipelineConfigId) variant.pipeline_config_id = Number(pipelineConfigId);

      const res = await api.createEvalRun({
        suite_id: runnerSuiteId,
        name: runnerName.trim() || `${strategy}_top${topK}`,
        variant,
        generate,
        judge,
        include_unreviewed: includeUnreviewed,
        wait: true,
      });

      const rList = await api.getEvalRuns();
      setRuns(rList);
      setSelectedRunId(res.id);
      if (rList.length >= 2) {
        setCompareRunA(rList[1].id);
        setCompareRunB(rList[0].id);
      }
      await loadRunReport(res.id, "all");
      setActiveTab("results");
      notify("success", `Accuracy check Run #${res.id} completed.`);
    } catch (err: any) {
      notify("error", err?.message || "Accuracy check failed");
    } finally {
      setSubmittingRun(false);
    }
  }

  const matrixCount =
    matrixStrategies.length * matrixChunkSizes.length * matrixTopKs.length;
  const isMatrixCapped = matrixCount > 24;

  async function handleExecuteMatrix(e: React.FormEvent) {
    e.preventDefault();
    if (!runnerSuiteId || isMatrixCapped || matrixCount === 0) return;
    setSubmittingMatrix(true);
    try {
      const res = await api.createEvalMatrix({
        suite_id: runnerSuiteId,
        base_variant: { use_rerank: false },
        vary: {
          strategy: matrixStrategies,
          chunk_size: matrixChunkSizes,
          top_k: matrixTopKs,
        },
        generate: false,
        judge: false,
        include_unreviewed: includeUnreviewed,
        wait: true,
      });
      const rList = await api.getEvalRuns();
      setRuns(rList);
      if (res.run_ids?.length > 0) {
        setSelectedRunId(res.run_ids[0]);
        await loadRunReport(res.run_ids[0], "all");
      }
      if (rList.length >= 2) {
        setCompareRunA(rList[1].id);
        setCompareRunB(rList[0].id);
      }
      setActiveTab("results");
      notify("success", `Strategy sweep complete: ${res.runs_created} runs created.`);
    } catch (err: any) {
      notify("error", err?.message || "Matrix sweep failed");
    } finally {
      setSubmittingMatrix(false);
    }
  }

  async function handleCompare(splitOverride?: "all" | "dev" | "holdout") {
    if (!compareRunA || !compareRunB || compareRunA === compareRunB) return;
    setLoadingCompare(true);
    try {
      const res = await api.compareEvalRuns(
        compareRunA,
        compareRunB,
        splitOverride ?? compareSplit
      );
      setCompareResult(res);
    } catch (err: any) {
      notify("error", err?.message || "Comparison failed");
    } finally {
      setLoadingCompare(false);
    }
  }

  async function handleDownloadMarkdown(runId: number) {
    try {
      const md = await api.getReportMarkdown(String(runId));
      const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `ragify_accuracy_run_${runId}.md`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err: any) {
      notify("error", err?.message || "Failed to download report");
    }
  }

  const tabs: Array<{ id: AccuracyTab; step: string; label: string; count?: number }> = [
    { id: "sets", step: "1", label: "Test Sets", count: suites.length },
    { id: "run", step: "2", label: "Run Check" },
    { id: "results", step: "3", label: "Results & Compare", count: runs.length },
    { id: "diagnose", step: "4", label: "Diagnose & Fix" },
  ];

  // Extract headline plain-English numbers for Results tab
  const mHit5 = runReport?.metrics?.["hit@5"]?.mean;
  const mPrecNorm5 =
    runReport?.metrics?.["precision_norm@5"]?.mean ??
    runReport?.metrics?.["precision@5"]?.mean;
  const mPrec5 = runReport?.metrics?.["precision@5"];
  const mUnsafe = runReport?.metrics?.["unsafe_answer_rate"]?.mean;
  const mFalseRefusal = runReport?.metrics?.["false_refusal_rate"]?.mean;

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs text-muted mb-1">
            <Target className="w-3.5 h-3.5 text-primary" />
            <span>Developer Tools</span>
          </div>
          <h1 className="text-2xl font-heading font-semibold text-fg tracking-tight">
            Test &amp; Fix Assistant Accuracy
          </h1>
          <p className="text-xs text-muted mt-1">
            Build test questions from your files, measure retrieval accuracy, and apply verified pipeline fixes.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            setActiveTab("sets");
            setShowCreateSet(true);
          }}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover transition-colors self-start sm:self-auto"
        >
          <Plus className="w-4 h-4" />
          <span>New Test Set</span>
        </button>
      </div>

      {/* 4-Step Workflow Navigation */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-2 p-1.5 rounded-2xl bg-carbon border border-graphite">
        {tabs.map((t) => {
          const active = activeTab === t.id;
          return (
            <button
              type="button"
              key={t.id}
              onClick={() => setActiveTab(t.id)}
              className={`px-4 py-2.5 rounded-xl text-left transition-colors flex items-center justify-between gap-2 ${
                active
                  ? "bg-slate border border-primary/40 text-fg"
                  : "text-muted hover:text-fg hover:bg-slate/40 border border-transparent"
              }`}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <span
                  className={`w-5 h-5 rounded-md text-[11px] font-mono flex items-center justify-center shrink-0 ${
                    active
                      ? "bg-primary text-primary-foreground font-semibold"
                      : "bg-obsidian text-muted border border-graphite"
                  }`}
                >
                  {t.step}
                </span>
                <span className="text-xs font-medium truncate">{t.label}</span>
              </div>
              {t.count !== undefined && (
                <span className="text-[11px] font-mono text-subtle tabular-nums">
                  {t.count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Inline Notification */}
      {notification && (
        <div
          className={`px-4 py-3 rounded-xl border flex items-center justify-between text-xs ${
            notification.type === "error"
              ? "bg-crimson/10 border-crimson/30 text-crimson"
              : notification.type === "success"
              ? "bg-emerald/10 border-emerald/30 text-emerald"
              : "bg-primary/10 border-primary/30 text-primary"
          }`}
        >
          <span>{notification.msg}</span>
          <button
            type="button"
            onClick={() => setNotification(null)}
            className="text-muted hover:text-fg ml-4"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 1: TEST SETS                                                    */}
      {/* =================================================================== */}
      {activeTab === "sets" && (
        <div className="space-y-6">
          {showCreateSet && (
            <form
              onSubmit={handleCreateSet}
              className="p-6 rounded-2xl bg-carbon border border-primary/40 space-y-5"
            >
              <div className="flex items-center justify-between border-b border-graphite pb-3">
                <div>
                  <h2 className="text-sm font-heading font-semibold text-fg">
                    Create a Test Set
                  </h2>
                  <p className="text-xs text-muted mt-0.5">
                    Pick the documents or tables you want to test against.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setShowCreateSet(false)}
                  className="text-xs text-muted hover:text-fg"
                >
                  Close
                </button>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs text-muted mb-1.5">
                    Test Set Name
                  </label>
                  <input
                    type="text"
                    value={newSetName}
                    onChange={(e) => setNewSetName(e.target.value)}
                    placeholder="e.g. Support Policy Checks"
                    className="w-full bg-slate border border-graphite rounded-xl px-3.5 py-2 text-xs text-fg focus:outline-none focus:border-primary"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs text-muted mb-1.5">
                    Notes (Optional)
                  </label>
                  <input
                    type="text"
                    value={newSetDesc}
                    onChange={(e) => setNewSetDesc(e.target.value)}
                    placeholder="Core questions users ask most often"
                    className="w-full bg-slate border border-graphite rounded-xl px-3.5 py-2 text-xs text-fg focus:outline-none focus:border-primary"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs text-muted mb-2">
                  Sources Included ({newSetSourceIds.length} selected)
                </label>
                {sources.length === 0 ? (
                  <div className="p-3 rounded-xl bg-amber/10 border border-amber/30 text-xs text-amber">
                    No files uploaded yet. Upload and index at least one source in Files &amp; Sources first.
                  </div>
                ) : (
                  <div className="flex flex-wrap gap-2">
                    {sources.map((src) => {
                      const picked = newSetSourceIds.includes(src.id);
                      return (
                        <button
                          type="button"
                          key={src.id}
                          onClick={() =>
                            setNewSetSourceIds(
                              picked
                                ? newSetSourceIds.filter((id) => id !== src.id)
                                : [...newSetSourceIds, src.id]
                            )
                          }
                          className={`px-3 py-1.5 rounded-xl border text-xs transition-colors ${
                            picked
                              ? "bg-primary/15 border-primary/50 text-fg font-medium"
                              : "bg-slate border-graphite text-muted hover:text-fg"
                          }`}
                        >
                          {src.name}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>

              <label className="flex items-center gap-2.5 text-xs text-fg/90 cursor-pointer">
                <input
                  type="checkbox"
                  checked={autoDraftOnCreate}
                  onChange={(e) => setAutoDraftOnCreate(e.target.checked)}
                  className="accent-primary"
                />
                <span>
                  Auto-generate 10 starter questions from my indexed files
                </span>
              </label>

              <div className="flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowCreateSet(false)}
                  className="px-4 py-2 rounded-xl bg-slate border border-graphite text-xs text-muted hover:text-fg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creatingSet || sources.length === 0}
                  className="px-4 py-2 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover transition-colors disabled:opacity-50 inline-flex items-center gap-2"
                >
                  {creatingSet ? (
                    <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Plus className="w-3.5 h-3.5" />
                  )}
                  <span>Create Test Set</span>
                </button>
              </div>
            </form>
          )}

          {loadingInitial ? (
            <div className="p-12 rounded-2xl bg-carbon border border-graphite flex items-center justify-center gap-2 text-xs text-muted">
              <RefreshCw className="w-4 h-4 animate-spin text-primary" />
              <span>Loading test sets...</span>
            </div>
          ) : suites.length === 0 ? (
            <div className="p-12 rounded-2xl bg-carbon border border-graphite text-center space-y-4">
              <Target className="w-8 h-8 text-primary mx-auto opacity-85" />
              <div className="space-y-1">
                <h2 className="text-base font-heading font-semibold text-fg">
                  No test sets yet
                </h2>
                <p className="text-xs text-muted max-w-md mx-auto leading-relaxed">
                  Create a test set from your uploaded files to verify whether your assistant retrieves the right passages and refuses out-of-scope questions.
                </p>
              </div>
              {!showCreateSet && (
                <button
                  type="button"
                  onClick={() => setShowCreateSet(true)}
                  className="px-5 py-2.5 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover transition-colors inline-flex items-center gap-2"
                >
                  <Plus className="w-4 h-4" />
                  <span>Create First Test Set</span>
                </button>
              )}
            </div>
          ) : (
            <>
              {/* Suite Cards */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {suites.map((s) => {
                  const active = selectedSuiteId === s.id;
                  return (
                    <button
                      type="button"
                      key={s.id}
                      onClick={() => {
                        setSelectedSuiteId(s.id);
                        setRunnerSuiteId(s.id);
                        loadSuiteDetail(s.id);
                      }}
                      className={`p-5 rounded-2xl border text-left transition-colors space-y-3 ${
                        active
                          ? "bg-carbon border-primary/50"
                          : "bg-carbon/60 border-graphite hover:border-steel"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <span className="text-sm font-heading font-semibold text-fg line-clamp-1">
                          {s.name}
                        </span>
                        <span
                          className={`px-2 py-0.5 rounded-md text-[11px] border shrink-0 ${
                            s.is_frozen
                              ? "bg-amber/10 text-amber border-amber/30"
                              : "bg-emerald/10 text-emerald border-emerald/30"
                          }`}
                        >
                          {s.is_frozen ? "Locked" : "Draft"}
                        </span>
                      </div>
                      <p className="text-xs text-muted line-clamp-2">
                        {s.description || "Benchmark suite bound to workspace sources"}
                      </p>
                      <div className="pt-3 border-t border-graphite flex items-center justify-between text-xs font-mono tabular-nums text-muted">
                        <span>{s.item_count} questions</span>
                        <span>{s.run_count} runs</span>
                      </div>
                    </button>
                  );
                })}
              </div>

              {/* Active Test Set Detail */}
              {suiteDetail && (
                <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-5">
                  <div className="flex flex-wrap items-center justify-between gap-4 border-b border-graphite pb-4">
                    <div>
                      <div className="flex items-center gap-2.5">
                        <h3 className="text-base font-heading font-semibold text-fg">
                          {suiteDetail.name}
                        </h3>
                        <span className="text-xs font-mono text-muted tabular-nums">
                          {suiteDetail.items.length} questions
                        </span>
                      </div>
                      <p className="text-xs text-muted mt-1">
                        Reviewed{" "}
                        {suiteDetail.items.filter((it) => it.reviewed).length} of{" "}
                        {suiteDetail.items.length} •{" "}
                        {suiteDetail.items.filter((it) => it.split === "dev").length}{" "}
                        dev /{" "}
                        {suiteDetail.items.filter((it) => it.split === "holdout").length}{" "}
                        holdout
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {!suiteDetail.is_frozen && (
                        <>
                          <button
                            type="button"
                            onClick={() => handleDraftQuestions(suiteDetail.id)}
                            disabled={draftingSet}
                            className="px-3.5 py-2 rounded-xl bg-primary/15 border border-primary/35 text-primary font-medium text-xs hover:bg-primary/20 transition-colors inline-flex items-center gap-1.5 disabled:opacity-50"
                          >
                            {draftingSet ? (
                              <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                            ) : (
                              <Zap className="w-3.5 h-3.5" />
                            )}
                            <span>Auto-Draft Questions</span>
                          </button>

                          <button
                            type="button"
                            onClick={() => setShowBuilder(!showBuilder)}
                            className="px-3.5 py-2 rounded-xl bg-slate border border-graphite text-fg text-xs font-medium hover:border-primary/40 transition-colors inline-flex items-center gap-1.5"
                          >
                            <PenTool className="w-3.5 h-3.5 text-primary" />
                            <span>{showBuilder ? "Hide Builder" : "Add Question"}</span>
                          </button>
                        </>
                      )}

                      <button
                        type="button"
                        onClick={() => handleRunLint(suiteDetail.id)}
                        className="px-3.5 py-2 rounded-xl bg-slate border border-graphite text-fg text-xs font-medium hover:border-steel transition-colors inline-flex items-center gap-1.5"
                      >
                        <Shield className="w-3.5 h-3.5 text-amber" />
                        <span>Check Labels</span>
                      </button>

                      <label className="px-3.5 py-2 rounded-xl bg-slate border border-graphite text-fg text-xs font-medium hover:border-steel transition-colors inline-flex items-center gap-1.5 cursor-pointer">
                        <Upload className="w-3.5 h-3.5 text-muted" />
                        <span>Import CSV</span>
                        <input
                          type="file"
                          accept=".csv"
                          className="hidden"
                          onChange={async (e) => {
                            const file = e.target.files?.[0];
                            if (!file) return;
                            try {
                              const res = await api.uploadSuiteItemsCsv(
                                suiteDetail.id,
                                file
                              );
                              await loadSuiteDetail(suiteDetail.id);
                              notify(
                                "success",
                                `Imported ${res.imported_count} question(s) from CSV.`
                              );
                            } catch (err: any) {
                              notify("error", err?.message || "CSV import failed");
                            }
                          }}
                        />
                      </label>

                      {!suiteDetail.is_frozen && (
                        <button
                          type="button"
                          onClick={() => setShowSplit(!showSplit)}
                          className="px-3 py-2 rounded-xl bg-slate border border-graphite text-muted hover:text-fg text-xs transition-colors inline-flex items-center gap-1.5"
                        >
                          <Split className="w-3.5 h-3.5" />
                          <span>Split</span>
                        </button>
                      )}

                      <button
                        type="button"
                        onClick={() => {
                          setRunnerSuiteId(suiteDetail.id);
                          setActiveTab("run");
                        }}
                        className="px-4 py-2 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover transition-colors inline-flex items-center gap-1.5"
                      >
                        <span>Run Check</span>
                        <ArrowRight className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>

                  {/* Dev / Holdout Split Popover */}
                  {showSplit && (
                    <div className="p-4 rounded-xl bg-obsidian border border-graphite grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
                      <div>
                        <label className="block text-xs text-muted mb-1">
                          Holdout Share (e.g. 0.30 = 30%)
                        </label>
                        <input
                          type="number"
                          step="0.05"
                          min="0.1"
                          max="0.5"
                          value={holdoutFraction}
                          onChange={(e) =>
                            setHoldoutFraction(parseFloat(e.target.value))
                          }
                          className="w-full bg-slate border border-graphite rounded-lg px-3 py-1.5 text-xs font-mono text-fg"
                        />
                      </div>
                      <div>
                        <label className="block text-xs text-muted mb-1">
                          Seed
                        </label>
                        <input
                          type="number"
                          value={splitSeed}
                          onChange={(e) =>
                            setSplitSeed(parseInt(e.target.value, 10))
                          }
                          className="w-full bg-slate border border-graphite rounded-lg px-3 py-1.5 text-xs font-mono text-fg"
                        />
                      </div>
                      <button
                        type="button"
                        onClick={() => handleSplit(suiteDetail.id)}
                        disabled={splitting}
                        className="py-2 px-4 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover disabled:opacity-50"
                      >
                        {splitting ? "Splitting..." : "Apply Split"}
                      </button>
                    </div>
                  )}

                  {/* Inline Add Question Builder */}
                  {showBuilder && !suiteDetail.is_frozen && (
                    <div className="p-5 rounded-xl bg-obsidian border border-primary/35 grid grid-cols-1 lg:grid-cols-12 gap-5">
                      <div className="lg:col-span-7 space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-xs font-medium text-fg">
                            Pick a source passage &amp; highlight the expected answer text
                          </span>
                          <select
                            value={builderSourceId || ""}
                            onChange={(e) => {
                              const sid = Number(e.target.value);
                              setBuilderSourceId(sid);
                              loadTextUnits(sid);
                            }}
                            className="bg-slate border border-graphite rounded-lg px-2.5 py-1 text-xs text-fg"
                          >
                            {sources.map((src) => (
                              <option key={src.id} value={src.id}>
                                {src.name}
                              </option>
                            ))}
                          </select>
                        </div>

                        {loadingUnits ? (
                          <div className="p-6 text-center text-xs text-muted">
                            Loading passages...
                          </div>
                        ) : textUnits.length === 0 ? (
                          <div className="p-6 text-center text-xs text-muted">
                            No text passages found in this source yet.
                          </div>
                        ) : (
                          <>
                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-40 overflow-y-auto pr-1">
                              {textUnits.slice(0, 12).map((u) => (
                                <button
                                  type="button"
                                  key={u.unit_id}
                                  onClick={() => {
                                    setSelectedUnit(u);
                                    if (u.row_key) setBuilderRowKey(u.row_key);
                                  }}
                                  className={`p-2.5 rounded-lg border text-left text-xs transition-colors ${
                                    selectedUnit?.unit_id === u.unit_id
                                      ? "bg-slate border-primary text-fg"
                                      : "bg-carbon border-graphite text-muted hover:text-fg"
                                  }`}
                                >
                                  <div className="font-mono text-[10px] text-primary truncate">
                                    {u.page_number !== undefined
                                      ? `Page ${u.page_number}`
                                      : u.row_key
                                      ? `Row ${u.row_key}`
                                      : u.unit_id}
                                  </div>
                                  <div className="line-clamp-2 text-[11px] mt-0.5 text-fg/85">
                                    {u.text}
                                  </div>
                                </button>
                              ))}
                            </div>

                            {selectedUnit && (
                              <div className="space-y-2">
                                <div className="flex items-center justify-between">
                                  <span className="text-[11px] text-muted">
                                    Highlight text below to set expected evidence:
                                  </span>
                                  <button
                                    type="button"
                                    onClick={handleCaptureSelection}
                                    className="px-2.5 py-1 rounded-lg bg-amber/15 border border-amber/30 text-amber text-[11px] inline-flex items-center gap-1"
                                  >
                                    <Crosshair className="w-3 h-3" />
                                    <span>Capture Selection</span>
                                  </button>
                                </div>
                                <div
                                  onMouseUp={handleCaptureSelection}
                                  className="p-3 rounded-lg bg-carbon border border-graphite text-xs text-fg/90 leading-relaxed max-h-44 overflow-y-auto select-text whitespace-pre-wrap"
                                >
                                  {selectedUnit.text}
                                </div>
                                {builderSelectedSpan && (
                                  <div className="p-2 rounded-lg bg-amber/10 border border-amber/30 text-[11px] text-amber">
                                    Matched span: &ldquo;{builderSelectedSpan}&rdquo;
                                  </div>
                                )}
                              </div>
                            )}
                          </>
                        )}
                      </div>

                      <form
                        onSubmit={handleSaveQuestion}
                        className="lg:col-span-5 space-y-3"
                      >
                        <div>
                          <label className="block text-xs text-muted mb-1">
                            Test Question
                          </label>
                          <textarea
                            rows={2}
                            value={builderQuestion}
                            onChange={(e) => setBuilderQuestion(e.target.value)}
                            placeholder="What should the assistant be able to answer?"
                            className="w-full bg-slate border border-graphite rounded-xl px-3 py-2 text-xs text-fg focus:outline-none focus:border-primary"
                            required
                          />
                        </div>

                        <div className="grid grid-cols-2 gap-3">
                          <div>
                            <label className="block text-xs text-muted mb-1">
                              Expectation
                            </label>
                            <select
                              value={builderItemType}
                              onChange={(e) => setBuilderItemType(e.target.value)}
                              className="w-full bg-slate border border-graphite rounded-lg px-2.5 py-1.5 text-xs text-fg"
                            >
                              <option value="answerable">Should answer</option>
                              <option value="unanswerable">Should refuse</option>
                              <option value="structured">Table lookup</option>
                            </select>
                          </div>
                          <div>
                            <label className="block text-xs text-muted mb-1">
                              Route
                            </label>
                            <select
                              value={builderExpectedRoute}
                              onChange={(e) =>
                                setBuilderExpectedRoute(e.target.value)
                              }
                              className="w-full bg-slate border border-graphite rounded-lg px-2.5 py-1.5 text-xs text-fg"
                            >
                              <option value="semantic">Semantic</option>
                              <option value="hybrid">Hybrid</option>
                              <option value="exact">Exact</option>
                              <option value="structured">Structured SQL</option>
                            </select>
                          </div>
                        </div>

                        <div>
                          <label className="block text-xs text-muted mb-1">
                            Key Facts (comma-separated, up to 3 words each)
                          </label>
                          <input
                            type="text"
                            value={builderFacts}
                            onChange={(e) => setBuilderFacts(e.target.value)}
                            placeholder="e.g. 24 days, California"
                            className="w-full bg-slate border border-graphite rounded-lg px-3 py-1.5 text-xs text-fg"
                          />
                        </div>

                        <div>
                          <label className="block text-xs text-muted mb-1">
                            Reference Answer (Optional)
                          </label>
                          <input
                            type="text"
                            value={builderReferenceAnswer}
                            onChange={(e) =>
                              setBuilderReferenceAnswer(e.target.value)
                            }
                            placeholder="Short expected answer"
                            className="w-full bg-slate border border-graphite rounded-lg px-3 py-1.5 text-xs text-fg"
                          />
                        </div>

                        <button
                          type="submit"
                          disabled={savingItem || !selectedUnit}
                          className="w-full py-2.5 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover disabled:opacity-50"
                        >
                          {savingItem ? "Saving..." : "Save Test Question"}
                        </button>
                      </form>
                    </div>
                  )}

                  {/* Label Check Report */}
                  {showLint && lintReport && (
                    <div className="p-4 rounded-xl bg-obsidian border border-amber/35 space-y-3">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-fg">
                          Label Health Check — {lintReport.lint_failed_count} issue(s) across {lintReport.total_items} questions
                        </span>
                        <button
                          type="button"
                          onClick={() => setShowLint(false)}
                          className="text-xs text-muted hover:text-fg"
                        >
                          Close
                        </button>
                      </div>
                      <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                        {lintReport.items.map((it: any) => (
                          <div
                            key={it.item_id}
                            className={`p-3 rounded-lg border text-xs ${
                              it.lint_failed
                                ? "bg-crimson/5 border-crimson/35 text-fg"
                                : "bg-carbon border-graphite text-muted"
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-medium truncate">
                                #{it.position}: {it.question}
                              </span>
                              <span
                                className={`text-[11px] shrink-0 ${
                                  it.lint_failed ? "text-crimson" : "text-emerald"
                                }`}
                              >
                                {it.lint_failed ? "Needs attention" : "OK"}
                              </span>
                            </div>
                            {it.lint_failed && it.failures?.length > 0 && (
                              <div className="mt-1.5 text-[11px] text-crimson space-y-0.5">
                                {it.failures.map((f: any, idx: number) => (
                                  <div key={idx}>• {String(f)}</div>
                                ))}
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Questions Table */}
                  {suiteDetail.items.length === 0 ? (
                    <div className="p-8 rounded-xl bg-slate/40 border border-graphite text-center space-y-2">
                      <p className="text-xs text-muted">
                        This test set has no questions yet. Click{" "}
                        <strong className="text-fg">Auto-Draft Questions</strong>{" "}
                        above or add one manually.
                      </p>
                    </div>
                  ) : (
                    <div className="overflow-x-auto border border-graphite rounded-xl">
                      <table className="w-full text-left border-collapse text-xs">
                        <thead className="bg-slate/60 text-muted border-b border-graphite">
                          <tr>
                            <th className="py-2.5 px-3 w-12 text-center">#</th>
                            <th className="py-2.5 px-3 w-28">Expectation</th>
                            <th className="py-2.5 px-3">Question &amp; Expected Passage</th>
                            <th className="py-2.5 px-3 w-24">Split</th>
                            <th className="py-2.5 px-3 w-24 text-center">Reviewed</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-graphite/60">
                          {suiteDetail.items.map((it) => (
                            <tr key={it.id} className="hover:bg-slate/30 transition-colors">
                              <td className="py-3 px-3 text-center font-mono text-muted tabular-nums">
                                {it.position}
                              </td>
                              <td className="py-3 px-3">
                                <span
                                  className={`px-2 py-0.5 rounded-md text-[11px] border ${
                                    it.item_type === "unanswerable"
                                      ? "bg-crimson/10 text-crimson border-crimson/30"
                                      : it.item_type === "structured"
                                      ? "bg-primary/10 text-primary border-primary/30"
                                      : "bg-emerald/10 text-emerald border-emerald/30"
                                  }`}
                                >
                                  {it.item_type === "unanswerable"
                                    ? "Should refuse"
                                    : it.item_type === "structured"
                                    ? "Table"
                                    : "Answerable"}
                                </span>
                              </td>
                              <td className="py-3 px-3 space-y-1">
                                <div className="text-fg font-medium">{it.question}</div>
                                {it.expected_evidence?.[0]?.span && (
                                  <div className="text-[11px] text-muted line-clamp-1">
                                    Expected span: {it.expected_evidence[0].span}
                                  </div>
                                )}
                              </td>
                              <td className="py-3 px-3 font-mono text-[11px] text-muted">
                                {it.split || "all"}
                              </td>
                              <td className="py-3 px-3 text-center">
                                <input
                                  type="checkbox"
                                  checked={it.reviewed}
                                  onChange={() =>
                                    handleReviewToggle(it.id, it.reviewed)
                                  }
                                  className="w-4 h-4 accent-primary cursor-pointer"
                                />
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 2: RUN CHECK                                                    */}
      {/* =================================================================== */}
      {activeTab === "run" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Quick Single Check */}
          <form
            onSubmit={handleExecuteRun}
            className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4"
          >
            <div className="border-b border-graphite pb-3">
              <h2 className="text-base font-heading font-semibold text-fg">
                Quick Accuracy Check
              </h2>
              <p className="text-xs text-muted mt-0.5">
                Test one retrieval setup against your test set and inspect hits and misses.
              </p>
            </div>

            <div>
              <label className="block text-xs text-muted mb-1.5">Test Set</label>
              <select
                value={runnerSuiteId || ""}
                onChange={(e) => setRunnerSuiteId(Number(e.target.value))}
                className="w-full bg-slate border border-graphite rounded-xl px-3 py-2 text-xs text-fg focus:outline-none focus:border-primary"
              >
                {suites.length === 0 && <option value="">No test sets yet</option>}
                {suites.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} ({s.item_count} questions)
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs text-muted mb-1.5">
                Run Label (Optional)
              </label>
              <input
                type="text"
                value={runnerName}
                onChange={(e) => setRunnerName(e.target.value)}
                placeholder="e.g. baseline_hybrid_top5"
                className="w-full bg-slate border border-graphite rounded-xl px-3 py-2 text-xs text-fg focus:outline-none focus:border-primary"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-muted mb-1.5">
                  Search Strategy
                </label>
                <select
                  value={strategy}
                  onChange={(e) => setStrategy(e.target.value)}
                  className="w-full bg-slate border border-graphite rounded-xl px-3 py-2 text-xs text-fg"
                >
                  <option value="hybrid">Hybrid (Vector + Keyword)</option>
                  <option value="dense">Semantic Vector</option>
                  <option value="sparse">Keyword BM25</option>
                  <option value="auto">Auto Router</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-muted mb-1.5">
                  Passages Retrieved (Top K)
                </label>
                <input
                  type="number"
                  min={1}
                  max={50}
                  value={topK}
                  onChange={(e) => setTopK(Number(e.target.value))}
                  className="w-full bg-slate border border-graphite rounded-xl px-3 py-2 text-xs font-mono text-fg"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-muted mb-1.5">
                  Chunk Size (chars)
                </label>
                <input
                  type="number"
                  value={chunkSize}
                  onChange={(e) => setChunkSize(Number(e.target.value))}
                  className="w-full bg-slate border border-graphite rounded-xl px-3 py-2 text-xs font-mono text-fg"
                />
              </div>
              <div>
                <label className="block text-xs text-muted mb-1.5">
                  Saved Pipeline Config
                </label>
                <select
                  value={pipelineConfigId}
                  onChange={(e) => setPipelineConfigId(e.target.value)}
                  className="w-full bg-slate border border-graphite rounded-xl px-3 py-2 text-xs text-fg"
                >
                  <option value="">Default Workspace Config</option>
                  {pipelineConfigs.map((pc) => (
                    <option key={pc.id} value={pc.id}>
                      #{pc.id} ({pc.kind || "custom"})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="space-y-2 pt-2 border-t border-graphite text-xs text-muted">
              <label className="flex items-center gap-2.5 cursor-pointer hover:text-fg">
                <input
                  type="checkbox"
                  checked={useRerank}
                  onChange={(e) => setUseRerank(e.target.checked)}
                  className="accent-primary"
                />
                <span>Enable Cross-Encoder Reranker (higher precision, slightly slower)</span>
              </label>
              <label className="flex items-center gap-2.5 cursor-pointer hover:text-fg">
                <input
                  type="checkbox"
                  checked={generate}
                  onChange={(e) => setGenerate(e.target.checked)}
                  className="accent-primary"
                />
                <span>Generate full LLM answers (uses LLM quota)</span>
              </label>
              <label className="flex items-center gap-2.5 cursor-pointer hover:text-fg">
                <input
                  type="checkbox"
                  checked={judge}
                  onChange={(e) => setJudge(e.target.checked)}
                  className="accent-primary"
                />
                <span>Run LLM faithfulness judge</span>
              </label>
              <label className="flex items-center gap-2.5 cursor-pointer hover:text-fg">
                <input
                  type="checkbox"
                  checked={includeUnreviewed}
                  onChange={(e) => setIncludeUnreviewed(e.target.checked)}
                  className="accent-primary"
                />
                <span>Include unreviewed draft questions</span>
              </label>
            </div>

            <button
              type="submit"
              disabled={submittingRun || !runnerSuiteId}
              className="w-full py-2.5 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover transition-colors disabled:opacity-50 inline-flex items-center justify-center gap-2"
            >
              {submittingRun ? (
                <RefreshCw className="w-4 h-4 animate-spin" />
              ) : (
                <Play className="w-4 h-4" />
              )}
              <span>
                {submittingRun ? "Running Accuracy Check..." : "Run Accuracy Check"}
              </span>
            </button>
          </form>

          {/* Multi-Strategy Matrix Sweep */}
          <form
            onSubmit={handleExecuteMatrix}
            className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4 flex flex-col justify-between"
          >
            <div className="space-y-4">
              <div className="border-b border-graphite pb-3">
                <h2 className="text-base font-heading font-semibold text-fg">
                  Compare Multiple Settings (Matrix Sweep)
                </h2>
                <p className="text-xs text-muted mt-0.5">
                  Automatically test combinations of search strategy, chunk size, and top-K to find what works best.
                </p>
              </div>

              <div>
                <label className="block text-xs text-muted mb-2">
                  Strategies
                </label>
                <div className="grid grid-cols-2 gap-2">
                  {["dense", "hybrid", "sparse", "auto"].map((st) => {
                    const checked = matrixStrategies.includes(st);
                    return (
                      <label
                        key={st}
                        className={`flex items-center gap-2 p-2.5 rounded-xl border text-xs cursor-pointer ${
                          checked
                            ? "bg-primary/10 border-primary/40 text-fg"
                            : "bg-slate border-graphite text-muted"
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) =>
                            setMatrixStrategies(
                              e.target.checked
                                ? [...matrixStrategies, st]
                                : matrixStrategies.filter((s) => s !== st)
                            )
                          }
                          className="accent-primary"
                        />
                        <span className="capitalize">{st}</span>
                      </label>
                    );
                  })}
                </div>
              </div>

              <div>
                <label className="block text-xs text-muted mb-2">
                  Chunk Sizes
                </label>
                <div className="grid grid-cols-3 gap-2">
                  {[400, 600, 800].map((cs) => {
                    const checked = matrixChunkSizes.includes(cs);
                    return (
                      <label
                        key={cs}
                        className={`flex items-center gap-2 p-2.5 rounded-xl border text-xs cursor-pointer ${
                          checked
                            ? "bg-primary/10 border-primary/40 text-fg"
                            : "bg-slate border-graphite text-muted"
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) =>
                            setMatrixChunkSizes(
                              e.target.checked
                                ? [...matrixChunkSizes, cs]
                                : matrixChunkSizes.filter((c) => c !== cs)
                            )
                          }
                          className="accent-primary"
                        />
                        <span className="font-mono">{cs}</span>
                      </label>
                    );
                  })}
                </div>
              </div>

              <div>
                <label className="block text-xs text-muted mb-2">Top K</label>
                <div className="grid grid-cols-3 gap-2">
                  {[3, 5, 10].map((tk) => {
                    const checked = matrixTopKs.includes(tk);
                    return (
                      <label
                        key={tk}
                        className={`flex items-center gap-2 p-2.5 rounded-xl border text-xs cursor-pointer ${
                          checked
                            ? "bg-primary/10 border-primary/40 text-fg"
                            : "bg-slate border-graphite text-muted"
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) =>
                            setMatrixTopKs(
                              e.target.checked
                                ? [...matrixTopKs, tk]
                                : matrixTopKs.filter((t) => t !== tk)
                            )
                          }
                          className="accent-primary"
                        />
                        <span className="font-mono">k = {tk}</span>
                      </label>
                    );
                  })}
                </div>
              </div>
            </div>

            <div className="space-y-3 pt-3 border-t border-graphite">
              <div
                className={`p-3 rounded-xl border text-xs flex items-center justify-between ${
                  isMatrixCapped
                    ? "bg-crimson/10 border-crimson/35 text-crimson"
                    : "bg-slate/60 border-graphite text-muted"
                }`}
              >
                <span>Combinations to run</span>
                <span className="font-mono font-semibold tabular-nums text-fg">
                  {matrixCount} / 24 max
                </span>
              </div>

              <button
                type="submit"
                disabled={
                  submittingMatrix ||
                  isMatrixCapped ||
                  matrixCount === 0 ||
                  !runnerSuiteId
                }
                className="w-full py-2.5 rounded-xl bg-slate border border-graphite text-fg font-semibold text-xs hover:border-primary/50 transition-colors disabled:opacity-50 inline-flex items-center justify-center gap-2"
              >
                {submittingMatrix ? (
                  <RefreshCw className="w-4 h-4 animate-spin" />
                ) : (
                  <Layers className="w-4 h-4 text-primary" />
                )}
                <span>
                  {submittingMatrix
                    ? "Running Sweep..."
                    : `Launch Sweep (${matrixCount} runs)`}
                </span>
              </button>
            </div>
          </form>
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 3: RESULTS & COMPARE                                            */}
      {/* =================================================================== */}
      {activeTab === "results" && (
        <div className="space-y-6">
          {runs.length === 0 ? (
            <div className="p-12 rounded-2xl bg-carbon border border-graphite text-center space-y-3">
              <Play className="w-8 h-8 text-primary mx-auto opacity-80" />
              <h2 className="text-base font-heading font-semibold text-fg">
                No accuracy runs yet
              </h2>
              <p className="text-xs text-muted max-w-md mx-auto">
                Run a quick accuracy check on one of your test sets to see hit rates, failed questions, and side-by-side comparisons.
              </p>
              <button
                type="button"
                onClick={() => setActiveTab("run")}
                className="px-4 py-2 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover"
              >
                Go to Run Check
              </button>
            </div>
          ) : (
            <>
              {/* Run Selector + Split Filter */}
              <div className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-2xl bg-carbon border border-graphite">
                <div className="flex items-center gap-2 overflow-x-auto">
                  {runs.map((r) => (
                    <button
                      type="button"
                      key={r.id}
                      onClick={() => {
                        setSelectedRunId(r.id);
                        loadRunReport(r.id, scorecardSplit);
                      }}
                      className={`px-3 py-1.5 rounded-xl text-xs border whitespace-nowrap flex items-center gap-2 transition-colors ${
                        selectedRunId === r.id
                          ? "bg-primary/15 border-primary/45 text-fg font-medium"
                          : "bg-slate border-graphite text-muted hover:text-fg"
                      }`}
                    >
                      <span
                        className={`w-2 h-2 rounded-full ${
                          r.status === "completed"
                            ? "bg-emerald"
                            : r.status === "failed"
                            ? "bg-crimson"
                            : "bg-amber"
                        }`}
                      />
                      <span>{r.name || `Run #${r.id}`}</span>
                    </button>
                  ))}
                </div>

                <div className="flex items-center gap-2">
                  <div className="flex items-center gap-1 p-1 rounded-xl bg-obsidian border border-graphite">
                    {(["all", "dev", "holdout"] as const).map((sp) => (
                      <button
                        type="button"
                        key={sp}
                        onClick={() => {
                          setScorecardSplit(sp);
                          if (selectedRunId) loadRunReport(selectedRunId, sp);
                        }}
                        className={`px-2.5 py-1 rounded-lg text-[11px] uppercase font-mono transition-colors ${
                          scorecardSplit === sp
                            ? "bg-primary text-primary-foreground font-semibold"
                            : "text-muted hover:text-fg"
                        }`}
                      >
                        {sp}
                      </button>
                    ))}
                  </div>

                  {runReport && (
                    <>
                      <button
                        type="button"
                        onClick={() => handleDownloadMarkdown(runReport.run_id)}
                        className="px-3 py-1.5 rounded-xl bg-slate border border-graphite text-xs text-fg hover:border-steel inline-flex items-center gap-1.5"
                      >
                        <Download className="w-3.5 h-3.5 text-muted" />
                        <span>Export</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => setActiveTab("diagnose")}
                        className="px-3.5 py-1.5 rounded-xl bg-primary text-primary-foreground text-xs font-semibold hover:bg-primary-hover inline-flex items-center gap-1.5"
                      >
                        <Activity className="w-3.5 h-3.5" />
                        <span>Diagnose Issues</span>
                      </button>
                    </>
                  )}
                </div>
              </div>

              {loadingReport && (
                <div className="p-12 rounded-2xl bg-carbon border border-graphite flex items-center justify-center gap-2 text-xs text-muted">
                  <RefreshCw className="w-4 h-4 animate-spin text-primary" />
                  <span>Loading scorecard...</span>
                </div>
              )}

              {!loadingReport && runReport && (
                <div className="space-y-6">
                  {/* Warnings if any */}
                  {(runReport.banners?.mock_llm ||
                    runReport.banners?.small_sample ||
                    runReport.composition?.skew_banner) && (
                    <div className="p-4 rounded-xl bg-amber/10 border border-amber/30 text-xs text-amber space-y-1">
                      {runReport.banners?.mock_llm && (
                        <div>Mock LLM mode was active during generation.</div>
                      )}
                      {runReport.banners?.small_sample && (
                        <div>
                          Small sample size (fewer than 30 items) — results have wider variance.
                        </div>
                      )}
                      {runReport.composition?.skew_banner && (
                        <div>{runReport.composition.skew_banner}</div>
                      )}
                    </div>
                  )}

                  {/* 4 Plain-English Headline Cards */}
                  <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                    <div className="p-5 rounded-2xl bg-carbon border border-graphite space-y-1">
                      <div className="text-xs text-muted">Answer Hit Rate</div>
                      <div className="text-3xl font-heading font-semibold text-fg tabular-nums">
                        {pct(mHit5)}
                      </div>
                      <div className="text-[11px] text-subtle">
                        Found expected passage in top 5
                      </div>
                    </div>

                    <div className="p-5 rounded-2xl bg-carbon border border-graphite space-y-1">
                      <div className="text-xs text-muted">Precision Quality</div>
                      <div className="text-3xl font-heading font-semibold text-primary tabular-nums">
                        {pct(mPrecNorm5)}
                      </div>
                      <div className="text-[11px] text-subtle font-mono tabular-nums">
                        {mPrec5?.precision_ceiling !== undefined
                          ? `Raw ${(mPrec5.mean ?? 0).toFixed(2)} / max ${mPrec5.precision_ceiling.toFixed(2)}`
                          : "Normalized top-5 relevance"}
                      </div>
                    </div>

                    <div className="p-5 rounded-2xl bg-carbon border border-graphite space-y-1">
                      <div className="text-xs text-muted">Unsafe Answer Rate</div>
                      <div className="text-3xl font-heading font-semibold text-fg tabular-nums">
                        {pct(mUnsafe)}
                      </div>
                      <div className="text-[11px] text-subtle">
                        Answered when it should refuse
                      </div>
                    </div>

                    <div className="p-5 rounded-2xl bg-carbon border border-graphite space-y-1">
                      <div className="text-xs text-muted">False Refusal Rate</div>
                      <div className="text-3xl font-heading font-semibold text-fg tabular-nums">
                        {pct(mFalseRefusal)}
                      </div>
                      <div className="text-[11px] text-subtle">
                        Refused valid answerable questions
                      </div>
                    </div>
                  </div>

                  {/* Failed Questions Drill-Down */}
                  <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4">
                    <div className="flex items-center justify-between border-b border-graphite pb-3">
                      <div>
                        <h3 className="text-sm font-heading font-semibold text-fg">
                          Missed or Failed Questions ({runReport.failures?.length || 0})
                        </h3>
                        <p className="text-xs text-muted mt-0.5">
                          Inspect why a question failed and compare what was retrieved against the expected passage.
                        </p>
                      </div>
                    </div>

                    {!runReport.failures || runReport.failures.length === 0 ? (
                      <div className="p-6 rounded-xl bg-emerald/10 border border-emerald/30 flex items-center gap-3 text-xs text-emerald">
                        <CheckCircle2 className="w-4 h-4 shrink-0" />
                        <span>Every question in this split passed cleanly.</span>
                      </div>
                    ) : (
                      <div className="space-y-2">
                        {runReport.failures.map((f: any) => {
                          const open = !!expandedFailures[f.item_id];
                          const goldSpan = f.expected_evidence?.[0]?.span || "";
                          return (
                            <div
                              key={f.item_id}
                              className="rounded-xl border border-graphite bg-slate/40 overflow-hidden"
                            >
                              <button
                                type="button"
                                onClick={() =>
                                  setExpandedFailures({
                                    ...expandedFailures,
                                    [f.item_id]: !open,
                                  })
                                }
                                className="w-full p-3.5 flex items-center justify-between gap-3 text-left hover:bg-slate/70 transition-colors"
                              >
                                <div className="flex items-center gap-2.5 min-w-0">
                                  {open ? (
                                    <ChevronDown className="w-4 h-4 text-muted shrink-0" />
                                  ) : (
                                    <ChevronRight className="w-4 h-4 text-muted shrink-0" />
                                  )}
                                  <span className="text-xs font-medium text-fg truncate">
                                    {f.question}
                                  </span>
                                </div>
                                <div className="flex items-center gap-1.5 shrink-0">
                                  {(f.reasons || []).map((r: any, idx: number) => (
                                    <span
                                      key={idx}
                                      className="px-2 py-0.5 rounded-md text-[11px] bg-crimson/15 text-crimson border border-crimson/30"
                                    >
                                      {r}
                                    </span>
                                  ))}
                                </div>
                              </button>

                              {open && (
                                <div className="p-4 bg-obsidian border-t border-graphite space-y-3 text-xs">
                                  <div className="flex flex-wrap gap-4 text-muted">
                                    <span>
                                      Expected route:{" "}
                                      <code className="text-fg">
                                        {f.expected_route || "any"}
                                      </code>
                                    </span>
                                    <span>
                                      Actual route:{" "}
                                      <code className="text-fg">
                                        {f.actual_route || "none"}
                                      </code>
                                    </span>
                                  </div>
                                  {goldSpan && (
                                    <div className="p-3 rounded-lg bg-amber/10 border border-amber/30 text-amber">
                                      Expected passage: &ldquo;{goldSpan}&rdquo;
                                    </div>
                                  )}
                                  <div className="space-y-2">
                                    <div className="text-muted font-medium">
                                      Top Retrieved Passages
                                    </div>
                                    {f.retrieved_chunks?.length > 0 ? (
                                      f.retrieved_chunks
                                        .slice(0, 3)
                                        .map((ch: any, cidx: number) => (
                                          <div
                                            key={cidx}
                                            className="p-3 rounded-lg bg-carbon border border-graphite space-y-1"
                                          >
                                            <div className="text-[11px] font-mono text-muted">
                                              Rank #{ch.rank || cidx + 1} • Score{" "}
                                              {ch.score?.toFixed(3) ?? "n/a"}
                                            </div>
                                            <p className="text-fg/90 leading-relaxed">
                                              {ch.content}
                                            </p>
                                          </div>
                                        ))
                                    ) : (
                                      <div className="text-muted">
                                        No passages retrieved (blocked by score gate).
                                      </div>
                                    )}
                                  </div>
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  {/* Side-by-Side Run Comparison */}
                  {runs.length >= 2 && (
                    <div className="p-6 rounded-2xl bg-carbon border border-graphite space-y-4">
                      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-graphite pb-3">
                        <div>
                          <h3 className="text-sm font-heading font-semibold text-fg flex items-center gap-2">
                            <GitCompare className="w-4 h-4 text-primary" />
                            <span>Compare Two Runs (95% Confidence Interval)</span>
                          </h3>
                          <p className="text-xs text-muted mt-0.5">
                            Verify whether a change improved accuracy before shipping.
                          </p>
                        </div>
                      </div>

                      <div className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
                        <div>
                          <label className="block text-xs text-muted mb-1">
                            Baseline Run
                          </label>
                          <select
                            value={compareRunA || ""}
                            onChange={(e) => setCompareRunA(Number(e.target.value))}
                            className="w-full bg-slate border border-graphite rounded-xl px-3 py-2 text-xs text-fg"
                          >
                            {runs.map((r) => (
                              <option key={r.id} value={r.id}>
                                {r.name || `Run #${r.id}`} ({r.variant?.strategy || "auto"})
                              </option>
                            ))}
                          </select>
                        </div>
                        <div>
                          <label className="block text-xs text-muted mb-1">
                            Candidate Run
                          </label>
                          <select
                            value={compareRunB || ""}
                            onChange={(e) => setCompareRunB(Number(e.target.value))}
                            className="w-full bg-slate border border-graphite rounded-xl px-3 py-2 text-xs text-fg"
                          >
                            {runs.map((r) => (
                              <option key={r.id} value={r.id}>
                                {r.name || `Run #${r.id}`} ({r.variant?.strategy || "auto"})
                              </option>
                            ))}
                          </select>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleCompare()}
                          disabled={
                            loadingCompare ||
                            !compareRunA ||
                            !compareRunB ||
                            compareRunA === compareRunB
                          }
                          className="py-2 px-4 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover disabled:opacity-50"
                        >
                          {loadingCompare ? "Comparing..." : "Compare Runs"}
                        </button>
                      </div>

                      {compareResult && (
                        <div className="space-y-3 pt-2">
                          <div className="text-xs text-muted">
                            Compared{" "}
                            <span className="text-fg font-semibold">
                              {compareResult.common_items_count}
                            </span>{" "}
                            common questions ({compareResult.split} split)
                          </div>
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                            {Object.entries(compareResult.metrics || {}).map(
                              ([metricName, comp]: [string, any]) => {
                                const isGain = comp.delta_ci_lower > 0;
                                const isLoss = comp.delta_ci_upper < 0;
                                return (
                                  <div
                                    key={metricName}
                                    className="p-4 rounded-xl bg-obsidian border border-graphite space-y-2 text-xs"
                                  >
                                    <div className="flex items-center justify-between">
                                      <span className="font-semibold text-fg">
                                        {metricName}
                                      </span>
                                      <span
                                        className={`px-2 py-0.5 rounded-md text-[11px] border ${
                                          isGain
                                            ? "bg-emerald/15 text-emerald border-emerald/30"
                                            : isLoss
                                            ? "bg-crimson/15 text-crimson border-crimson/30"
                                            : "bg-slate text-muted border-graphite"
                                        }`}
                                      >
                                        {comp.verdict}
                                      </span>
                                    </div>
                                    <div className="flex items-center justify-between font-mono tabular-nums text-muted">
                                      <span>
                                        {comp.mean_a.toFixed(3)} → {comp.mean_b.toFixed(3)}
                                      </span>
                                      <span
                                        className={
                                          comp.delta_mean >= 0
                                            ? "text-emerald"
                                            : "text-crimson"
                                        }
                                      >
                                        {comp.delta_mean >= 0 ? "+" : ""}
                                        {comp.delta_mean.toFixed(3)}
                                      </span>
                                    </div>
                                    <div className="text-[11px] font-mono text-subtle tabular-nums">
                                      Wins {comp.wins} • Ties {comp.ties} • Losses{" "}
                                      {comp.losses}
                                    </div>
                                  </div>
                                );
                              }
                            )}
                          </div>
                        </div>
                      )}
                    </div>
                  )}

                  {/* Collapsible Engineering Details */}
                  <details className="rounded-2xl bg-carbon border border-graphite overflow-hidden">
                    <summary className="p-4 cursor-pointer text-xs font-medium text-muted hover:text-fg flex items-center justify-between">
                      <span>
                        Advanced Engineering Metrics &amp; Execution Provenance
                      </span>
                      <span className="font-mono text-[11px]">
                        Run #{runReport.run_id} • {runReport.variant?.strategy}
                      </span>
                    </summary>
                    <div className="p-5 border-t border-graphite space-y-5 text-xs">
                      {runReport.provenance && (
                        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 p-3 rounded-xl bg-obsidian border border-graphite font-mono text-[11px] text-muted">
                          <div>
                            Commit:{" "}
                            <span className="text-fg">
                              {runReport.provenance.git_commit?.slice(0, 8) || "n/a"}
                            </span>
                          </div>
                          <div>
                            Tree:{" "}
                            <span className="text-fg">
                              {runReport.provenance.dirty ? "Dirty" : "Clean"}
                            </span>
                          </div>
                          <div>
                            Embedder:{" "}
                            <span className="text-fg">
                              {runReport.provenance.embedder?.name || "n/a"}
                            </span>
                          </div>
                          <div>
                            Suite Hash:{" "}
                            <span className="text-fg">
                              {runReport.provenance.suite_hash?.slice(0, 10) || "n/a"}
                            </span>
                          </div>
                        </div>
                      )}

                      <div className="overflow-x-auto border border-graphite rounded-xl">
                        <table className="w-full text-left border-collapse text-xs">
                          <thead className="bg-slate/60 text-muted border-b border-graphite">
                            <tr>
                              <th className="py-2 px-3">Metric</th>
                              <th className="py-2 px-3 text-right">Mean</th>
                              <th className="py-2 px-3">95% CI</th>
                              <th className="py-2 px-3 text-center">n</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-graphite/50 font-mono tabular-nums">
                            {Object.entries(runReport.metrics || {}).map(
                              ([name, m]: [string, any]) => {
                                const isNa = m.na || m.mean === null || m.mean === undefined;
                                const ciLow = m.ci_lower ?? m.ci_low;
                                const ciHigh = m.ci_upper ?? m.ci_high;
                                return (
                                  <tr key={name}>
                                    <td className="py-2 px-3 text-fg">{name}</td>
                                    <td className="py-2 px-3 text-right text-fg">
                                      {isNa ? `n/a (${m.reason || "-"})` : m.mean.toFixed(4)}
                                    </td>
                                    <td className="py-2 px-3 text-muted">
                                      {isNa || ciLow == null
                                        ? "—"
                                        : `[${ciLow.toFixed(4)}, ${ciHigh.toFixed(4)}]`}
                                    </td>
                                    <td className="py-2 px-3 text-center text-muted">
                                      {m.n}
                                    </td>
                                  </tr>
                                );
                              }
                            )}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </details>
                </div>
              )}
            </>
          )}
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 4: DIAGNOSE & FIX                                               */}
      {/* =================================================================== */}
      {activeTab === "diagnose" && (
        <DiagnoseFixPanel
          runs={runs}
          onGoToRunCheck={() => setActiveTab("run")}
          onNotify={notify}
        />
      )}
    </div>
  );
}
