"use client";

import React from "react";
import { motion, useReducedMotion } from "framer-motion";
import { ease } from "@/lib/motion";

export interface EvidenceSample {
  id: string;
  chip: string;
  question: string;
  answer: string;
  citation?: string;
  source?: string;
  before?: string;
  highlight?: string;
  after?: string;
  insufficient?: boolean;
}

export const HERO_SAMPLE: EvidenceSample = {
  id: "leave",
  chip: "Annual leave policy",
  question: "How many days of annual leave do full-time staff get?",
  answer: "Full-time staff receive 24 days of paid annual leave per calendar year.",
  citation: "1",
  source: "handbook.pdf, page 3",
  before: "Section 4.2 — Full-time employees are entitled to ",
  highlight: "24 days of paid annual leave",
  after: " in each calendar year, accrued monthly.",
};

export function EvidenceDemo({
  sample = HERO_SAMPLE,
  animateTrace = true,
}: {
  sample?: EvidenceSample;
  animateTrace?: boolean;
}) {
  const still = useReducedMotion() || !animateTrace;

  const step = (delay: number) => ({
    initial: still ? false : { opacity: 0, y: 8 },
    animate: { opacity: 1, y: 0 },
    transition: { delay, duration: 0.35, ease },
  });

  return (
    <div className="rounded-[14px] border border-graphite bg-card p-5 text-[15px] leading-relaxed">
      <motion.p {...step(0.1)} className="text-[13px] font-medium text-subtle">
        {sample.question}
      </motion.p>

      {sample.insufficient ? (
        <motion.div
          {...step(0.35)}
          className="mt-3 rounded-[10px] border border-primary/30 bg-primary/10 px-3.5 py-2.5 text-[13px] text-primary"
        >
          <span className="font-medium">Not enough evidence</span>
          <p className="mt-1 text-fg">
            {sample.answer}
          </p>
        </motion.div>
      ) : (
        <>
          <motion.p {...step(0.45)} className="mt-3 text-fg">
            {sample.answer}
            {sample.citation && (
              <sup className="ml-1.5 rounded bg-primary/15 px-1.5 py-0.5 font-mono text-[11px] font-medium text-primary">
                {sample.citation}
              </sup>
            )}
          </motion.p>

          <motion.div
            aria-hidden="true"
            className="ml-6 h-8 w-px origin-top bg-primary"
            initial={still ? false : { scaleY: 0 }}
            animate={{ scaleY: 1 }}
            transition={{ delay: 0.85, duration: 0.35, ease }}
          />

          <motion.div
            {...step(1.25)}
            className="rounded-[10px] border border-graphite bg-slate p-4"
          >
            <p className="font-mono text-xs text-subtle">{sample.source}</p>
            <p className="mt-2 text-sm text-muted">
              {sample.before}
              <mark className="rounded bg-primary/20 px-1 text-fg">
                {sample.highlight}
              </mark>
              {sample.after}
            </p>
          </motion.div>
        </>
      )}
    </div>
  );
}

export default EvidenceDemo;
