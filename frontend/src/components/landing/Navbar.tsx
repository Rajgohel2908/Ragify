"use client";

import { useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import Link from "next/link";
import { usePathname } from "next/navigation";
import RagifyLogo from "@/components/RagifyLogo";
import ThemeSwitcher from "@/components/ThemeSwitcher";
import { Menu, X } from "lucide-react";
import { ease, fast } from "@/lib/motion";

const navLinks = [
  { label: "How it works", href: "#how-it-works", id: "how-it-works" },
  { label: "Use cases", href: "#use-cases", id: "use-cases" },
  { label: "Docs", href: "/docs", id: "docs" },
];

export default function Navbar() {
  const pathname = usePathname();
  const [scrolled, setScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [activeId, setActiveId] = useState<string>(
    pathname?.startsWith("/docs") ? "docs" : "how-it-works"
  );

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 16);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    if (!mobileOpen) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [mobileOpen]);

  const handleClick = (
    e: React.MouseEvent<HTMLAnchorElement>,
    href: string,
    id: string
  ) => {
    setActiveId(id);
    setMobileOpen(false);
    if (href.startsWith("#")) {
      e.preventDefault();
      const el = document.getElementById(id);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "start" });
        window.history.replaceState(null, "", href);
      }
    }
  };

  return (
    <>
      <header
        className={`fixed top-0 inset-x-0 z-40 h-16 transition-colors duration-200 ${
          scrolled
            ? "bg-obsidian/85 backdrop-blur-md border-b border-graphite"
            : "bg-transparent"
        }`}
      >
        <nav className="max-w-6xl mx-auto h-full px-4 sm:px-6 flex items-center justify-between gap-4">
          <Link href="/" className="flex items-center shrink-0">
            <RagifyLogo size="sm" iconSize={28} />
          </Link>

          {/* Desktop Links with 2px sliding active indicator */}
          <div className="hidden md:flex items-center gap-1">
            {navLinks.map((link) => {
              const active = activeId === link.id;
              return (
                <a
                  key={link.href}
                  href={link.href}
                  onClick={(e) => handleClick(e, link.href, link.id)}
                  className={`relative h-10 px-3 inline-flex items-center text-[13px] font-medium transition-colors ${
                    active ? "text-fg" : "text-muted hover:text-fg"
                  }`}
                >
                  <span>{link.label}</span>
                  {active && (
                    <motion.span
                      layoutId="nav-line"
                      transition={{ duration: 0.25, ease }}
                      className="absolute inset-x-3 bottom-0 h-0.5 bg-primary"
                    />
                  )}
                </a>
              );
            })}
          </div>

          {/* Desktop Actions */}
          <div className="hidden md:flex items-center gap-3">
            <div className="w-[88px]">
              <ThemeSwitcher />
            </div>
            <Link
              href="/login"
              className="px-3 h-9 inline-flex items-center text-[13px] font-medium text-muted hover:text-fg transition-colors"
            >
              Sign in
            </Link>
            <Link
              href="/signup"
              className="h-9 px-4 inline-flex items-center rounded-[10px] bg-primary text-primary-foreground text-[13px] font-semibold hover:bg-primary-hover transition-colors"
            >
              Get started
            </Link>
          </div>

          {/* Mobile Menu Trigger */}
          <button
            type="button"
            aria-label="Open menu"
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen(true)}
            className="md:hidden w-10 h-10 inline-flex items-center justify-center rounded-[10px] text-fg hover:bg-slate transition-colors cursor-pointer"
          >
            <Menu className="w-5 h-5" />
          </button>
        </nav>
      </header>

      {/* Full-screen Mobile Sheet */}
      <AnimatePresence>
        {mobileOpen && (
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label="Mobile navigation"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={fast}
            className="fixed inset-0 z-50 bg-obsidian flex flex-col justify-between p-6 pb-[calc(1.5rem+env(safe-area-inset-bottom))] md:hidden"
          >
            <div>
              <div className="flex items-center justify-between h-12">
                <Link href="/" onClick={() => setMobileOpen(false)}>
                  <RagifyLogo size="sm" iconSize={28} />
                </Link>
                <button
                  type="button"
                  aria-label="Close menu"
                  onClick={() => setMobileOpen(false)}
                  className="w-10 h-10 inline-flex items-center justify-center rounded-[10px] text-fg hover:bg-slate cursor-pointer"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              <div className="mt-8 flex flex-col">
                {navLinks.map((link) => (
                  <a
                    key={link.href}
                    href={link.href}
                    onClick={(e) => handleClick(e, link.href, link.id)}
                    className="h-14 flex items-center text-2xl font-heading font-semibold text-fg border-b border-graphite"
                  >
                    {link.label}
                  </a>
                ))}
              </div>
            </div>

            <div className="space-y-4">
              <div className="flex items-center justify-between py-2 border-t border-graphite">
                <span className="text-sm text-muted">Theme</span>
                <div className="w-28">
                  <ThemeSwitcher />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <Link
                  href="/login"
                  onClick={() => setMobileOpen(false)}
                  className="h-12 rounded-[10px] border border-graphite bg-slate text-fg text-sm font-medium inline-flex items-center justify-center"
                >
                  Sign in
                </Link>
                <Link
                  href="/signup"
                  onClick={() => setMobileOpen(false)}
                  className="h-12 rounded-[10px] bg-primary text-primary-foreground text-sm font-semibold inline-flex items-center justify-center"
                >
                  Get started
                </Link>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
