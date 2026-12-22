"use client";

import React, { useState, useEffect, useRef, useMemo } from "react";
import Link from "next/link";
import { useReducedMotion } from "framer-motion";
import {
  Send,
  Plus,
  MessageSquare,
  Trash2,
  Edit3,
  Check,
  X,
  Search,
  Globe,
  Folder,
  FileText,
  Loader2,
  BookOpen,
  Sparkles,
  PanelLeft,
  Copy,
  Upload,
  Share2,
  Bot,
  Cpu,
} from "lucide-react";
import { authFetch } from "@/lib/auth";
import ChatMarkdownRenderer, { stripInlineCitations } from "@/components/ChatMarkdownRenderer";
import CitationDrawer, { CitationData } from "@/components/CitationDrawer";
import { usePopup } from "@/components/PopupProvider";

interface ThreadSummary {
  id: number;
  title: string;
  scope_mode: "all" | "space" | "sources";
  space_id?: number | null;
  source_ids: number[];
  assistant_id?: number | null;
  message_count: number;
  created_at?: string;
  updated_at?: string;
}

interface AssistantOption {
  id: number;
  name: string;
  slug: string;
  description?: string;
  model?: string;
  starter_prompts?: string[];
  allow_diagrams?: boolean;
  spaces?: Array<{ id: number; name: string; slug: string }>;
}

interface ActiveLlmInfo {
  source: string;
  provider: string;
  model: string;
}

interface ThreadMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  citations?: CitationData[];
  status?: string;
  created_at?: string;
}

interface SpaceOption {
  id: number;
  name: string;
  slug: string;
}

interface SourceOption {
  id: number;
  name: string;
  source_type: string;
}

const STARTER_PROMPTS = [
  "Summarize the main topics across my uploaded documents",
  "Explain the key concepts with a visual diagram",
  "List the most important rules or definitions in bullet points",
  "What are the main takeaways from my files?",
];

export default function WorkspaceChatPage() {
  const { notify } = usePopup();
  const [sharingThread, setSharingThread] = useState(false);
  const [shareModalUrl, setShareModalUrl] = useState<string | null>(null);
  const [shareCopied, setShareCopied] = useState(false);
  // Threads & Active Thread
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ThreadMessage[]>([]);
  const [loadingThreads, setLoadingThreads] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);

  // Workspace Resources (Spaces, Sources & Assistants)
  const [spaces, setSpaces] = useState<SpaceOption[]>([]);
  const [sources, setSources] = useState<SourceOption[]>([]);
  const [assistants, setAssistants] = useState<AssistantOption[]>([]);
  const [selectedAssistantId, setSelectedAssistantId] = useState<number | null>(null);
  const [assistantPickerOpen, setAssistantPickerOpen] = useState(false);
  const [activeLlmInfo, setActiveLlmInfo] = useState<ActiveLlmInfo | null>(null);
  const [scopeMode, setScopeMode] = useState<"all" | "space" | "sources">("all");
  const [selectedSpaceId, setSelectedSpaceId] = useState<number | null>(null);
  const [selectedSourceIds, setSelectedSourceIds] = useState<number[]>([]);
  const [scopePickerOpen, setScopePickerOpen] = useState(false);

  // Sidebar & Editing (closed by default on mobile; auto-opened on desktop post-mount)
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [threadSearch, setThreadSearch] = useState("");
  const [editingThreadId, setEditingThreadId] = useState<number | null>(null);
  const [editingTitle, setEditingTitle] = useState("");

  // Composer & Sending
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [streamingMsgId, setStreamingMsgId] = useState<number | null>(null);
  const [copiedMsgId, setCopiedMsgId] = useState<number | null>(null);
  const [activeCitation, setActiveCitation] = useState<CitationData | null>(null);
  const prefersReducedMotion = useReducedMotion();

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const streamTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const stopStreaming = () => {
    if (streamTimerRef.current) {
      clearInterval(streamTimerRef.current);
      streamTimerRef.current = null;
    }
    setStreamingMsgId(null);
  };

  useEffect(() => {
    return () => {
      if (streamTimerRef.current) clearInterval(streamTimerRef.current);
      if (abortRef.current) abortRef.current.abort();
    };
  }, []);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  // Initial load: threads + spaces + sources
  const loadInitialData = async () => {
    try {
      setLoadingThreads(true);
      const [tRes, spRes, srcRes, asstRes] = await Promise.all([
        authFetch("/api/workspace-chat/threads"),
        authFetch("/api/spaces"),
        authFetch("/api/sources"),
        authFetch("/api/assistants"),
      ]);
      if (spRes.ok) {
        const spData = await spRes.json();
        setSpaces(Array.isArray(spData) ? spData : []);
      }
      if (srcRes.ok) {
        const srcData = await srcRes.json();
        setSources(Array.isArray(srcData) ? srcData : []);
      }
      if (asstRes.ok) {
        const asstData = await asstRes.json();
        setAssistants(Array.isArray(asstData) ? asstData : []);
      }
      const urlAsstParam =
        typeof window !== "undefined" ? Number(new URLSearchParams(window.location.search).get("assistant")) : 0;
      if (urlAsstParam > 0) {
        setActiveThreadId(null);
        setMessages([]);
        setSelectedAssistantId(urlAsstParam);
      }
      if (tRes.ok) {
        const tData: ThreadSummary[] = await tRes.json();
        setThreads(Array.isArray(tData) ? tData : []);
        if (!urlAsstParam && Array.isArray(tData) && tData.length > 0) {
          selectThread(tData[0].id);
        }
      }
    } catch {
      // ignore
    } finally {
      setLoadingThreads(false);
    }
  };

  useEffect(() => {
    if (typeof window !== "undefined" && window.innerWidth >= 768) {
      setSidebarOpen(true);
    }
    loadInitialData();
  }, []);

  const selectThread = async (threadId: number) => {
    stopStreaming();
    setActiveThreadId(threadId);
    if (typeof window !== "undefined" && window.innerWidth < 768) {
      setSidebarOpen(false);
    }
    setLoadingMessages(true);
    try {
      const res = await authFetch(`/api/workspace-chat/threads/${threadId}`);
      if (res.ok) {
        const data = await res.json();
        setMessages(Array.isArray(data.messages) ? data.messages : []);
        setScopeMode(data.scope_mode || "all");
        setSelectedSpaceId(data.space_id || null);
        setSelectedSourceIds(Array.isArray(data.source_ids) ? data.source_ids : []);
        setSelectedAssistantId(data.assistant_id ?? null);
        setActiveLlmInfo(data.llm_info || null);
      }
    } catch {
      setMessages([]);
    } finally {
      setLoadingMessages(false);
    }
  };

  const handleNewChat = async () => {
    stopStreaming();
    setActiveThreadId(null);
    setMessages([]);
    setScopeMode("all");
    setSelectedSpaceId(null);
    setSelectedSourceIds([]);
    setActiveLlmInfo(null);
    setInput("");
    if (typeof window !== "undefined" && window.innerWidth < 768) {
      setSidebarOpen(false);
    }
  };

  const handleSelectAssistant = async (nextId: number | null) => {
    setSelectedAssistantId(nextId);
    setAssistantPickerOpen(false);
    if (activeThreadId) {
      try {
        const res = await authFetch(`/api/workspace-chat/threads/${activeThreadId}`, {
          method: "PATCH",
          body: JSON.stringify(
            nextId === null ? { clear_assistant: true } : { assistant_id: nextId }
          ),
        });
        if (res.ok) {
          const updated = await res.json();
          setActiveLlmInfo(updated.llm_info || null);
          setThreads((prev) =>
            prev.map((t) => (t.id === activeThreadId ? { ...t, assistant_id: nextId } : t))
          );
        }
      } catch {
        // ignore
      }
    }
  };

  const handleUpdateScope = async (
    nextMode: "all" | "space" | "sources",
    nextSpaceId: number | null,
    nextSourceIds: number[]
  ) => {
    setScopeMode(nextMode);
    setSelectedSpaceId(nextSpaceId);
    setSelectedSourceIds(nextSourceIds);

    if (activeThreadId) {
      try {
        await authFetch(`/api/workspace-chat/threads/${activeThreadId}`, {
          method: "PATCH",
          body: JSON.stringify({
            scope_mode: nextMode,
            space_id: nextSpaceId,
            source_ids: nextSourceIds,
          }),
        });
        setThreads((prev) =>
          prev.map((t) =>
            t.id === activeThreadId
              ? { ...t, scope_mode: nextMode, space_id: nextSpaceId, source_ids: nextSourceIds }
              : t
          )
        );
      } catch {
        // ignore
      }
    }
  };

  const handleSend = async (customPrompt?: string) => {
    const text = (customPrompt ?? input).trim();
    if (!text || sending) return;

    if (!customPrompt) setInput("");
    setSending(true);

    let threadId = activeThreadId;

    try {
      // Create thread lazily on first message
      if (!threadId) {
        const createRes = await authFetch("/api/workspace-chat/threads", {
          method: "POST",
          body: JSON.stringify({
            title: "New Chat",
            scope_mode: scopeMode,
            space_id: selectedSpaceId,
            source_ids: selectedSourceIds,
            assistant_id: selectedAssistantId,
          }),
        });
        if (!createRes.ok) throw new Error("Failed to start conversation");
        const created: ThreadSummary = await createRes.json();
        threadId = created.id;
        setActiveThreadId(created.id);
        setThreads((prev) => [created, ...prev]);
      }

      // Optimistic user message
      const tempUserId = Date.now();
      setMessages((prev) => [
        ...prev,
        { id: tempUserId, role: "user", content: text },
      ]);

      if (abortRef.current) abortRef.current.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      const msgRes = await authFetch(`/api/workspace-chat/threads/${threadId}/messages`, {
        method: "POST",
        body: JSON.stringify({ message: text }),
        signal: controller.signal,
      });

      if (!msgRes.ok) {
        const errPayload = await msgRes.json().catch(() => null);
        const detail =
          errPayload && typeof errPayload.detail === "string"
            ? errPayload.detail
            : `Failed to get response (HTTP ${msgRes.status})`;
        throw new Error(detail);
      }

      const data = await msgRes.json();
      const assistantMsg: ThreadMessage = data.assistant_message;
      const fullContent = assistantMsg?.content || "";

      stopStreaming();
      if (prefersReducedMotion || fullContent.length === 0) {
        setMessages((prev) => [
          ...prev.filter((m) => m.id !== tempUserId),
          data.user_message,
          assistantMsg,
        ]);
        setSending(false);
      } else {
        setMessages((prev) => [
          ...prev.filter((m) => m.id !== tempUserId),
          data.user_message,
          { ...assistantMsg, content: "" },
        ]);
        setSending(false);
        setStreamingMsgId(assistantMsg.id);
        let cursor = 0;
        const step = Math.max(8, Math.ceil(fullContent.length / 18));
        streamTimerRef.current = setInterval(() => {
          cursor = Math.min(fullContent.length, cursor + step);
          const slice = fullContent.slice(0, cursor);
          setMessages((prev) =>
            prev.map((m) => (m.id === assistantMsg.id ? { ...m, content: slice } : m))
          );
          if (cursor >= fullContent.length) {
            stopStreaming();
          }
        }, 8);
      }

      // Update thread title & timestamp in sidebar
      setThreads((prev) => {
        const updated = prev.map((t) =>
          t.id === threadId
            ? {
                ...t,
                title: data.thread_title || t.title,
                message_count: (t.message_count || 0) + 2,
                updated_at: new Date().toISOString(),
              }
            : t
        );
        return [...updated].sort(
          (a, b) => new Date(b.updated_at || 0).getTime() - new Date(a.updated_at || 0).getTime()
        );
      });
    } catch (err: any) {
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now() + 1,
          role: "assistant",
          content: err?.message || "Something went wrong sending your message. Please try again.",
          status: "error",
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  const handleRenameSubmit = async (threadId: number) => {
    const clean = editingTitle.trim();
    setEditingThreadId(null);
    if (!clean) return;
    try {
      const res = await authFetch(`/api/workspace-chat/threads/${threadId}`, {
        method: "PATCH",
        body: JSON.stringify({ title: clean }),
      });
      if (res.ok) {
        setThreads((prev) => prev.map((t) => (t.id === threadId ? { ...t, title: clean } : t)));
      }
    } catch {
      // ignore
    }
  };

  const handleDeleteThread = async (threadId: number) => {
    try {
      const res = await authFetch(`/api/workspace-chat/threads/${threadId}`, {
        method: "DELETE",
      });
      if (res.ok) {
        const remaining = threads.filter((t) => t.id !== threadId);
        setThreads(remaining);
        if (activeThreadId === threadId) {
          if (remaining.length > 0) {
            selectThread(remaining[0].id);
          } else {
            handleNewChat();
          }
        }
      }
    } catch {
      // ignore
    }
  };

  const handleShareThread = async () => {
    if (!activeThreadId || sharingThread) return;
    setSharingThread(true);
    setShareCopied(false);
    try {
      const res = await authFetch(`/api/workspace-chat/threads/${activeThreadId}/share`, {
        method: "POST",
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        notify(err.detail || "Failed to create share link", "error");
        return;
      }
      const data = await res.json();
      const shareUrl = `${window.location.origin}${data.share_path}`;
      setShareModalUrl(shareUrl);
    } catch (err: any) {
      notify(err?.message || "Failed to share chat", "error");
    } finally {
      setSharingThread(false);
    }
  };

  const handleCopyShareUrl = async () => {
    if (!shareModalUrl) return;
    await navigator.clipboard.writeText(shareModalUrl).catch(() => {});
    setShareCopied(true);
    notify("Shareable chat link copied to clipboard!", "success");
    setTimeout(() => setShareCopied(false), 2000);
  };

  const handleRevokeShare = async () => {
    if (!activeThreadId) return;
    try {
      await authFetch(`/api/workspace-chat/threads/${activeThreadId}/share`, {
        method: "DELETE",
      });
      setShareModalUrl(null);
      notify("Share link revoked.", "info");
    } catch {
      notify("Failed to revoke share link", "error");
    }
  };

  const copyMessage = (id: number, text: string) => {
    navigator.clipboard.writeText(stripInlineCitations(text));
    setCopiedMsgId(id);
    setTimeout(() => setCopiedMsgId(null), 1800);
  };

  // Filter & Group threads by date (Today, Previous 7 Days, Older)
  const groupedThreads = useMemo(() => {
    const q = threadSearch.trim().toLowerCase();
    const filtered = q ? threads.filter((t) => t.title.toLowerCase().includes(q)) : threads;

    const now = new Date();
    const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
    const sevenDaysAgo = startOfToday - 7 * 24 * 60 * 60 * 1000;

    const today: ThreadSummary[] = [];
    const week: ThreadSummary[] = [];
    const older: ThreadSummary[] = [];

    for (const t of filtered) {
      const ts = t.updated_at ? new Date(t.updated_at).getTime() : now.getTime();
      if (ts >= startOfToday) today.push(t);
      else if (ts >= sevenDaysAgo) week.push(t);
      else older.push(t);
    }
    return { today, week, older };
  }, [threads, threadSearch]);

  const activeScopeLabel = useMemo(() => {
    if (scopeMode === "space" && selectedSpaceId) {
      const sp = spaces.find((s) => s.id === selectedSpaceId);
      return sp ? `Space: ${sp.name}` : "Specific Space";
    }
    if (scopeMode === "sources" && selectedSourceIds.length > 0) {
      return `${selectedSourceIds.length} Selected File${selectedSourceIds.length !== 1 ? "s" : ""}`;
    }
    return `All Documents (${sources.length})`;
  }, [scopeMode, selectedSpaceId, selectedSourceIds, spaces, sources.length]);

  const renderThreadGroup = (label: string, items: ThreadSummary[]) => {
    if (items.length === 0) return null;
    return (
      <div className="space-y-1">
        <div className="px-2.5 pt-2 pb-1 text-[10px] font-mono uppercase tracking-wider text-muted">
          {label}
        </div>
        {items.map((t) => {
          const active = t.id === activeThreadId;
          const isEditing = editingThreadId === t.id;
          return (
            <div
              key={t.id}
              onClick={() => !isEditing && selectThread(t.id)}
              className={`group flex items-center justify-between gap-2 px-2.5 py-2 rounded-xl text-xs cursor-pointer transition-colors ${
                active
                  ? "bg-primary/12 border border-primary/30 text-fg"
                  : "text-muted hover:bg-slate hover:text-fg border border-transparent"
              }`}
            >
              <div className="flex items-center gap-2 min-w-0 flex-1">
                <MessageSquare className={`w-3.5 h-3.5 shrink-0 ${active ? "text-primary" : "text-muted"}`} />
                {isEditing ? (
                  <input
                    type="text"
                    value={editingTitle}
                    autoFocus
                    onChange={(e) => setEditingTitle(e.target.value)}
                    onBlur={() => handleRenameSubmit(t.id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") handleRenameSubmit(t.id);
                      if (e.key === "Escape") setEditingThreadId(null);
                    }}
                    onClick={(e) => e.stopPropagation()}
                    className="w-full bg-obsidian border border-primary rounded px-1.5 py-0.5 text-xs text-fg focus:outline-none"
                  />
                ) : (
                  <span className="truncate font-medium">{t.title}</span>
                )}
              </div>

              {!isEditing && (
                <div className="flex md:hidden md:group-hover:flex items-center gap-1 shrink-0" onClick={(e) => e.stopPropagation()}>
                  <button
                    type="button"
                    onClick={() => {
                      setEditingThreadId(t.id);
                      setEditingTitle(t.title);
                    }}
                    className="min-w-[28px] min-h-[28px] inline-flex items-center justify-center rounded-md text-muted hover:text-fg hover:bg-graphite transition-colors cursor-pointer"
                    title="Rename"
                    aria-label="Rename conversation"
                  >
                    <Edit3 className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDeleteThread(t.id)}
                    className="min-w-[28px] min-h-[28px] inline-flex items-center justify-center rounded-md text-muted hover:text-crimson hover:bg-graphite transition-colors cursor-pointer"
                    title="Delete"
                    aria-label="Delete conversation"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              )}
            </div>
          );
        })}
      </div>
    );
  };

  return (
    <div className="h-[calc(100dvh-7.5rem)] md:h-[calc(100vh-5.5rem)] max-w-7xl mx-auto flex rounded-[14px] border border-graphite bg-obsidian overflow-hidden relative">
      {/* Mobile Backdrop for History Drawer */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/70 backdrop-blur-sm z-30 md:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Left History Sidebar (Slide-over drawer on mobile, inline on desktop) */}
      {sidebarOpen && (
        <aside className="fixed md:static inset-y-0 left-0 z-40 w-72 max-w-[85vw] border-r border-graphite bg-obsidian flex flex-col shrink-0 shadow-2xl md:shadow-none">
          <div className="p-3 border-b border-graphite space-y-2.5">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleNewChat}
                className="flex-1 h-9 flex items-center justify-center gap-2 px-3 rounded-lg bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover transition-colors cursor-pointer"
              >
                <Plus className="w-4 h-4" />
                New Chat
              </button>
              <button
                type="button"
                onClick={() => setSidebarOpen(false)}
                className="md:hidden p-2 rounded-xl bg-slate border border-graphite text-muted hover:text-fg"
                aria-label="Close History"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="relative">
              <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" />
              <input
                type="text"
                value={threadSearch}
                onChange={(e) => setThreadSearch(e.target.value)}
                placeholder="Search chat history..."
                className="w-full pl-8 pr-2.5 py-1.5 rounded-lg bg-input border border-graphite text-xs text-fg placeholder-faint focus:outline-none focus:border-primary/50"
              />
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-2 space-y-2">
            {loadingThreads ? (
              <div className="py-10 flex flex-col items-center gap-2 text-xs text-muted">
                <Loader2 className="w-4 h-4 animate-spin text-primary" />
                <span>Loading history...</span>
              </div>
            ) : threads.length === 0 ? (
              <div className="py-10 px-3 text-center text-xs text-muted space-y-1">
                <p>No saved chats yet.</p>
                <p className="text-[11px] text-faint">
                  Start a conversation on the right — it will be saved here automatically.
                </p>
              </div>
            ) : (
              <>
                {renderThreadGroup("Today", groupedThreads.today)}
                {renderThreadGroup("Previous 7 Days", groupedThreads.week)}
                {renderThreadGroup("Older", groupedThreads.older)}
              </>
            )}
          </div>
        </aside>
      )}

      {/* Main Chat Area */}
      <div className="flex-1 flex flex-col min-w-0 bg-obsidian">
        {/* Top Chat Header */}
        <header className="h-14 px-3 sm:px-4 border-b border-graphite bg-carbon flex items-center justify-between gap-2 sm:gap-3 shrink-0">
          <div className="flex items-center gap-2 sm:gap-2.5 min-w-0 flex-1">
            <button
              type="button"
              onClick={() => setSidebarOpen((p) => !p)}
              className="w-8 h-8 inline-flex items-center justify-center rounded-lg bg-slate border border-graphite text-muted hover:text-fg transition-colors cursor-pointer shrink-0"
              title="Toggle Chat History"
              aria-label="Toggle Chat History"
            >
              <PanelLeft className="w-4 h-4" />
            </button>
            <div className="min-w-0">
              <h1 className="text-sm font-heading font-semibold text-fg truncate">
                {activeThreadId
                  ? threads.find((t) => t.id === activeThreadId)?.title || "Workspace Chat"
                  : "New Workspace Chat"}
              </h1>
              <p className="hidden sm:block text-[11px] text-muted truncate">
                Chat directly with your uploaded knowledge base
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {activeThreadId && messages.length > 0 && (
              <button
                type="button"
                onClick={handleShareThread}
                disabled={sharingThread}
                className="inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-xl bg-slate border border-graphite hover:border-primary/50 text-xs text-fg transition-colors cursor-pointer disabled:opacity-50"
                title="Copy shareable link for this chat"
              >
                {sharingThread ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin text-primary" />
                ) : (
                  <Share2 className="w-3.5 h-3.5 text-primary" />
                )}
                <span className="hidden sm:inline">Share</span>
              </button>
            )}

          {/* Assistant Selector */}
          <div className="relative shrink-0">
            <button
              type="button"
              onClick={() => setAssistantPickerOpen((p) => !p)}
              className="inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-xl bg-slate border border-graphite hover:border-primary/50 text-xs text-fg transition-colors cursor-pointer"
              title="Choose an Assistant persona & custom LLM"
            >
              <Bot className="w-3.5 h-3.5 text-primary shrink-0" />
              <span className="max-w-[95px] sm:max-w-[140px] truncate">
                {assistants.find((a) => a.id === selectedAssistantId)?.name || "Workspace AI"}
              </span>
            </button>

            {assistantPickerOpen && (
              <div className="absolute right-0 mt-2 w-64 rounded-2xl bg-carbon border border-steel shadow-2xl p-2 z-30 space-y-1 text-xs">
                <div className="px-2 py-1.5 border-b border-graphite font-heading font-semibold text-fg flex items-center justify-between">
                  <span>Chat Assistant</span>
                  <Link
                    href="/console/assistants"
                    className="text-[11px] font-normal text-primary hover:underline"
                  >
                    Manage
                  </Link>
                </div>
                <button
                  type="button"
                  onClick={() => handleSelectAssistant(null)}
                  className={`w-full text-left px-2.5 py-2 rounded-xl flex items-center justify-between cursor-pointer ${
                    selectedAssistantId === null
                      ? "bg-primary/15 text-primary font-semibold"
                      : "text-muted hover:bg-slate hover:text-fg"
                  }`}
                >
                  <span>Default Workspace AI</span>
                  {selectedAssistantId === null && <Check className="w-3.5 h-3.5" />}
                </button>
                {assistants.map((a) => (
                  <button
                    key={a.id}
                    type="button"
                    onClick={() => handleSelectAssistant(a.id)}
                    className={`w-full text-left px-2.5 py-2 rounded-xl flex items-center justify-between gap-2 cursor-pointer ${
                      selectedAssistantId === a.id
                        ? "bg-primary/15 text-primary font-semibold"
                        : "text-muted hover:bg-slate hover:text-fg"
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="truncate">{a.name}</div>
                      {a.model && (
                        <div className="text-[10px] font-mono opacity-75 truncate">{a.model}</div>
                      )}
                    </div>
                    {selectedAssistantId === a.id && <Check className="w-3.5 h-3.5 shrink-0" />}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Scope Picker Button */}
          <div className="relative shrink-0">
            <button
              type="button"
              onClick={() => setScopePickerOpen((p) => !p)}
              className="inline-flex items-center gap-1.5 sm:gap-2 px-2.5 sm:px-3 py-1.5 rounded-xl bg-slate border border-graphite hover:border-primary/50 text-xs text-fg transition-colors cursor-pointer"
            >
              {scopeMode === "space" ? (
                <Folder className="w-3.5 h-3.5 text-primary shrink-0" />
              ) : scopeMode === "sources" ? (
                <FileText className="w-3.5 h-3.5 text-primary shrink-0" />
              ) : (
                <Globe className="w-3.5 h-3.5 text-primary shrink-0" />
              )}
              <span className="max-w-[110px] sm:max-w-[200px] truncate">{activeScopeLabel}</span>
            </button>

            {scopePickerOpen && (
              <div className="absolute right-0 mt-2 w-[calc(100vw-2rem)] sm:w-72 max-w-xs rounded-2xl bg-carbon border border-steel shadow-2xl p-3 z-30 space-y-3 text-xs">
                <div className="flex items-center justify-between pb-2 border-b border-graphite">
                  <span className="font-heading font-semibold text-fg">Knowledge Scope</span>
                  <button
                    type="button"
                    onClick={() => setScopePickerOpen(false)}
                    className="text-muted hover:text-fg"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>

                {/* All Documents Option */}
                <button
                  type="button"
                  onClick={() => {
                    handleUpdateScope("all", null, []);
                    setScopePickerOpen(false);
                  }}
                  className={`w-full flex items-center justify-between p-2.5 rounded-xl border text-left cursor-pointer ${
                    scopeMode === "all"
                      ? "bg-primary/10 border-primary/40 text-fg"
                      : "bg-slate border-graphite text-muted hover:text-fg"
                  }`}
                >
                  <div className="flex items-center gap-2">
                    <Globe className="w-3.5 h-3.5 text-primary" />
                    <span>All Workspace Documents ({sources.length})</span>
                  </div>
                  {scopeMode === "all" && <Check className="w-3.5 h-3.5 text-primary" />}
                </button>

                {/* Specific Space */}
                {spaces.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[10px] font-mono uppercase tracking-wider text-muted px-1">
                      Or Filter by Space
                    </div>
                    <div className="max-h-28 overflow-y-auto space-y-1">
                      {spaces.map((sp) => {
                        const active = scopeMode === "space" && selectedSpaceId === sp.id;
                        return (
                          <button
                            key={sp.id}
                            type="button"
                            onClick={() => {
                              handleUpdateScope("space", sp.id, []);
                              setScopePickerOpen(false);
                            }}
                            className={`w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg text-left cursor-pointer ${
                              active
                                ? "bg-primary/10 text-primary font-medium"
                                : "text-muted hover:bg-slate hover:text-fg"
                            }`}
                          >
                            <span className="truncate flex items-center gap-1.5">
                              <Folder className="w-3 h-3 shrink-0" />
                              {sp.name}
                            </span>
                            {active && <Check className="w-3 h-3 shrink-0" />}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}

                {/* Specific Files */}
                {sources.length > 0 && (
                  <div className="space-y-1 pt-1 border-t border-graphite">
                    <div className="text-[10px] font-mono uppercase tracking-wider text-muted px-1">
                      Or Select Specific Files
                    </div>
                    <div className="max-h-32 overflow-y-auto space-y-1">
                      {sources.map((src) => {
                        const checked = scopeMode === "sources" && selectedSourceIds.includes(src.id);
                        return (
                          <label
                            key={src.id}
                            className="flex items-center gap-2 px-2 py-1 rounded hover:bg-slate cursor-pointer text-muted hover:text-fg"
                          >
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={(e) => {
                                const nextIds = e.target.checked
                                  ? [...(scopeMode === "sources" ? selectedSourceIds : []), src.id]
                                  : selectedSourceIds.filter((id) => id !== src.id);
                                if (nextIds.length === 0) {
                                  handleUpdateScope("all", null, []);
                                } else {
                                  handleUpdateScope("sources", null, nextIds);
                                }
                              }}
                              className="accent-primary"
                            />
                            <span className="truncate">{src.name}</span>
                          </label>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
          </div>
        </header>

        {/* Messages Canvas */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-6">
          <div className="max-w-[720px] mx-auto space-y-6">
            {loadingMessages ? (
              <div className="py-16 flex flex-col items-center gap-2 text-xs text-muted">
                <Loader2 className="w-5 h-5 animate-spin text-primary" />
                <span>Loading conversation...</span>
              </div>
            ) : messages.length === 0 ? (
              <div className="py-10 sm:py-16 text-center space-y-6">
                <div className="w-12 h-12 rounded-2xl bg-primary/10 border border-primary/30 flex items-center justify-center text-primary mx-auto">
                  <Sparkles className="w-6 h-6" />
                </div>
                <div className="space-y-1.5">
                  <h2 className="text-xl font-heading font-bold text-fg">
                    Ask anything across your documents
                  </h2>
                  <p className="text-xs text-muted max-w-md mx-auto leading-relaxed">
                    Your conversations are saved automatically so you can continue anytime with full context, verified citations, and visual diagrams.
                  </p>
                </div>

                {sources.length === 0 ? (
                  <Link
                    href="/sources"
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-primary text-primary-foreground font-semibold text-xs hover:bg-primary-hover"
                  >
                    <Upload className="w-4 h-4" />
                    Upload Your First Document
                  </Link>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 max-w-xl mx-auto text-left">
                    {((assistants.find((a) => a.id === selectedAssistantId)?.starter_prompts?.length
                      ? assistants.find((a) => a.id === selectedAssistantId)!.starter_prompts!
                      : STARTER_PROMPTS)
                    ).map((promptText, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => handleSend(promptText)}
                        className="p-3 rounded-xl bg-carbon border border-graphite hover:border-primary/40 text-xs text-fg/80 hover:text-fg transition-all text-left cursor-pointer"
                      >
                        {promptText}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`flex flex-col ${msg.role === "user" ? "items-end" : "items-start"}`}
                >
                  <div
                    className={
                      msg.role === "user"
                        ? "max-w-[88%] sm:max-w-[80%] rounded-[14px] px-4 py-2.5 text-[15px] bg-slate border border-graphite text-fg font-medium"
                        : "w-full text-[15px] leading-relaxed text-fg"
                    }
                  >
                    {msg.role === "assistant" ? (
                      <div>
                        <ChatMarkdownRenderer content={msg.content} />
                        {streamingMsgId === msg.id && (
                          <span className="inline-block w-1.5 h-4 ml-0.5 align-middle bg-primary animate-pulse rounded-sm" />
                        )}
                      </div>
                    ) : (
                      <div className="whitespace-pre-wrap">{msg.content}</div>
                    )}

                    {/* Citations & Copy Footer */}
                    {msg.role === "assistant" && streamingMsgId !== msg.id && (
                      <div className="mt-3 pt-2.5 border-t border-graphite flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {msg.citations && msg.citations.length > 0 && (
                            <>
                              <span className="text-[10px] text-muted flex items-center gap-1 font-mono uppercase tracking-wider">
                                <BookOpen className="w-3 h-3 text-primary" /> Sources:
                              </span>
                              {msg.citations.map((c, cIdx) => (
                                <button
                                  key={cIdx}
                                  type="button"
                                  onClick={() => setActiveCitation(c)}
                                  className="px-2 py-0.5 rounded bg-slate hover:bg-graphite border border-graphite hover:border-primary/50 text-[10px] text-primary font-mono transition-colors cursor-pointer"
                                  title="Click to inspect source paragraph"
                                >
                                  [{c.chunk_id}] {(c.source_name || c.title || "Source").slice(0, 38)}
                                </button>
                              ))}
                            </>
                          )}
                        </div>

                        <button
                          type="button"
                          onClick={() => copyMessage(msg.id, msg.content)}
                          className="text-[10px] font-mono text-muted hover:text-fg inline-flex items-center gap-1 cursor-pointer ml-auto"
                        >
                          {copiedMsgId === msg.id ? <Check className="w-3 h-3 text-primary" /> : <Copy className="w-3 h-3" />}
                          {copiedMsgId === msg.id ? "Copied" : "Copy"}
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              ))
            )}

            {sending && (
              <div className="flex items-center gap-2 text-xs text-muted bg-carbon border border-graphite rounded-xl px-4 py-2.5 w-fit">
                <Loader2 className="w-3.5 h-3.5 animate-spin text-primary" />
                <span>Searching {activeScopeLabel} &amp; synthesizing answer...</span>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>
        </div>

        {/* Sticky Bottom Composer */}
        <div className="p-3 sm:p-4 border-t border-graphite bg-carbon shrink-0">
          <div className="max-w-[720px] mx-auto">
            <div className="flex items-end gap-2 bg-input border border-graphite rounded-[14px] p-2 focus-within:border-primary transition-colors">
              <textarea
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    handleSend();
                  }
                }}
                placeholder={`Ask a question across ${activeScopeLabel}...`}
                disabled={sending}
                className="flex-1 bg-transparent px-2.5 py-1.5 text-[16px] sm:text-sm text-fg placeholder-faint focus:outline-none resize-none max-h-36"
              />
              <button
                type="button"
                onClick={() => handleSend()}
                disabled={sending || !input.trim()}
                className="w-9 h-9 rounded-[10px] bg-primary text-primary-foreground flex items-center justify-center hover:bg-primary-hover transition-colors disabled:opacity-40 disabled:cursor-not-allowed shrink-0 cursor-pointer"
              >
                {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              </button>
            </div>
            <div className="mt-1.5 flex items-center justify-between gap-2 px-1 text-[10px] font-mono text-muted">
              <span className="hidden sm:inline">Press Enter to send &bull; Shift+Enter for new line</span>
              <Link
                href="/console/settings?tab=models"
                className="inline-flex items-center gap-1 hover:text-primary transition-colors truncate"
                title="Configure your own LLM provider and API key in Settings"
              >
                <Cpu className="w-3 h-3 shrink-0" />
                <span>
                  {activeLlmInfo
                    ? `${activeLlmInfo.model} (${activeLlmInfo.source})`
                    : selectedAssistantId
                    ? `${assistants.find((a) => a.id === selectedAssistantId)?.model || "Assistant LLM"}`
                    : "Workspace Model · Change in Settings"}
                </span>
              </Link>
              <span className="hidden md:inline">Tap any [chunk] badge to inspect evidence</span>
            </div>
          </div>
        </div>
      </div>

      {/* Clickable Citation Inspector Drawer */}
      <CitationDrawer citation={activeCitation} onClose={() => setActiveCitation(null)} />

      {/* Share Chat Link Card Modal */}
      {shareModalUrl && (
        <div
          className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4"
          onClick={() => setShareModalUrl(null)}
        >
          <div
            className="bg-carbon border border-graphite rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Share2 className="w-4 h-4 text-primary" />
                <h3 className="font-heading font-semibold text-sm text-fg">
                  Share Chat Link
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setShareModalUrl(null)}
                className="text-muted hover:text-fg p-1"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <p className="text-xs text-muted leading-relaxed">
              Anyone with this link can view a read-only snapshot of this conversation.
            </p>

            <div className="flex items-center gap-2 p-2 rounded-xl bg-input border border-graphite">
              <input
                type="text"
                readOnly
                value={shareModalUrl}
                onClick={(e) => (e.target as HTMLInputElement).select()}
                className="flex-1 bg-transparent px-2 text-xs font-mono text-fg outline-none min-w-0"
              />
              <button
                type="button"
                onClick={handleCopyShareUrl}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary hover:bg-primary-hover text-primary-foreground text-xs font-semibold shrink-0 transition-colors"
              >
                {shareCopied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                {shareCopied ? "Copied" : "Copy"}
              </button>
            </div>

            <div className="flex items-center justify-between pt-2 border-t border-graphite text-xs">
              <button
                type="button"
                onClick={handleRevokeShare}
                className="text-red-400 hover:text-red-300 font-medium"
              >
                Revoke Link
              </button>
              <a
                href={shareModalUrl}
                target="_blank"
                rel="noreferrer"
                className="text-primary hover:underline font-medium"
              >
                Open Shared Page
              </a>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
