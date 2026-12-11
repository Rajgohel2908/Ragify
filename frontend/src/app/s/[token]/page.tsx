"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { AlertCircle, Check, Copy, Loader2, MessageSquare } from "lucide-react";
import ChatMarkdownRenderer from "@/components/ChatMarkdownRenderer";
import RagifyLogo from "@/components/RagifyLogo";

interface SharedMessage {
  role: "user" | "assistant";
  content: string;
  citations?: Array<{ chunk_id?: number; title?: string; score?: number }>;
  created_at?: string;
}

export default function SharedChatPage() {
  const params = useParams();
  const token = (params?.token as string) || "";

  const [title, setTitle] = useState("Shared Chat");
  const [createdAt, setCreatedAt] = useState<string | null>(null);
  const [messages, setMessages] = useState<SharedMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!token) return;
    setLoading(true);
    fetch(`/api/workspace-chat/shared/${encodeURIComponent(token)}`)
      .then(async (res) => {
        if (!res.ok) {
          const data = await res.json().catch(() => ({}));
          throw new Error(data.detail || "Shared chat link not found or expired.");
        }
        return res.json();
      })
      .then((data) => {
        setTitle(data.title || "Shared Chat");
        setCreatedAt(data.created_at || null);
        setMessages(data.messages || []);
      })
      .catch((err: any) => {
        setError(err?.message || "Failed to load shared chat.");
      })
      .finally(() => setLoading(false));
  }, [token]);

  const handleCopy = () => {
    navigator.clipboard.writeText(window.location.href);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="min-h-screen bg-obsidian text-fg flex flex-col">
      <header className="h-14 border-b border-graphite bg-carbon/80 backdrop-blur px-4 sm:px-6 flex items-center justify-between sticky top-0 z-20">
        <Link href="/" className="flex items-center gap-2.5">
          <RagifyLogo size="sm" iconSize={26} />
          <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-primary/15 border border-primary/30 text-primary">
            Shared Chat
          </span>
        </Link>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate border border-graphite hover:border-primary/40 text-xs text-fg transition-colors"
          >
            {copied ? <Check className="w-3.5 h-3.5 text-emerald" /> : <Copy className="w-3.5 h-3.5 text-primary" />}
            {copied ? "Copied" : "Copy Link"}
          </button>
          <Link
            href="/ask"
            className="px-3 py-1.5 rounded-xl bg-primary hover:bg-primary-hover text-primary-foreground text-xs font-semibold transition-colors"
          >
            Open Ragify
          </Link>
        </div>
      </header>

      <main className="flex-1 max-w-3xl w-full mx-auto px-4 py-8 space-y-6">
        {loading ? (
          <div className="py-20 flex flex-col items-center gap-3 text-xs font-mono text-muted">
            <Loader2 className="w-6 h-6 animate-spin text-primary" />
            Loading shared conversation...
          </div>
        ) : error ? (
          <div className="bg-carbon border border-graphite rounded-2xl p-8 text-center space-y-3">
            <AlertCircle className="w-8 h-8 text-red-400 mx-auto" />
            <h1 className="font-heading font-semibold text-base text-fg">Link Unavailable</h1>
            <p className="text-xs text-muted">{error}</p>
          </div>
        ) : (
          <>
            <div className="border-b border-graphite pb-4 space-y-1">
              <h1 className="font-heading font-bold text-xl text-fg flex items-center gap-2">
                <MessageSquare className="w-5 h-5 text-primary shrink-0" />
                <span>{title}</span>
              </h1>
              {createdAt && (
                <p className="text-[11px] font-mono text-subtle">
                  Shared snapshot · {new Date(createdAt).toLocaleString()}
                </p>
              )}
            </div>

            <div className="space-y-4">
              {messages.map((m, idx) => (
                <div
                  key={idx}
                  className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  <div
                    className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm ${
                      m.role === "user"
                        ? "bg-primary text-primary-foreground"
                        : "bg-carbon border border-graphite text-fg"
                    }`}
                  >
                    {m.role === "user" ? (
                      <p className="whitespace-pre-wrap">{m.content}</p>
                    ) : (
                      <div className="space-y-2">
                        <ChatMarkdownRenderer content={m.content} />
                        {m.citations && m.citations.length > 0 && (
                          <div className="pt-2 border-t border-graphite/60 flex flex-wrap gap-1.5">
                            {m.citations.map((c, ci) => (
                              <span
                                key={ci}
                                className="px-2 py-0.5 rounded bg-slate border border-graphite text-[10px] font-mono text-muted"
                              >
                                {c.title || `Source #${c.chunk_id ?? ci + 1}`}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </>
        )}
      </main>
    </div>
  );
}
