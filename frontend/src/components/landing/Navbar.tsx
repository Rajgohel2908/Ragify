"use client";

import { useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import Link from "next/link";
import { RagifyMark } from "@/components/RagifyLogo";
import ThemeSwitcher from "@/components/ThemeSwitcher";
import { ArrowUpRight, Menu, X } from "lucide-react";

const navLinks = [
  { label: "How it Works", href: "#how-it-works" },
  { label: "Features", href: "#features" },
  { label: "Use Cases", href: "#use-cases" },
  { label: "Docs", href: "/docs" },
];

export default function Navbar() {
  const [scrolled, setScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 32);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const handleClick = (e: React.MouseEvent<HTMLAnchorElement>, href: string) => {
    setMobileOpen(false);
    if (href.startsWith("#")) {
      e.preventDefault();
      const id = href.replace("#", "");
      const el = document.getElementById(id);
      if (el) {
        el.scrollIntoView({ behavior: "smooth", block: "start" });
        window.history.replaceState(null, "", href);
      }
    }
  };

  return (
    <motion.header
      className="fixed top-0 left-0 right-0 z-50 flex flex-col items-center px-4 pt-4 pointer-events-none"
      initial={{ y: -40, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      transition={{ duration: 0.4, ease: [0.16, 1, 0.3, 1] }}
    >
      <nav
        className={[
          "pointer-events-auto flex items-center justify-between w-full max-w-5xl h-14 pl-5 pr-3 rounded-full border border-graphite backdrop-blur-xl transition-colors duration-200 shadow-card",
          scrolled ? "bg-carbon/95" : "bg-carbon/85",
        ].join(" ")}
      >
        <Link href="/" className="flex items-center gap-2.5 shrink-0 group select-none py-1">
          <div className="w-7 h-7 transition-transform duration-200 group-hover:scale-105">
            <RagifyMark size={28} />
          </div>
          <span className="inline-flex items-baseline leading-none">
            <span
              style={{ fontFamily: 'var(--font-ragify-l, "Niconne", cursive)' }}
              className="text-[26px] font-normal text-fg -translate-y-[1px]"
            >
              R
            </span>
            <span
              style={{
                fontFamily: 'var(--font-ragify-sans, "Plus Jakarta Sans", sans-serif)',
                fontWeight: 400,
                letterSpacing: "0.22em",
              }}
              className="text-[16px] ml-[3px] uppercase text-fg/95"
            >
              AGIFY
            </span>
          </span>
        </Link>

        {/* Desktop Links */}
        <div className="hidden lg:flex items-center gap-1">
          {navLinks.map((link) => (
            <a
              key={link.href}
              href={link.href}
              onClick={(e) => handleClick(e, link.href)}
              className="px-3 py-1.5 text-xs font-medium text-muted hover:text-fg rounded-full transition-colors duration-150 hover:bg-slate"
            >
              {link.label}
            </a>
          ))}
        </div>

        {/* Action buttons */}
        <div className="flex items-center gap-2">
          <div className="hidden sm:block w-[88px]">
            <ThemeSwitcher />
          </div>
          <Link
            href="/login"
            className="hidden sm:inline-flex px-3 py-1.5 text-xs font-medium text-muted hover:text-fg transition-colors"
          >
            Sign In
          </Link>
          <Link href="/signup">
            <button
              type="button"
              className="group bg-primary text-primary-foreground text-xs font-semibold h-9 px-4 rounded-full hover:bg-primary-hover transition-colors flex items-center gap-1.5 cursor-pointer"
            >
              <span>Get Started</span>
              <ArrowUpRight className="w-3.5 h-3.5 transition-transform duration-150 group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
            </button>
          </Link>
          <button
            type="button"
            aria-label={mobileOpen ? "Close menu" : "Open menu"}
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen((v) => !v)}
            className="lg:hidden inline-flex items-center justify-center w-9 h-9 rounded-full text-muted hover:text-fg hover:bg-slate transition-colors cursor-pointer"
          >
            {mobileOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
          </button>
        </div>
      </nav>

      {/* Mobile Dropdown */}
      <AnimatePresence>
        {mobileOpen && (
          <motion.div
            initial={{ opacity: 0, y: -8, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -8, scale: 0.98 }}
            transition={{ duration: 0.18, ease: [0.16, 1, 0.3, 1] }}
            className="pointer-events-auto lg:hidden mt-2 w-full max-w-5xl rounded-card border border-graphite bg-carbon/95 backdrop-blur-xl p-4 shadow-card space-y-3"
          >
            <div className="flex flex-col gap-1">
              {navLinks.map((link) => (
                <a
                  key={link.href}
                  href={link.href}
                  onClick={(e) => handleClick(e, link.href)}
                  className="px-3 py-2 text-sm font-medium text-muted hover:text-fg hover:bg-slate rounded-lg transition-colors"
                >
                  {link.label}
                </a>
              ))}
              <Link
                href="/login"
                onClick={() => setMobileOpen(false)}
                className="sm:hidden px-3 py-2 text-sm font-medium text-muted hover:text-fg hover:bg-slate rounded-lg transition-colors"
              >
                Sign In
              </Link>
            </div>
            <div className="pt-2 border-t border-graphite flex items-center justify-between sm:hidden">
              <span className="text-xs text-muted">Theme</span>
              <div className="w-28">
                <ThemeSwitcher />
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.header>
  );
}
