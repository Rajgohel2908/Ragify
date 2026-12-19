"use client";

import React, { useEffect, useRef, useState } from "react";
import { useTheme } from "@/components/ThemeProvider";

declare global {
  interface Window {
    mermaid?: any;
    __mermaidLoadPromise?: Promise<any>;
  }
}

function loadMermaidBundle(): Promise<any> {
  if (typeof window === "undefined") {
    return Promise.reject(new Error("Cannot load mermaid on server"));
  }
  if (window.mermaid) {
    return Promise.resolve(window.mermaid);
  }
  if (window.__mermaidLoadPromise) {
    return window.__mermaidLoadPromise;
  }

  window.__mermaidLoadPromise = new Promise((resolve, reject) => {
    const existing = document.querySelector('script[src="/mermaid.min.js"]') as HTMLScriptElement | null;
    if (existing) {
      existing.addEventListener("load", () => resolve(window.mermaid));
      existing.addEventListener("error", () => reject(new Error("Failed to load mermaid bundle")));
      return;
    }

    const script = document.createElement("script");
    script.src = "/mermaid.min.js";
    script.async = true;
    script.onload = () => {
      if (window.mermaid) {
        resolve(window.mermaid);
      } else {
        reject(new Error("Mermaid global not found after script load"));
      }
    };
    script.onerror = () => reject(new Error("Failed to load /mermaid.min.js"));
    document.head.appendChild(script);
  });

  return window.__mermaidLoadPromise;
}

export interface MermaidRendererProps {
  chart: string;
  zoom?: number;
  onSvgReady?: (svgEl: SVGSVGElement | null) => void;
  className?: string;
}

export default function MermaidRenderer({
  chart,
  zoom = 1,
  onSvgReady,
  className = "",
}: MermaidRendererProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const { resolvedTheme } = useTheme();
  const [error, setError] = useState<string | null>(null);
  const [baseSize, setBaseSize] = useState<{ w: number; h: number } | null>(null);

  useEffect(() => {
    let isMounted = true;

    const renderChart = async () => {
      try {
        if (!chart || !containerRef.current) return;
        const mermaid = await loadMermaidBundle();

        const isDark = resolvedTheme === "dark";
        mermaid.initialize({
          startOnLoad: false,
          theme: isDark ? "dark" : "base",
          securityLevel: "strict",
          themeVariables: isDark
            ? {
                darkMode: true,
                background: "#090909",
                primaryColor: "#141414",
                primaryTextColor: "#F5F5F5",
                primaryBorderColor: "#A83E5D",
                lineColor: "#A3A3A3",
                secondaryColor: "#1B1719",
                tertiaryColor: "#292326",
              }
            : {
                darkMode: false,
                background: "#FFFFFF",
                primaryColor: "#F5E8ED",
                primaryTextColor: "#21191C",
                primaryBorderColor: "#8F2948",
                lineColor: "#71666B",
                secondaryColor: "#F3ECEF",
                tertiaryColor: "#F8F6F6",
              },
        });

        const id = `mermaid-${Math.random().toString(36).substring(2, 9)}`;
        const { svg: renderedSvg } = await mermaid.render(id, chart);

        if (isMounted && containerRef.current) {
          const parser = new DOMParser();
          const doc = parser.parseFromString(renderedSvg, "image/svg+xml");
          const svgElem = doc.documentElement as unknown as SVGSVGElement;
          svgElem.style.maxWidth = "none";
          containerRef.current.replaceChildren(svgElem);
          setError(null);

          // Measure intrinsic SVG bounds so zoomed layout scrolls cleanly
          const vb = svgElem.viewBox?.baseVal;
          const rect = svgElem.getBoundingClientRect();
          const w = vb && vb.width > 0 ? vb.width : rect.width || 600;
          const h = vb && vb.height > 0 ? vb.height : rect.height || 320;
          setBaseSize({ w, h });
          if (onSvgReady) {
            onSvgReady(containerRef.current.querySelector("svg"));
          }
        }
      } catch (err: any) {
        if (isMounted) {
          setError(err?.message || "Failed to render graph");
          if (onSvgReady) onSvgReady(null);
        }
      }
    };

    renderChart();
    return () => {
      isMounted = false;
    };
  }, [chart, resolvedTheme]);

  if (error) {
    return (
      <div className="p-4 rounded bg-obsidian border border-crimson/30 text-crimson text-xs font-mono">
        Mermaid Render Error: {error}
      </div>
    );
  }

  const scaledStyle: React.CSSProperties =
    baseSize && zoom !== 1
      ? {
          width: `${Math.round(baseSize.w * zoom)}px`,
          height: `${Math.round(baseSize.h * zoom)}px`,
        }
      : {};

  return (
    <div
      className={`overflow-auto p-4 bg-obsidian rounded-lg border border-graphite min-h-[100px] ${className}`}
    >
      <div style={scaledStyle} className="mx-auto flex justify-center">
        <div
          ref={containerRef}
          style={{
            transform: `scale(${zoom})`,
            transformOrigin: "top left",
          }}
          className="inline-block"
        />
      </div>
    </div>
  );
}
