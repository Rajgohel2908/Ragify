"use client";

import React, { useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  FileText,
  Layers,
  ShieldCheck,
  Cpu,
  BookOpen,
  Share2,
} from "lucide-react";
import Button from "@/components/ui/Button";
import Panel from "@/components/ui/Panel";
import EvidenceDemo, {
  EvidenceSample,
  HERO_SAMPLE,
} from "@/components/landing/EvidenceDemo";
import { ease } from "@/lib/motion";

const TRY_SAMPLES: EvidenceSample[] = [
  HERO_SAMPLE,
  {
    id: "sql",
    chip: "CS average score",
    question: "What is the average score in Computer Science?",
    answer: "The average score for Computer Science is 88.4 across 312 records.",
    citation: "1",
    source: "enrollments_2026.csv • SQL query (312 rows)",
    before: "SELECT ROUND(AVG(score), 1) FROM enrollments WHERE department = 'Computer Science' → ",
    highlight: "88.4",
    after: " (computed directly over active rows).",
  },
  {
    id: "missing",
    chip: "Gym reimbursement?",
    question: "Does the company reimburse international gym memberships?",
    answer:
      "I searched handbook.pdf and did not find any policy covering international gym reimbursements.",
    insufficient: true,
  },
];

const HOW_STEPS = [
  {
    num: "01",
    title: "Upload",
    body: "Add PDFs, Word documents, spreadsheets, images, or website links into a workspace.",
    previewTitle: "Source ingestion",
    previewRows: [
      { name: "handbook.pdf", meta: "42 pages • Parsed" },
      { name: "enrollments_2026.csv", meta: "1,240 rows • Table schema" },
      { name: "help.company.com", meta: "18 pages • Crawled" },
    ],
  },
  {
    num: "02",
    title: "Index",
    body: "Documents are segmented into context-preserving paragraphs and indexed for hybrid retrieval and SQL queries.",
    previewTitle: "Index build",
    previewRows: [
      { name: "Paragraph segmentation", meta: "Headings kept with sections" },
      { name: "Hybrid search", meta: "Vector + keyword matching" },
      { name: "Spreadsheet routing", meta: "Exact SQL aggregations" },
    ],
  },
  {
    num: "03",
    title: "Ask",
    body: "Every answer traces back to the exact source page and excerpt. If your files don't say it, Ragify tells you.",
    previewTitle: "Evidence verification",
    previewRows: [
      { name: "Claim check", meta: "Verified against retrieved spans" },
      { name: "Inline citation [1]", meta: "Opens exact source paragraph" },
      { name: "Abstain on doubt", meta: "Not enough evidence when missing" },
    ],
  },
];

const USE_CASES = [
  {
    id: "students",
    label: "Students",
    title: "Study from your own notes",
    body: "Upload lecture slides, textbooks, and syllabi. Ask questions and jump straight to the exact page in your notes.",
    points: [
      "Every answer links back to the source page",
      "Generate zoomable diagrams for complex topics",
      "Stays strictly inside your uploaded course files",
    ],
  },
  {
    id: "teams",
    label: "Teams",
    title: "Search policies, sheets, and databases together",
    body: "Keep handbooks, reports, and CSVs organized in separate Knowledge Spaces with exact SQL answers for numeric questions.",
    points: [
      "Dedicated spaces with strict document boundaries",
      "Deterministic counts and averages on spreadsheets",
      "Insights view highlights unanswered team questions",
    ],
  },
  {
    id: "support",
    label: "Support",
    title: "Share a hosted assistant that refuses to guess",
    body: "Crawl your help docs, choose a tone, and share a public link or embeddable API key that cites every answer.",
    points: [
      "Hosted chat link (/a/your-slug) ready in minutes",
      "Evidence gate blocks unsupported product claims",
      "Publishable API keys with origin and rate controls",
    ],
  },
];

export default function LandingSections() {
  const [tryIdx, setTryIdx] = useState(0);
  const [stepIdx, setStepIdx] = useState(0);
  const [useCaseIdx, setUseCaseIdx] = useState(0);

  const activeStep = HOW_STEPS[stepIdx];
  const activeUseCase = USE_CASES[useCaseIdx];

  return (
    <main>
      {/* 1. HERO */}
      <section className="pt-28 pb-[72px] md:pt-36 md:pb-[128px] px-4 sm:px-6">
        <div className="max-w-6xl mx-auto grid lg:grid-cols-12 gap-10 lg:gap-12 items-center">
          <div className="lg:col-span-6">
            <h1 className="font-heading font-semibold text-fg tracking-tight text-[40px] leading-[1.05] md:text-[72px] md:leading-[1.02]">
              Turn your files into an AI that answers.
            </h1>
            <p className="mt-5 text-[15px] leading-[1.6] md:text-base md:leading-[1.65] text-muted max-w-lg">
              Upload PDFs, sheets, Word files or links. Every answer traces directly to the source page—and if your files don&apos;t cover it, Ragify says so.
            </p>
            <div className="mt-8 flex flex-col sm:flex-row sm:items-center gap-3">
              <Link href="/signup" className="w-full sm:w-auto">
                <Button variant="primary" size="lg" className="w-full sm:w-auto">
                  Get started free
                </Button>
              </Link>
              <a href="#demo" className="w-full sm:w-auto">
                <Button variant="secondary" size="lg" className="w-full sm:w-auto">
                  See demo
                </Button>
              </a>
            </div>
          </div>

          <div className="lg:col-span-6">
            <EvidenceDemo sample={HERO_SAMPLE} animateTrace />
          </div>
        </div>
      </section>

      {/* 2. TRY IT */}
      <section
        id="demo"
        className="py-[72px] md:py-[128px] px-4 sm:px-6 border-t border-graphite"
      >
        <div className="max-w-6xl mx-auto grid lg:grid-cols-12 gap-8 items-start">
          <div className="lg:col-span-5 space-y-4">
            <h2 className="font-heading font-semibold text-fg tracking-tight text-[28px] leading-[1.15] md:text-[44px] md:leading-[1.1]">
              If your files don&apos;t say it, Ragify tells you.
            </h2>
            <p className="text-[15px] leading-[1.6] md:text-base md:leading-[1.65] text-muted">
              Try a sample question below. When a topic isn&apos;t in your documents, Ragify stops instead of guessing.
            </p>

            <div className="pt-2 flex flex-wrap gap-2">
              {TRY_SAMPLES.map((s, idx) => {
                const active = idx === tryIdx;
                return (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => setTryIdx(idx)}
                    className={`h-8 px-3.5 rounded-full text-[13px] font-medium border transition-colors cursor-pointer ${
                      active
                        ? "bg-primary/15 border-primary text-primary"
                        : "bg-card border-graphite text-muted hover:text-fg"
                    }`}
                  >
                    {s.chip}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="lg:col-span-7">
            <EvidenceDemo key={TRY_SAMPLES[tryIdx].id} sample={TRY_SAMPLES[tryIdx]} animateTrace={false} />
          </div>
        </div>
      </section>

      {/* 3. HOW IT WORKS */}
      <section
        id="how-it-works"
        className="py-[72px] md:py-[128px] px-4 sm:px-6 border-t border-graphite"
      >
        <div className="max-w-6xl mx-auto">
          <h2 className="font-heading font-semibold text-fg tracking-tight text-[28px] leading-[1.15] md:text-[44px] md:leading-[1.1] mb-10">
            How it works
          </h2>

          {/* Mobile: simple vertical list */}
          <div className="space-y-4 md:hidden">
            {HOW_STEPS.map((st) => (
              <Panel key={st.num} padding="md" className="space-y-2">
                <div className="font-mono text-xs text-primary">{st.num}</div>
                <h3 className="font-heading text-lg font-semibold text-fg">
                  {st.title}
                </h3>
                <p className="text-[15px] leading-[1.6] text-muted">{st.body}</p>
              </Panel>
            ))}
          </div>

          {/* Desktop: sticky steps left, preview right */}
          <div className="hidden md:grid md:grid-cols-12 gap-8 items-start">
            <div className="md:col-span-5 space-y-3 md:sticky md:top-24">
              {HOW_STEPS.map((st, idx) => {
                const active = idx === stepIdx;
                return (
                  <button
                    key={st.num}
                    type="button"
                    onClick={() => setStepIdx(idx)}
                    className={`w-full text-left p-5 rounded-[14px] border transition-colors cursor-pointer ${
                      active
                        ? "bg-card border-primary"
                        : "bg-transparent border-graphite hover:bg-card"
                    }`}
                  >
                    <div className="flex items-center gap-3">
                      <span
                        className={`font-mono text-xs font-medium ${
                          active ? "text-primary" : "text-subtle"
                        }`}
                      >
                        {st.num}
                      </span>
                      <h3 className="font-heading text-lg font-semibold text-fg">
                        {st.title}
                      </h3>
                    </div>
                    <p className="mt-2 text-sm text-muted leading-relaxed">
                      {st.body}
                    </p>
                  </button>
                );
              })}
            </div>

            <div className="md:col-span-7">
              <Panel padding="lg" className="space-y-4">
                <div className="flex items-center justify-between border-b border-graphite pb-3">
                  <span className="text-[13px] font-medium text-fg">
                    {activeStep.previewTitle}
                  </span>
                  <span className="font-mono text-xs text-primary">
                    Step {activeStep.num}
                  </span>
                </div>
                <div className="space-y-2.5">
                  {activeStep.previewRows.map((row) => (
                    <div
                      key={row.name}
                      className="flex items-center justify-between px-4 py-3 rounded-[10px] bg-slate border border-graphite text-sm"
                    >
                      <span className="font-medium text-fg">{row.name}</span>
                      <span className="font-mono text-xs text-muted">{row.meta}</span>
                    </div>
                  ))}
                </div>
              </Panel>
            </div>
          </div>
        </div>
      </section>

      {/* 4. FEATURES (2 large panels + 4 rows) */}
      <section
        id="features"
        className="py-[72px] md:py-[128px] px-4 sm:px-6 border-t border-graphite"
      >
        <div className="max-w-6xl mx-auto space-y-6">
          <h2 className="font-heading font-semibold text-fg tracking-tight text-[28px] leading-[1.15] md:text-[44px] md:leading-[1.1] mb-8">
            Built for verifiable answers
          </h2>

          {/* Two large panels */}
          <div className="grid md:grid-cols-2 gap-6">
            <Panel padding="lg" className="space-y-4">
              <div className="w-9 h-9 rounded-[10px] bg-primary/10 text-primary flex items-center justify-center">
                <BookOpen className="w-4 h-4" />
              </div>
              <h3 className="font-heading text-xl font-semibold text-fg">
                Answers that show their source
              </h3>
              <p className="text-[15px] leading-[1.6] text-muted">
                Every cited statement links to the exact chunk, page number, and surrounding context in your document so anyone can verify it in one click.
              </p>
            </Panel>

            <Panel padding="lg" className="space-y-4">
              <div className="w-9 h-9 rounded-[10px] bg-primary/10 text-primary flex items-center justify-center">
                <Share2 className="w-4 h-4" />
              </div>
              <h3 className="font-heading text-xl font-semibold text-fg">
                Sharing and embed
              </h3>
              <p className="text-[15px] leading-[1.6] text-muted">
                Publish a hosted assistant link, share read-only conversation threads, or connect your own app using scoped API keys and origin allowlists.
              </p>
            </Panel>
          </div>

          {/* Four compact rows below */}
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {[
              {
                icon: FileText,
                title: "File types",
                desc: "PDF, DOCX, CSV, XLSX, TXT, images (OCR), and crawled web pages.",
              },
              {
                icon: Layers,
                title: "Knowledge Spaces",
                desc: "Group documents into dedicated folders with strict retrieval boundaries.",
              },
              {
                icon: ShieldCheck,
                title: "Access control",
                desc: "Role-based team access, MFA, and scoped assistant permissions.",
              },
              {
                icon: Cpu,
                title: "Own model",
                desc: "Use workspace defaults or connect Gemini, OpenAI, Anthropic, or Ollama.",
              },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <Panel key={item.title} padding="md" className="space-y-2">
                  <div className="flex items-center gap-2 text-fg font-medium text-sm">
                    <Icon className="w-4 h-4 text-primary shrink-0" />
                    <span>{item.title}</span>
                  </div>
                  <p className="text-[13px] text-muted leading-relaxed">
                    {item.desc}
                  </p>
                </Panel>
              );
            })}
          </div>
        </div>
      </section>

      {/* 5. USE CASES */}
      <section
        id="use-cases"
        className="py-[72px] md:py-[128px] px-4 sm:px-6 border-t border-graphite"
      >
        <div className="max-w-6xl mx-auto space-y-8">
          <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
            <h2 className="font-heading font-semibold text-fg tracking-tight text-[28px] leading-[1.15] md:text-[44px] md:leading-[1.1]">
              Who uses Ragify
            </h2>

            <div className="inline-flex p-1 rounded-[10px] bg-slate border border-graphite self-start">
              {USE_CASES.map((uc, idx) => {
                const active = idx === useCaseIdx;
                return (
                  <button
                    key={uc.id}
                    type="button"
                    onClick={() => setUseCaseIdx(idx)}
                    className={`relative px-4 h-8 rounded-[8px] text-[13px] font-medium transition-colors cursor-pointer ${
                      active ? "text-primary-foreground" : "text-muted hover:text-fg"
                    }`}
                  >
                    {active && (
                      <motion.span
                        layoutId="landing-usecase-pill"
                        transition={{ duration: 0.25, ease }}
                        className="absolute inset-0 rounded-[8px] bg-primary"
                      />
                    )}
                    <span className="relative z-10">{uc.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <Panel padding="lg" className="grid md:grid-cols-12 gap-6 items-start">
            <div className="md:col-span-6 space-y-3">
              <h3 className="font-heading text-2xl font-semibold text-fg">
                {activeUseCase.title}
              </h3>
              <p className="text-[15px] leading-[1.6] text-muted">
                {activeUseCase.body}
              </p>
            </div>
            <ul className="md:col-span-6 space-y-2.5">
              {activeUseCase.points.map((pt) => (
                <li
                  key={pt}
                  className="px-4 py-3 rounded-[10px] bg-slate border border-graphite text-sm text-fg"
                >
                  {pt}
                </li>
              ))}
            </ul>
          </Panel>
        </div>
      </section>

      {/* 6. FINAL CTA */}
      <section className="py-[72px] md:py-[128px] px-4 sm:px-6 border-t border-graphite">
        <div className="max-w-6xl mx-auto space-y-5">
          <h2 className="font-heading font-semibold text-fg tracking-tight text-[28px] leading-[1.15] md:text-[44px] md:leading-[1.1]">
            Start your workspace in minutes.
          </h2>
          <div className="flex flex-wrap items-center gap-4">
            <Link href="/signup">
              <Button variant="primary" size="lg">
                Get started free
              </Button>
            </Link>
            <Link
              href="/login"
              className="text-[13px] font-medium text-primary hover:underline"
            >
              Sign in
            </Link>
          </div>
        </div>
      </section>
    </main>
  );
}
