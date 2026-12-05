"use client";

import React, { useState, useEffect, useRef, useMemo } from "react";
import Link from "next/link";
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
} from "lucide-react";
import { authFetch } from "@/lib/auth";
import ChatMarkdownRenderer from "@/components/ChatMarkdownRenderer";
import CitationDrawer, { CitationData } from "@/components/CitationDrawer";

interface ThreadSummary {
  id: number;
  title: string;
  scope_mode: "all" | "space" | "sources";
  space_id?: number | null;
  source_ids: number[];
  message_count: number;
  created_at?: string;
  updated_at?: string;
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
  // Threads & Active Thread
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ThreadMessage[]>([]);
  const [loadingThreads, setLoadingThreads] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);

  // Workspace Resources (Spaces & Sources)
  const [spaces, setSpaces] = useState<SpaceOption[]>([]);
  const [sources, setSources] = useState<SourceOption[]>([]);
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
  const [copiedMsgId, setCopiedMsgId] = useState<number | null>(null);
  const [activeCitation, setActiveCitation] = useState<CitationData | null>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  // Initial load: threads + spaces + sources
  const loadInitialData = async () => {
    try {
      setLoadingThreads(true);
      const [tRes, spRes, srcRes] = await Promise.all([
        authFetch("/api/workspace-chat/threads"),
        authFetch("/api/spaces"),
        authFetch("/api/sources"),
      ]);
      if (spRes.ok) {
        const spData = await spRes.json();
        setSpaces(Array.isArray(spData) ? spData : []);
      }
      if (srcRes.ok) {
        const srcData = await srcRes.json();
        setSources(Array.isArray(srcData) ? srcData : []);
      }
      if (tRes.ok) {
        const tData: ThreadSummary[] = await tRes.json();
        setThreads(Array.isArray(tData) ? tData : []);
        if (Array.isArray(tData) && tData.length > 0) {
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
      }
    } catch {
      setMessages([]);
    } finally {
      setLoadingMessages(false);
    }
  };

  const handleNewChat = async () => {
    setActiveThreadId(null);
    setMessages([]);
    setScopeMode("all");
    setSelectedSpaceId(null);
    setSelectedSourceIds([]);
    setInput("");
    if (typeof window !== "undefined" && window.innerWidth < 768) {
      setSidebarOpen(false);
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

      const msgRes = await authFetch(`/api/workspace-chat/threads/${threadId}/messages`, {
        method: "POST",
        body: JSON.stringify({ message: text }),
      });

      if (!msgRes.ok) {
        throw new Error("Failed to get response");
      }

      const data = await msgRes.json();
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== tempUserId),
        data.user_message,
        data.assistant_message,
      ]);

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

  const copyMessage = (id: number, text: string) => {
    navigator.clipboard.writeText(text);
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
                  ? "bg-[#C8F432]/12 border border-[#C8F432]/30 text-white"
                  : "text-[#A1A1AA] hover:bg-[#131316] hover:text-white border border-transparent"
              }`}
            >
              <div className="flex items-center gap-2 min-w-0 flex-1">
                <MessageSquare className={`w-3.5 h-3.5 shrink-0 ${active ? "text-[#C8F432]" : "text-muted"}`} />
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
                    className="w-full bg-[#09090B] border border-[#C8F432] rounded px-1.5 py-0.5 text-xs text-white focus:outline-none"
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
                    className="p-1 rounded text-muted hover:text-white hover:bg-[#1E1E22]"
                    title="Rename"
                  >
                    <Edit3 className="w-3 h-3" />
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDeleteThread(t.id)}
                    className="p-1 rounded text-muted hover:text-crimson hover:bg-[#1E1E22]"
                    title="Delete"
                  >
                    <Trash2 className="w-3 h-3" />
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
    <div className="h-[calc(100dvh-5.25rem)] md:h-[calc(100vh-5.5rem)] max-w-7xl mx-auto flex rounded-2xl border border-[#1E1E22] bg-[#080808] overflow-hidden shadow-2xl relative">
      {/* Mobile Backdrop for History Drawer */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/70 backdrop-blur-sm z-30 md:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Left History Sidebar (Slide-over drawer on mobile, inline on desktop) */}
      {sidebarOpen && (
        <aside className="fixed md:static inset-y-0 left-0 z-40 w-72 max-w-[85vw] border-r border-[#1E1E22] bg-[#0B0B0D] flex flex-col shrink-0 shadow-2xl md:shadow-none">
          <div className="p-3 border-b border-[#1E1E22] space-y-2.5">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleNewChat}
                className="flex-1 flex items-center justify-center gap-2 px-3 py-2 rounded-xl bg-[#C8F432] text-black font-semibold text-xs hover:bg-[#b5e025] transition-colors cursor-pointer shadow-[0_0_15px_rgba(200,244,50,0.12)]"
              >
                <Plus className="w-4 h-4" />
                New Chat
              </button>
              <button
                type="button"
                onClick={() => setSidebarOpen(false)}
                className="md:hidden p-2 rounded-xl bg-[#131316] border border-[#1E1E22] text-muted hover:text-white"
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
                className="w-full pl-8 pr-2.5 py-1.5 rounded-lg bg-[#131316] border border-[#1E1E22] text-xs text-white placeholder-[#52525B] focus:outline-none focus:border-[#C8F432]/50"
              />
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-2 space-y-2">
            {loadingThreads ? (
              <div className="py-10 flex flex-col items-center gap-2 text-xs text-muted">
                <Loader2 className="w-4 h-4 animate-spin text-[#C8F432]" />
                <span>Loading history...</span>
              </div>
            ) : threads.length === 0 ? (
              <div className="py-10 px-3 text-center text-xs text-muted space-y-1">
                <p>No saved chats yet.</p>
                <p className="text-[11px] text-[#52525B]">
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
      <div className="flex-1 flex flex-col min-w-0 bg-[#080808]">
        {/* Top Chat Header */}
        <header className="h-14 px-3 sm:px-4 border-b border-[#1E1E22] bg-[#0E0E10] flex items-center justify-between gap-2 sm:gap-3 shrink-0">
          <div className="flex items-center gap-2 sm:gap-2.5 min-w-0 flex-1">
            <button
              type="button"
              onClick={() => setSidebarOpen((p) => !p)}
              className="p-1.5 rounded-lg bg-[#131316] border border-[#1E1E22] text-muted hover:text-white transition-colors cursor-pointer shrink-0"
              title="Toggle Chat History"
            >
              <PanelLeft className="w-4 h-4" />
            </button>
            <div className="min-w-0">
              <h1 className="text-sm font-heading font-semibold text-white truncate">
                {activeThreadId
                  ? threads.find((t) => t.id === activeThreadId)?.title || "Workspace Chat"
                  : "New Workspace Chat"}
              </h1>
              <p className="hidden sm:block text-[11px] text-muted truncate">
                Chat directly with your uploaded knowledge base
              </p>
            </div>
          </div>

          {/* Scope Picker Button */}
          <div className="relative shrink-0">
            <button
              type="button"
              onClick={() => setScopePickerOpen((p) => !p)}
              className="inline-flex items-center gap-1.5 sm:gap-2 px-2.5 sm:px-3 py-1.5 rounded-xl bg-[#131316] border border-[#1E1E22] hover:border-[#C8F432]/50 text-xs text-white transition-colors cursor-pointer"
            >
              {scopeMode === "space" ? (
                <Folder className="w-3.5 h-3.5 text-[#C8F432] shrink-0" />
              ) : scopeMode === "sources" ? (
                <FileText className="w-3.5 h-3.5 text-electric shrink-0" />
              ) : (
                <Globe className="w-3.5 h-3.5 text-[#C8F432] shrink-0" />
              )}
              <span className="max-w-[110px] sm:max-w-[200px] truncate">{activeScopeLabel}</span>
            </button>

            {scopePickerOpen && (
              <div className="absolute right-0 mt-2 w-[calc(100vw-2rem)] sm:w-72 max-w-xs rounded-2xl bg-[#0E0E10] border border-[#27272A] shadow-2xl p-3 z-30 space-y-3 text-xs">
                <div className="flex items-center justify-between pb-2 border-b border-[#1E1E22]">
                  <span className="font-heading font-semibold text-white">Knowledge Scope</span>
                  <button
                    type="button"
                    onClick={() => setScopePickerOpen(false)}
                    className="text-muted hover:text-white"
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
                      ? "bg-[#C8F432]/10 border-[#C8F432]/40 text-white"
                      : "bg-[#131316] border-[#1E1E22] text-muted hover:text-white"
                  }`}
                >
                  <div className="flex items-center gap-2">
                    <Globe className="w-3.5 h-3.5 text-[#C8F432]" />
                    <span>All Workspace Documents ({sources.length})</span>
                  </div>
                  {scopeMode === "all" && <Check className="w-3.5 h-3.5 text-[#C8F432]" />}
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
                                ? "bg-[#C8F432]/10 text-[#C8F432] font-medium"
                                : "text-muted hover:bg-[#131316] hover:text-white"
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
                  <div className="space-y-1 pt-1 border-t border-[#1E1E22]">
                    <div className="text-[10px] font-mono uppercase tracking-wider text-muted px-1">
                      Or Select Specific Files
                    </div>
                    <div className="max-h-32 overflow-y-auto space-y-1">
                      {sources.map((src) => {
                        const checked = scopeMode === "sources" && selectedSourceIds.includes(src.id);
                        return (
                          <label
                            key={src.id}
                            className="flex items-center gap-2 px-2 py-1 rounded hover:bg-[#131316] cursor-pointer text-muted hover:text-white"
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
                              className="accent-[#C8F432]"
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
        </header>

        {/* Messages Canvas */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-6">
          <div className="max-w-3xl mx-auto space-y-5">
            {loadingMessages ? (
              <div className="py-16 flex flex-col items-center gap-2 text-xs text-muted">
                <Loader2 className="w-5 h-5 animate-spin text-[#C8F432]" />
                <span>Loading conversation...</span>
              </div>
            ) : messages.length === 0 ? (
              <div className="py-10 sm:py-16 text-center space-y-6">
                <div className="w-12 h-12 rounded-2xl bg-[#C8F432]/10 border border-[#C8F432]/30 flex items-center justify-center text-[#C8F432] mx-auto">
                  <Sparkles className="w-6 h-6" />
                </div>
                <div className="space-y-1.5">
                  <h2 className="text-xl font-heading font-bold text-white">
                    Ask anything across your documents
                  </h2>
                  <p className="text-xs text-muted max-w-md mx-auto leading-relaxed">
                    Your conversations are saved automatically so you can continue anytime with full context, verified citations, and visual diagrams.
                  </p>
                </div>

                {sources.length === 0 ? (
                  <Link
                    href="/sources"
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#C8F432] text-black font-semibold text-xs hover:bg-[#b5e025]"
                  >
                    <Upload className="w-4 h-4" />
                    Upload Your First Document
                  </Link>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 max-w-xl mx-auto text-left">
                    {STARTER_PROMPTS.map((promptText, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => handleSend(promptText)}
                        className="p-3 rounded-xl bg-[#0E0E10] border border-[#1E1E22] hover:border-[#C8F432]/40 text-xs text-[#D4D4D8] hover:text-white transition-all text-left cursor-pointer"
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
                    className={`max-w-[88%] sm:max-w-[80%] rounded-2xl px-4 py-3 text-sm ${
                      msg.role === "user"
                        ? "bg-[#C8F432] text-black font-medium rounded-br-sm"
                        : "bg-[#0E0E10] border border-[#1E1E22] text-[#FAFAFA] rounded-bl-sm"
                    }`}
                  >
                    {msg.role === "assistant" ? (
                      <ChatMarkdownRenderer content={msg.content} />
                    ) : (
                      <div className="whitespace-pre-wrap">{msg.content}</div>
                    )}

                    {/* Citations & Copy Footer */}
                    {msg.role === "assistant" && (
                      <div className="mt-3 pt-2.5 border-t border-[#1E1E22] flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {msg.citations && msg.citations.length > 0 && (
                            <>
                              <span className="text-[10px] text-muted flex items-center gap-1 font-mono uppercase tracking-wider">
                                <BookOpen className="w-3 h-3 text-[#C8F432]" /> Sources:
                              </span>
                              {msg.citations.map((c, cIdx) => (
                                <button
                                  key={cIdx}
                                  type="button"
                                  onClick={() => setActiveCitation(c)}
                                  className="px-2 py-0.5 rounded bg-[#131316] hover:bg-[#1E1E22] border border-[#1E1E22] hover:border-[#C8F432]/50 text-[10px] text-[#C8F432] font-mono transition-colors cursor-pointer"
                                  title="Click to inspect source paragraph"
                                >
                                  [{c.chunk_id}] {(c.source_name || c.title || "Source").slice(0, 22)}
                                </button>
                              ))}
                            </>
                          )}
                        </div>

                        <button
                          type="button"
                          onClick={() => copyMessage(msg.id, msg.content)}
                          className="text-[10px] font-mono text-muted hover:text-white inline-flex items-center gap-1 cursor-pointer ml-auto"
                        >
                          {copiedMsgId === msg.id ? <Check className="w-3 h-3 text-[#C8F432]" /> : <Copy className="w-3 h-3" />}
                          {copiedMsgId === msg.id ? "Copied" : "Copy"}
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              ))
            )}

            {sending && (
              <div className="flex items-center gap-2 text-xs text-muted bg-[#0E0E10] border border-[#1E1E22] rounded-xl px-4 py-2.5 w-fit">
                <Loader2 className="w-3.5 h-3.5 animate-spin text-[#C8F432]" />
                <span>Searching {activeScopeLabel} &amp; synthesizing answer...</span>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>
        </div>

        {/* Sticky Bottom Composer */}
        <div className="p-3 sm:p-4 border-t border-[#1E1E22] bg-[#0E0E10] shrink-0">
          <div className="max-w-3xl mx-auto">
            <div className="flex items-end gap-2 bg-[#131316] border border-[#1E1E22] rounded-2xl p-2 focus-within:border-[#C8F432]/60 transition-colors">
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
                className="flex-1 bg-transparent px-2.5 py-1.5 text-sm text-white placeholder-[#52525B] focus:outline-none resize-none max-h-36"
              />
              <button
                type="button"
                onClick={() => handleSend()}
                disabled={sending || !input.trim()}
                className="w-9 h-9 rounded-xl bg-[#C8F432] text-black flex items-center justify-center hover:bg-[#b5e025] transition-colors disabled:opacity-40 disabled:cursor-not-allowed shrink-0 cursor-pointer"
              >
                {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              </button>
            </div>
            <div className="mt-1.5 flex items-center justify-between px-1 text-[10px] font-mono text-muted">
              <span className="hidden sm:inline">Press Enter to send &bull; Shift+Enter for new line</span>
              <span>Tap any [chunk] badge to inspect evidence</span>
            </div>
          </div>
        </div>
      </div>

      {/* Clickable Citation Inspector Drawer */}
      <CitationDrawer citation={activeCitation} onClose={() => setActiveCitation(null)} />
    </div>
  );
}
