"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { Layers, Bot, Key, FileText, ArrowRight, Plus } from "lucide-react";
import { authFetch } from "@/lib/auth";

export default function ConsoleDashboard() {
  const [stats, setStats] = useState({
    spaces: 0,
    assistants: 0,
    keys: 0,
    sources: 0,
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

        setStats({
          spaces: Array.isArray(spaces) ? spaces.length : 0,
          assistants: Array.isArray(assistants) ? assistants.length : 0,
          keys: Array.isArray(keys) ? keys.length : 0,
          sources: Array.isArray(sources) ? sources.length : 0,
        });
      } catch {
        // Fallback to zeros
      }
    }
    loadStats();
  }, []);

  const cards = [
    {
      title: "Knowledge Spaces",
      count: stats.spaces,
      description: "Isolated vector indexing domains with strict cross-space boundaries.",
      href: "/console/spaces",
      icon: Layers,
      actionText: "Manage Spaces",
    },
    {
      title: "Grounded Assistants",
      count: stats.assistants,
      description: "Configurable AI agents bound to specific spaces with citation enforcement.",
      href: "/console/assistants",
      icon: Bot,
      actionText: "Build Assistant",
    },
    {
      title: "API Keys",
      count: stats.keys,
      description: "Publishable (locus_pk_) and secret (locus_sk_) keys with origin and rate controls.",
      href: "/console/keys",
      icon: Key,
      actionText: "Manage Keys",
    },
    {
      title: "Ingested Sources",
      count: stats.sources,
      description: "Tabular, document, and web sources indexed for semantic and exact retrieval.",
      href: "/sources",
      icon: FileText,
      actionText: "View Sources",
    },
  ];

  return (
    <div className="max-w-6xl mx-auto space-y-8">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-heading font-bold text-white tracking-tight">
            Workspace Overview
          </h1>
          <p className="text-xs text-[#A1A1AA] mt-1">
            Grounded RAG architecture, row-level multi-tenancy, and scoped assistant management.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <Link
            href="/console/spaces"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-[#131316] border border-[#1E1E22] rounded-xl text-xs font-medium text-white hover:border-[#C8F432]/40 transition-colors"
          >
            <Plus className="w-3.5 h-3.5 text-[#C8F432]" />
            New Space
          </Link>
          <Link
            href="/console/assistants"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-[#C8F432] text-black font-semibold rounded-xl text-xs hover:bg-[#b5e025] transition-colors"
          >
            <Bot className="w-3.5 h-3.5" />
            Build Assistant
          </Link>
        </div>
      </div>

      {/* Metric Cards Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div
              key={c.title}
              className="p-5 rounded-2xl bg-[#0E0E10] border border-[#1E1E22] flex flex-col justify-between hover:border-[#1E1E22]/80 transition-all shadow-card"
            >
              <div>
                <div className="flex items-center justify-between mb-3">
                  <span className="text-xs font-medium text-[#A1A1AA]">{c.title}</span>
                  <div className="w-8 h-8 rounded-lg bg-[#131316] border border-[#1E1E22] flex items-center justify-center text-[#C8F432]">
                    <Icon className="w-4 h-4" />
                  </div>
                </div>
                <div className="text-3xl font-heading font-bold text-white mb-2">
                  {c.count}
                </div>
                <p className="text-[11px] text-[#71717A] leading-relaxed">
                  {c.description}
                </p>
              </div>

              <div className="mt-5 pt-3 border-t border-[#1E1E22]">
                <Link
                  href={c.href}
                  className="inline-flex items-center gap-1.5 text-xs text-[#C8F432] font-medium hover:underline"
                >
                  <span>{c.actionText}</span>
                  <ArrowRight className="w-3 h-3" />
                </Link>
              </div>
            </div>
          );
        })}
      </div>

      {/* Architecture & Scoping Overview */}
      <div className="p-6 rounded-2xl bg-[#0E0E10] border border-[#1E1E22] space-y-4">
        <h2 className="text-sm font-heading font-semibold text-white tracking-tight">
          Multi-Tenant Isolation & Retrieval Priors
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
          <div className="p-4 rounded-xl bg-[#131316] border border-[#1E1E22]/80 space-y-1.5">
            <span className="text-white font-medium block">Row Level Security (RLS)</span>
            <p className="text-[#A1A1AA] text-[11px] leading-relaxed">
              Every database table enforces PostgreSQL Row Level Security bound to the active session tenant context.
            </p>
          </div>
          <div className="p-4 rounded-xl bg-[#131316] border border-[#1E1E22]/80 space-y-1.5">
            <span className="text-white font-medium block">Scoped Knowledge Spaces</span>
            <p className="text-[#A1A1AA] text-[11px] leading-relaxed">
              Assistants are strictly scoped to one or more spaces. Chunks outside bound spaces are completely excluded from candidate retrieval.
            </p>
          </div>
          <div className="p-4 rounded-xl bg-[#131316] border border-[#1E1E22]/80 space-y-1.5">
            <span className="text-white font-medium block">Dual-Key Access Model</span>
            <p className="text-[#A1A1AA] text-[11px] leading-relaxed">
              Client-side widgets use publishable keys (<code className="text-[#C8F432]">locus_pk_</code>) with origin checks. Server integrations use bearer secret keys (<code className="text-[#C8F432]">locus_sk_</code>).
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
