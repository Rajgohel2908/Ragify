"use client";

import React, { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  Bot,
  BookOpen,
  BarChart3,
  Database,
  FileText,
  Key,
  Layers,
  LayoutDashboard,
  Link2,
  MessageSquare,
  Plus,
  Search,
  Settings,
  Target,
  X,
} from "lucide-react";
import { api, SourceItem } from "@/lib/api";
import { fast } from "@/lib/motion";

const PAGE_ITEMS = [
  { label: "New chat", href: "/ask?new=1", icon: Plus, group: "Actions" },
  { label: "Overview", href: "/console", icon: LayoutDashboard, group: "Workspace" },
  { label: "Chat", href: "/ask", icon: MessageSquare, group: "Workspace" },
  { label: "Sources", href: "/sources", icon: Database, group: "Workspace" },
  { label: "Spaces", href: "/console/spaces", icon: Layers, group: "Workspace" },
  { label: "Assistants", href: "/console/assistants", icon: Bot, group: "Workspace" },
  { label: "Insights", href: "/console/insights", icon: BarChart3, group: "Workspace" },
  { label: "Settings", href: "/console/settings", icon: Settings, group: "Workspace" },
  { label: "Accuracy", href: "/evaluation", icon: Target, group: "Developer" },
  { label: "Connectors", href: "/console/connectors", icon: Link2, group: "Developer" },
  { label: "API keys", href: "/console/keys", icon: Key, group: "Developer" },
  { label: "Docs", href: "/docs", icon: BookOpen, group: "Developer" },
];

export default function CommandPalette({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [sources, setSources] = useState<SourceItem[]>([]);

  useEffect(() => {
    if (!open) {
      setQuery("");
      return;
    }
    let mounted = true;
    api
      .getSources()
      .then((list) => {
        if (mounted && Array.isArray(list)) setSources(list.slice(0, 12));
      })
      .catch(() => {});

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      mounted = false;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open, onClose]);

  const filteredPages = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return PAGE_ITEMS;
    return PAGE_ITEMS.filter((p) => p.label.toLowerCase().includes(q));
  }, [query]);

  const filteredSources = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return sources.slice(0, 5);
    return sources.filter((s) => s.name.toLowerCase().includes(q)).slice(0, 6);
  }, [query, sources]);

  const go = (href: string) => {
    onClose();
    router.push(href);
  };

  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 flex items-start justify-center pt-[12vh] px-4">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.15 }}
            onClick={onClose}
            className="fixed inset-0 bg-black/60 backdrop-blur-sm"
            aria-hidden="true"
          />

          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label="Command palette"
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={fast}
            className="relative z-10 w-full max-w-lg rounded-[14px] border border-graphite bg-carbon shadow-card overflow-hidden"
          >
            <div className="flex items-center gap-2.5 px-4 h-12 border-b border-graphite">
              <Search className="w-4 h-4 text-muted shrink-0" />
              <input
                type="text"
                autoFocus
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Jump to page, source, or new chat..."
                className="flex-1 bg-transparent text-[16px] sm:text-sm text-fg placeholder:text-faint focus:outline-none"
              />
              <button
                type="button"
                onClick={onClose}
                aria-label="Close palette"
                className="w-7 h-7 inline-flex items-center justify-center rounded-[10px] text-muted hover:text-fg hover:bg-slate cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="max-h-[55vh] overflow-y-auto p-2 space-y-3">
              {filteredPages.length > 0 && (
                <div>
                  <div className="px-2.5 py-1 text-[11px] font-medium text-subtle">
                    Navigation
                  </div>
                  <div className="space-y-0.5">
                    {filteredPages.map((item) => {
                      const Icon = item.icon;
                      return (
                        <button
                          key={item.href + item.label}
                          type="button"
                          onClick={() => go(item.href)}
                          className="w-full h-9 px-2.5 rounded-[10px] flex items-center justify-between text-[13px] text-fg hover:bg-slate transition-colors cursor-pointer"
                        >
                          <span className="flex items-center gap-2.5">
                            <Icon className="w-4 h-4 text-muted" />
                            <span>{item.label}</span>
                          </span>
                          <span className="text-[11px] text-subtle">{item.group}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              {filteredSources.length > 0 && (
                <div>
                  <div className="px-2.5 py-1 text-[11px] font-medium text-subtle">
                    Sources
                  </div>
                  <div className="space-y-0.5">
                    {filteredSources.map((src) => (
                      <button
                        key={src.id}
                        type="button"
                        onClick={() => go(`/sources/${src.id}`)}
                        className="w-full h-9 px-2.5 rounded-[10px] flex items-center justify-between text-[13px] text-fg hover:bg-slate transition-colors cursor-pointer"
                      >
                        <span className="flex items-center gap-2.5 min-w-0">
                          <FileText className="w-4 h-4 text-primary shrink-0" />
                          <span className="truncate">{src.name}</span>
                        </span>
                        <span className="text-[11px] font-mono text-subtle shrink-0">
                          #{src.id}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {filteredPages.length === 0 && filteredSources.length === 0 && (
                <div className="py-8 text-center text-xs text-muted">
                  No matching pages or sources.
                </div>
              )}
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
