"use client";

import React from "react";

export default function ConsoleLayout({ children }: { children: React.ReactNode }) {
  // The full Console Shell is provided globally by ConsoleShell in AppShell
  return <>{children}</>;
}
