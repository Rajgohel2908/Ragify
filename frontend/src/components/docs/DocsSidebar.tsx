"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { BookOpen, Layers, Menu, X } from "lucide-react";
import { DocItem } from "@/lib/docs";

interface DocsSidebarProps {
  docs: DocItem[];
  currentSlug: string;
  audience: string;
  onAudienceChange: (newAudience: string) => void;
  basePath: string; // "/docs" or "/console/docs"
}

export default function DocsSidebar({
  docs,
  currentSlug,
  audience,
  onAudienceChange,
  basePath,
}: DocsSidebarProps) {
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);

  const audiences = [
    { id: "developer", label: "Developer" },
    { id: "business", label: "Business" },
    { id: "operator", label: "Operator" },
  ];

  // Filter docs according to active audience
  const filteredDocs = docs.filter((doc) => {
    if (audience === "operator") return true;
    if (audience === "business") return doc.audience === "business" || doc.slug === "quickstart";
    return doc.audience !== "operator";
  });

  const handleAudienceClick = (newAud: string) => {
    onAudienceChange(newAud);
    const stillExists = docs.some((d) => {
      if (d.slug !== currentSlug) return false;
      if (newAud === "operator") return true;
      if (newAud === "business") return d.audience === "business" || d.slug === "quickstart";
      return d.audience !== "operator";
    });

    if (!stillExists) {
      const targetDocs = docs.filter((d) => {
        if (newAud === "operator") return true;
        if (newAud === "business") return d.audience === "business" || d.slug === "quickstart";
        return d.audience !== "operator";
      });
      if (targetDocs.length > 0) {
        router.push(`${basePath}/${targetDocs[0].slug}`);
      }
    }
  };

  const navContent = (
    <div className="flex flex-col h-full py-4 space-y-6">
      {/* Audience Switcher Pills */}
      <div>
        <p className="text-[11px] font-semibold text-muted uppercase tracking-wider mb-2 px-3">
          Audience
        </p>
        <div className="grid grid-cols-3 gap-1 bg-slate p-1 rounded-lg border border-graphite">
          {audiences.map((aud) => {
            const isSelected = audience === aud.id;
            return (
              <button
                key={aud.id}
                onClick={() => handleAudienceClick(aud.id)}
                className={`py-1.5 text-xs font-medium rounded transition-all text-center ${
                  isSelected
                    ? "bg-card text-primary shadow-sm font-semibold"
                    : "text-muted hover:text-fg"
                }`}
              >
                {aud.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Navigation List */}
      <div className="space-y-1">
        <p className="text-[11px] font-semibold text-muted uppercase tracking-wider mb-2 px-3">
          Guides & References
        </p>
        <ul className="space-y-0.5">
          {filteredDocs.map((doc) => {
            const isActive = doc.slug === currentSlug;
            return (
              <li key={doc.slug}>
                <a
                  href={`${basePath}/${doc.slug}`}
                  onClick={() => setMobileOpen(false)}
                  className={`flex items-center justify-between px-3 py-2 rounded-lg text-xs transition-colors ${
                    isActive
                      ? "bg-primary-soft text-primary font-semibold border-l-2 border-primary"
                      : "text-muted hover:bg-slate hover:text-fg"
                  }`}
                >
                  <span className="truncate">{doc.title}</span>
                  <span className="text-[10px] font-mono uppercase text-muted px-1 py-0.5 rounded bg-slate">
                    {doc.audience.slice(0, 3)}
                  </span>
                </a>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );

  return (
    <>
      {/* Mobile Drawer Button */}
      <div className="lg:hidden flex items-center justify-between p-3 border-b border-graphite bg-carbon rounded-xl">
        <button
          onClick={() => setMobileOpen(!mobileOpen)}
          className="flex items-center space-x-2 text-xs text-fg px-2.5 py-1.5 rounded bg-slate border border-graphite"
        >
          {mobileOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
          <span>Navigation</span>
        </button>
        <span className="text-xs text-primary font-mono capitalize">{audience} mode</span>
      </div>

      {/* Mobile Backdrop */}
      {mobileOpen && (
        <div
          className="lg:hidden fixed inset-0 z-40 bg-black/60 backdrop-blur-sm"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Mobile Drawer */}
      <div
        className={`lg:hidden fixed top-0 bottom-0 left-0 z-50 w-72 bg-carbon border-r border-graphite p-4 transform transition-transform duration-200 ease-in-out ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between pb-3 border-b border-graphite">
          <span className="text-sm font-bold text-fg">Documentation</span>
          <button onClick={() => setMobileOpen(false)} className="text-muted hover:text-fg">
            <X className="w-4 h-4" />
          </button>
        </div>
        {navContent}
      </div>

      {/* Desktop Fixed Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 border-r border-graphite pr-4 py-6 lg:h-full lg:overflow-y-auto">
        {navContent}
      </aside>
    </>
  );
}
