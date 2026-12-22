"use client";

import React, { useEffect } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { X } from "lucide-react";
import { sheet } from "@/lib/motion";

export interface SheetProps {
  open: boolean;
  onClose: () => void;
  title?: string;
  description?: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
}

export function Sheet({
  open,
  onClose,
  title,
  description,
  children,
  footer,
}: SheetProps) {
  useEffect(() => {
    if (!open) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open, onClose]);

  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 flex items-end md:items-stretch md:justify-end">
          {/* Backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.18 }}
            onClick={onClose}
            className="fixed inset-0 bg-black/60 backdrop-blur-sm"
            aria-hidden="true"
          />

          {/* Bottom sheet on mobile, right drawer on desktop */}
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label={title || "Panel"}
            initial={{ opacity: 0, y: 24 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 24 }}
            transition={sheet}
            className="relative z-10 w-full md:max-w-md bg-carbon border-t md:border-t-0 md:border-l border-graphite rounded-t-[14px] md:rounded-none max-h-[85dvh] md:max-h-none md:h-full flex flex-col shadow-card pb-[env(safe-area-inset-bottom)]"
          >
            {(title || description) && (
              <div className="px-5 py-4 border-b border-graphite flex items-start justify-between gap-3 shrink-0">
                <div className="min-w-0">
                  {title && (
                    <h2 className="font-heading text-base font-semibold text-fg truncate">
                      {title}
                    </h2>
                  )}
                  {description && (
                    <p className="text-xs text-muted mt-0.5">{description}</p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={onClose}
                  aria-label="Close"
                  className="w-8 h-8 inline-flex items-center justify-center rounded-[10px] text-muted hover:text-fg hover:bg-slate transition-colors cursor-pointer shrink-0"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            )}

            <div className="flex-1 overflow-y-auto p-5">{children}</div>

            {footer && (
              <div className="px-5 py-3.5 border-t border-graphite flex items-center justify-end gap-2 shrink-0">
                {footer}
              </div>
            )}
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}

export default Sheet;
