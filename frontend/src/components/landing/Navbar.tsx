"use client";

import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import Link from "next/link";
import { RagifyMark } from "@/components/RagifyLogo";
import ThemeSwitcher from "@/components/ThemeSwitcher";
import { ArrowUpRight } from "lucide-react";

const navLinks = [
  { label: "How it Works", href: "#how-it-works" },
  { label: "Features", href: "#features" },
  { label: "Use Cases", href: "#use-cases" },
  { label: "Docs", href: "/docs" },
];

export default function Navbar() {
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 32);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const handleClick = (e: React.MouseEvent<HTMLAnchorElement>, href: string) => {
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
      className="fixed top-0 left-0 right-0 z-50 flex justify-center px-4 pt-4 pointer-events-none"
      initial={{ y: -60, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      /* Principle 6: Slow in & slow out with spring settle */
      transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
    >
      <nav
        className={[
          "pointer-events-auto flex items-center justify-between w-full max-w-5xl h-16 pl-6 pr-4 rounded-full border border-fg/10 backdrop-blur-xl transition-all duration-300 shadow-[0_20px_50px_rgb(var(--shadow-color)/calc(0.8*var(--shadow-strength)))]",
          scrolled ? "bg-obsidian/95 border-fg/15" : "bg-obsidian/80",
        ].join(" ")}
      >
        {/* Brand Logo with Principle 1: Squash & Stretch + Principle 2: Anticipation */}
        <Link href="/" className="flex items-center gap-[10px] shrink-0 group select-none relative py-2">
          <motion.div
            className="w-8 h-8"
            whileHover={{ scale: 1.08, rotate: 4 }}
            whileTap={{ scaleX: 1.1, scaleY: 0.88 }}
            transition={{ type: "spring", stiffness: 450, damping: 20 }}
          >
            <RagifyMark size={32} />
          </motion.div>
          <span className="inline-flex items-baseline leading-none">
            <span
              style={{ fontFamily: 'var(--font-ragify-l, "Niconne", cursive)' }}
              className="text-[29px] font-normal text-fg -translate-y-[1px]"
            >
              R
            </span>
            <span
              style={{
                fontFamily: 'var(--font-ragify-sans, "Satoshi", sans-serif)',
                fontWeight: 300,
                letterSpacing: "0.22em",
              }}
              className="text-[18px] ml-[3px] uppercase text-fg/95 font-light"
            >
              AGIFY
            </span>
          </span>
        </Link>

        {/* Nav links + CTA */}
        <div className="flex items-center gap-6">
          {/* Principle 14: Bigger Hit Areas & Principle 15: Hick's Law */}
          <div className="hidden lg:flex items-center gap-2">
            {navLinks.map((link) => (
              <a
                key={link.href}
                href={link.href}
                onClick={(e) => handleClick(e, link.href)}
                /* Hit area expanded with px-3 py-2 -my-2 relative for effortless clicking */
                className="relative px-3 py-2 text-xs font-mono text-fg/60 hover:text-fg rounded-lg transition-colors duration-150 hover:bg-fg/[0.04] before:absolute before:-inset-1 before:content-['']"
              >
                {link.label}
              </a>
            ))}
          </div>

          {/* Action buttons */}
          <div className="flex items-center gap-2">
            <div className="hidden sm:block w-[84px]">
              <ThemeSwitcher />
            </div>
            <Link
              href="/login"
              className="px-3.5 py-2 text-xs font-medium text-fg/75 hover:text-fg transition-colors"
            >
              Sign In
            </Link>
            <Link href="/signup">
              <motion.button
                whileHover={{ scale: 1.03 }}
                whileTap={{ scaleX: 1.05, scaleY: 0.92 }}
                transition={{ type: "spring", stiffness: 500, damping: 22 }}
                className="group relative bg-primary text-primary-foreground text-xs font-semibold px-4 py-2.5 rounded-full font-body hover:brightness-110 active:brightness-95 transition-all shadow-[0_0_20px_rgb(var(--primary)/0.3)] flex items-center gap-1.5 cursor-pointer overflow-hidden"
              >
                <span>Get Started</span>
                {/* Principle 2: Anticipation windup — arrow pulls back slightly then drives forward */}
                <motion.div
                  className="flex items-center"
                  initial={{ x: 0 }}
                  whileHover={{ x: [0, -2, 3] }}
                  transition={{ duration: 0.25, ease: "easeInOut" }}
                >
                  <ArrowUpRight className="w-3.5 h-3.5 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
                </motion.div>
              </motion.button>
            </Link>
          </div>
        </div>
      </nav>
    </motion.header>
  );
}
