"use client";

import React from "react";

export function RagifyMark({ size = 30, className = "" }: { size?: number; className?: string }) {
  return (
    <svg viewBox="0 0 48 48" width={size} height={size} fill="none" role="img" aria-label="Ragify" className={`text-fg ${className}`}>
      <circle cx="24" cy="24" r="21.5" stroke="currentColor" strokeOpacity="0.9" strokeWidth="1" />
      <circle cx="24" cy="24" r="11" stroke="currentColor" strokeOpacity="0.4" strokeWidth="0.5" />
      <circle cx="24" cy="24" r="4" className="fill-primary" />
      <circle cx="24" cy="13" r="2" fill="currentColor" />
      <circle cx="35" cy="24" r="2" fill="currentColor" />
      <circle cx="24" cy="35" r="2" fill="currentColor" />
      <circle cx="13" cy="24" r="2" fill="currentColor" />
    </svg>
  );
}

export function RagifyWordmark({ size = "sm", className = "" }: { size?: "sm" | "md" | "lg"; className?: string }) {
  const config = {
    sm: { lSize: "text-[23px]", restSize: "text-[14px]", spacing: "ml-[2px]", niconneOffset: "-translate-y-[0.5px]" },
    md: { lSize: "text-[29px]", restSize: "text-[18px]", spacing: "ml-[3px]", niconneOffset: "-translate-y-[1px]" },
    lg: { lSize: "text-[42px]", restSize: "text-[26px]", spacing: "ml-[4px]", niconneOffset: "-translate-y-[1.5px]" },
  }[size];

  return (
    <span className={`inline-flex items-baseline select-none text-fg leading-none ${className}`}>
      <span
        style={{ fontFamily: 'var(--font-ragify-l, "Niconne", cursive)' }}
        className={`${config.lSize} font-normal text-fg leading-none ${config.niconneOffset}`}
      >
        R
      </span>
      <span
        style={{
          fontFamily: 'var(--font-ragify-sans, "Satoshi", sans-serif)',
          fontWeight: 300,
          letterSpacing: "0.22em",
        }}
        className={`${config.restSize} ${config.spacing} uppercase leading-none text-fg/95 font-light`}
      >
        AGIFY
      </span>
    </span>
  );
}

export function RagifyAdminLogo({ showBadge = true }: { showBadge?: boolean }) {
  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <RagifyMark size={28} />
      <div className="flex items-center gap-2">
        <RagifyWordmark size="sm" />
        {showBadge && (
          <span className="text-[10px] font-mono uppercase tracking-wider px-1.5 py-0.5 rounded bg-primary/15 border border-primary/30 text-primary font-semibold">
            Admin
          </span>
        )}
      </div>
    </div>
  );
}
