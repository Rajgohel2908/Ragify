"use client";

import React, { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Check, Copy } from "lucide-react";

interface CodeBlockProps {
  language?: string;
  code: string;
  tabLabel?: string;
}

export function CodeBlockGroup({ blocks }: { blocks: CodeBlockProps[] }) {
  const [activeTab, setActiveTab] = useState(0);
  const [copied, setCopied] = useState(false);

  const activeCode = blocks[activeTab]?.code || "";

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(activeCode);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // ignore clipboard error
    }
  };

  return (
    <div className="my-5 rounded-lg border border-graphite bg-card overflow-hidden text-sm">
      {/* Tab bar header */}
      <div className="flex items-center justify-between border-b border-graphite bg-slate px-3 py-1.5">
        <div role="tablist" aria-label="Code tabs" className="flex items-center space-x-1">
          {blocks.map((b, idx) => {
            const isSelected = idx === activeTab;
            const label = b.tabLabel || b.language || "Code";
            return (
              <button
                key={idx}
                role="tab"
                id={`code-tab-${idx}`}
                aria-selected={isSelected}
                aria-controls={`code-panel-${idx}`}
                tabIndex={isSelected ? 0 : -1}
                onClick={() => setActiveTab(idx)}
                onKeyDown={(e) => {
                  if (e.key === "ArrowRight") {
                    setActiveTab((idx + 1) % blocks.length);
                  } else if (e.key === "ArrowLeft") {
                    setActiveTab((idx - 1 + blocks.length) % blocks.length);
                  }
                }}
                className={`px-3 py-1 text-xs font-mono rounded transition-colors ${
                  isSelected
                    ? "bg-card text-primary font-medium border border-graphite"
                    : "text-muted hover:text-fg"
                }`}
              >
                {label}
              </button>
            );
          })}
        </div>

        {/* Copy button */}
        <button
          onClick={handleCopy}
          aria-label="Copy code to clipboard"
          className="flex items-center space-x-1.5 px-2.5 py-1 text-xs text-muted hover:text-fg rounded hover:bg-elevated transition-colors"
        >
          {copied ? (
            <>
              <Check className="w-3.5 h-3.5 text-primary" />
              <span className="text-primary" aria-live="polite">Copied</span>
            </>
          ) : (
            <>
              <Copy className="w-3.5 h-3.5" />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>

      {/* Code body */}
      <div
        role="tabpanel"
        id={`code-panel-${activeTab}`}
        aria-labelledby={`code-tab-${activeTab}`}
        className="p-4 overflow-x-auto font-mono text-xs text-fg leading-relaxed"
      >
        <pre>{activeCode}</pre>
      </div>
    </div>
  );
}

export default function DocsRenderer({ content }: { content: string }) {
  return (
    <div className="max-w-none space-y-4 text-fg text-sm leading-relaxed">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          h1: ({ children }) => (
            <h1 className="text-2xl font-bold tracking-tight text-fg mb-4 pb-2 border-b border-graphite">
              {children}
            </h1>
          ),
          h2: ({ children }) => {
            const text = String(children);
            const id = text
              .toLowerCase()
              .replace(/[^\w\s-]/g, "")
              .replace(/[\s_-]+/g, "-");
            return (
              <h2 id={id} className="text-lg font-semibold text-fg mt-8 mb-3 scroll-mt-20">
                {children}
              </h2>
            );
          },
          h3: ({ children }) => {
            const text = String(children);
            const id = text
              .toLowerCase()
              .replace(/[^\w\s-]/g, "")
              .replace(/[\s_-]+/g, "-");
            return (
              <h3 id={id} className="text-base font-medium text-fg mt-6 mb-2 scroll-mt-20">
                {children}
              </h3>
            );
          },
          p: ({ children }) => <p className="text-muted leading-relaxed mb-3">{children}</p>,
          ul: ({ children }) => <ul className="list-disc list-inside space-y-1 text-muted mb-4 ml-2">{children}</ul>,
          ol: ({ children }) => <ol className="list-decimal list-inside space-y-1 text-muted mb-4 ml-2">{children}</ol>,
          li: ({ children }) => <li className="text-muted leading-normal">{children}</li>,
          blockquote: ({ children }) => (
            <blockquote className="border-l-2 border-primary bg-slate p-3 text-xs text-fg rounded-r my-4">
              {children}
            </blockquote>
          ),
          table: ({ children }) => (
            <div className="overflow-x-auto my-5 rounded border border-graphite">
              <table className="w-full text-left text-xs text-muted">{children}</table>
            </div>
          ),
          thead: ({ children }) => <thead className="bg-slate text-fg border-b border-graphite">{children}</thead>,
          th: ({ children }) => <th className="px-3 py-2 font-medium">{children}</th>,
          td: ({ children }) => <td className="px-3 py-2 border-b border-graphite">{children}</td>,
          code: ({ className, children, ...props }) => {
            const match = /language-(\w+)/.exec(className || "");
            const isInline = !match;
            if (isInline) {
              return (
                <code className="bg-primary-soft text-primary font-mono px-1.5 py-0.5 rounded text-xs" {...props}>
                  {children}
                </code>
              );
            }

            const codeStr = String(children).replace(/\n$/, "");
            const lang = match[1] || "";
            let tabLabel = lang.toUpperCase();
            if (lang === "bash" || lang === "sh") tabLabel = "cURL";
            if (lang === "python" || lang === "py") tabLabel = "Python";
            if (lang === "typescript" || lang === "ts") tabLabel = "TypeScript";
            if (lang === "sql") tabLabel = "SQL";
            if (lang === "json") tabLabel = "JSON";

            return <CodeBlockGroup blocks={[{ language: lang, code: codeStr, tabLabel }]} />;
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}
