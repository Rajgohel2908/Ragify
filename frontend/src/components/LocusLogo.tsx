"use client";

import React from "react";

interface LocusWordmarkProps {
  size?: "sm" | "md" | "lg";
  className?: string;
}

interface LocusLogoProps {
  showIcon?: boolean;
  iconSize?: number;
  size?: "sm" | "md" | "lg";
  className?: string;
  tagline?: boolean;
}

/** Ragify mark — same geometry as /locus-icon.svg, drawn inline so it follows the theme. */
export function LocusMark({ size = 32, className = "" }: { size?: number; className?: string }) {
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

export function LocusWordmark({
  size = "md",
  className = "",
}: LocusWordmarkProps) {
  // Proportions tuned specifically for Niconne "R" + Satoshi "AGIFY"
  const config = {
    sm: {
      lSize: "text-[23px]",
      ocusSize: "text-[14px]",
      spacing: "ml-[2px]",
      tracking: "tracking-[0.22em]",
      niconneOffset: "-translate-y-[0.5px]",
    },
    md: {
      lSize: "text-[29px]",
      ocusSize: "text-[18px]",
      spacing: "ml-[3px]",
      tracking: "tracking-[0.22em]",
      niconneOffset: "-translate-y-[1px]",
    },
    lg: {
      lSize: "text-[42px]",
      ocusSize: "text-[26px]",
      spacing: "ml-[4px]",
      tracking: "tracking-[0.24em]",
      niconneOffset: "-translate-y-[1.5px]",
    },
  }[size];

  return (
    <span
      className={`inline-flex items-baseline select-none text-fg leading-none ${className}`}
    >
      <span
        style={{
          fontFamily: 'var(--font-locus-l, "Niconne", cursive)',
        }}
        className={`${config.lSize} font-normal text-fg leading-none ${config.niconneOffset}`}
      >
        R
      </span>
      <span
        style={{
          fontFamily: 'var(--font-locus-sans, "Satoshi", sans-serif)',
          fontWeight: 300,
          letterSpacing: "0.22em",
        }}
        className={`${config.ocusSize} ${config.spacing} uppercase leading-none text-fg/95 font-light`}
      >
        AGIFY
      </span>
    </span>
  );
}

export function LocusLogo({
  showIcon = true,
  iconSize = 32,
  size = "md",
  className = "",
  tagline = false,
}: LocusLogoProps) {
  return (
    <div className={`inline-flex items-center gap-[10px] select-none ${className}`}>
      {showIcon && (
        <LocusMark size={iconSize} className="shrink-0 transition-transform duration-200 group-hover:scale-105" />
      )}
      <div className="flex flex-col">
        <LocusWordmark size={size} />
        {tagline && (
          <span
            style={{
              fontFamily: 'var(--font-locus-sans, "Satoshi", sans-serif)',
              letterSpacing: "0.24em",
            }}
            className="text-[8.5px] font-medium text-fg/50 uppercase mt-1 tracking-widest font-mono"
          >
            TRAIN &bull; EMBED &bull; RETRIEVE
          </span>
        )}
      </div>
    </div>
  );
}

export default LocusLogo;

