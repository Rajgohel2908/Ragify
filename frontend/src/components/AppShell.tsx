"use client";

import React from "react";
import { usePathname } from "next/navigation";
import { MotionConfig } from "framer-motion";
import ConsoleShell from "@/components/ConsoleShell";

const CONSOLE_PREFIXES = [
  "/console",
  "/ask",
  "/sources",
  "/compare",
  "/pipeline",
  "/evaluation",
  "/doctor",
  "/settings",
];

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  // Only valid workspace/console routes should mount ConsoleShell (with sidebar & auth guard).
  // Unknown paths (404), landing (/), auth pages, docs, and hosted chats render full-screen standalone.
  const isConsoleRoute = Boolean(
    pathname &&
    CONSOLE_PREFIXES.some(
      (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`)
    )
  );

  if (!isConsoleRoute) {
    return (
      <MotionConfig reducedMotion="user">
        <div className="min-h-screen bg-obsidian text-fg selection:bg-primary selection:text-primary-foreground overflow-x-hidden">
          {children}
        </div>
      </MotionConfig>
    );
  }

  // Known workspace pages render inside the unified Console Shell.
  return (
    <MotionConfig reducedMotion="user">
      <ConsoleShell>{children}</ConsoleShell>
    </MotionConfig>
  );
}
