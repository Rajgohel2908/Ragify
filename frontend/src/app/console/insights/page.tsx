"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import {
  BarChart3,
  MessageSquare,
  CheckCircle2,
  AlertTriangle,
  Loader2,
  Upload,
  TrendingUp,
  HelpCircle,
} from "lucide-react";
import { authFetch } from "@/lib/auth";

interface InsightsData {
  total_queries: number;
  answered_count: number;
  gaps_count: number;
  unverified_count: number;
  answer_rate: number;
  thread_count: number;
  top_questions: Array<{ question: string; count: number }>;
  knowledge_gaps: Array<{ id: number; question: string; created_at?: string }>;
  clustered_gaps?: Array<{ topic: string; count: number; sample_questions: string[] }>;
  feedback_summary?: { up_count: number; down_count: number; wrong_citation_count: number };
  cost_and_latency?: { sql_fast_path_saved_calls: number; estimated_usd_saved: number; avg_latency_ms_by_route: Record<string, number> };
  recent_queries: Array<{ id: number; question: string; status: string; created_at?: string }>;
}

export default function InsightsPage() {
  const [data, setData] = useState<InsightsData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadInsights() {
      try {
        const res = await authFetch("/api/insights/summary");
        if (res.ok) {
          setData(await res.json());
        }
      } catch {
        // ignore
      } finally {
        setLoading(false);
      }
    }
    loadInsights();
  }, []);

  if (loading) {
    return (
      <div className="p-16 flex flex-col items-center justify-center gap-3 text-xs font-mono text-muted">
        <Loader2 className="w-6 h-6 animate-spin text-primary" />
        <span>Loading workspace insights...</span>
      </div>
    );
  }

  const stats = data || {
    total_queries: 0,
    answered_count: 0,
    gaps_count: 0,
    unverified_count: 0,
    answer_rate: 0,
    thread_count: 0,
    top_questions: [],
    knowledge_gaps: [],
    recent_queries: [],
  };

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-heading font-bold text-fg tracking-tight">
            Insights &amp; Knowledge Gaps
          </h1>
          <p className="text-xs text-muted mt-1">
            Track what users are asking and spot missing topics in your documents before users hit dead ends.
          </p>
        </div>

        <Link
          href="/sources"
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover transition-colors self-start sm:self-auto"
        >
          <Upload className="w-3.5 h-3.5" />
          Upload Missing Docs
        </Link>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 rounded-2xl bg-carbon border border-graphite space-y-1">
          <span className="text-[11px] font-mono uppercase tracking-wider text-muted flex items-center gap-1.5">
            <MessageSquare className="w-3.5 h-3.5 text-primary" /> Total Questions
          </span>
          <div className="text-2xl font-heading font-bold text-fg">{stats.total_queries}</div>
          <span className="text-[11px] text-subtle">{stats.thread_count} saved chat threads</span>
        </div>

        <div className="p-5 rounded-2xl bg-carbon border border-graphite space-y-1">
          <span className="text-[11px] font-mono uppercase tracking-wider text-muted flex items-center gap-1.5">
            <TrendingUp className="w-3.5 h-3.5 text-emerald" /> Answer Rate
          </span>
          <div className="text-2xl font-heading font-bold text-emerald">{stats.answer_rate}%</div>
          <span className="text-[11px] text-subtle">Grounded with citations</span>
        </div>

        <div className="p-5 rounded-2xl bg-carbon border border-graphite space-y-1">
          <span className="text-[11px] font-mono uppercase tracking-wider text-muted flex items-center gap-1.5">
            <CheckCircle2 className="w-3.5 h-3.5 text-primary" /> Answered
          </span>
          <div className="text-2xl font-heading font-bold text-fg">{stats.answered_count}</div>
          <span className="text-[11px] text-subtle">Passed evidence gate</span>
        </div>

        <div className="p-5 rounded-2xl bg-carbon border border-graphite space-y-1">
          <span className="text-[11px] font-mono uppercase tracking-wider text-muted flex items-center gap-1.5">
            <AlertTriangle className="w-3.5 h-3.5 text-amber" /> Knowledge Gaps
          </span>
          <div className="text-2xl font-heading font-bold text-amber">{stats.gaps_count}</div>
          <span className="text-[11px] text-subtle">Insufficient evidence</span>
        </div>
      </div>

      {/* Two-Column Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Knowledge Gaps */}
        <div className="p-5 rounded-2xl bg-carbon border border-graphite space-y-4">
          <div className="flex items-center justify-between border-b border-graphite pb-3">
            <div>
              <h2 className="text-sm font-heading font-semibold text-fg flex items-center gap-2">
                <HelpCircle className="w-4 h-4 text-amber" /> Unanswered Questions (Knowledge Gaps)
              </h2>
              <p className="text-[11px] text-muted">
                Upload documents covering these topics to improve your Answer Rate.
              </p>
            </div>
          </div>

          {stats.knowledge_gaps.length === 0 ? (
            <div className="py-10 text-center text-xs text-subtle">
              No knowledge gaps detected yet — your documents are covering user questions well!
            </div>
          ) : (
            <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
              {stats.knowledge_gaps.map((g) => (
                <div
                  key={g.id}
                  className="p-3 rounded-xl bg-slate border border-graphite flex items-center justify-between gap-3 text-xs"
                >
                  <span className="text-fg/90 line-clamp-2">{g.question}</span>
                  <span className="text-[10px] font-mono text-subtle shrink-0">
                    {g.created_at ? new Date(g.created_at).toLocaleDateString() : ""}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Top Questions */}
        <div className="p-5 rounded-2xl bg-carbon border border-graphite space-y-4">
          <div className="border-b border-graphite pb-3">
            <h2 className="text-sm font-heading font-semibold text-fg flex items-center gap-2">
              <BarChart3 className="w-4 h-4 text-primary" /> Most Frequently Asked
            </h2>
            <p className="text-[11px] text-muted">
              Popular topics your users ask about most often.
            </p>
          </div>

          {stats.top_questions.length === 0 ? (
            <div className="py-10 text-center text-xs text-subtle">
              Ask a few questions in Workspace Chat or an Assistant to see analytics here.
            </div>
          ) : (
            <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
              {stats.top_questions.map((tq, idx) => (
                <div
                  key={idx}
                  className="p-3 rounded-xl bg-slate border border-graphite flex items-center justify-between gap-3 text-xs"
                >
                  <span className="text-fg/90 truncate">{tq.question}</span>
                  <span className="px-2 py-0.5 rounded-full bg-primary/10 border border-primary/30 text-primary font-mono text-[10px] shrink-0">
                    {tq.count}x
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Clustered Gaps, Feedback & SQL Fast-Path Savings */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="p-5 rounded-2xl bg-carbon border border-graphite space-y-3">
          <h2 className="text-sm font-heading font-semibold text-fg">Topic-Clustered Gaps</h2>
          {(stats.clustered_gaps || []).length === 0 ? (
            <p className="text-xs text-subtle">No recurring gap topics yet.</p>
          ) : (
            <div className="space-y-2">
              {(stats.clustered_gaps || []).slice(0, 5).map((cg, idx) => (
                <div key={idx} className="p-2.5 rounded-xl bg-slate border border-graphite text-xs flex items-center justify-between">
                  <span className="font-mono text-primary">{cg.topic}</span>
                  <span className="text-muted">{cg.count} question(s)</span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="p-5 rounded-2xl bg-carbon border border-graphite space-y-3">
          <h2 className="text-sm font-heading font-semibold text-fg">End-User Feedback</h2>
          <div className="grid grid-cols-3 gap-2 text-center text-xs">
            <div className="p-3 rounded-xl bg-slate border border-graphite">
              <div className="text-lg font-bold text-primary">{stats.feedback_summary?.up_count ?? 0}</div>
              <div className="text-muted">Helpful</div>
            </div>
            <div className="p-3 rounded-xl bg-slate border border-graphite">
              <div className="text-lg font-bold text-red-400">{stats.feedback_summary?.down_count ?? 0}</div>
              <div className="text-muted">Downvoted</div>
            </div>
            <div className="p-3 rounded-xl bg-slate border border-graphite">
              <div className="text-lg font-bold text-amber-400">{stats.feedback_summary?.wrong_citation_count ?? 0}</div>
              <div className="text-muted">Bad Cite</div>
            </div>
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-carbon border border-graphite space-y-3">
          <h2 className="text-sm font-heading font-semibold text-fg">SQL Fast-Path Savings</h2>
          <div className="p-3 rounded-xl bg-slate border border-graphite flex items-center justify-between text-xs">
            <span className="text-muted">LLM Calls Saved (0-LLM SQL)</span>
            <span className="text-base font-bold text-primary">{stats.cost_and_latency?.sql_fast_path_saved_calls ?? 0}</span>
          </div>
          <div className="p-3 rounded-xl bg-slate border border-graphite flex items-center justify-between text-xs">
            <span className="text-muted">Estimated Cost Saved</span>
            <span className="font-mono text-fg">${(stats.cost_and_latency?.estimated_usd_saved ?? 0).toFixed(4)}</span>
          </div>
        </div>
      </div>
    </div>
  );
}
