"use client";

import React from "react";

const TONE_MAP: Record<string, string> = {
  active: "bg-emerald/15 text-emerald border-emerald/30",
  completed: "bg-emerald/15 text-emerald border-emerald/30",
  success: "bg-emerald/15 text-emerald border-emerald/30",
  answered: "bg-emerald/15 text-emerald border-emerald/30",
  up: "bg-emerald/15 text-emerald border-emerald/30",
  healthy: "bg-emerald/15 text-emerald border-emerald/30",
  running: "bg-sky-500/15 text-sky-400 border-sky-500/30",
  pending: "bg-amber/15 text-amber border-amber/30",
  paused: "bg-amber/15 text-amber border-amber/30",
  insufficient_evidence: "bg-amber/15 text-amber border-amber/30",
  suspended: "bg-crimson/15 text-crimson border-crimson/30",
  failed: "bg-crimson/15 text-crimson border-crimson/30",
  error: "bg-crimson/15 text-crimson border-crimson/30",
  revoked: "bg-crimson/15 text-crimson border-crimson/30",
  down: "bg-crimson/15 text-crimson border-crimson/30",
  llm_error: "bg-crimson/15 text-crimson border-crimson/30",
};

export function StatusBadge({ status, label }: { status?: string | null; label?: string }) {
  const key = (status || "unknown").toLowerCase();
  const cls = TONE_MAP[key] || "bg-slate text-muted border-graphite";
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-mono border ${cls}`}>
      {label || status || "unknown"}
    </span>
  );
}
