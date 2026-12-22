"use client";

import React, { useState, useEffect, useRef } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import RagifyLogo from "@/components/RagifyLogo";
import ThemeSwitcher from "@/components/ThemeSwitcher";
import { IndexingProvider } from "@/components/IndexingProvider";
import {
  Layers,
  Bot,
  Key,
  Settings,
  LayoutDashboard,
  LogOut,
  ChevronDown,
  ChevronRight,
  ShieldAlert,
  Loader2,
  Database,
  MessageSquare,
  Menu,
  X,
  Link2,
  ShieldCheck,
  BookOpen,
  Code2,
  BarChart3,
  Target,
} from "lucide-react";
import { getMeWithStatus, logout, logoutAll, AuthMeResponse } from "@/lib/auth";

export default function ConsoleShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();

  const [authData, setAuthData] = useState<AuthMeResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [authStatusText, setAuthStatusText] = useState("Authenticating Ragify workspace...");
  const [transientOffline, setTransientOffline] = useState(false);
  const [retryTick, setRetryTick] = useState(0);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const [devToolsOpen, setDevToolsOpen] = useState(false);
  const userMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setUserMenuOpen(false);
        setIsMobileMenuOpen(false);
      }
    };
    const onMouseDown = (e: MouseEvent) => {
      if (userMenuRef.current && !userMenuRef.current.contains(e.target as Node)) {
        setUserMenuOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    document.addEventListener("mousedown", onMouseDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("mousedown", onMouseDown);
    };
  }, []);

  useEffect(() => {
    if (
      pathname?.startsWith("/console/connectors") ||
      pathname?.startsWith("/console/keys") ||
      pathname?.startsWith("/evaluation") ||
      pathname?.startsWith("/doctor") ||
      pathname?.startsWith("/docs")
    ) {
      setDevToolsOpen(true);
    }
  }, [pathname]);

  useEffect(() => {
    let mounted = true;
    setTransientOffline(false);
    setAuthStatusText("Authenticating Ragify workspace...");

    const checkSession = async () => {
      const delays = [1500, 2500];
      for (let attempt = 0; attempt <= delays.length; attempt++) {
        const result = await getMeWithStatus();
        if (!mounted) return;
        if (result.user) {
          setAuthData(result.user);
          setLoading(false);
          return;
        }
        if (result.unauthorized) {
          router.push(`/login?redirect=${encodeURIComponent(pathname)}`);
          return;
        }
        if (attempt < delays.length) {
          setAuthStatusText("Reconnecting to server...");
          await new Promise((r) => setTimeout(r, delays[attempt]));
          if (!mounted) return;
        }
      }
      setTransientOffline(true);
      setLoading(false);
    };

    checkSession();
    return () => {
      mounted = false;
    };
  }, [router, pathname, retryTick]);

  // Close mobile drawer on route change
  useEffect(() => {
    setIsMobileMenuOpen(false);
    setUserMenuOpen(false);
  }, [pathname]);

  const handleLogout = async () => {
    await logout();
    router.push("/login");
  };

  const handleLogoutAll = async () => {
    await logoutAll();
    router.push("/login");
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-obsidian flex flex-col items-center justify-center gap-3 font-mono text-xs text-fg/70">
        <Loader2 className="w-6 h-6 animate-spin text-primary" />
        <span>{authStatusText}</span>
      </div>
    );
  }

  if (transientOffline) {
    return (
      <div className="min-h-screen bg-obsidian flex flex-col items-center justify-center gap-4 p-6 text-center">
        <div className="max-w-sm p-6 rounded-2xl bg-carbon border border-graphite space-y-3">
          <h2 className="text-sm font-heading font-semibold text-fg">
            Unable to reach the server
          </h2>
          <p className="text-xs text-muted leading-relaxed">
            Your workspace backend is starting up or temporarily unreachable. Your session was not cleared.
          </p>
          <div className="flex items-center justify-center gap-2 pt-1">
            <button
              type="button"
              onClick={() => {
                setLoading(true);
                setRetryTick((t) => t + 1);
              }}
              className="px-4 py-2 rounded-xl bg-primary text-primary-foreground text-xs font-semibold hover:bg-primary-hover cursor-pointer"
            >
              Retry Connection
            </button>
            <button
              type="button"
              onClick={() => router.push(`/login?redirect=${encodeURIComponent(pathname)}`)}
              className="px-4 py-2 rounded-xl bg-slate border border-graphite text-xs text-fg cursor-pointer"
            >
              Go to Login
            </button>
          </div>
        </div>
      </div>
    );
  }

  const primaryNavItems = [
    { href: "/console", label: "Overview", icon: LayoutDashboard },
    { href: "/ask", label: "Workspace Chat", icon: MessageSquare },
    { href: "/sources", label: "Files & Sources", icon: Database },
    { href: "/console/spaces", label: "Knowledge Spaces", icon: Layers },
    { href: "/console/assistants", label: "Assistants", icon: Bot },
    { href: "/console/insights", label: "Insights", icon: BarChart3 },
    { href: "/console/settings", label: "Settings", icon: Settings },
  ];

  const devNavItems = [
    { href: "/evaluation", label: "Test & Fix Accuracy", icon: Target },
    { href: "/console/connectors", label: "Database Connectors", icon: Link2 },
    { href: "/console/keys", label: "API Keys", icon: Key },
    { href: "/docs", label: "Documentation", icon: BookOpen },
  ];

  const sidebarContent = (
    <div className="flex flex-col h-full justify-between">
      <div className="p-4 space-y-5 overflow-y-auto">
        {/* Brand Header */}
        <div className="flex items-center justify-between px-1">
          <Link href="/console" className="flex items-center gap-2 group py-1">
            <RagifyLogo size="md" iconSize={30} />
          </Link>
          {isMobileMenuOpen && (
            <button
              onClick={() => setIsMobileMenuOpen(false)}
              className="md:hidden p-1.5 rounded-lg text-fg/60 hover:text-fg hover:bg-fg/10"
            >
              <X className="w-5 h-5" />
            </button>
          )}
        </div>

        {/* Workspace Header Card */}
        <div className="p-2.5 rounded-xl bg-slate border border-graphite">
          <div className="text-xs font-semibold text-fg truncate">
            {authData?.tenant?.name || "Workspace"}
          </div>
          <div className="text-[10px] text-subtle capitalize truncate">
            {authData?.role}
          </div>
        </div>

        {/* Primary Nav */}
        <div className="space-y-1 pt-1">
          <div className="px-3 mb-1.5 text-[11px] font-medium text-subtle">
            Workspace
          </div>
          <nav className="space-y-1">
            {primaryNavItems.map((item) => {
              const Icon = item.icon;
              const active =
                pathname === item.href ||
                (item.href !== "/console" && pathname?.startsWith(item.href));
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`h-9 flex items-center gap-2.5 px-3 rounded-lg text-xs font-medium transition-colors ${active
                    ? "bg-primary/10 text-primary border border-primary/20 font-semibold"
                    : "text-muted hover:text-fg hover:bg-slate"
                    }`}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  <span className="truncate">{item.label}</span>
                </Link>
              );
            })}
          </nav>

          {/* Collapsible Developer Tools */}
          <div className="pt-3 mt-3 border-t border-graphite">
            <button
              type="button"
              onClick={() => setDevToolsOpen(!devToolsOpen)}
              className="w-full h-8 flex items-center justify-between px-3 text-[11px] font-medium text-subtle hover:text-muted transition-colors rounded-lg hover:bg-slate cursor-pointer"
            >
              <span className="flex items-center gap-2">
                <Code2 className="w-3.5 h-3.5 text-muted" />
                Developer tools
              </span>
              {devToolsOpen ? (
                <ChevronDown className="w-3.5 h-3.5 text-subtle" />
              ) : (
                <ChevronRight className="w-3.5 h-3.5 text-subtle" />
              )}
            </button>
            {devToolsOpen && (
              <nav className="space-y-1 mt-1.5 pl-1">
                {devNavItems.map((item) => {
                  const Icon = item.icon;
                  const active =
                    pathname === item.href ||
                    (item.href === "/evaluation" && pathname?.startsWith("/doctor")) ||
                    (item.href !== "/console" && pathname?.startsWith(item.href));
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      className={`h-9 flex items-center gap-2.5 px-3 rounded-lg text-xs font-medium transition-colors ${active
                        ? "bg-primary/10 text-primary border border-primary/20 font-semibold"
                        : "text-muted hover:text-fg hover:bg-slate"
                        }`}
                    >
                      <Icon className="w-4 h-4 shrink-0" />
                      <span className="truncate">{item.label}</span>
                    </Link>
                  );
                })}
              </nav>
            )}
          </div>
        </div>
      </div>

      {/* User Profile Card */}
      <div className="p-4 border-t border-graphite shrink-0" ref={userMenuRef}>
        <div className="relative">
          <button
            type="button"
            aria-expanded={userMenuOpen}
            onClick={() => setUserMenuOpen(!userMenuOpen)}
            className="w-full flex items-center justify-between p-2 rounded-lg hover:bg-slate transition-colors text-left cursor-pointer"
          >
            <div className="truncate">
              <div className="text-xs font-semibold text-fg truncate">
                {authData?.user?.display_name || authData?.user?.email}
              </div>
              <div className="text-[10px] text-muted truncate flex items-center gap-1.5">
                <span className="capitalize font-mono text-primary">{authData?.role}</span>
                <span>•</span>
                <span className="text-subtle truncate">{authData?.user?.email}</span>
              </div>
            </div>
            <ChevronDown className="w-3.5 h-3.5 text-subtle shrink-0 ml-1" />
          </button>

          {userMenuOpen && (
            <div className="absolute left-0 right-0 bottom-full mb-1.5 bg-carbon border border-graphite rounded-xl shadow-card z-50 py-1 text-xs">
              <div className="px-3 pt-1.5 pb-2 mb-1 border-b border-graphite">
                <div className="mb-1.5 text-[11px] font-medium text-subtle">
                  Theme
                </div>
                <ThemeSwitcher />
              </div>
              <button
                type="button"
                onClick={handleLogout}
                className="w-full h-9 px-3 text-left text-fg hover:bg-slate flex items-center gap-2 text-xs cursor-pointer"
              >
                <LogOut className="w-3.5 h-3.5 text-subtle" />
                <span>Sign Out</span>
              </button>
              <button
                type="button"
                onClick={handleLogoutAll}
                className="w-full h-9 px-3 text-left text-crimson hover:bg-slate flex items-center gap-2 text-xs cursor-pointer"
              >
                <LogOut className="w-3.5 h-3.5 text-crimson" />
                <span>Sign Out Other Sessions</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );

  return (
    <div className="h-screen overflow-hidden bg-obsidian text-fg flex flex-col font-sans">
      {/* 1. Support Access Banner */}
      {authData?.tenant?.support_access_active && (
        <div className="bg-purple-950/80 border-b border-purple-800/80 px-4 py-2 flex items-center justify-between text-xs text-purple-200 shrink-0">
          <div className="flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-purple-400" />
            <span className="font-semibold">Ragify Support Access Active</span>
            <span className="text-purple-300">
              — An operator is currently authorized to inspect this workspace.
            </span>
          </div>
        </div>
      )}

      {/* Mobile Top Header */}
      <div className="md:hidden flex items-center justify-between px-4 py-2.5 bg-carbon border-b border-graphite shrink-0">
        <Link href="/" className="flex items-center">
          <RagifyLogo size="sm" iconSize={26} />
        </Link>
        <div className="flex items-center gap-2">
          <div className="w-24">
            <ThemeSwitcher />
          </div>
          <button
            type="button"
            aria-label="Open navigation menu"
            onClick={() => setIsMobileMenuOpen(!isMobileMenuOpen)}
            className="p-2 rounded-lg text-muted hover:text-fg hover:bg-slate cursor-pointer"
          >
            <Menu className="w-5 h-5" />
          </button>
        </div>
      </div>

      <div className="flex flex-1 overflow-hidden relative">
        {/* Desktop Sidebar */}
        <aside className="w-64 bg-carbon border-r border-graphite flex flex-col justify-between hidden md:flex shrink-0">
          {sidebarContent}
        </aside>

        {/* Mobile Slide-out Drawer */}
        {isMobileMenuOpen && (
          <div className="fixed inset-0 z-50 md:hidden flex">
            <div
              className="fixed inset-0 bg-black/80 backdrop-blur-sm"
              onClick={() => setIsMobileMenuOpen(false)}
            />
            <aside className="relative w-72 max-w-[85vw] bg-carbon border-r border-graphite flex flex-col z-50 h-full">
              {sidebarContent}
            </aside>
          </div>
        )}

        {/* Main Content Area */}
        <main className="flex-1 overflow-y-auto bg-obsidian p-4 sm:p-8">
          <IndexingProvider>{children}</IndexingProvider>
        </main>
      </div>
    </div>
  );
}
