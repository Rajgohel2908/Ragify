"use client";

import React, { useEffect, useRef, useState } from "react";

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
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;

    const renderChart = async () => {
      try {
        if (!chart || !containerRef.current) return;
        const mermaid = await loadMermaidBundle();

        mermaid.initialize({
          startOnLoad: false,
          theme: "dark",
          securityLevel: "strict",
          themeVariables: {
            darkMode: true,
            background: "#09090B",
            primaryColor: "#111113",
            primaryTextColor: "#FAFAFA",
            primaryBorderColor: "#3B82F6",
            lineColor: "#A1A1AA",
            secondaryColor: "#18181B",
            tertiaryColor: "#2A2A2E",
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
  }, [chart]);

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
