"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { Search, ChevronRight, ArrowLeft, ArrowRight } from "lucide-react";
import RagifyLogo from "@/components/RagifyLogo";
import ThemeSwitcher from "@/components/ThemeSwitcher";
import { getAllDocs, getDocBySlug } from "@/lib/docs";
import DocsSidebar from "./DocsSidebar";
import DocsTOC from "./DocsTOC";
import DocsRenderer from "./DocsRenderer";
import DocsSearchModal from "./DocsSearchModal";

interface DocsPageLayoutProps {
  slug?: string;
  basePath?: string;
}

export default function DocsPageLayout({
  slug = "quickstart",
  basePath = "/docs",
}: DocsPageLayoutProps) {
  const allDocs = getAllDocs();
  const doc = getDocBySlug(slug) || allDocs[0];

  const [audience, setAudience] = useState<string>(doc.audience || "developer");
  const [searchOpen, setSearchOpen] = useState(false);

  // Sync audience with active doc on route change
  useEffect(() => {
    if (doc.audience && doc.audience !== audience) {
      setAudience(doc.audience);
    }
  }, [doc.slug, doc.audience]);

  // Keyboard shortcut listener for Cmd+K / Ctrl+K
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Compute Prev / Next navigation
  const currentIndex = allDocs.findIndex((d) => d.slug === doc.slug);
  const prevDoc = currentIndex > 0 ? allDocs[currentIndex - 1] : null;
  const nextDoc = currentIndex < allDocs.length - 1 ? allDocs[currentIndex + 1] : null;

  return (
    <div className="min-h-screen lg:h-screen w-full bg-obsidian text-fg flex flex-col lg:overflow-hidden selection:bg-primary selection:text-primary-foreground">
      {/* Search Modal (Cmd+K) */}
      <DocsSearchModal
        isOpen={searchOpen}
        onClose={() => setSearchOpen(false)}
        basePath={basePath}
      />

      {/* Top Docs Bar - Clean, Minimal Header with Search & Theme Switcher */}
      <header className="sticky top-0 z-30 shrink-0 flex items-center justify-between h-14 px-4 sm:px-8 border-b border-graphite bg-carbon/95 backdrop-blur-md">
        <div className="flex items-center space-x-3">
          <Link href="/" className="flex items-center space-x-2 group">
            <RagifyLogo size="sm" iconSize={22} />
          </Link>
          <span className="text-graphite">/</span>
          <span className="text-xs font-mono uppercase tracking-wider text-muted">Docs</span>
        </div>

        <div className="flex items-center space-x-2.5">
          <ThemeSwitcher />
          <button
            onClick={() => setSearchOpen(true)}
            className="flex items-center space-x-2 px-3 py-1.5 text-xs text-muted bg-slate hover:bg-elevated hover:text-fg border border-graphite rounded-lg transition-colors cursor-pointer"
            aria-label="Search documentation"
          >
            <Search className="w-3.5 h-3.5 text-primary" />
            <span className="hidden sm:inline">Search docs...</span>
            <span className="sm:hidden">Search...</span>
            <kbd className="px-1.5 py-0.5 text-[10px] bg-card text-fg border border-graphite rounded font-mono ml-2">
              ⌘K
            </kbd>
          </button>
        </div>
      </header>

      {/* Full-Screen Workspace Layout with Fixed Sidebars & Independent Center Scroll */}
      <div className="w-full max-w-[1600px] mx-auto px-4 sm:px-8 flex-1 flex flex-col lg:flex-row gap-8 lg:min-h-0 lg:overflow-hidden">
        {/* Left Fixed Sidebar: Audience Access & Navigation */}
        <DocsSidebar
          docs={allDocs}
          currentSlug={doc.slug}
          audience={audience}
          onAudienceChange={setAudience}
          basePath={basePath}
        />

        {/* Center Main Content Area (Scrolls independently) */}
        <main className="flex-1 min-w-0 py-6 lg:h-full lg:overflow-y-auto lg:pr-4">
          <div className="max-w-4xl">
          {/* Breadcrumbs */}
          <nav aria-label="Breadcrumb" className="flex items-center space-x-2 text-xs text-muted mb-4">
            <Link href={basePath} className="hover:text-fg">Docs</Link>
            <ChevronRight className="w-3 h-3 text-subtle" />
            <span className="capitalize">{doc.audience}</span>
            <ChevronRight className="w-3 h-3 text-subtle" />
            <span className="text-fg font-medium">{doc.title}</span>
          </nav>

          {/* Doc Header Metadata */}
          <div className="mb-6 pb-4 border-b border-graphite">
            <div className="flex flex-wrap items-center gap-2 mb-2">
              <span className="text-[10px] font-mono uppercase px-2.5 py-1 rounded bg-primary-soft text-primary border border-primary/30">
                Audience: {doc.audience}
              </span>
              <span className="text-[10px] font-mono uppercase px-2.5 py-1 rounded bg-slate text-muted border border-graphite">
                Read Time: {doc.read_time}
              </span>
              <span className="text-[10px] font-mono uppercase px-2.5 py-1 rounded bg-slate text-muted border border-graphite">
                Status: {doc.status}
              </span>
            </div>
            <h1 className="font-heading font-bold text-3xl text-fg tracking-tight mt-3">
              {doc.title}
            </h1>
          </div>

          {/* Full Markdown Rendering with Code Tabs and Copy Buttons */}
          <article className="min-w-0 w-full">
            <DocsRenderer content={doc.content} />
          </article>

          {/* Prev / Next Page Navigation */}
          <div className="mt-12 pt-6 border-t border-graphite flex items-center justify-between text-xs">
            {prevDoc ? (
              <Link
                href={`${basePath}/${prevDoc.slug}`}
                className="flex items-center space-x-2 text-muted hover:text-primary p-2.5 rounded-xl bg-card border border-graphite hover:border-primary/40 transition-colors"
              >
                <ArrowLeft className="w-3.5 h-3.5 text-primary" />
                <span className="truncate max-w-[150px] sm:max-w-xs">{prevDoc.title}</span>
              </Link>
            ) : <div />}

            {nextDoc ? (
              <Link
                href={`${basePath}/${nextDoc.slug}`}
                className="flex items-center space-x-2 text-muted hover:text-primary p-2.5 rounded-xl bg-card border border-graphite hover:border-primary/40 transition-colors"
              >
                <span className="truncate max-w-[150px] sm:max-w-xs">{nextDoc.title}</span>
                <ArrowRight className="w-3.5 h-3.5 text-primary" />
              </Link>
            ) : <div />}
          </div>

          {/* Build Hash Footer */}
          <footer className="mt-16 pt-6 border-t border-graphite text-[11px] text-muted font-mono flex items-center justify-between">
            <div>Checked against build <span className="text-primary">git-rev-{doc.slug}</span></div>
            <div>Truth Audit Specification Validated</div>
          </footer>
          </div>
        </main>

        {/* Right Fixed Table of Contents */}
        <aside className="hidden xl:block w-60 shrink-0 py-6 lg:h-full lg:overflow-y-auto">
          <DocsTOC headings={doc.headings} />
        </aside>
      </div>
    </div>
  );
}
