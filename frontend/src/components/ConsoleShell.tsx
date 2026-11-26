"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Crosshair,
  Layers,
  Bot,
  Key,
  Settings,
  LayoutDashboard,
  LogOut,
  ChevronDown,
  ShieldAlert,
  Loader2,
  Database,
  MessageSquare,
  GitCompare,
  Cpu,
  CheckSquare,
  Activity,
  Menu,
  X,
  Link2,
  ShieldCheck,
  Terminal,
  BookOpen,
} from "lucide-react";
import { getMe, logout, logoutAll, AuthMeResponse } from "@/lib/auth";

export default function ConsoleShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();

  const [authData, setAuthData] = useState<AuthMeResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);

  useEffect(() => {
    let mounted = true;
    getMe().then((data) => {
      if (!mounted) return;
      if (!data) {
        router.push(`/login?redirect=${encodeURIComponent(pathname)}`);
      } else {
        setAuthData(data);
        setLoading(false);
      }
    });
    return () => {
      mounted = false;
    };
  }, [router, pathname]);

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
      <div className="min-h-screen bg-[#080808] flex flex-col items-center justify-center gap-3 font-mono text-xs text-white/70">
        <Loader2 className="w-6 h-6 animate-spin text-[#C8F432]" />
        <span>Authenticating Locus workspace...</span>
      </div>
    );
  }

  const navSections = [
    {
      title: "WORKSPACE",
      items: [
        { href: "/console", label: "Overview", icon: LayoutDashboard },
        { href: "/console/spaces", label: "Knowledge Spaces", icon: Layers },
        { href: "/console/assistants", label: "Assistants", icon: Bot },
        { href: "/console/keys", label: "API Keys", icon: Key },
      ],
    },
    {
      title: "CONNECTIONS & ACCESS",
      items: [
        { href: "/console/connectors", label: "Connectors", icon: Link2 },
        { href: "/console/access", label: "Access & Semantics", icon: ShieldCheck },
        { href: "/console/simulate", label: "Simulate Query", icon: Terminal },
      ],
    },
    {
      title: "DATA & RAG",
      items: [
        { href: "/sources", label: "Sources", icon: Database },
        { href: "/ask", label: "Chat & Ask", icon: MessageSquare },
        { href: "/compare", label: "Strategy Compare", icon: GitCompare },
        { href: "/pipeline", label: "Pipeline", icon: Cpu },
      ],
    },
    {
      title: "QUALITY & HEALTH",
      items: [
        { href: "/evaluation", label: "Evaluation", icon: CheckSquare },
        { href: "/doctor", label: "Doctor", icon: Activity },
      ],
    },
    {
      title: "SETTINGS",
      items: [
        { href: "/console/settings", label: "Settings", icon: Settings },
        { href: "/docs", label: "Documentation", icon: BookOpen },
      ],
    },
  ];

  const sidebarContent = (
    <div className="flex flex-col h-full justify-between">
      <div className="p-4 space-y-5 overflow-y-auto">
        {/* Brand Header */}
        <div className="flex items-center justify-between px-1">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-[#131316] border border-[#1E1E22] flex items-center justify-center text-[#C8F432]">
              <Crosshair className="w-5 h-5" />
            </div>
            <span className="font-heading font-bold text-xl tracking-tight text-white">
              LOCUS
            </span>
          </Link>
          {isMobileMenuOpen && (
            <button
              onClick={() => setIsMobileMenuOpen(false)}
              className="md:hidden p-1.5 rounded-lg text-white/60 hover:text-white hover:bg-white/10"
            >
              <X className="w-5 h-5" />
            </button>
          )}
        </div>

        {/* Workspace Header Card */}
        <div className="p-2.5 rounded-xl bg-[#131316] border border-[#1E1E22]">
          <div className="text-xs font-semibold text-white truncate">
            {authData?.tenant?.name || "Workspace"}
          </div>
          <div className="text-[10px] text-[#71717A] capitalize truncate">
            {authData?.role}
          </div>
        </div>

        {/* Nav Sections */}
        <div className="space-y-4 pt-1">
          {navSections.map((sec) => (
            <div key={sec.title}>
              <div className="px-3 mb-1 text-[10px] font-mono font-medium text-[#71717A] uppercase tracking-wider">
                {sec.title}
              </div>
              <nav className="space-y-0.5">
                {sec.items.map((item) => {
                  const Icon = item.icon;
                  const active =
                    pathname === item.href ||
                    (item.href !== "/console" && pathname?.startsWith(item.href));
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      className={`flex items-center gap-3 px-3 py-2 rounded-xl text-xs font-medium transition-colors ${
                        active
                          ? "bg-[#C8F432]/10 text-[#C8F432] border border-[#C8F432]/20 font-semibold"
                          : "text-[#A1A1AA] hover:text-white hover:bg-[#131316]"
                      }`}
                    >
                      <Icon className="w-4 h-4 shrink-0" />
                      <span className="truncate">{item.label}</span>
                    </Link>
                  );
                })}
              </nav>
            </div>
          ))}
        </div>
      </div>

      {/* User Profile Card */}
      <div className="p-4 border-t border-[#1E1E22] shrink-0">
        <div className="relative">
          <button
            type="button"
            onClick={() => setUserMenuOpen(!userMenuOpen)}
            className="w-full flex items-center justify-between p-2 rounded-xl hover:bg-[#131316] transition-colors text-left"
          >
            <div className="truncate">
              <div className="text-xs font-semibold text-white truncate">
                {authData?.user?.display_name || authData?.user?.email}
              </div>
              <div className="text-[10px] text-[#A1A1AA] truncate flex items-center gap-1.5">
                <span className="capitalize font-mono text-[#C8F432]/80">{authData?.role}</span>
                <span>•</span>
                <span className="text-[#71717A] truncate">{authData?.user?.email}</span>
              </div>
            </div>
            <ChevronDown className="w-3.5 h-3.5 text-[#71717A] shrink-0 ml-1" />
          </button>

          {userMenuOpen && (
            <div className="absolute left-0 right-0 bottom-full mb-1.5 bg-[#0E0E10] border border-[#1E1E22] rounded-xl shadow-card z-50 py-1 text-xs">
              <button
                onClick={handleLogout}
                className="w-full px-3 py-2 text-left text-white hover:bg-[#131316] flex items-center gap-2 text-xs"
              >
                <LogOut className="w-3.5 h-3.5 text-[#71717A]" />
                <span>Sign Out</span>
              </button>
              <button
                onClick={handleLogoutAll}
                className="w-full px-3 py-2 text-left text-red-400 hover:bg-[#131316] flex items-center gap-2 text-xs"
              >
                <LogOut className="w-3.5 h-3.5 text-red-400" />
                <span>Sign Out Other Sessions</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#080808] text-white flex flex-col font-sans">
      {/* 1. Support Access Banner */}
      {authData?.tenant?.support_access_active && (
        <div className="bg-purple-950/80 border-b border-purple-800/80 px-4 py-2 flex items-center justify-between text-xs text-purple-200 shrink-0">
          <div className="flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-purple-400" />
            <span className="font-semibold">Locus Support Access Active</span>
            <span className="text-purple-300">
              — An operator is currently authorized to inspect this workspace.
            </span>
          </div>
        </div>
      )}

      {/* Mobile Top Header */}
      <div className="md:hidden flex items-center justify-between px-4 py-3 bg-[#0E0E10] border-b border-[#1E1E22] shrink-0">
        <Link href="/" className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-xl bg-[#131316] border border-[#1E1E22] flex items-center justify-center text-[#C8F432]">
            <Crosshair className="w-4 h-4" />
          </div>
          <span className="font-heading font-bold text-lg text-white">LOCUS</span>
        </Link>
        <button
          onClick={() => setIsMobileMenuOpen(!isMobileMenuOpen)}
          className="p-2 rounded-xl text-white/70 hover:text-white hover:bg-white/10"
        >
          <Menu className="w-5 h-5" />
        </button>
      </div>

      <div className="flex flex-1 overflow-hidden relative">
        {/* Desktop Sidebar */}
        <aside className="w-64 bg-[#0E0E10] border-r border-[#1E1E22] flex flex-col justify-between hidden md:flex shrink-0">
          {sidebarContent}
        </aside>

        {/* Mobile Slide-out Drawer */}
        {isMobileMenuOpen && (
          <div className="fixed inset-0 z-50 md:hidden flex">
            <div
              className="fixed inset-0 bg-black/80 backdrop-blur-sm"
              onClick={() => setIsMobileMenuOpen(false)}
            />
            <aside className="relative w-72 max-w-[85vw] bg-[#0E0E10] border-r border-[#1E1E22] flex flex-col z-50 h-full">
              {sidebarContent}
            </aside>
          </div>
        )}

        {/* Main Content Area */}
        <main className="flex-1 overflow-y-auto bg-[#080808] p-4 sm:p-8">
          {children}
        </main>
      </div>
    </div>
  );
}
