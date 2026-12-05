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

export default function MermaidRenderer({ chart }: { chart: string }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const { resolvedTheme } = useTheme();
  const [error, setError] = useState<string | null>(null);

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
          const svgElem = doc.documentElement;
          containerRef.current.replaceChildren(svgElem);
          setError(null);
        }
      } catch (err: any) {
        if (isMounted) {
          setError(err?.message || "Failed to render graph");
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

  return (
    <div
      ref={containerRef}
      className="overflow-x-auto p-4 flex justify-center bg-obsidian rounded-lg border border-graphite min-h-[80px]"
    />
  );
}
