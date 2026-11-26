"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import { FileText, Table2, Globe, Sparkles, MessageSquare, ShieldCheck, Layers } from "lucide-react";

const SUPPORTED_ITEMS = [
  { name: "PDF Documents", category: "Manuals, policies & handbooks", Icon: FileText },
  { name: "CSV & Excel Sheets", category: "Structured tables & catalogs", Icon: Table2 },
  { name: "Word Documents", category: "DOCX notes & guides", Icon: FileText },
  { name: "Websites & Help Pages", category: "Import pages by link", Icon: Globe },
  { name: "Google Gemini", category: "Fast grounded AI answers", Icon: Sparkles },
  { name: "Knowledge Spaces", category: "Organize files by folder", Icon: Layers },
  { name: "Shareable Chat Link", category: "Instant public assistant page", Icon: MessageSquare },
  { name: "Access Controls", category: "Keep private team data private", Icon: ShieldCheck },
];

export default function SocialProof() {
  const [isHovered, setIsHovered] = useState(false);

  return (
    <>
      <style>{`
        @keyframes marquee-infinite-loop {
          0% { transform: translate3d(0, 0, 0); }
          100% { transform: translate3d(-25%, 0, 0); }
        }
        .marquee-track {
          will-change: transform;
          animation: marquee-infinite-loop 34s linear infinite;
        }
        .marquee-container:hover .marquee-track,
        .marquee-track:hover,
        .marquee-card:hover {
          animation-play-state: paused !important;
        }
        @media (max-width: 768px) {
          .marquee-track { animation-duration: 28s !important; }
        }
      `}</style>

      <section
        onMouseEnter={() => setIsHovered(true)}
        onMouseLeave={() => setIsHovered(false)}
        className="marquee-container relative w-full bg-[#080808] border-y border-white/[0.08] py-8 overflow-hidden group select-none"
      >
        <div className="max-w-7xl mx-auto px-6 mb-4 text-center">
          <p className="text-[11px] font-mono uppercase tracking-[0.25em] text-white/35">
            Upload &bull; Organize &bull; Share With Your Customers &amp; Team
          </p>
        </div>

        <div className="pointer-events-none absolute inset-y-0 left-0 z-20 w-24 md:w-44 bg-gradient-to-r from-[#080808] via-[#080808]/90 to-transparent" />
        <div className="pointer-events-none absolute inset-y-0 right-0 z-20 w-24 md:w-44 bg-gradient-to-l from-[#080808] via-[#080808]/90 to-transparent" />

        <div
          className="marquee-track flex w-max gap-4 sm:gap-5 items-center"
          style={{ animationPlayState: isHovered ? "paused" : "running" }}
        >
          {[0, 1, 2, 3].map((setIndex) => (
            <div key={`set-${setIndex}`} className="flex shrink-0 gap-4 sm:gap-5 items-center">
              {SUPPORTED_ITEMS.map(({ name, category, Icon }) => (
                <motion.div
                  key={`set-${setIndex}-${name}`}
                  whileHover={{ scale: 1.04, y: -2 }}
                  transition={{ duration: 0.18, ease: "easeOut" }}
                  title={category}
                  className="marquee-card group/card relative flex items-center gap-3 px-4 py-3 rounded-2xl border border-white/[0.08] bg-white/[0.025] hover:bg-[#C8F432]/[0.08] hover:border-[#C8F432]/40 backdrop-blur-md transition-all duration-300 cursor-default"
                >
                  <Icon className="w-4 h-4 text-white/60 group-hover/card:text-[#C8F432] transition-colors shrink-0" />
                  <span className="text-xs font-medium text-white/80 whitespace-nowrap">{name}</span>
                </motion.div>
              ))}
            </div>
          ))}
        </div>
      </section>
    </>
  );
}
