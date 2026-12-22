"use client";

import React, { useEffect, useRef } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { fast } from "@/lib/motion";

export interface PopoverProps {
  open: boolean;
  onClose: () => void;
  trigger: React.ReactNode;
  children: React.ReactNode;
  align?: "left" | "right";
  side?: "top" | "bottom";
  className?: string;
}

export function Popover({
  open,
  onClose,
  trigger,
  children,
  align = "left",
  side = "bottom",
  className = "",
}: PopoverProps) {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    const onMouseDown = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    document.addEventListener("mousedown", onMouseDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("mousedown", onMouseDown);
    };
  }, [open, onClose]);

  const posClass =
    side === "top" ? "bottom-full mb-1.5" : "top-full mt-1.5";
  const alignClass = align === "right" ? "right-0" : "left-0";
  const slideOffset = side === "top" ? 6 : -6;

  return (
    <div ref={containerRef} className="relative inline-block">
      {trigger}
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: slideOffset }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: slideOffset }}
            transition={fast}
            className={`absolute ${posClass} ${alignClass} z-50 min-w-[200px] rounded-[14px] border border-graphite bg-carbon shadow-card p-1.5 ${className}`}
          >
            {children}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export default Popover;
