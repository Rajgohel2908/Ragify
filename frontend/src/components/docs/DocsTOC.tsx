"use client";

import React, { useEffect, useState } from "react";
import { DocHeading } from "@/lib/docs";

export default function DocsTOC({ headings }: { headings: DocHeading[] }) {
  const [activeId, setActiveId] = useState<string>("");

  useEffect(() => {
    if (headings.length === 0) return;

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            setActiveId(entry.target.id);
            break;
          }
        }
      },
      {
        rootMargin: "0px 0px -60% 0px",
        threshold: 0.1,
      }
    );

    headings.forEach((h) => {
      const el = document.getElementById(h.id);
      if (el) observer.observe(el);
    });

    return () => observer.disconnect();
  }, [headings]);

  if (headings.length === 0) return null;

  return (
    <nav aria-label="Table of contents" className="space-y-2 text-xs">
      <p className="font-semibold text-fg uppercase tracking-wider text-[11px] mb-3">
        On This Page
      </p>
      <ul className="space-y-1.5 border-l border-graphite pl-3">
        {headings.map((h) => {
          const isActive = activeId === h.id;
          return (
            <li
              key={h.id}
              className={`${h.level === 3 ? "pl-2" : ""}`}
            >
              <a
                href={`#${h.id}`}
                onClick={(e) => {
                  e.preventDefault();
                  const target = document.getElementById(h.id);
                  if (target) {
                    target.scrollIntoView({ behavior: "smooth" });
                    setActiveId(h.id);
                    history.pushState(null, "", `#${h.id}`);
                  }
                }}
                className={`block truncate transition-colors ${
                  isActive
                    ? "text-primary font-medium"
                    : "text-muted hover:text-fg"
                }`}
              >
                {h.text}
              </a>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
