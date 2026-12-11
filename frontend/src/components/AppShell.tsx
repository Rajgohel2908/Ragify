"use client";

import React from "react";
import { usePathname } from "next/navigation";
import ConsoleShell from "@/components/ConsoleShell";

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  // Public standalone pages that do NOT render inside the Console Shell:
  // 1. Landing page: /
  // 2. Public auth flows: /login, /signup, /forgot-password, /reset-password, /accept-invite
  // 3. Public hosted chat: /a/[slug]
  const isAuthRoute =
    pathname === "/login" ||
    pathname === "/signup" ||
    pathname === "/forgot-password" ||
    pathname === "/reset-password" ||
    pathname === "/accept-invite";

  const isHostedChat = pathname?.startsWith("/a/") || pathname?.startsWith("/s/");
  const isLanding = pathname === "/";
  const isDocs = pathname === "/docs" || pathname?.startsWith("/docs/");

  const isStandalone = isLanding || isAuthRoute || isHostedChat || isDocs;

  if (isStandalone) {
    return (
      <div className="min-h-screen bg-obsidian text-fg selection:bg-primary selection:text-primary-foreground overflow-x-hidden">
        {children}
      </div>
    );
  }

  // All workspace pages (/console, /sources, /ask, /compare, /pipeline, /evaluation, /doctor, /settings)
  // are rendered inside the single unified Console Shell.
  return <ConsoleShell>{children}</ConsoleShell>;
}
