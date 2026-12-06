"use client";

import { motion } from "framer-motion";
import { RagifyMark } from "@/components/RagifyLogo";
import { Star } from "lucide-react";

const footerLinks = [
  { label: "Documentation", href: "/docs" },
  { label: "Features", href: "#features" },
  { label: "How it Works", href: "#how-it-works" },
  { label: "Use Cases", href: "#use-cases" },
];

function GitHubStarButton() {
  return (
    <motion.a
      href="https://github.com/Rajgohel2908/Ragify"
      target="_blank"
      rel="noopener noreferrer"
      whileHover={{ scale: 1.04 }}
      whileTap={{ scaleX: 1.05, scaleY: 0.92 }} // Principle 1: Squash & Stretch
      transition={{ type: "spring", stiffness: 400, damping: 20 }}
      className="relative inline-flex items-center gap-2 border border-fg/10 hover:border-primary/50 bg-fg/[0.04] hover:bg-fg/[0.08] rounded-full px-5 py-2.5 text-xs text-fg/70 hover:text-fg transition-colors duration-200 font-mono shadow-md before:absolute before:-inset-1 before:content-['']"
    >
      <Star className="w-3.5 h-3.5 text-primary fill-primary" />
      <span>Star Ragify on GitHub</span>
    </motion.a>
  );
}

export default function Footer() {
  return (
    <footer className="bg-obsidian border-t border-fg/10 relative overflow-hidden before:absolute before:inset-x-0 before:top-0 before:h-px before:bg-gradient-to-r before:from-transparent before:via-primary/30 before:to-transparent">
      <div className="max-w-6xl mx-auto px-6 sm:px-8 py-14">
        {/* Top row */}
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-8">
          {/* Left — logo + tagline */}
          <div className="flex flex-col gap-2">
            <div className="flex items-center gap-2.5">
              <RagifyMark size={24} />
              <span className="inline-flex items-baseline leading-none">
                <span
                  style={{ fontFamily: 'var(--font-ragify-l, "Niconne", cursive)' }}
                  className="text-[26px] font-normal text-fg -translate-y-[1px]"
                >
                  R
                </span>
                <span
                  style={{
                    fontFamily: 'var(--font-ragify-sans, "Satoshi", sans-serif)',
                    fontWeight: 300,
                    letterSpacing: "0.22em",
                  }}
                  className="text-[15px] ml-[2.5px] uppercase text-fg/95 font-light"
                >
                  AGIFY
                </span>
              </span>
            </div>
            <span className="text-fg/40 text-[11px] font-mono tracking-widest">
              TRAIN &bull; EMBED &bull; RETRIEVE
            </span>
          </div>

          {/* Center — links with Principle 14: Bigger Hit Areas */}
          <div className="flex flex-wrap items-center gap-7">
            {footerLinks.map((link) => (
              <a
                key={link.label}
                href={link.href}
                className="relative text-xs font-mono text-fg/50 hover:text-primary transition-colors duration-150 py-1 before:absolute before:-inset-2 before:content-['']"
              >
                {link.label}
              </a>
            ))}
          </div>

          {/* Right — star + built info */}
          <div className="flex flex-col items-start md:items-end gap-2.5">
            <GitHubStarButton />
            <span className="text-[11px] text-fg/30 font-mono">
              Designed for verifiable knowledge retrieval
            </span>
          </div>
        </div>

        {/* Bottom row */}
        <div className="mt-12 pt-6 border-t border-fg/5 flex flex-col sm:flex-row items-center justify-between gap-4">
          <p className="text-[11px] text-fg/30 font-mono text-center sm:text-left">
            &copy; 2026 Ragify &bull; Place where knowledge lives.
          </p>
          <div className="flex items-center gap-2 text-[11px] font-mono text-fg/40">
            <span className="w-1.5 h-1.5 rounded-full bg-primary animate-pulse" />
            <span>Powered by Google Gemini</span>
          </div>
        </div>
      </div>
    </footer>
  );
}
