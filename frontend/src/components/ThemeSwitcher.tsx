"use client";

import React from "react";
import { Sun, Moon, Monitor } from "lucide-react";
import { useTheme } from "@/components/ThemeProvider";
import type { ThemePreference } from "@/lib/theme";

const OPTIONS: { value: ThemePreference; label: string; icon: typeof Sun }[] = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
  { value: "system", label: "System", icon: Monitor },
];

/**
 * Light / Dark / System selector.
 * - compact: icon segmented control (profile menu)
 * - full: labelled options (Settings page)
 */
export default function ThemeSwitcher({ variant = "compact" }: { variant?: "compact" | "full" }) {
  const { preference, setPreference } = useTheme();

  if (variant === "full") {
    return (
      <div role="radiogroup" aria-label="Theme" className="grid grid-cols-3 gap-3">
        {OPTIONS.map(({ value, label, icon: Icon }) => {
          const active = preference === value;
          return (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={active}
              onClick={() => setPreference(value)}
              className={`flex items-center justify-center gap-2 px-3 py-2.5 rounded-xl border text-xs font-medium transition-colors cursor-pointer ${
                active
                  ? "bg-primary/10 border-primary/40 text-primary font-semibold"
                  : "bg-slate border-graphite text-muted hover:text-fg hover:border-steel"
              }`}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span>{label}</span>
            </button>
          );
        })}
      </div>
    );
  }

  return (
    <div role="radiogroup" aria-label="Theme" className="flex items-center gap-0.5 p-0.5 rounded-lg bg-slate border border-graphite">
      {OPTIONS.map(({ value, label, icon: Icon }) => {
        const active = preference === value;
        return (
          <button
            key={value}
            type="button"
            role="radio"
            aria-checked={active}
            aria-label={label}
            title={label}
            onClick={() => setPreference(value)}
            className={`flex-1 flex items-center justify-center py-1 rounded-md transition-colors cursor-pointer ${
              active ? "bg-primary/15 text-primary" : "text-subtle hover:text-fg"
            }`}
          >
            <Icon className="w-3.5 h-3.5" />
          </button>
        );
      })}
    </div>
  );
}
