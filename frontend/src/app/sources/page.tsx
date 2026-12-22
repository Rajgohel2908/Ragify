"use client";

import React, { useEffect, useState, useRef } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  UploadCloud,
  Globe,
  FileText,
  Table as TableIcon,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  Database,
  ExternalLink,
  Trash2,
  Cpu,
  Sparkles,
  Layers,
  Loader2,
  Image as ImageIcon,
} from "lucide-react";
import { api, SourceItem } from "@/lib/api";
import StatusBadge from "@/components/StatusBadge";
import { useIndexing } from "@/components/IndexingProvider";

export default function SourcesPage() {
  const [sources, setSources] = useState<SourceItem[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Upload state
  const { activeSourceIds, isBatchActive, trackRuns, subscribeRunComplete } = useIndexing();
  const [isDragging, setIsDragging] = useState<boolean>(false);
  const [uploading, setUploading] = useState<boolean>(false);
  const [uploadProgress, setUploadProgress] = useState<{ current: number; total: number; name: string } | null>(null);
  const [queuingBatch, setQueuingBatch] = useState<boolean>(false);
  const batchIndexing = queuingBatch || isBatchActive;
  const docInputRef = useRef<HTMLInputElement>(null);
  const imgInputRef = useRef<HTMLInputElement>(null);

  // URL Ingest state
  const [urlInput, setUrlInput] = useState<string>("");
  const [maxPages, setMaxPages] = useState<number>(10);
  const [ingesting, setIngesting] = useState<boolean>(false);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [sourceQuery, setSourceQuery] = useState<string>("");

  // Toast state
  const [toast, setToast] = useState<{
    message: string;
    sourceId?: number;
    sourceName?: string;
    type: "success" | "error";
  } | null>(null);

  async function loadSources(): Promise<SourceItem[] | null> {
    try {
      setLoading(true);
      setError(null);
      const data = await api.getSources();
      setSources(data);
      return data;
    } catch (err: any) {
      setError(err.message || "Failed to load sources");
      return null;
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadSources();
    return subscribeRunComplete(() => {
      loadSources();
    });
  }, [subscribeRunComplete]);

  // Handle multi-file batch upload (Without immediate auto-indexing)
  async function handleBatchUpload(files: File[]) {
    if (!files || files.length === 0) return;
    setUploading(true);
    let uploadedCount = 0;
    const errors: string[] = [];

    const ALLOWED_EXTS = [
      ".pdf", ".docx", ".doc", ".csv", ".xlsx", ".xls", ".txt", ".png", ".jpg", ".jpeg", ".tiff", ".bmp", ".webp"
    ];

    for (let i = 0; i < files.length; i++) {
      const file = files[i];
      setUploadProgress({ current: i + 1, total: files.length, name: file.name });

      const ext = "." + file.name.split(".").pop()?.toLowerCase();
      if (!ALLOWED_EXTS.includes(ext)) {
        errors.push(`"${file.name}" is not supported. Please upload PDF, DOCX, CSV, XLSX, TXT, or images.`);
        continue;
      }

      if (file.size > 20 * 1024 * 1024) {
        errors.push(`"${file.name}" exceeds 20 MB.`);
        continue;
      }

      try {
        await api.uploadFile(file);
        uploadedCount++;
      } catch (err: any) {
        errors.push(`"${file.name}": ${err.message || "Failed"}`);
      }
    }

    await loadSources();
    setUploading(false);
    setUploadProgress(null);
    if (docInputRef.current) docInputRef.current.value = "";
    if (imgInputRef.current) imgInputRef.current.value = "";

    if (errors.length > 0 && uploadedCount === 0) {
      setToast({
        message: errors.join(" • "),
        type: "error",
      });
    } else if (errors.length > 0) {
      setToast({
        message: `Uploaded ${uploadedCount} file(s). Some failed: ${errors.join(" • ")}`,
        type: "error",
      });
    } else {
      setToast({
        message: `Uploaded ${uploadedCount} file(s). Click "Index Unindexed Documents" below when ready to build their search index!`,
        type: "success",
      });
    }
  }

  // Handle indexing unindexed sources (dispatched to global IndexingProvider so page navigation keeps progress toast alive)
  async function handleIndexUnindexed() {
    try {
      setQueuingBatch(true);
      const targets = sources.filter((s) => !s.is_indexed && !activeSourceIds.includes(s.id));
      if (targets.length === 0) {
        setToast({
          message: isBatchActive ? "Indexing is already running in the background." : "All documents are already indexed.",
          type: "success",
        });
        return;
      }

      const queued: Array<{ id: number; sourceId: number; sourceName: string; chunkCount?: number; status?: string }> = [];
      let queueErrors = 0;
      let firstError = "";

      for (const src of targets) {
        try {
          const run = await api.startIndexRun(src.id, {});
          queued.push({
            id: run.id,
            sourceId: src.id,
            sourceName: src.name,
            chunkCount: run.chunk_count,
            status: run.status,
          });
        } catch (err: any) {
          queueErrors += 1;
          if (!firstError) firstError = err?.message || "Failed to queue indexing.";
        }
      }

      if (queued.length > 0) {
        trackRuns(queued);
      }
      if (queueErrors > 0) {
        setToast({
          message: `Failed to queue ${queueErrors} document(s). ${firstError}`,
          type: "error",
        });
      }
    } catch (err: any) {
      setToast({
        message: `Indexing request failed: ${err.message || "unknown error"}.`,
        type: "error",
      });
    } finally {
      setQueuingBatch(false);
    }
  }

  // Handle single source indexing (dispatched to global IndexingProvider)
  async function handleIndexSingle(sourceId: number, sourceName: string) {
    try {
      const currentRun = await api.startIndexRun(sourceId, {
        version: 1,
        chunk_size: 800,
        chunk_overlap: 120,
      });
      trackRuns([
        {
          id: currentRun.id,
          sourceId,
          sourceName,
          chunkCount: currentRun.chunk_count,
          status: currentRun.status,
        },
      ]);
    } catch (err: any) {
      setToast({
        message: err.message || "Indexing failed.",
        type: "error",
      });
    }
  }

  // Handle URL ingest
  async function handleUrlIngest(e: React.FormEvent) {
    e.preventDefault();
    if (!urlInput.trim()) return;

    try {
      setIngesting(true);
      const res = await api.ingestUrl(urlInput.trim(), maxPages);
      await loadSources();
      setToast({
        message: `Fetched ${res.pages_fetched} page(s) from "${urlInput}"`,
        sourceId: res.source_id,
        sourceName: urlInput,
        type: "success",
      });
      setUrlInput("");
    } catch (err: any) {
      setToast({
        message: err.message || "URL ingest failed.",
        type: "error",
      });
    } finally {
      setIngesting(false);
    }
  }

  // Delete Modal & 2-Second Purge Animation State
  const [deleteModalTarget, setDeleteModalTarget] = useState<{ id: number; name: string } | null>(null);
  const [isDeleting, setIsDeleting] = useState<boolean>(false);

  async function handleConfirmDelete() {
    if (!deleteModalTarget) return;
    setIsDeleting(true);
    try {
      // Execute backend delete and enforce a satisfying 2-second purging animation
      await Promise.all([
        api.deleteSource(deleteModalTarget.id),
        new Promise((resolve) => setTimeout(resolve, 2000)),
      ]);
      await loadSources();
      setToast({
        message: `Permanently deleted "${deleteModalTarget.name}" and purged all vector chunks.`,
        type: "success",
      });
      setDeleteModalTarget(null);
    } catch (err: any) {
      setToast({
        message: err.message || "Failed to delete document.",
        type: "error",
      });
    } finally {
      setIsDeleting(false);
    }
  }

  return (
    <div className="space-y-8">
      {/* Toast Notification */}
      {toast && (
        <div
          className={`p-4 rounded-card border flex items-center justify-between transition-all ${
            toast.type === "success"
              ? "bg-emerald/10 border-emerald/30 text-fg"
              : "bg-crimson/10 border-crimson/30 text-fg"
          }`}
        >
          <div className="flex items-center gap-3">
            {toast.type === "success" ? (
              <CheckCircle2 className="w-5 h-5 text-emerald flex-shrink-0" />
            ) : (
              <AlertCircle className="w-5 h-5 text-crimson flex-shrink-0" />
            )}
            <span className="text-sm">{toast.message}</span>
          </div>

          <div className="flex items-center gap-3">
            {toast.sourceId && (
              <Link
                href={`/sources/${toast.sourceId}?tab=health`}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-primary hover:underline"
              >
                Inspect Data Health <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            )}
            <button
              onClick={() => setToast(null)}
              className="text-muted hover:text-fg text-xs px-2 py-1 rounded"
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {/* Header */}
      <div>
        <h1 className="font-heading font-bold text-3xl text-fg tracking-tight">
          Files & Documents
        </h1>
        <p className="text-sm text-muted mt-1">
          Upload documents or connect websites for your AI assistants to reference and learn from.
        </p>
      </div>

      {/* Ingestion Panels (File Upload + URL Ingest) */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* File Drag-and-Drop & Multi-file Upload Scanner */}
        <div
          onDragOver={(e) => {
            e.preventDefault();
            if (!uploading) setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setIsDragging(false);
            if (!uploading && e.dataTransfer.files && e.dataTransfer.files.length > 0) {
              handleBatchUpload(Array.from(e.dataTransfer.files));
            }
          }}
          className={`p-6 rounded-card border transition-all flex flex-col items-center justify-center text-center min-h-[220px] relative overflow-hidden ${
            uploading
              ? "border-primary/50 bg-carbon shadow-[0_0_30px_rgb(var(--primary)/0.08)] cursor-wait"
              : isDragging
              ? "border-primary bg-primary/10 cursor-copy"
              : "border-graphite bg-carbon hover:border-muted/50 cursor-pointer"
          }`}
          onClick={() => {
            if (!uploading) docInputRef.current?.click();
          }}
        >
          {/* Document input: strictly non-media MIME types so Android/iOS bypasses the restricted Photo Picker */}
          <input
            type="file"
            ref={docInputRef}
            multiple
            accept="application/pdf,.pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document,.docx,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,.xlsx,text/plain,.txt,text/csv,.csv"
            onClick={(e) => e.stopPropagation()}
            onChange={(e) => {
              if (e.target.files && e.target.files.length > 0) {
                handleBatchUpload(Array.from(e.target.files));
              }
            }}
            className="hidden"
            disabled={uploading}
          />

          {/* Image input: dedicated for scans and photos */}
          <input
            type="file"
            ref={imgInputRef}
            multiple
            accept="image/*,.png,.jpg,.jpeg,.webp,.tiff,.bmp"
            onClick={(e) => e.stopPropagation()}
            onChange={(e) => {
              if (e.target.files && e.target.files.length > 0) {
                handleBatchUpload(Array.from(e.target.files));
              }
            }}
            className="hidden"
            disabled={uploading}
          />

          {uploading ? (
            <div className="w-full flex flex-col items-center justify-center space-y-4 py-2">
              {/* Radar pulse with scanning laser */}
              <div className="relative flex items-center justify-center">
                <motion.div
                  className="absolute w-20 h-20 rounded-full border-2 border-primary/30"
                  animate={{ scale: [1, 1.45, 1], opacity: [0.6, 0.1, 0.6] }}
                  transition={{ duration: 2, repeat: Infinity, ease: "easeInOut" }}
                />
                <div className="relative w-14 h-14 rounded-2xl bg-slate border border-primary/40 flex items-center justify-center text-primary shadow-[0_0_20px_rgb(var(--primary)/0.2)] overflow-hidden">
                  <motion.div
                    className="absolute inset-x-0 h-1 bg-gradient-to-r from-transparent via-primary to-transparent shadow-[0_0_8px_rgb(var(--primary))]"
                    animate={{ top: ["0%", "100%", "0%"] }}
                    transition={{ duration: 1.5, repeat: Infinity, ease: "linear" }}
                  />
                  <UploadCloud className="w-6 h-6 animate-pulse" />
                </div>
              </div>

              {/* Title & Batch Progress */}
              <div className="space-y-1 max-w-sm">
                <div className="flex items-center justify-center gap-2">
                  <span className="font-heading font-semibold text-sm text-fg">
                    {uploadProgress
                      ? `Uploading file ${uploadProgress.current} of ${uploadProgress.total}`
                      : "Processing Documents..."}
                  </span>
                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-primary/10 border border-primary/30 text-primary animate-pulse">
                    Saving
                  </span>
                </div>
                <p className="text-xs text-muted font-mono truncate max-w-xs">
                  {uploadProgress?.name || "Reading file stream..."}
                </p>
              </div>

              {/* Progress Bar */}
              <div className="w-full max-w-xs space-y-1.5">
                <div className="h-1.5 w-full bg-graphite rounded-full overflow-hidden relative">
                  <motion.div
                    className="h-full rounded-full bg-gradient-to-r from-primary/70 via-primary to-primary-hover"
                    initial={{ width: "10%" }}
                    animate={{
                      width: uploadProgress
                        ? `${(uploadProgress.current / uploadProgress.total) * 100}%`
                        : "50%",
                    }}
                    transition={{ duration: 0.3, ease: "easeOut" }}
                  />
                </div>
                <span className="text-[10px] font-mono text-subtle">
                  Uploading to server (ready for indexing next)
                </span>
              </div>
            </div>
          ) : (
            <>
              <div className="w-12 h-12 rounded-full bg-slate flex items-center justify-center text-primary mb-3 border border-graphite">
                <UploadCloud className="w-6 h-6" />
              </div>

              <div className="font-heading font-semibold text-base text-fg">
                Upload Files or Documents
              </div>
              <p className="text-xs text-muted mt-1 max-w-sm">
                Select multiple files: PDF, DOCX, CSV, XLSX, TXT, or Images
              </p>

              {/* Dedicated Pickers for Mobile & Desktop */}
              <div className="flex flex-wrap items-center justify-center gap-2.5 mt-4">
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    if (!uploading) docInputRef.current?.click();
                  }}
                  className="inline-flex items-center gap-2 h-9 px-3.5 rounded-lg bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover transition-colors cursor-pointer"
                >
                  <FileText className="w-4 h-4" />
                  Choose Documents (PDF / Word / TXT)
                </button>

                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    if (!uploading) imgInputRef.current?.click();
                  }}
                  className="inline-flex items-center gap-2 h-9 px-3 rounded-lg bg-elevated hover:bg-steel border border-graphite text-fg font-medium text-xs transition-colors cursor-pointer"
                >
                  <ImageIcon className="w-3.5 h-3.5 text-muted" />
                  Choose Images / Photos
                </button>
              </div>

              <div className="mt-3.5 inline-flex items-center gap-1.5 text-[11px] font-mono text-muted">
                Multi-file upload &bull; Max 20 MB each
              </div>
            </>
          )}
        </div>

        {/* URL Ingest */}
        <div className="p-6 rounded-card border border-graphite bg-carbon flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <Globe className="w-5 h-5 text-primary" />
              <h2 className="font-heading font-semibold text-base text-fg">
                Connect Website Link
              </h2>
            </div>
            <p className="text-xs text-muted">
              Import pages directly from a website or online knowledge portal.
            </p>
          </div>

          <form onSubmit={handleUrlIngest} className="mt-4 space-y-3">
            <div>
              <label className="block text-xs font-medium text-muted mb-1">
                Target URL
              </label>
              <input
                type="url"
                value={urlInput}
                onChange={(e) => setUrlInput(e.target.value)}
                placeholder="https://example.com/docs"
                required
                className="w-full px-3 py-2 rounded-lg bg-obsidian border border-graphite text-sm text-fg placeholder-muted/50 focus:border-primary focus:outline-none"
              />
            </div>

            <div className="flex items-end gap-3">
              <div className="flex-1">
                <label className="block text-xs font-medium text-muted mb-1">
                  Max Pages (Cap: 50)
                </label>
                <input
                  type="number"
                  min="1"
                  max="50"
                  value={maxPages}
                  onChange={(e) => setMaxPages(Math.min(50, Math.max(1, parseInt(e.target.value) || 1)))}
                  className="w-full h-10 px-3 rounded-lg bg-input border border-graphite text-sm text-fg focus:border-primary focus:outline-none font-mono tabular-nums"
                />
              </div>

              <button
                type="submit"
                disabled={ingesting || !urlInput.trim()}
                className="h-10 px-5 rounded-lg bg-primary hover:bg-primary-hover text-primary-foreground font-semibold text-xs transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2 cursor-pointer shrink-0"
              >
                {ingesting ? "Crawling..." : "Start Ingest"}
              </button>
            </div>
          </form>
        </div>
      </div>

      {/* Sources Table */}
      <div className="rounded-[14px] border border-graphite bg-card overflow-hidden">
        <div className="px-4 sm:px-6 py-4 border-b border-graphite flex items-center justify-between flex-wrap gap-3">
          <div className="flex items-center gap-2">
            <Database className="w-4 h-4 text-primary" />
            <h3 className="font-heading font-semibold text-base text-fg">
              Uploaded Documents &amp; Files ({sources.length})
            </h3>
          </div>

          <div className="flex items-center gap-2.5 flex-wrap w-full sm:w-auto">
            {sources.length > 0 && (
              <input
                type="search"
                value={sourceQuery}
                onChange={(e) => setSourceQuery(e.target.value)}
                placeholder="Filter files..."
                aria-label="Filter files"
                className="h-8 px-3 rounded-[10px] bg-input border border-graphite text-[16px] sm:text-xs text-fg placeholder:text-faint focus:outline-none focus:border-primary w-full sm:w-44"
              />
            )}
            {sources.filter((s) => !s.is_indexed).length > 0 && (
              <button
                type="button"
                onClick={handleIndexUnindexed}
                disabled={batchIndexing}
                className="inline-flex items-center gap-1.5 h-8 px-3 rounded-[10px] bg-primary hover:bg-primary-hover text-primary-foreground text-xs font-semibold transition-colors disabled:opacity-50 disabled:cursor-wait cursor-pointer"
              >
                {batchIndexing ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    <span>Indexing Unindexed...</span>
                  </>
                ) : (
                  <>
                    <Sparkles className="w-3.5 h-3.5" />
                    <span>
                      Index Unindexed ({sources.filter((s) => !s.is_indexed).length})
                    </span>
                  </>
                )}
              </button>
            )}

            <button
              type="button"
              onClick={loadSources}
              className="h-8 px-3 text-xs text-muted hover:text-fg font-medium rounded-[10px] border border-graphite bg-slate hover:border-steel transition-colors cursor-pointer"
            >
              Refresh
            </button>
          </div>
        </div>

        {loading ? (
          <div className="p-6 space-y-3">
            {[1, 2, 3].map((i) => (
              <div key={i} className="h-12 bg-slate rounded-[10px] animate-pulse" />
            ))}
          </div>
        ) : error ? (
          <div className="p-8 text-center text-sm text-crimson">
            {error}
          </div>
        ) : sources.length === 0 ? (
          <div className="p-12 text-center space-y-3">
            <Database className="w-8 h-8 text-muted mx-auto opacity-50" />
            <div className="text-sm font-medium text-fg">No sources uploaded yet</div>
            <p className="text-xs text-muted max-w-sm mx-auto">
              Upload your first PDF, Word file, spreadsheet, or website link to start asking questions.
            </p>
            <button
              type="button"
              onClick={() => docInputRef.current?.click()}
              className="inline-flex items-center gap-2 h-9 px-4 rounded-[10px] bg-primary text-primary-foreground text-xs font-semibold hover:bg-primary-hover transition-colors cursor-pointer"
            >
              Upload your first file
            </button>
          </div>
        ) : (
          <>
            {/* Mobile Card Rows */}
            <div className="md:hidden divide-y divide-graphite">
              {sources
                .filter((s) =>
                  !sourceQuery.trim()
                    ? true
                    : s.name.toLowerCase().includes(sourceQuery.trim().toLowerCase())
                )
                .map((s) => {
                  const isStructured = s.name.endsWith(".csv") || s.name.endsWith(".xlsx");
                  return (
                    <div key={s.id} className="p-4 space-y-2.5">
                      <div className="flex items-start justify-between gap-2">
                        <Link
                          href={`/sources/${s.id}`}
                          className="flex items-center gap-2 font-medium text-sm text-fg hover:text-primary min-w-0"
                        >
                          {isStructured ? (
                            <TableIcon className="w-4 h-4 text-amber shrink-0" />
                          ) : (
                            <FileText className="w-4 h-4 text-primary shrink-0" />
                          )}
                          <span className="truncate">{s.name}</span>
                        </Link>
                        <button
                          type="button"
                          onClick={() => setDeleteModalTarget({ id: s.id, name: s.name })}
                          className="w-8 h-8 inline-flex items-center justify-center rounded-[10px] text-muted hover:text-crimson shrink-0"
                          aria-label={`Delete ${s.name}`}
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                        {s.is_indexed ? (
                          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald/10 border border-emerald/30 text-emerald text-[11px] font-medium">
                            Indexed ({s.chunks_count ?? 0} chunks)
                          </span>
                        ) : (
                          <div className="inline-flex items-center gap-2">
                            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-amber/10 border border-amber/30 text-amber text-[11px] font-medium">
                              Unindexed
                            </span>
                            <button
                              type="button"
                              onClick={() => handleIndexSingle(s.id, s.name)}
                              disabled={activeSourceIds.includes(s.id)}
                              className="text-[11px] text-primary hover:underline font-medium"
                            >
                              {activeSourceIds.includes(s.id) ? "Indexing..." : "Index Now"}
                            </button>
                          </div>
                        )}
                        <Link
                          href={`/sources/${s.id}`}
                          className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                        >
                          Details <ArrowRight className="w-3.5 h-3.5" />
                        </Link>
                      </div>
                    </div>
                  );
                })}
            </div>

            {/* Desktop Table */}
            <div className="hidden md:block overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate border-b border-graphite text-xs text-muted font-medium">
                  <tr>
                    <th className="py-3 px-6">Source Name</th>
                    <th className="py-3 px-6">Type</th>
                    <th className="py-3 px-6">Index Status</th>
                    <th className="py-3 px-6">Counts</th>
                    <th className="py-3 px-6">Date Added</th>
                    <th className="py-3 px-6 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-graphite/60">
                  {sources
                    .filter((s) =>
                      !sourceQuery.trim()
                        ? true
                        : s.name.toLowerCase().includes(sourceQuery.trim().toLowerCase())
                    )
                    .map((s) => {
                  const isStructured = s.name.endsWith(".csv") || s.name.endsWith(".xlsx");
                  return (
                    <tr
                      key={s.id}
                      className="hover:bg-slate/40 transition-colors group"
                    >
                      <td className="py-4 px-6 font-medium text-fg">
                        <Link
                          href={`/sources/${s.id}`}
                          className="flex items-center gap-2.5 hover:text-primary transition-colors"
                        >
                          {isStructured ? (
                            <TableIcon className="w-4 h-4 text-amber flex-shrink-0" />
                          ) : (
                            <FileText className="w-4 h-4 text-primary flex-shrink-0" />
                          )}
                          <span>{s.name}</span>
                        </Link>
                      </td>
                      <td className="py-4 px-6 text-xs text-muted font-mono">
                        {s.source_type}
                      </td>
                      <td className="py-4 px-6 text-xs font-mono">
                        {s.is_indexed ? (
                          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald/10 border border-emerald/30 text-emerald text-[11px] font-medium">
                            <span className="w-1.5 h-1.5 rounded-full bg-emerald" />
                            Indexed ({s.chunks_count ?? 0} chunks)
                          </span>
                        ) : (
                          <div className="inline-flex items-center gap-2">
                            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-amber/10 border border-amber/30 text-amber text-[11px] font-medium">
                              <span className="w-1.5 h-1.5 rounded-full bg-amber animate-pulse" />
                              Unindexed
                            </span>
                            <button
                              onClick={() => handleIndexSingle(s.id, s.name)}
                              disabled={activeSourceIds.includes(s.id)}
                              className="text-[11px] text-primary hover:underline font-medium"
                            >
                              {activeSourceIds.includes(s.id) ? "Indexing..." : "Index Now"}
                            </button>
                          </div>
                        )}
                      </td>
                      <td className="py-4 px-6 text-xs text-muted font-mono">
                        {isStructured ? (
                          <span>{(s as any).records_count ?? (s as any).record_count ?? "n/a"} rows</span>
                        ) : (
                          <span>{(s as any).documents_count ?? (s as any).document_count ?? "n/a"} docs</span>
                        )}
                      </td>
                      <td className="py-4 px-6 text-xs text-muted font-mono">
                        {s.created_at ? new Date(s.created_at).toLocaleDateString() : "n/a"}
                      </td>
                      <td className="py-4 px-6 text-right">
                        <div className="inline-flex items-center gap-3">
                          <Link
                            href={`/sources/${s.id}`}
                            className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                          >
                            Details <ArrowRight className="w-3.5 h-3.5" />
                          </Link>
                          <button
                            type="button"
                            onClick={() => setDeleteModalTarget({ id: s.id, name: s.name })}
                            className="p-1.5 rounded-lg text-muted hover:text-crimson hover:bg-crimson/10 transition-colors cursor-pointer"
                            title={`Delete ${s.name}`}
                            aria-label={`Delete ${s.name}`}
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          </>
        )}
      </div>

      {/* Custom Delete Confirmation & 2-Second Purge Animation Modal */}
      {deleteModalTarget && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <motion.div
            initial={{ scale: 0.95, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            exit={{ scale: 0.95, opacity: 0 }}
            className="bg-carbon border border-graphite rounded-2xl max-w-md w-full p-6 space-y-5 shadow-2xl relative overflow-hidden"
          >
            {isDeleting ? (
              /* 2-Second Purge Animation */
              <div className="py-6 flex flex-col items-center justify-center text-center space-y-4">
                <div className="relative flex items-center justify-center">
                  <motion.div
                    className="absolute w-20 h-20 rounded-full border-2 border-red-500/30"
                    animate={{ scale: [1, 1.4, 1], opacity: [0.6, 0.1, 0.6] }}
                    transition={{ duration: 1.2, repeat: Infinity, ease: "easeInOut" }}
                  />
                  <div className="w-16 h-16 rounded-2xl bg-red-950/50 border border-red-500/40 flex items-center justify-center text-red-400 shadow-[0_0_25px_rgba(239,68,68,0.25)]">
                    <Trash2 className="w-8 h-8 animate-pulse text-red-400" />
                  </div>
                </div>

                <div className="space-y-1">
                  <h3 className="text-base font-heading font-semibold text-fg">
                    Purging Document &amp; Vector Chunks
                  </h3>
                  <p className="text-xs text-muted font-mono">
                    Deleting &quot;{deleteModalTarget.name}&quot; and removing embeddings from pgvector...
                  </p>
                </div>

                <div className="w-full max-w-xs space-y-1 pt-2">
                  <div className="h-1.5 w-full bg-graphite rounded-full overflow-hidden relative">
                    <motion.div
                      className="h-full bg-gradient-to-r from-red-600 via-red-500 to-amber-500"
                      initial={{ width: "0%" }}
                      animate={{ width: "100%" }}
                      transition={{ duration: 2, ease: "easeInOut" }}
                    />
                  </div>
                  <span className="text-[10px] text-subtle font-mono">
                    Deep database purge in progress...
                  </span>
                </div>
              </div>
            ) : (
              /* Confirmation Prompt (No browser popup!) */
              <>
                <div className="flex items-start gap-3.5">
                  <div className="w-10 h-10 rounded-xl bg-red-950/50 border border-red-500/30 flex items-center justify-center text-red-400 shrink-0">
                    <AlertTriangle className="w-5 h-5" />
                  </div>
                  <div>
                    <h3 className="text-base font-heading font-semibold text-fg">
                      Delete Document Permanently?
                    </h3>
                    <p className="text-xs text-muted mt-1 leading-relaxed">
                      Are you sure you want to delete <strong className="text-fg">&quot;{deleteModalTarget.name}&quot;</strong>?
                    </p>
                  </div>
                </div>

                <div className="p-3 rounded-xl bg-slate border border-graphite text-xs text-muted space-y-1.5">
                  <div className="text-[11px] font-mono text-subtle uppercase tracking-wider">
                    Purge Scope:
                  </div>
                  <ul className="list-disc list-inside space-y-1 text-[11px] text-muted">
                    <li>Original file record &amp; document metadata</li>
                    <li>All generated text sections &amp; chunk records</li>
                    <li>Dense vector embeddings in PostgreSQL pgvector</li>
                    <li>Space links &amp; retrieval cache</li>
                  </ul>
                </div>

                <div className="flex items-center justify-end gap-3 pt-2">
                  <button
                    type="button"
                    onClick={() => setDeleteModalTarget(null)}
                    className="px-4 py-2 rounded-xl bg-slate border border-graphite text-xs font-medium text-fg hover:bg-graphite transition-colors"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={handleConfirmDelete}
                    className="px-4 py-2 rounded-xl bg-red-600 hover:bg-red-500 text-white text-xs font-semibold transition-all shadow-[0_0_15px_rgba(220,38,38,0.3)] flex items-center gap-1.5 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    Delete Permanently
                  </button>
                </div>
              </>
            )}
          </motion.div>
        </div>
      )}
    </div>
  );
}

