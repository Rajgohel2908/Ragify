"use client";

import React, { useState, useRef, useEffect } from "react";
import { useParams } from "next/navigation";
import { Send, Loader2, AlertCircle, Sparkles, BookOpen } from "lucide-react";
import ChatMarkdownRenderer from "@/components/ChatMarkdownRenderer";
import { RagifyMark } from "@/components/RagifyLogo";
import CitationDrawer, { CitationData } from "@/components/CitationDrawer";

interface Message {
  role: "user" | "assistant";
  content: string;
  citations?: Array<{ chunk_id: number; title?: string; score?: number }>;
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

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || loading) return;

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

      const data = await res.json();
      if (data.assistant?.name) {
        setAssistantName(data.assistant.name);
      }
      if (data.assistant?.description) {
        setDescription(data.assistant.description);
      }

      const fullAnswer =
        data.answer || "No grounded answer could be generated from available evidence.";
      const targetIdx = newMessages.length;

      if (streamTimerRef.current) clearInterval(streamTimerRef.current);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: "",
          citations: data.citations || [],
          model_used: data.model_used,
        },
      ]);
      setLoading(false);
      setStreamingIdx(targetIdx);

      let cursor = 0;
      const step = Math.max(8, Math.ceil(fullAnswer.length / 18));
      streamTimerRef.current = setInterval(() => {
        cursor = Math.min(fullAnswer.length, cursor + step);
        const slice = fullAnswer.slice(0, cursor);
        setMessages((prev) =>
          prev.map((m, i) => (i === targetIdx ? { ...m, content: slice } : m))
        );
        if (cursor >= fullAnswer.length) {
          if (streamTimerRef.current) {
            clearInterval(streamTimerRef.current);
            streamTimerRef.current = null;
          }
          setStreamingIdx(null);
        }
      }, 8);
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
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="w-9 h-9 rounded-lg bg-primary text-primary-foreground flex items-center justify-center hover:bg-primary-hover transition-colors disabled:opacity-40 disabled:cursor-not-allowed shrink-0"
          >
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
          </button>
        </form>
        <div className="max-w-3xl mx-auto flex items-center justify-center gap-1.5 mt-2">
          <RagifyMark size={14} className="opacity-70" />
          <p className="text-[11px] text-subtle">
            Powered by <span className="text-fg/90 font-medium">Ragify</span> &bull; Verified AI Assistant
          </p>
        </div>
      </footer>

      <CitationDrawer citation={activeCitation} onClose={() => setActiveCitation(null)} />
    </div>
  );
}
