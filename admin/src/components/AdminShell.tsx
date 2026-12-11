"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  Bot,
  Building2,
  Database,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareText,
  Plug,
  Server,
  ShieldAlert,
  Users,
  X,
} from "lucide-react";
import { RagifyAdminLogo } from "./RagifyLogo";
import { ThemeSwitcher } from "./ThemeSwitcher";
import { AdminUser, fetchCurrentAdmin, logoutAdmin } from "@/lib/auth";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/tenants", label: "Tenants & Quotas", icon: Building2 },
  { href: "/users", label: "Users & Access", icon: Users },
  { href: "/assistants", label: "Assistants & Keys", icon: Bot },
  { href: "/knowledge", label: "Knowledge & Index", icon: Database },
  { href: "/queries", label: "Queries & Quality", icon: MessageSquareText },
  { href: "/connectors", label: "Connectors & Syncs", icon: Plug },
  { href: "/audit", label: "Security & Audit", icon: ShieldAlert },
  { href: "/system", label: "System & Health", icon: Server },
];

export default function AdminShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [adminUser, setAdminUser] = useState<AdminUser | null>(null);
  const [authState, setAuthState] = useState<"loading" | "ok" | "denied">("loading");
  const [mobileOpen, setMobileOpen] = useState(false);

  const isLogin = pathname === "/login";

  useEffect(() => {
    if (isLogin) return;
    let active = true;
    fetchCurrentAdmin().then((u) => {
      if (!active) return;
      if (!u) {
        window.location.href = "/login";
        return;
      }
      setAdminUser(u);
      setAuthState(u.is_platform_admin ? "ok" : "denied");
    });
    return () => {
      active = false;
    };
  }, [isLogin]);

  if (isLogin) {
    return <div className="min-h-screen bg-obsidian text-fg">{children}</div>;
  }

  if (authState === "loading") {
    return (
      <div className="min-h-screen bg-obsidian text-fg flex items-center justify-center">
        <div className="flex items-center gap-3 text-sm text-muted font-mono">
          <Activity className="w-4 h-4 text-primary animate-pulse" />
          Verifying Platform Admin session...
        </div>
      </div>
    );
  }

  if (authState === "denied") {
    return (
      <div className="min-h-screen bg-obsidian text-fg flex items-center justify-center p-6">
        <div className="max-w-md w-full bg-card border border-graphite rounded-card p-6 text-center space-y-4 shadow-card">
          <ShieldAlert className="w-10 h-10 text-crimson mx-auto" />
          <h1 className="font-heading font-bold text-lg">Platform Admin Access Required</h1>
          <p className="text-xs text-muted">
            Signed in as <span className="font-mono text-fg">{adminUser?.email}</span>, which does not have{" "}
            <code className="font-mono text-primary">is_platform_admin</code> privileges.
          </p>
          <button
            onClick={logoutAdmin}
            className="w-full py-2.5 rounded-lg bg-primary hover:bg-primary-hover text-primary-foreground text-xs font-semibold transition-colors"
          >
            Sign Out & Switch Account
          </button>
        </div>
      </div>
    );
  }

  const currentNav = NAV_ITEMS.find((item) =>
    item.href === "/" ? pathname === "/" : pathname?.startsWith(item.href)
  );

  const sidebarContent = (
    <div className="flex flex-col h-full bg-carbon border-r border-graphite w-64">
      <div className="h-14 px-4 flex items-center justify-between border-b border-graphite">
        <RagifyAdminLogo />
        <button
          onClick={() => setMobileOpen(false)}
          className="lg:hidden p-1 text-muted hover:text-fg"
          aria-label="Close navigation"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto p-3 space-y-1">
        {NAV_ITEMS.map((item) => {
          const active = item.href === "/" ? pathname === "/" : pathname?.startsWith(item.href);
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMobileOpen(false)}
              className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium transition-colors ${
                active
                  ? "bg-primary-soft text-primary border border-primary/30"
                  : "text-muted hover:text-fg hover:bg-slate"
              }`}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>

      <div className="p-3 border-t border-graphite space-y-2">
        <div className="px-2 py-1.5 rounded-lg bg-slate border border-graphite">
          <div className="text-xs font-medium text-fg truncate">{adminUser?.display_name}</div>
          <div className="text-[11px] font-mono text-muted truncate">{adminUser?.email}</div>
        </div>
        <button
          onClick={logoutAdmin}
          className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg border border-graphite hover:bg-elevated text-xs text-muted hover:text-fg transition-colors"
        >
          <LogOut className="w-3.5 h-3.5" />
          Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="h-screen overflow-hidden bg-obsidian text-fg flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block shrink-0 h-full">{sidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-black/60" onClick={() => setMobileOpen(false)} />
          <div className="relative z-10 h-full">{sidebarContent}</div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0 h-full overflow-hidden">
        <header className="h-14 shrink-0 border-b border-graphite bg-carbon/95 backdrop-blur px-4 lg:px-6 flex items-center justify-between z-30">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-1.5 rounded-lg border border-graphite text-muted hover:text-fg shrink-0"
              aria-label="Open menu"
            >
              <Menu className="w-4 h-4" />
            </button>
            <span className="text-xs font-mono text-muted hidden sm:inline truncate">
              RAGIFY PLATFORM CONTROL PLANE
            </span>
            {currentNav && (
              <>
                <span className="text-graphite hidden sm:inline">/</span>
                <span className="text-xs font-mono text-fg font-medium truncate">
                  {currentNav.label.toUpperCase()}
                </span>
              </>
            )}
          </div>
          <div className="flex items-center gap-3 shrink-0">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-mono bg-emerald/10 border border-emerald/30 text-emerald">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald animate-pulse" />
              Platform Live
            </span>
            <ThemeSwitcher />
          </div>
        </header>

        <main className="flex-1 overflow-y-auto">
          <div className="p-4 lg:p-6 max-w-[1440px] w-full mx-auto">{children}</div>
        </main>
      </div>
    </div>
  );
}
