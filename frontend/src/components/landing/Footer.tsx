"use client";

import React from "react";
import Link from "next/link";
import RagifyLogo from "@/components/RagifyLogo";
import ThemeSwitcher from "@/components/ThemeSwitcher";

const FOOTER_LINKS = [
  { label: "How it works", href: "#how-it-works" },
  { label: "Features", href: "#features" },
  { label: "Use cases", href: "#use-cases" },
  { label: "Docs", href: "/docs" },
  { label: "GitHub", href: "https://github.com/Rajgohel2908/Ragify", external: true },
];

export default function Footer() {
  return (
    <footer className="border-t border-graphite bg-obsidian">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-12 flex flex-col gap-8">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-2">
            <RagifyLogo size="sm" iconSize={24} />
            <p className="text-xs text-subtle">
              Grounded answers with verifiable citations.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-5">
            {FOOTER_LINKS.map((link) =>
              link.external ? (
                <a
                  key={link.label}
                  href={link.href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-[13px] text-muted hover:text-fg transition-colors"
                >
                  {link.label}
                </a>
              ) : (
                <Link
                  key={link.label}
                  href={link.href}
                  className="text-[13px] text-muted hover:text-fg transition-colors"
                >
                  {link.label}
                </Link>
              )
            )}
          </div>

          <div className="w-28">
            <ThemeSwitcher />
          </div>
        </div>

        <div className="pt-6 border-t border-graphite flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 text-xs text-subtle">
          <span>&copy; 2026 Ragify</span>
          <span>Place where knowledge lives</span>
        </div>
      </div>
    </footer>
  );
}
