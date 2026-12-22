"use client";

import React, { useState, useEffect, useRef } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { motion } from "framer-motion";
import RagifyLogo, { RagifyMark } from "@/components/RagifyLogo";
import ThemeSwitcher from "@/components/ThemeSwitcher";
import CommandPalette from "@/components/CommandPalette";
import Sheet from "@/components/ui/Sheet";
import { IndexingProvider, useIndexing } from "@/components/IndexingProvider";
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
  Link2,
  BookOpen,
  Code2,
  BarChart3,
  Target,
  Plus,
  Search,
  PanelLeftClose,
  PanelLeftOpen,
  Ellipsis,
} from "lucide-react";
import { getMeWithStatus, logout, logoutAll, AuthMeResponse } from "@/lib/auth";
import { ease } from "@/lib/motion";

const PRIMARY_NAV = [
  { href: "/console", label: "Overview", icon: LayoutDashboard },
  { href: "/ask", label: "Chat", icon: MessageSquare },
  { href: "/sources", label: "Sources", icon: Database },
  { href: "/console/spaces", label: "Spaces", icon: Layers },
  { href: "/console/assistants", label: "Assistants", icon: Bot },
  { href: "/console/insights", label: "Insights", icon: BarChart3 },
];

const DEV_NAV = [
  { href: "/evaluation", label: "Accuracy", icon: Target },
  { href: "/console/connectors", label: "Connectors", icon: Link2 },
  { href: "/console/keys", label: "API keys", icon: Key },
  { href: "/docs", label: "Docs", icon: BookOpen },
];

const MOBILE_TABS = [
  { href: "/ask", label: "Chat", icon: MessageSquare },
  { href: "/sources", label: "Sources", icon: Database },
  { href: "/console/assistants", label: "Assistants", icon: Bot },
];

function ConsoleShellInner({
  children,
  authData,
}: {
  children: React.ReactNode;
  authData: AuthMeResponse | null;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { isBatchActive } = useIndexing();

  const [collapsed, setCollapsed] = useState(false);
  const [devOpen, setDevOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const userMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (
      pathname?.startsWith("/console/connectors") ||
      pathname?.startsWith("/console/keys") ||
      pathname?.startsWith("/evaluation") ||
      pathname?.startsWith("/doctor") ||
      pathname?.startsWith("/docs")
    ) {
      setDevOpen(true);
    }
    setMoreOpen(false);
    setUserMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      } else if (e.key === "Escape") {
        setUserMenuOpen(false);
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

  const handleLogout = async () => {
    await logout();
    router.push("/login");
  };

  const handleLogoutAll = async () => {
    await logoutAll();
    router.push("/login");
  };

  const isNavActive = (href: string) =>
    pathname === href ||
    (href === "/evaluation" && pathname?.startsWith("/doctor")) ||
    (href !== "/console" && pathname?.startsWith(href));

  return (
    <div className="h-screen overflow-hidden bg-obsidian text-fg flex flex-col">
      {authData?.tenant?.support_access_active && (
        <div className="bg-primary-soft border-b border-graphite px-4 py-2 flex items-center gap-2 text-xs text-fg shrink-0">
          <ShieldAlert className="w-4 h-4 text-primary shrink-0" />
          <span className="font-semibold">Ragify Support Access Active</span>
          <span className="text-muted">
            — An operator is currently authorized to inspect this workspace.
          </span>
        </div>
      )}

      {/* Mobile Top Bar */}
      <div className="md:hidden h-12 px-4 bg-carbon border-b border-graphite flex items-center justify-between shrink-0">
        <Link href="/console" className="flex items-center">
          <RagifyLogo size="sm" iconSize={24} />
        </Link>
        <button
          type="button"
          onClick={() => setPaletteOpen(true)}
          aria-label="Search workspace"
          className="w-9 h-9 inline-flex items-center justify-center rounded-[10px] text-muted hover:text-fg hover:bg-slate cursor-pointer"
        >
          <Search className="w-4 h-4" />
        </button>
      </div>

      <div className="flex flex-1 overflow-hidden relative">
        {/* Desktop Sidebar (248px -> 64px rail) */}
        <aside
          className={`hidden md:flex flex-col justify-between bg-carbon border-r border-graphite shrink-0 transition-[width] duration-200 ${
            collapsed ? "w-16" : "w-[248px]"
          }`}
        >
          <div className="p-3 space-y-4 overflow-y-auto flex-1">
            {/* Brand + Collapse Toggle */}
            <div className="flex items-center justify-between px-1 h-9">
              <Link href="/console" className="flex items-center overflow-hidden">
                {collapsed ? <RagifyMark size={26} /> : <RagifyLogo size="sm" iconSize={26} />}
              </Link>
              <button
                type="button"
                onClick={() => setCollapsed((v) => !v)}
                aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                className="w-7 h-7 inline-flex items-center justify-center rounded-[10px] text-muted hover:text-fg hover:bg-slate cursor-pointer shrink-0"
              >
                {collapsed ? (
                  <PanelLeftOpen className="w-4 h-4" />
                ) : (
                  <PanelLeftClose className="w-4 h-4" />
                )}
              </button>
            </div>

            {/* Workspace Badge & New Chat + Quick Search */}
            {!collapsed && (
              <div className="px-2.5 py-2 rounded-[10px] bg-slate border border-graphite">
                <div className="text-[13px] font-medium text-fg truncate">
                  {authData?.tenant?.name || "Workspace"}
                </div>
                <div className="text-[11px] text-subtle capitalize truncate">
                  {authData?.role}
                </div>
              </div>
            )}

            <div className="space-y-1.5">
              <Link
                href="/ask?new=1"
                title="New chat"
                className={`h-9 rounded-[10px] bg-primary text-primary-foreground hover:bg-primary-hover text-[13px] font-semibold flex items-center justify-center gap-2 transition-colors ${
                  collapsed ? "px-0" : "px-3"
                }`}
              >
                <Plus className="w-4 h-4 shrink-0" />
                {!collapsed && <span>New chat</span>}
              </Link>

              <button
                type="button"
                onClick={() => setPaletteOpen(true)}
                title="Search (Ctrl/Cmd + K)"
                className={`w-full h-9 rounded-[10px] bg-slate border border-graphite text-muted hover:text-fg text-[13px] flex items-center transition-colors cursor-pointer ${
                  collapsed ? "justify-center px-0" : "justify-between px-3"
                }`}
              >
                <span className="flex items-center gap-2">
                  <Search className="w-3.5 h-3.5 shrink-0" />
                  {!collapsed && <span>Search</span>}
                </span>
                {!collapsed && (
                  <kbd className="text-[10px] font-mono text-subtle">⌘K</kbd>
                )}
              </button>
            </div>

            {/* Primary Nav */}
            <nav className="space-y-0.5 pt-1">
              {PRIMARY_NAV.map((item) => {
                const Icon = item.icon;
                const active = isNavActive(item.href);
                const showIndexingDot = item.href === "/sources" && isBatchActive;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    title={collapsed ? item.label : undefined}
                    className={`relative h-9 flex items-center gap-2.5 rounded-[10px] text-[13px] font-medium transition-colors ${
                      collapsed ? "justify-center px-0" : "px-3"
                    } ${
                      active
                        ? "bg-primary/10 text-primary"
                        : "text-muted hover:text-fg hover:bg-slate"
                    }`}
                  >
                    {active && (
                      <motion.span
                        layoutId="sidebar-active"
                        transition={{ duration: 0.25, ease }}
                        className="absolute left-0 top-1.5 bottom-1.5 w-0.5 bg-primary rounded-full"
                      />
                    )}
                    <Icon className="w-4 h-4 shrink-0" />
                    {!collapsed && <span className="truncate flex-1">{item.label}</span>}
                    {showIndexingDot && (
                      <span
                        className="w-2 h-2 rounded-full bg-primary animate-pulse shrink-0"
                        title="Indexing in progress"
                      />
                    )}
                  </Link>
                );
              })}
            </nav>

            {/* Developer Section */}
            <div className="pt-2 border-t border-graphite">
              {!collapsed ? (
                <button
                  type="button"
                  onClick={() => setDevOpen((v) => !v)}
                  className="w-full h-8 px-3 flex items-center justify-between text-[12px] font-medium text-subtle hover:text-fg rounded-[10px] hover:bg-slate transition-colors cursor-pointer"
                >
                  <span className="flex items-center gap-2">
                    <Code2 className="w-3.5 h-3.5" />
                    <span>Developer</span>
                  </span>
                  {devOpen ? (
                    <ChevronDown className="w-3.5 h-3.5" />
                  ) : (
                    <ChevronRight className="w-3.5 h-3.5" />
                  )}
                </button>
              ) : null}

              {(devOpen || collapsed) && (
                <nav className="space-y-0.5 mt-1">
                  {DEV_NAV.map((item) => {
                    const Icon = item.icon;
                    const active = isNavActive(item.href);
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        title={collapsed ? item.label : undefined}
                        className={`relative h-9 flex items-center gap-2.5 rounded-[10px] text-[13px] font-medium transition-colors ${
                          collapsed ? "justify-center px-0" : "px-3"
                        } ${
                          active
                            ? "bg-primary/10 text-primary"
                            : "text-muted hover:text-fg hover:bg-slate"
                        }`}
                      >
                        {active && (
                          <motion.span
                            layoutId="sidebar-active"
                            transition={{ duration: 0.25, ease }}
                            className="absolute left-0 top-1.5 bottom-1.5 w-0.5 bg-primary rounded-full"
                          />
                        )}
                        <Icon className="w-4 h-4 shrink-0" />
                        {!collapsed && <span className="truncate">{item.label}</span>}
                      </Link>
                    );
                  })}
                </nav>
              )}
            </div>
          </div>

          {/* Bottom Settings + User Menu */}
          <div className="p-3 border-t border-graphite space-y-1 shrink-0" ref={userMenuRef}>
            <Link
              href="/console/settings"
              title={collapsed ? "Settings" : undefined}
              className={`relative h-9 flex items-center gap-2.5 rounded-[10px] text-[13px] font-medium transition-colors ${
                collapsed ? "justify-center px-0" : "px-3"
              } ${
                isNavActive("/console/settings")
                  ? "bg-primary/10 text-primary"
                  : "text-muted hover:text-fg hover:bg-slate"
              }`}
            >
              {isNavActive("/console/settings") && (
                <motion.span
                  layoutId="sidebar-active"
                  transition={{ duration: 0.25, ease }}
                  className="absolute left-0 top-1.5 bottom-1.5 w-0.5 bg-primary rounded-full"
                />
              )}
              <Settings className="w-4 h-4 shrink-0" />
              {!collapsed && <span>Settings</span>}
            </Link>

            <div className="relative">
              <button
                type="button"
                aria-expanded={userMenuOpen}
                onClick={() => setUserMenuOpen((v) => !v)}
                className={`w-full h-10 flex items-center gap-2.5 rounded-[10px] hover:bg-slate transition-colors cursor-pointer ${
                  collapsed ? "justify-center px-0" : "px-2.5"
                }`}
              >
                <div className="w-6 h-6 rounded-full bg-primary-soft text-primary text-xs font-semibold flex items-center justify-center shrink-0">
                  {(authData?.user?.display_name || authData?.user?.email || "U")
                    .charAt(0)
                    .toUpperCase()}
                </div>
                {!collapsed && (
                  <>
                    <span className="text-[13px] font-medium text-fg truncate flex-1 text-left">
                      {authData?.user?.display_name || authData?.user?.email}
                    </span>
                    <ChevronDown className="w-3.5 h-3.5 text-subtle shrink-0" />
                  </>
                )}
              </button>

              {userMenuOpen && (
                <div className="absolute left-0 bottom-full mb-1.5 w-56 bg-carbon border border-graphite rounded-[14px] shadow-card z-50 p-1.5 text-[13px]">
                  <div className="px-2.5 pt-1 pb-2 mb-1 border-b border-graphite">
                    <div className="mb-1.5 text-[11px] font-medium text-subtle">Theme</div>
                    <ThemeSwitcher />
                  </div>
                  <button
                    type="button"
                    onClick={handleLogout}
                    className="w-full h-9 px-2.5 rounded-[10px] text-left text-fg hover:bg-slate flex items-center gap-2 cursor-pointer"
                  >
                    <LogOut className="w-4 h-4 text-subtle" />
                    <span>Sign out</span>
                  </button>
                  <button
                    type="button"
                    onClick={handleLogoutAll}
                    className="w-full h-9 px-2.5 rounded-[10px] text-left text-crimson hover:bg-slate flex items-center gap-2 cursor-pointer"
                  >
                    <LogOut className="w-4 h-4 text-crimson" />
                    <span>Sign out other sessions</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </aside>

        {/* Main Content Area */}
        <main className="flex-1 overflow-y-auto bg-obsidian p-4 pb-20 sm:p-6 md:pb-8">
          {children}
        </main>
      </div>

      {/* Mobile Bottom Tab Bar */}
      <nav
        aria-label="Mobile navigation"
        className="fixed inset-x-0 bottom-0 z-40 flex border-t border-graphite bg-carbon pb-[env(safe-area-inset-bottom)] md:hidden"
      >
        {MOBILE_TABS.map(({ href, label, icon: Icon }) => {
          const on = isNavActive(href);
          const showDot = href === "/sources" && isBatchActive;
          return (
            <Link
              key={href}
              href={href}
              aria-current={on ? "page" : undefined}
              className={`relative flex h-14 flex-1 flex-col items-center justify-center gap-1 text-[11px] font-medium ${
                on ? "text-primary" : "text-subtle"
              }`}
            >
              {on && (
                <motion.span
                  layoutId="mobile-tab"
                  transition={{ duration: 0.25, ease }}
                  className="absolute top-0 h-0.5 w-8 bg-primary"
                />
              )}
              <span className="relative">
                <Icon className="h-5 w-5" />
                {showDot && (
                  <span className="absolute -top-0.5 -right-1 w-2 h-2 rounded-full bg-primary animate-pulse" />
                )}
              </span>
              <span>{label}</span>
            </Link>
          );
        })}
        <button
          type="button"
          onClick={() => setMoreOpen(true)}
          className={`flex h-14 flex-1 flex-col items-center justify-center gap-1 text-[11px] font-medium cursor-pointer ${
            moreOpen ? "text-primary" : "text-subtle"
          }`}
        >
          <Ellipsis className="h-5 w-5" />
          <span>More</span>
        </button>
      </nav>

      {/* Mobile "More" Bottom Sheet */}
      <Sheet
        open={moreOpen}
        onClose={() => setMoreOpen(false)}
        title={authData?.tenant?.name || "Workspace"}
        description={authData?.user?.email}
      >
        <div className="space-y-5">
          <div className="space-y-1">
            {[
              { href: "/console", label: "Overview", icon: LayoutDashboard },
              { href: "/console/spaces", label: "Spaces", icon: Layers },
              { href: "/console/insights", label: "Insights", icon: BarChart3 },
              { href: "/console/settings", label: "Settings", icon: Settings },
            ].map(({ href, label, icon: Icon }) => (
              <Link
                key={href}
                href={href}
                className={`h-11 px-3 rounded-[10px] flex items-center gap-3 text-sm font-medium ${
                  isNavActive(href) ? "bg-primary/10 text-primary" : "text-fg hover:bg-slate"
                }`}
              >
                <Icon className="w-4 h-4" />
                <span>{label}</span>
              </Link>
            ))}
          </div>

          <div className="pt-3 border-t border-graphite space-y-1">
            <div className="px-3 pb-1 text-xs font-medium text-subtle">Developer</div>
            {DEV_NAV.map(({ href, label, icon: Icon }) => (
              <Link
                key={href}
                href={href}
                className={`h-11 px-3 rounded-[10px] flex items-center gap-3 text-sm font-medium ${
                  isNavActive(href) ? "bg-primary/10 text-primary" : "text-fg hover:bg-slate"
                }`}
              >
                <Icon className="w-4 h-4" />
                <span>{label}</span>
              </Link>
            ))}
          </div>

          <div className="pt-3 border-t border-graphite flex items-center justify-between px-1">
            <span className="text-xs text-muted">Theme</span>
            <div className="w-28">
              <ThemeSwitcher />
            </div>
          </div>

          <div className="pt-3 border-t border-graphite space-y-1">
            <button
              type="button"
              onClick={handleLogout}
              className="w-full h-11 px-3 rounded-[10px] text-left text-sm text-fg hover:bg-slate flex items-center gap-3 cursor-pointer"
            >
              <LogOut className="w-4 h-4 text-subtle" />
              <span>Sign out</span>
            </button>
            <button
              type="button"
              onClick={handleLogoutAll}
              className="w-full h-11 px-3 rounded-[10px] text-left text-sm text-crimson hover:bg-slate flex items-center gap-3 cursor-pointer"
            >
              <LogOut className="w-4 h-4 text-crimson" />
              <span>Sign out other sessions</span>
            </button>
          </div>
        </div>
      </Sheet>

      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  );
}

export default function ConsoleShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();

  const [authData, setAuthData] = useState<AuthMeResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [authStatusText, setAuthStatusText] = useState("Authenticating Ragify workspace...");
  const [transientOffline, setTransientOffline] = useState(false);
  const [retryTick, setRetryTick] = useState(0);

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

  if (loading) {
    return (
      <div className="min-h-screen bg-obsidian flex flex-col items-center justify-center gap-3 font-mono text-xs text-muted">
        <Loader2 className="w-5 h-5 animate-spin text-primary" />
        <span>{authStatusText}</span>
      </div>
    );
  }

  if (transientOffline) {
    return (
      <div className="min-h-screen bg-obsidian flex flex-col items-center justify-center gap-4 p-6 text-center">
        <div className="max-w-sm p-6 rounded-[14px] bg-carbon border border-graphite space-y-3">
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
              className="h-9 px-4 rounded-[10px] bg-primary text-primary-foreground text-xs font-semibold hover:bg-primary-hover cursor-pointer"
            >
              Retry Connection
            </button>
            <button
              type="button"
              onClick={() => router.push(`/login?redirect=${encodeURIComponent(pathname)}`)}
              className="h-9 px-4 rounded-[10px] bg-slate border border-graphite text-xs text-fg cursor-pointer"
            >
              Go to Login
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <IndexingProvider>
      <ConsoleShellInner authData={authData}>{children}</ConsoleShellInner>
    </IndexingProvider>
  );
}
