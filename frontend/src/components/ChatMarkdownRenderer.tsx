"use client";

import React, { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { GitBranch, Code2, Copy, Check, ZoomIn, ZoomOut, RotateCcw, Download, Maximize2, X } from "lucide-react";
import MermaidRenderer from "./MermaidRenderer";
import { useTheme } from "@/components/ThemeProvider";

function exportMermaidSvgAsPng(svgEl: SVGSVGElement | null, isDark: boolean) {
  if (!svgEl) return;
  const cloned = svgEl.cloneNode(true) as SVGSVGElement;
  const vb = svgEl.viewBox?.baseVal;
  const rect = svgEl.getBoundingClientRect();
  const width = Math.max(100, Math.round((vb && vb.width > 0 ? vb.width : rect.width) || 800));
  const height = Math.max(80, Math.round((vb && vb.height > 0 ? vb.height : rect.height) || 500));

  cloned.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  cloned.setAttribute("width", String(width));
  cloned.setAttribute("height", String(height));
  if (!cloned.getAttribute("viewBox")) {
    cloned.setAttribute("viewBox", `0 0 ${width} ${height}`);
  }

  const serializer = new XMLSerializer();
  const svgString = serializer.serializeToString(cloned);
  const svgDataUrl = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svgString);

  const img = new Image();
  img.onload = () => {
    const scale = 2;
    const canvas = document.createElement("canvas");
    canvas.width = width * scale;
    canvas.height = height * scale;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.fillStyle = isDark ? "#090909" : "#FFFFFF";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.scale(scale, scale);
    ctx.drawImage(img, 0, 0, width, height);
    canvas.toBlob((blob) => {
      if (!blob) return;
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `ragify-diagram-${Date.now()}.png`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    }, "image/png");
  };
  img.onerror = () => {
    // Fallback to clean SVG download if PNG rasterization fails
    const a = document.createElement("a");
    a.href = svgDataUrl;
    a.download = `ragify-diagram-${Date.now()}.svg`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  };
  img.src = svgDataUrl;
}

function MermaidArtifactCard({ code }: { code: string }) {
  const { resolvedTheme } = useTheme();
  const [showSource, setShowSource] = useState(false);
  const [copied, setCopied] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [expanded, setExpanded] = useState(false);
  const svgRef = React.useRef<SVGSVGElement | null>(null);

  const handleCopy = () => {
    navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const handleZoomOut = () => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))));
  const handleZoomIn = () => setZoom((z) => Math.min(2.5, Number((z + 0.25).toFixed(2))));
  const handleZoomReset = () => setZoom(1);
  const handleDownload = () => exportMermaidSvgAsPng(svgRef.current, resolvedTheme === "dark");

  return (
    <>
      <div className="my-3 rounded-xl border border-steel bg-obsidian overflow-hidden shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 bg-slate border-b border-steel">
          <div className="flex items-center gap-1.5 text-[11px] font-mono text-primary">
            <GitBranch className="w-3.5 h-3.5" />
            <span>Visual Diagram</span>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {!showSource && (
              <>
                <button
                  type="button"
                  onClick={handleZoomOut}
                  title="Zoom out"
                  className="inline-flex items-center px-1.5 py-0.5 rounded bg-elevated border border-steel text-[10px] font-mono text-muted hover:text-fg transition-colors cursor-pointer"
                >
                  <ZoomOut className="w-3 h-3" />
                </button>
                <button
                  type="button"
                  onClick={handleZoomReset}
                  title="Reset zoom"
                  className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-elevated border border-steel text-[10px] font-mono text-muted hover:text-fg transition-colors cursor-pointer"
                >
                  <span>{Math.round(zoom * 100)}%</span>
                  {zoom !== 1 && <RotateCcw className="w-2.5 h-2.5" />}
                </button>
                <button
                  type="button"
                  onClick={handleZoomIn}
                  title="Zoom in"
                  className="inline-flex items-center px-1.5 py-0.5 rounded bg-elevated border border-steel text-[10px] font-mono text-muted hover:text-fg transition-colors cursor-pointer"
                >
                  <ZoomIn className="w-3 h-3" />
                </button>
                <button
                  type="button"
                  onClick={() => setExpanded(true)}
                  title="Expand fullscreen"
                  className="inline-flex items-center px-1.5 py-0.5 rounded bg-elevated border border-steel text-[10px] font-mono text-muted hover:text-fg transition-colors cursor-pointer"
                >
                  <Maximize2 className="w-3 h-3" />
                </button>
                <button
                  type="button"
                  onClick={handleDownload}
                  title="Download diagram as PNG image"
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-elevated border border-steel text-[10px] font-mono text-primary hover:text-fg transition-colors cursor-pointer"
                >
                  <Download className="w-3 h-3" />
                  PNG
                </button>
              </>
            )}
            <button
              type="button"
              onClick={() => setShowSource((prev) => !prev)}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-elevated border border-steel text-[10px] font-mono text-muted hover:text-fg transition-colors cursor-pointer"
            >
              <Code2 className="w-3 h-3" />
              {showSource ? "View Diagram" : "View Code"}
            </button>
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-elevated border border-steel text-[10px] font-mono text-muted hover:text-fg transition-colors cursor-pointer"
            >
              {copied ? <Check className="w-3 h-3 text-primary" /> : <Copy className="w-3 h-3" />}
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
        </div>

        <div className="p-2">
          {showSource ? (
            <pre className="p-3 text-[11px] font-mono text-fg/90 overflow-x-auto whitespace-pre">
              {code}
            </pre>
          ) : (
            <MermaidRenderer
              chart={code}
              zoom={zoom}
              onSvgReady={(el) => {
                svgRef.current = el;
              }}
              className="max-h-[460px]"
            />
          )}
        </div>
      </div>

      {expanded && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-6xl max-h-[92vh] rounded-2xl border border-steel bg-obsidian flex flex-col overflow-hidden shadow-2xl">
            <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 bg-slate border-b border-steel">
              <div className="flex items-center gap-2 text-xs font-mono text-primary">
                <GitBranch className="w-4 h-4" />
                <span>Diagram Viewer</span>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleZoomOut}
                  className="inline-flex items-center px-2 py-1 rounded bg-elevated border border-steel text-xs font-mono text-muted hover:text-fg cursor-pointer"
                >
                  <ZoomOut className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={handleZoomReset}
                  className="inline-flex items-center gap-1 px-2 py-1 rounded bg-elevated border border-steel text-xs font-mono text-muted hover:text-fg cursor-pointer"
                >
                  {Math.round(zoom * 100)}%
                </button>
                <button
                  type="button"
                  onClick={handleZoomIn}
                  className="inline-flex items-center px-2 py-1 rounded bg-elevated border border-steel text-xs font-mono text-muted hover:text-fg cursor-pointer"
                >
                  <ZoomIn className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={handleDownload}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-elevated border border-steel text-xs font-mono text-primary hover:text-fg cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5" />
                  Download PNG
                </button>
                <button
                  type="button"
                  onClick={() => setExpanded(false)}
                  className="inline-flex items-center p-1 rounded bg-elevated border border-steel text-muted hover:text-fg cursor-pointer"
                  title="Close"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>
            <div className="p-3 overflow-auto flex-1">
              <MermaidRenderer chart={code} zoom={zoom} className="max-h-[78vh] min-h-[300px]" />
            </div>
          </div>
        </div>
      )}
    </>
  );
}

export function stripInlineCitations(text: string): string {
  if (!text) return text;
  // Preserve fenced code blocks while removing inline numeric [chunk_id] markers from prose
  return text
    .split(/(```[\s\S]*?```)/g)
    .map((part) => {
      if (part.startsWith("```")) return part;
      return part
        .replace(/[ \t]*\[\s*\d+(?:\s*,\s*\d+)*\s*\](?!\()/g, "")
        .replace(/[ \t]+([.,;:!?])/g, "$1")
        .replace(/[ \t]{2,}/g, " ");
    })
    .join("");
}

export default function ChatMarkdownRenderer({ content }: { content: string }) {
  const displayContent = stripInlineCitations(content);
  return (
    <div className="space-y-2.5 text-sm leading-relaxed text-fg break-words">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          h1: ({ children }) => (
            <h1 className="text-base font-heading font-bold text-fg mt-3 mb-1.5">
              {children}
            </h1>
          ),
          h2: ({ children }) => (
            <h2 className="text-sm font-heading font-bold text-fg mt-3 mb-1">
              {children}
            </h2>
          ),
          h3: ({ children }) => (
            <h3 className="text-xs font-heading font-semibold uppercase tracking-wide text-primary mt-2.5 mb-1">
              {children}
            </h3>
          ),
          p: ({ children }) => <p className="leading-relaxed">{children}</p>,
          ul: ({ children }) => (
            <ul className="list-disc pl-5 space-y-1 text-fg/90">{children}</ul>
          ),
          ol: ({ children }) => (
            <ol className="list-decimal pl-5 space-y-1 text-fg/90">{children}</ol>
          ),
          li: ({ children }) => <li className="leading-relaxed">{children}</li>,
          strong: ({ children }) => (
            <strong className="font-semibold text-fg">{children}</strong>
          ),
          blockquote: ({ children }) => (
            <blockquote className="border-l-2 border-primary/60 pl-3 py-0.5 text-muted italic my-2">
              {children}
            </blockquote>
          ),
          table: ({ children }) => (
            <div className="overflow-x-auto my-2 rounded-lg border border-steel">
              <table className="min-w-full text-xs border-collapse">{children}</table>
            </div>
          ),
          thead: ({ children }) => (
            <thead className="bg-slate text-muted font-mono text-[11px]">
              {children}
            </thead>
          ),
          th: ({ children }) => (
            <th className="px-3 py-2 text-left border-b border-steel font-semibold">
              {children}
            </th>
          ),
          td: ({ children }) => (
            <td className="px-3 py-2 border-b border-graphite text-fg/90">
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
                <pre className="my-2 p-3 rounded-xl bg-obsidian border border-steel overflow-x-auto text-xs font-mono text-fg/90">
                  <code className={className} {...props}>
                    {codeText}
                  </code>
                </pre>
              );
            }

            return (
              <code
                className="px-1.5 py-0.5 rounded bg-elevated border border-steel text-[12px] font-mono text-primary"
                {...props}
              >
                {children}
              </code>
            );
          },
        }}
      >
        {displayContent}
      </ReactMarkdown>
    </div>
  );
}
