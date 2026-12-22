"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { Layers, Bot, Key, FileText, ArrowRight, Upload, FolderPlus, ArrowUpRight } from "lucide-react";
import { authFetch } from "@/lib/auth";

export default function ConsoleDashboard() {
  const [stats, setStats] = useState({
    spaces: 0,
    assistants: 0,
    keys: 0,
    sources: 0,
    unindexed: 0,
  });

  useEffect(() => {
    async function loadStats() {
      try {
        const [spRes, asstRes, keyRes, srcRes] = await Promise.all([
          authFetch("/api/spaces"),
          authFetch("/api/assistants"),
          authFetch("/api/api-keys"),
          authFetch("/api/sources"),
        ]);
        const spaces = spRes.ok ? await spRes.json() : [];
        const assistants = asstRes.ok ? await asstRes.json() : [];
        const keys = keyRes.ok ? await keyRes.json() : [];
        const sources = srcRes.ok ? await srcRes.json() : [];
        const sourceList = Array.isArray(sources) ? sources : [];

        setStats({
          spaces: Array.isArray(spaces) ? spaces.length : 0,
          assistants: Array.isArray(assistants) ? assistants.length : 0,
          keys: Array.isArray(keys) ? keys.length : 0,
          sources: sourceList.length,
          unindexed: sourceList.filter((s: any) => !s.is_indexed).length,
        });
      } catch {
        // Fallback to zeros
      }
    }
    loadStats();
  }, []);

  const cards = [
    {
      title: "Documents & Files",
      count: stats.sources,
      description: "PDFs, spreadsheets, and web links loaded and ready for your assistants.",
      href: "/sources",
      icon: FileText,
      actionText: "Upload Documents",
    },
    {
      title: "Knowledge Spaces",
      count: stats.spaces,
      description: "Organize documents into dedicated folders with strict privacy boundaries.",
      href: "/console/spaces",
      icon: Layers,
      actionText: "Manage Spaces",
    },
    {
      title: "AI Assistants",
      count: stats.assistants,
      description: "Custom chatbots that answer questions with exact citations from your files.",
      href: "/console/assistants",
      icon: Bot,
      actionText: "Build Assistant",
    },
    {
      title: "Developer API Keys",
      count: stats.keys,
      description: "Publishable and secret keys to embed assistants into external apps or websites.",
      href: "/console/keys",
      icon: Key,
      actionText: "Manage Keys",
    },
  ];

  return (
    <div className="max-w-6xl mx-auto space-y-8">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-heading font-bold text-fg tracking-tight">
            Workspace Overview
          </h1>
          <p className="text-xs text-muted mt-1">
            Build and manage AI assistants powered directly by your documents.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <Link
            href="/sources"
            className="inline-flex items-center gap-1.5 h-9 px-3.5 bg-slate border border-graphite rounded-lg text-xs font-medium text-fg hover:border-primary/40 transition-colors"
          >
            <Upload className="w-3.5 h-3.5 text-primary" />
            Upload File
          </Link>
          <Link
            href="/console/assistants"
            className="inline-flex items-center gap-1.5 h-9 px-3.5 bg-primary text-primary-foreground font-semibold rounded-lg text-xs hover:bg-primary-hover transition-colors"
          >
            <Bot className="w-3.5 h-3.5" />
            Build Assistant
          </Link>
        </div>
      </div>

      {/* Next Action Banner */}
      {(stats.sources === 0 || stats.unindexed > 0) && (
        <div className="p-4 rounded-[14px] bg-card border border-primary/40 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="space-y-0.5">
            <div className="text-sm font-medium text-fg">
              {stats.sources === 0
                ? "Upload your first file to begin"
                : `${stats.unindexed} ${stats.unindexed === 1 ? "file is" : "files are"} unindexed`}
            </div>
            <p className="text-xs text-muted">
              {stats.sources === 0
                ? "Add a PDF, Word doc, spreadsheet, or link to start asking grounded questions."
                : "Index uploaded sources so your assistants can retrieve and cite them."}
            </p>
          </div>
          <Link
            href="/sources"
            className="inline-flex items-center justify-center gap-1.5 h-9 px-4 rounded-[10px] bg-primary text-primary-foreground text-xs font-semibold hover:bg-primary-hover transition-colors shrink-0"
          >
            {stats.sources === 0 ? "Upload your first file" : "Go to Sources"}
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      )}

      {/* Metric Cards Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div
              key={c.title}
              className="p-5 rounded-[14px] bg-card border border-graphite flex flex-col justify-between hover:border-primary/30 transition-colors"
            >
              <div>
                <div className="flex items-center justify-between mb-3">
                  <span className="text-xs font-medium text-muted">{c.title}</span>
                  <div className="w-8 h-8 rounded-lg bg-slate border border-graphite flex items-center justify-center text-primary">
                    <Icon className="w-4 h-4" />
                  </div>
                </div>
                <div className="text-3xl font-heading font-semibold text-fg tabular-nums mb-2">
                  {c.count}
                </div>
                <p className="text-[11px] text-subtle leading-relaxed">
                  {c.description}
                </p>
              </div>

              <div className="mt-5 pt-3 border-t border-graphite">
                <Link
                  href={c.href}
                  className="inline-flex items-center gap-1.5 text-xs text-primary font-medium hover:underline"
                >
                  <span>{c.actionText}</span>
                  <ArrowRight className="w-3 h-3" />
                </Link>
              </div>
            </div>
          );
        })}
      </div>

      {/* Getting Started Guide */}
      <div className="p-6 rounded-card bg-carbon border border-graphite space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-heading font-semibold text-fg tracking-tight flex items-center gap-2">
            <ArrowUpRight className="w-4 h-4 text-primary" />
            Getting Started in 3 Simple Steps
          </h2>
          <span className="text-[11px] text-subtle">No coding required</span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
          <div className="p-4 rounded-xl bg-slate border border-graphite/80 space-y-2">
            <div className="flex items-center gap-2">
              <span className="w-5 h-5 rounded-full bg-primary/10 border border-primary/30 text-primary text-[11px] font-bold flex items-center justify-center">
                1
              </span>
              <span className="text-fg font-medium">Upload Documents</span>
            </div>
            <p className="text-muted text-[11px] leading-relaxed">
              Upload your PDFs, Word files, spreadsheets, or website links in{" "}
              <Link href="/sources" className="text-primary underline">
                Files & Sources
              </Link>
              .
            </p>
          </div>
          <div className="p-4 rounded-xl bg-slate border border-graphite/80 space-y-2">
            <div className="flex items-center gap-2">
              <span className="w-5 h-5 rounded-full bg-primary/10 border border-primary/30 text-primary text-[11px] font-bold flex items-center justify-center">
                2
              </span>
              <span className="text-fg font-medium">Create a Knowledge Space</span>
            </div>
            <p className="text-muted text-[11px] leading-relaxed">
              In{" "}
              <Link href="/console/spaces" className="text-primary underline">
                Spaces
              </Link>
              , group related documents into folders (e.g. &ldquo;School Policies&rdquo;, &ldquo;HR Handbook&rdquo;).
            </p>
          </div>
          <div className="p-4 rounded-xl bg-slate border border-graphite/80 space-y-2">
            <div className="flex items-center gap-2">
              <span className="w-5 h-5 rounded-full bg-primary/10 border border-primary/30 text-primary text-[11px] font-bold flex items-center justify-center">
                3
              </span>
              <span className="text-fg font-medium">Launch & Share Assistant</span>
            </div>
            <p className="text-muted text-[11px] leading-relaxed">
              Build an{" "}
              <Link href="/console/assistants" className="text-primary underline">
                Assistant
              </Link>
              , select your Space, and copy the hosted chat link to share with anyone.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
