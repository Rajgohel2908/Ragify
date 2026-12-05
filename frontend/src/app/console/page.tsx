"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { Layers, Bot, Key, FileText, ArrowRight, Plus, Upload, FolderPlus, Sparkles } from "lucide-react";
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
          <h1 className="text-2xl font-heading font-bold text-white tracking-tight">
            Workspace Overview
          </h1>
          <p className="text-xs text-[#A1A1AA] mt-1">
            Build and manage AI assistants powered directly by your documents.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <Link
            href="/sources"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-[#131316] border border-[#1E1E22] rounded-xl text-xs font-medium text-white hover:border-[#C8F432]/40 transition-colors"
          >
            <Upload className="w-3.5 h-3.5 text-[#C8F432]" />
            Upload File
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

      {/* Getting Started Guide */}
      <div className="p-6 rounded-2xl bg-[#0E0E10] border border-[#1E1E22] space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-heading font-semibold text-white tracking-tight flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-[#C8F432]" />
            Getting Started in 3 Simple Steps
          </h2>
          <span className="text-[11px] text-[#71717A]">No coding required</span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
          <div className="p-4 rounded-xl bg-[#131316] border border-[#1E1E22]/80 space-y-2">
            <div className="flex items-center gap-2">
              <span className="w-5 h-5 rounded-full bg-[#C8F432]/10 border border-[#C8F432]/30 text-[#C8F432] text-[11px] font-bold flex items-center justify-center">
                1
              </span>
              <span className="text-white font-medium">Upload Documents</span>
            </div>
            <p className="text-[#A1A1AA] text-[11px] leading-relaxed">
              Upload your PDFs, Word files, spreadsheets, or website links in{" "}
              <Link href="/sources" className="text-[#C8F432] underline">
                Files & Sources
              </Link>
              .
            </p>
          </div>
          <div className="p-4 rounded-xl bg-[#131316] border border-[#1E1E22]/80 space-y-2">
            <div className="flex items-center gap-2">
              <span className="w-5 h-5 rounded-full bg-[#C8F432]/10 border border-[#C8F432]/30 text-[#C8F432] text-[11px] font-bold flex items-center justify-center">
                2
              </span>
              <span className="text-white font-medium">Create a Knowledge Space</span>
            </div>
            <p className="text-[#A1A1AA] text-[11px] leading-relaxed">
              In{" "}
              <Link href="/console/spaces" className="text-[#C8F432] underline">
                Spaces
              </Link>
              , group related documents into folders (e.g. "School Policies", "HR Handbook").
            </p>
          </div>
          <div className="p-4 rounded-xl bg-[#131316] border border-[#1E1E22]/80 space-y-2">
            <div className="flex items-center gap-2">
              <span className="w-5 h-5 rounded-full bg-[#C8F432]/10 border border-[#C8F432]/30 text-[#C8F432] text-[11px] font-bold flex items-center justify-center">
                3
              </span>
              <span className="text-white font-medium">Launch & Share Assistant</span>
            </div>
            <p className="text-[#A1A1AA] text-[11px] leading-relaxed">
              Build an{" "}
              <Link href="/console/assistants" className="text-[#C8F432] underline">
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
