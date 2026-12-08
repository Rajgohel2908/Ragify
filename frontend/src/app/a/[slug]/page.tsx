"use client";

import React, { useState, useRef, useEffect } from "react";
import { useParams } from "next/navigation";
import { Send, Loader2, AlertCircle, Sparkles, BookOpen, ThumbsUp, ThumbsDown, Square, HelpCircle } from "lucide-react";
import ChatMarkdownRenderer from "@/components/ChatMarkdownRenderer";
import { RagifyMark } from "@/components/RagifyLogo";
import CitationDrawer, { CitationData } from "@/components/CitationDrawer";

interface Message {
  role: "user" | "assistant";
  content: string;
  query_id?: number;
  citations?: Array<{ chunk_id: number; title?: string; score?: number }>;
  claim_grounding?: Array<{ sentence: string; supported: boolean }>;
  feedback?: "up" | "down";
  model_used?: string;
}

export default function HostedChatPage() {
  const params = useParams();
  const slug = (params?.slug as string) || "assistant";

  const [assistantName, setAssistantName] = useState<string>(slug);
  const [description, setDescription] = useState<string>("Grounded knowledge assistant");
  const [messages, setMessages] = useState<Message[]>([
    {
      role: "assistant",
      content: `Hello! I am your AI assistant for ${slug}. Ask me anything about our knowledge base.`,
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [streamingIdx, setStreamingIdx] = useState<number | null>(null);
  const [rateLimitBanner, setRateLimitBanner] = useState<string | null>(null);
  const [activeCitation, setActiveCitation] = useState<CitationData | null>(null);
  const [explainInfo, setExplainInfo] = useState<any | null>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const streamTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      if (streamTimerRef.current) clearInterval(streamTimerRef.current);
      if (abortRef.current) abortRef.current.abort();
    };
  }, []);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, loading]);

  const sendFeedback = async (idx: number, rating: "up" | "down") => {
    const m = messages[idx];
    setMessages((prev) => prev.map((item, i) => (i === idx ? { ...item, feedback: rating } : item)));
    try {
      await fetch("/api/v1/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query_id: m?.query_id ?? null,
          assistant_slug: slug,
          rating,
          reason: rating === "down" ? "inaccurate" : undefined,
        }),
      });
    } catch {
      // ignore
    }
  };

  const handleExplain = async (queryId?: number) => {
    if (!queryId) return;
    try {
      const res = await fetch(`/api/v1/hosted/${encodeURIComponent(slug)}/explain/${queryId}`);
      if (res.ok) setExplainInfo(await res.json());
    } catch {
      // ignore
    }
  };

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || loading || streamingIdx !== null) return;

    const userMsg = input.trim();
    setInput("");
    setRateLimitBanner(null);

    const newMessages: Message[] = [...messages, { role: "user", content: userMsg }];
    setMessages(newMessages);
    setLoading(true);

    try {
      if (abortRef.current) abortRef.current.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      const res = await fetch(`/api/v1/hosted/${encodeURIComponent(slug)}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: userMsg,
          history: newMessages.slice(-6).map((m) => ({ role: m.role, content: m.content })),
          stream: true,
        }),
        signal: controller.signal,
      });

      if (!res.ok) {
        if (res.status === 429) {
          setRateLimitBanner("Rate limit exceeded. Please wait a few moments before asking another question.");
          setMessages((prev) => [
            ...prev,
            {
              role: "assistant",
              content: "I have received too many requests in a short period. Please try again in 1 minute.",
            },
          ]);
        } else if (res.status === 404) {
          setMessages((prev) => [
            ...prev,
            {
              role: "assistant",
              content: `Assistant "${slug}" was not found or is currently private.`,
            },
          ]);
        } else {
          setMessages((prev) => [
            ...prev,
            {
              role: "assistant",
              content: "An unexpected error occurred while retrieving evidence. Please try again.",
            },
          ]);
        }
        setLoading(false);
        return;
      }

      const contentType = res.headers.get("content-type") || "";
      const targetIdx = newMessages.length;

      if (contentType.includes("text/event-stream") && res.body) {
        setMessages((prev) => [...prev, { role: "assistant", content: "", citations: [] }]);
        setLoading(false);
        setStreamingIdx(targetIdx);

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let accText = "";

        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() || "";
          for (const line of lines) {
            if (!line.startsWith("data: ")) continue;
            const raw = line.slice(6).trim();
            if (!raw || raw === "[DONE]") continue;
            try {
              const evt = JSON.parse(raw);
              if (evt.delta) {
                accText += evt.delta;
                const snap = accText;
                setMessages((prev) => prev.map((m, i) => (i === targetIdx ? { ...m, content: snap } : m)));
              } else if (evt.status !== undefined || evt.citations !== undefined) {
                if (evt.assistant?.name) setAssistantName(evt.assistant.name);
                if (evt.assistant?.description) setDescription(evt.assistant.description);
                const finalText = accText || "No grounded answer could be generated from available evidence.";
                setMessages((prev) =>
                  prev.map((m, i) =>
                    i === targetIdx
                      ? {
                          ...m,
                          content: finalText,
                          query_id: evt.query_id,
                          citations: evt.citations || [],
                          claim_grounding: evt.claim_grounding || [],
                          model_used: evt.model_used,
                        }
                      : m
                  )
                );
              }
            } catch {
              // ignore malformed SSE line
            }
          }
        }
        setStreamingIdx(null);
      } else {
        const data = await res.json();
        if (data.assistant?.name) setAssistantName(data.assistant.name);
        if (data.assistant?.description) setDescription(data.assistant.description);
        const fullAnswer = data.answer || "No grounded answer could be generated from available evidence.";
        setMessages((prev) => [
          ...prev,
          {
            role: "assistant",
            content: fullAnswer,
            query_id: data.query_id,
            citations: data.citations || [],
            claim_grounding: data.claim_grounding || [],
            model_used: data.model_used,
          },
        ]);
        setLoading(false);
      }
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: "Network error communicating with the chat endpoint.",
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-obsidian text-fg flex flex-col font-sans">
      {/* Header */}
      <header className="h-14 border-b border-graphite bg-carbon px-4 flex items-center justify-between sticky top-0 z-20">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-slate border border-graphite flex items-center justify-center">
            <RagifyMark size={20} className="shrink-0" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-sm font-heading font-semibold text-fg tracking-tight">
                {assistantName}
              </h1>
              <span className="px-1.5 py-0.5 rounded text-[10px] bg-graphite text-muted font-mono">
                /{slug}
              </span>
            </div>
            <p className="text-[11px] text-subtle truncate max-w-xs sm:max-w-md">
              {description}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 px-2 py-1 rounded-full text-[10px] font-medium bg-primary/10 text-primary border border-primary/20">
            <span className="w-1.5 h-1.5 rounded-full bg-primary animate-pulse" />
            Active
          </span>
        </div>
      </header>

      {/* Rate limit banner */}
      {rateLimitBanner && (
        <div className="bg-amber-950/40 border-b border-amber-800/50 px-4 py-2.5 flex items-center gap-2 text-xs text-amber-300">
          <AlertCircle className="w-4 h-4 shrink-0 text-amber-400" />
          <span>{rateLimitBanner}</span>
        </div>
      )}

      {/* Chat Messages */}
      <main className="flex-1 max-w-3xl w-full mx-auto p-4 sm:p-6 overflow-y-auto space-y-4">
        {messages.map((msg, idx) => (
          <div
            key={idx}
            className={`flex flex-col ${
              msg.role === "user" ? "items-end" : "items-start"
            }`}
          >
            <div
              className={`max-w-[85%] sm:max-w-[75%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                msg.role === "user"
                  ? "bg-primary text-primary-foreground font-medium rounded-br-sm"
                  : "bg-carbon border border-graphite text-fg rounded-bl-sm"
              }`}
            >
              {msg.role === "assistant" ? (
                <div>
                  <ChatMarkdownRenderer content={msg.content} />
                  {streamingIdx === idx && (
                    <span className="inline-block w-1.5 h-4 ml-0.5 align-middle bg-primary animate-pulse rounded-sm" />
                  )}
                </div>
              ) : (
                <div className="whitespace-pre-wrap">{msg.content}</div>
              )}

              {/* Citations block for assistant responses */}
              {msg.citations && msg.citations.length > 0 && streamingIdx !== idx && (
                <div className="mt-3 pt-3 border-t border-graphite flex flex-wrap gap-1.5">
                  <span className="text-[10px] text-muted flex items-center gap-1 font-mono uppercase tracking-wider">
                    <BookOpen className="w-3 h-3 text-primary" /> Citations:
                  </span>
                  {msg.citations.map((c, cIdx) => (
                    <button
                      key={cIdx}
                      type="button"
                      onClick={() => setActiveCitation(c)}
                      className="px-2 py-0.5 rounded bg-slate hover:bg-graphite border border-graphite hover:border-primary/50 text-[10px] text-primary font-mono transition-colors cursor-pointer"
                      title="Click to inspect source evidence"
                    >
                      [{c.chunk_id}] {c.title ? c.title.slice(0, 24) : "Source chunk"}
                    </button>
                  ))}
                </div>
              )}

              {/* Feedback & Explain controls */}
              {msg.role === "assistant" && idx > 0 && streamingIdx !== idx && (
                <div className="mt-2 pt-2 border-t border-graphite/50 flex items-center justify-between gap-2 text-[11px] text-subtle">
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => sendFeedback(idx, "up")}
                      className={`p-1 rounded hover:bg-slate ${msg.feedback === "up" ? "text-primary" : ""}`}
                      title="Helpful answer"
                    >
                      <ThumbsUp className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => sendFeedback(idx, "down")}
                      className={`p-1 rounded hover:bg-slate ${msg.feedback === "down" ? "text-red-400" : ""}`}
                      title="Inaccurate or wrong citation"
                    >
                      <ThumbsDown className="w-3.5 h-3.5" />
                    </button>
                    {msg.claim_grounding && msg.claim_grounding.some((g) => !g.supported) && (
                      <span className="text-[10px] text-amber-400 ml-1">Partial grounding</span>
                    )}
                  </div>
                  {msg.query_id && (
                    <button
                      type="button"
                      onClick={() => handleExplain(msg.query_id)}
                      className="inline-flex items-center gap-1 text-[10px] text-muted hover:text-primary"
                    >
                      <HelpCircle className="w-3 h-3" /> Explain
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
        ))}

        {loading && (
          <div className="flex items-center gap-2 text-xs text-muted bg-carbon border border-graphite rounded-xl px-4 py-2.5 w-fit">
            <Loader2 className="w-3.5 h-3.5 animate-spin text-primary" />
            <span>Searching documents &amp; generating answer...</span>
          </div>
        )}

        <div ref={messagesEndRef} />
      </main>

      {/* Input Bar */}
      <footer className="border-t border-graphite bg-carbon p-4 sticky bottom-0">
        <form
          onSubmit={handleSend}
          className="max-w-3xl mx-auto flex items-center gap-2 bg-slate border border-graphite rounded-xl p-1.5 focus-within:border-primary/60 transition-colors"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask a question..."
            className="flex-1 bg-transparent px-3 py-1.5 text-sm text-fg placeholder-faint focus:outline-none"
            disabled={loading}
          />
          {(loading || streamingIdx !== null) ? (
            <button
              type="button"
              onClick={() => {
                if (abortRef.current) abortRef.current.abort();
                setLoading(false);
                setStreamingIdx(null);
              }}
              className="w-9 h-9 rounded-lg bg-red-500/20 text-red-400 border border-red-500/40 flex items-center justify-center hover:bg-red-500/30 transition-colors shrink-0"
              title="Stop generating"
            >
              <Square className="w-3.5 h-3.5" />
            </button>
          ) : (
            <button
              type="submit"
              disabled={!input.trim()}
              className="w-9 h-9 rounded-lg bg-primary text-primary-foreground flex items-center justify-center hover:bg-primary-hover transition-colors disabled:opacity-40 disabled:cursor-not-allowed shrink-0"
            >
              <Send className="w-4 h-4" />
            </button>
          )}
        </form>
        <div className="max-w-3xl mx-auto flex items-center justify-center gap-1.5 mt-2">
          <RagifyMark size={14} className="opacity-70" />
          <p className="text-[11px] text-subtle">
            Powered by <span className="text-fg/90 font-medium">Ragify</span> &bull; Verified AI Assistant
          </p>
        </div>
      </footer>

      <CitationDrawer citation={activeCitation} onClose={() => setActiveCitation(null)} />
      {explainInfo && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4" onClick={() => setExplainInfo(null)}>
          <div className="bg-carbon border border-graphite rounded-2xl max-w-lg w-full p-5 space-y-3 text-xs" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between border-b border-graphite pb-2">
              <h3 className="font-heading font-semibold text-fg">How this answer was grounded</h3>
              <button type="button" onClick={() => setExplainInfo(null)} className="text-muted hover:text-fg">Close</button>
            </div>
            <div className="text-muted">Route: <span className="text-fg font-mono">{explainInfo.route || "rag"}</span> &bull; Type: <span className="text-fg font-mono">{explainInfo.answer_type}</span></div>
            <div className="space-y-2 max-h-60 overflow-y-auto">
              {(explainInfo.evidence || []).map((ev: any, i: number) => (
                <div key={i} className="p-2.5 rounded-xl bg-slate border border-graphite space-y-1">
                  <div className="font-mono text-primary">{ev.source_name}{ev.page_number ? ` (p.${ev.page_number})` : ""} &bull; score {ev.score}</div>
                  <div className="text-fg/80">{ev.excerpt}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
