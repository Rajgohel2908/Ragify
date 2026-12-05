"use client";

import React, { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { GitBranch, Code2, Copy, Check } from "lucide-react";
import MermaidRenderer from "./MermaidRenderer";

function MermaidArtifactCard({ code }: { code: string }) {
  const [showSource, setShowSource] = useState(false);
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="my-3 rounded-xl border border-[#27272A] bg-[#09090B] overflow-hidden shadow-sm">
      <div className="flex items-center justify-between px-3 py-2 bg-[#131316] border-b border-[#27272A]">
        <div className="flex items-center gap-1.5 text-[11px] font-mono text-[#C8F432]">
          <GitBranch className="w-3.5 h-3.5" />
          <span>Visual Diagram</span>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowSource((prev) => !prev)}
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#18181B] border border-[#27272A] text-[10px] font-mono text-[#A1A1AA] hover:text-white transition-colors cursor-pointer"
          >
            <Code2 className="w-3 h-3" />
            {showSource ? "View Diagram" : "View Code"}
          </button>
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#18181B] border border-[#27272A] text-[10px] font-mono text-[#A1A1AA] hover:text-white transition-colors cursor-pointer"
          >
            {copied ? <Check className="w-3 h-3 text-[#C8F432]" /> : <Copy className="w-3 h-3" />}
            {copied ? "Copied" : "Copy"}
          </button>
        </div>
      </div>

      <div className="p-2">
        {showSource ? (
          <pre className="p-3 text-[11px] font-mono text-[#E4E4E7] overflow-x-auto whitespace-pre">
            {code}
          </pre>
        ) : (
          <MermaidRenderer chart={code} />
        )}
      </div>
    </div>
  );
}

export default function ChatMarkdownRenderer({ content }: { content: string }) {
  return (
    <div className="space-y-2.5 text-sm leading-relaxed text-[#FAFAFA] break-words">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          h1: ({ children }) => (
            <h1 className="text-base font-heading font-bold text-white mt-3 mb-1.5">
              {children}
            </h1>
          ),
          h2: ({ children }) => (
            <h2 className="text-sm font-heading font-bold text-white mt-3 mb-1">
              {children}
            </h2>
          ),
          h3: ({ children }) => (
            <h3 className="text-xs font-heading font-semibold uppercase tracking-wide text-[#C8F432] mt-2.5 mb-1">
              {children}
            </h3>
          ),
          p: ({ children }) => <p className="leading-relaxed">{children}</p>,
          ul: ({ children }) => (
            <ul className="list-disc pl-5 space-y-1 text-[#E4E4E7]">{children}</ul>
          ),
          ol: ({ children }) => (
            <ol className="list-decimal pl-5 space-y-1 text-[#E4E4E7]">{children}</ol>
          ),
          li: ({ children }) => <li className="leading-relaxed">{children}</li>,
          strong: ({ children }) => (
            <strong className="font-semibold text-white">{children}</strong>
          ),
          blockquote: ({ children }) => (
            <blockquote className="border-l-2 border-[#C8F432]/60 pl-3 py-0.5 text-[#A1A1AA] italic my-2">
              {children}
            </blockquote>
          ),
          table: ({ children }) => (
            <div className="overflow-x-auto my-2 rounded-lg border border-[#27272A]">
              <table className="min-w-full text-xs border-collapse">{children}</table>
            </div>
          ),
          thead: ({ children }) => (
            <thead className="bg-[#131316] text-[#A1A1AA] font-mono text-[11px]">
              {children}
            </thead>
          ),
          th: ({ children }) => (
            <th className="px-3 py-2 text-left border-b border-[#27272A] font-semibold">
              {children}
            </th>
          ),
          td: ({ children }) => (
            <td className="px-3 py-2 border-b border-[#1E1E22] text-[#E4E4E7]">
              {children}
            </td>
          ),
          code: ({ className, children, ...props }) => {
            const match = /language-(\w+)/.exec(className || "");
            const lang = match ? match[1].toLowerCase() : "";
            const codeText = String(children).replace(/\n$/, "");

            if (lang === "mermaid") {
              return <MermaidArtifactCard code={codeText} />;
            }

            const isBlock = Boolean(match) || codeText.includes("\n");
            if (isBlock) {
              return (
                <pre className="my-2 p-3 rounded-xl bg-[#09090B] border border-[#27272A] overflow-x-auto text-xs font-mono text-[#E4E4E7]">
                  <code className={className} {...props}>
                    {codeText}
                  </code>
                </pre>
              );
            }

            return (
              <code
                className="px-1.5 py-0.5 rounded bg-[#18181B] border border-[#27272A] text-[12px] font-mono text-[#C8F432]"
                {...props}
              >
                {children}
              </code>
            );
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}
