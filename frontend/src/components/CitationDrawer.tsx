"use client";

import React, { useEffect } from "react";
import { X, BookOpen, FileText, Globe, Sparkles } from "lucide-react";

export interface CitationData {
  chunk_id: number;
  source_name?: string;
  title?: string;
  page_number?: number | null;
  url?: string | null;
  row_index?: number | null;
  score?: number | null;
  snippet?: string;
  excerpt?: string;
  prev_context?: string | null;
  next_context?: string | null;
}

export default function CitationDrawer({
  citation,
  onClose,
}: {
  citation: CitationData | null;
  onClose: () => void;
}) {
  useEffect(() => {
    if (!citation) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [citation, onClose]);

  if (!citation) return null;

  const displayName = citation.source_name || citation.title || "Source Document";
  const mainText = citation.excerpt || citation.snippet || "No excerpt text available.";

  return (
    <div
      className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-end md:items-stretch md:justify-end"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Source Evidence #${citation.chunk_id}`}
        className="w-full md:max-w-md bg-carbon border-t md:border-t-0 md:border-l border-graphite rounded-t-[14px] md:rounded-none max-h-[85dvh] md:max-h-none md:h-full flex flex-col shadow-card pb-[env(safe-area-inset-bottom)]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="p-4 border-b border-graphite flex items-center justify-between bg-slate">
          <div className="flex items-center gap-2 min-w-0">
            <div className="w-8 h-8 rounded-lg bg-primary/10 border border-primary/30 flex items-center justify-center text-primary shrink-0">
              <BookOpen className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <h3 className="text-sm font-heading font-semibold text-fg truncate">
                Source Evidence #{citation.chunk_id}
              </h3>
              <p className="text-[11px] font-mono text-muted truncate">
                {displayName}
                {citation.page_number ? ` • Page ${citation.page_number}` : ""}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-subtle hover:text-fg hover:bg-graphite transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4 text-xs">
          {/* Metadata pills */}
          <div className="flex flex-wrap gap-2">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate border border-graphite text-fg/90 font-mono text-[11px]">
              {citation.url ? <Globe className="w-3 h-3 text-cyan-400" /> : <FileText className="w-3 h-3 text-primary" />}
              {displayName}
            </span>
            {citation.page_number != null && (
              <span className="px-2.5 py-1 rounded-lg bg-slate border border-graphite text-muted font-mono text-[11px]">
                Page {citation.page_number}
              </span>
            )}
            {citation.row_index != null && (
              <span className="px-2.5 py-1 rounded-lg bg-slate border border-graphite text-muted font-mono text-[11px]">
                Row {citation.row_index}
              </span>
            )}
            {typeof citation.score === "number" && (
              <span className="px-2.5 py-1 rounded-lg bg-primary/10 border border-primary/30 text-primary font-mono text-[11px]">
                Match: {(citation.score * 100).toFixed(0)}%
              </span>
            )}
          </div>

          {/* Before Context */}
          {citation.prev_context && (
            <div className="p-3 rounded-xl bg-slate/60 border border-graphite space-y-1">
              <span className="text-[10px] font-mono uppercase tracking-wider text-subtle">
                Paragraph Before
              </span>
              <p className="text-muted leading-relaxed whitespace-pre-wrap">
                {citation.prev_context}
              </p>
            </div>
          )}

          {/* Primary Matched Paragraph */}
          <div className="p-4 rounded-xl bg-primary/5 border border-primary/35 space-y-2">
            <span className="inline-flex items-center gap-1 text-[10px] font-mono uppercase tracking-wider text-primary">
              <Sparkles className="w-3 h-3" /> Matched Evidence
            </span>
            <p className="text-sm text-fg leading-relaxed whitespace-pre-wrap">
              {mainText}
            </p>
          </div>

          {/* After Context */}
          {citation.next_context && (
            <div className="p-3 rounded-xl bg-slate/60 border border-graphite space-y-1">
              <span className="text-[10px] font-mono uppercase tracking-wider text-subtle">
                Paragraph After
              </span>
              <p className="text-muted leading-relaxed whitespace-pre-wrap">
                {citation.next_context}
              </p>
            </div>
          )}

          {citation.url && /^https?:\/\//i.test(citation.url) && (
            <a
              href={citation.url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 text-xs text-primary hover:underline font-medium"
            >
              Open original web page &rarr;
            </a>
          )}
        </div>
      </div>
    </div>
  );
}
