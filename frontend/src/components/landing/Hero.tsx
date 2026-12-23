"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  FileText,
  Table2,
  GitBranch,
  ArrowRight,
  Play,
  ChevronDown,
  CheckCircle2,
  Quote,
} from "lucide-react";

const HERO_DEMOS = [
  {
    id: "policy",
    label: "PDF Policy",
    icon: FileText,
    source: "handbook.pdf",
    meta: "Page 3 • Verified",
    question: "How many days of annual leave do full-time staff receive?",
    answer:
      "Full-time staff receive 24 days of paid annual leave per calendar year, accrued monthly from the start date.",
    excerpt:
      "Section 4.2 — Leave Entitlement: Full-time employees are entitled to 24 days of paid annual leave each year...",
    score: "96% grounded",
  },
  {
    id: "csv",
    label: "CSV Data",
    icon: Table2,
    source: "enrollments_2026.csv",
    meta: "SQL fast-path • 1,240 rows",
    question: "Which department has the highest average score?",
    answer:
      "Computer Science leads with an average score of 88.4 across 312 active records, followed by Data Engineering at 85.1.",
    excerpt:
      "Computed directly via read-only SQL aggregation over 1,240 rows (0 hallucinated figures).",
    score: "100% exact",
  },
  {
    id: "diagram",
    label: "Architecture",
    icon: GitBranch,
    source: "system_design.docx",
    meta: "Page 7 • Diagram",
    question: "Explain the ingestion pipeline with a flow",
    answer:
      "Files pass through text extraction, adaptive paragraph chunking, and hybrid vector + keyword indexing before verification.",
    excerpt:
      "Upload -> Parse & Clean -> Adaptive Chunks -> pgvector + BM25 -> Evidence Gate -> Cited Answer",
    score: "94% grounded",
  },
];

export default function Hero() {
  const [activeIdx, setActiveIdx] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => {
      setActiveIdx((prev) => (prev + 1) % HERO_DEMOS.length);
    }, 5200);
    return () => clearInterval(timer);
  }, []);

  const demo = HERO_DEMOS[activeIdx];
  const DemoIcon = demo.icon;

  const scrollToHowItWorks = () => {
    const el = document.getElementById("how-it-works");
    if (el) el.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <section className="relative min-h-[88vh] overflow-hidden flex items-center pt-28 pb-16">
      {/* Subtle architectural grid */}
      <div
        className="absolute inset-0 pointer-events-none"
        style={{
          backgroundImage: `
            linear-gradient(to right, rgb(var(--foreground) / 0.035) 1px, transparent 1px),
            linear-gradient(to bottom, rgb(var(--foreground) / 0.035) 1px, transparent 1px)
          `,
          backgroundSize: "48px 48px",
        }}
      />

      <div className="relative z-10 max-w-7xl mx-auto w-full px-6 grid lg:grid-cols-12 gap-12 items-center">
        {/* Left: Copy & Primary Actions */}
        <div className="lg:col-span-6">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
            className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-slate border border-graphite text-xs font-medium text-muted mb-6"
          >
            <span className="w-1.5 h-1.5 rounded-full bg-primary" />
            <span>Citation-verified AI workspace</span>
          </motion.div>

          <motion.h1
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.06, duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
            className="text-4xl sm:text-5xl lg:text-6xl font-bold tracking-tight text-fg font-heading leading-[1.06]"
          >
            Turn your files
            <br />
            into an AI
            <br />
            <span className="text-muted">that proves every <span className="text-primary">answer.</span></span>
          </motion.h1>

          <motion.p
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.14, duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
            className="mt-5 text-muted text-base md:text-lg max-w-lg font-body leading-relaxed"
          >
            Upload PDFs, spreadsheets, Word files, or website links. Build a custom assistant that answers strictly from your data with exact page citations.
          </motion.p>

          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.22, duration: 0.4, ease: [0.16, 1, 0.3, 1] }}
            className="mt-8 flex flex-wrap items-center gap-3"
          >
            <Link href="/signup">
              <button
                type="button"
                className="group bg-primary text-primary-foreground px-6 h-11 rounded-full font-semibold font-body text-sm hover:bg-primary-hover transition-colors flex items-center gap-2 cursor-pointer"
              >
                <span>Get Started — Free</span>
                <ArrowRight className="w-4 h-4 transition-transform duration-150 group-hover:translate-x-0.5" strokeWidth={1.8} />
              </button>
            </Link>

            <button
              type="button"
              onClick={scrollToHowItWorks}
              className="bg-card border border-graphite text-fg px-5 h-11 rounded-full text-sm font-medium font-body hover:bg-slate transition-colors flex items-center gap-2 cursor-pointer"
            >
              <Play className="w-3.5 h-3.5 text-primary" strokeWidth={1.75} />
              <span>How it Works</span>
            </button>
          </motion.div>
        </div>

        {/* Right: Interactive Live Product Preview */}
        <motion.div
          initial={{ opacity: 0, y: 24 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.18, duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
          className="lg:col-span-6 w-full"
        >
          <div className="rounded-card border border-graphite bg-card shadow-card overflow-hidden">
            {/* Preview Top Bar + Sample Switcher */}
            <div className="px-4 py-3 border-b border-graphite bg-slate/70 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5">
                {HERO_DEMOS.map((item, idx) => {
                  const Icon = item.icon;
                  const active = idx === activeIdx;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setActiveIdx(idx)}
                      className={`relative px-3 py-1.5 rounded-full text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer ${
                        active ? "text-primary-foreground" : "text-muted hover:text-fg"
                      }`}
                    >
                      {active && (
                        <motion.span
                          layoutId="hero-demo-pill"
                          transition={{ type: "spring", stiffness: 380, damping: 28 }}
                          className="absolute inset-0 rounded-full bg-primary"
                        />
                      )}
                      <Icon className="w-3.5 h-3.5 relative z-10" />
                      <span className="relative z-10">{item.label}</span>
                    </button>
                  );
                })}
              </div>
              <span className="text-[11px] font-mono text-primary font-medium tabular-nums">
                {demo.score}
              </span>
            </div>

            {/* Animated Conversation & Citation Card */}
            <div className="p-5 sm:p-6 min-h-[290px] flex flex-col justify-between">
              <AnimatePresence mode="wait">
                <motion.div
                  key={demo.id}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.24, ease: [0.16, 1, 0.3, 1] }}
                  className="space-y-4"
                >
                  {/* User Question */}
                  <div className="flex justify-end">
                    <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-primary/10 border border-primary/20 px-4 py-2.5 text-sm text-fg font-medium">
                      {demo.question}
                    </div>
                  </div>

                  {/* Grounded Assistant Response */}
                  <div className="rounded-2xl bg-slate border border-graphite p-4 space-y-3">
                    <div className="flex items-center justify-between text-xs text-muted">
                      <span className="inline-flex items-center gap-1.5 font-medium text-fg">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald" />
                        Verified Answer
                      </span>
                      <span className="font-mono text-[11px]">{demo.meta}</span>
                    </div>
                    <p className="text-sm text-fg leading-relaxed">
                      {demo.answer}
                    </p>
                    <div className="pt-2.5 border-t border-graphite flex items-start gap-2 text-xs text-muted">
                      <Quote className="w-3.5 h-3.5 text-primary shrink-0 mt-0.5" />
                      <span className="font-mono text-[11px] leading-relaxed">
                        {demo.excerpt}
                      </span>
                    </div>
                  </div>
                </motion.div>
              </AnimatePresence>

              {/* Source Pill Footer */}
              <div className="mt-4 pt-3 border-t border-graphite flex items-center justify-between text-xs text-muted">
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-primary-soft text-primary font-mono text-[11px] font-medium">
                  <DemoIcon className="w-3 h-3" />
                  {demo.source}
                </span>
                <span className="font-mono text-[11px]">Zero unverified claims</span>
              </div>
            </div>
          </div>
        </motion.div>
      </div>

      {/* Scroll Down Indicator */}
      <button
        type="button"
        onClick={scrollToHowItWorks}
        className="absolute bottom-4 left-1/2 -translate-x-1/2 z-20 hidden md:flex flex-col items-center gap-1 text-muted hover:text-fg transition-colors p-2 cursor-pointer"
      >
        <span className="text-[11px] font-mono">Scroll</span>
        <ChevronDown className="w-4 h-4 animate-bounce" strokeWidth={1.5} />
      </button>
    </section>
  );
}
