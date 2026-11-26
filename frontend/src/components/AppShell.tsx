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

  const isHostedChat = pathname?.startsWith("/a/");
  const isLanding = pathname === "/";
  const isDocs = pathname === "/docs" || pathname?.startsWith("/docs/");

  const isStandalone = isLanding || isAuthRoute || isHostedChat || isDocs;

  if (isStandalone) {
    return (
      <div className="min-h-screen bg-[#080808] text-[#F5F5F0] selection:bg-[#C8F432] selection:text-black overflow-x-hidden">
        {children}
      </div>
    );
  }

  // All workspace pages (/console, /sources, /ask, /compare, /pipeline, /evaluation, /doctor, /settings)
  // are rendered inside the single unified Console Shell.
  return <ConsoleShell>{children}</ConsoleShell>;
}
