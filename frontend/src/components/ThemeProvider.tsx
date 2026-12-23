"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { flushSync } from "react-dom";
import {
  DEFAULT_THEME_PREFERENCE,
  THEME_STORAGE_KEY,
  ResolvedTheme,
  ThemePreference,
  applyTheme,
  getStoredThemePreference,
  isThemePreference,
  resolveTheme,
  storeThemePreference,
  watchSystemTheme,
} from "@/lib/theme";

interface ThemeOrigin {
  x: number;
  y: number;
}

interface ThemeContextValue {
  /** What the user picked: light, dark or system. */
  preference: ThemePreference;
  /** The theme actually on screen. */
  resolvedTheme: ResolvedTheme;
  setPreference: (preference: ThemePreference, origin?: ThemeOrigin) => void;
}

const ThemeContext = createContext<ThemeContextValue>({
  preference: DEFAULT_THEME_PREFERENCE,
  resolvedTheme: "dark",
  setPreference: () => {},
});

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  // Server render and first client render use the default; the inline head
  // script has already painted the correct theme, and the effect below syncs state.
  const [preference, setPreferenceState] = useState<ThemePreference>(DEFAULT_THEME_PREFERENCE);
  const [resolvedTheme, setResolvedTheme] = useState<ResolvedTheme>("dark");

  const sync = useCallback((next: ThemePreference) => {
    const resolved = resolveTheme(next);
    setPreferenceState(next);
    setResolvedTheme(resolved);
    applyTheme(resolved);
  }, []);

  useEffect(() => {
    sync(getStoredThemePreference());

    // Keep other open tabs in step.
    const onStorage = (e: StorageEvent) => {
      if (e.key !== THEME_STORAGE_KEY) return;
      sync(isThemePreference(e.newValue) ? e.newValue : DEFAULT_THEME_PREFERENCE);
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [sync]);

  // Follow OS changes while System is selected.
  useEffect(() => {
    if (preference !== "system") return;
    return watchSystemTheme((theme) => {
      setResolvedTheme(theme);
      applyTheme(theme);
    });
  }, [preference]);

  const setPreference = useCallback(
    (next: ThemePreference, origin?: ThemeOrigin) => {
      const nextResolved = resolveTheme(next);
      const reducedMotion =
        typeof window !== "undefined" &&
        window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      const startVT =
        typeof document !== "undefined"
          ? (document as Document & {
              startViewTransition?: (cb: () => void) => { ready: Promise<void> };
            }).startViewTransition?.bind(document)
          : undefined;

      if (!origin || !startVT || reducedMotion || nextResolved === resolvedTheme) {
        storeThemePreference(next);
        sync(next);
        return;
      }

      const { x, y } = origin;
      const endRadius = Math.hypot(
        Math.max(x, window.innerWidth - x),
        Math.max(y, window.innerHeight - y)
      );

      const transition = startVT(() => {
        storeThemePreference(next);
        flushSync(() => {
          sync(next);
        });
      });

      transition.ready
        .then(() => {
          document.documentElement.animate(
            {
              clipPath: [
                `circle(0px at ${x}px ${y}px)`,
                `circle(${endRadius}px at ${x}px ${y}px)`,
              ],
            },
            {
              duration: 850,
              easing: "cubic-bezier(0.22, 1, 0.36, 1)",
              pseudoElement: "::view-transition-new(root)",
            }
          );
        })
        .catch(() => {
          // Ignore transition abort if user clicks again rapidly
        });
    },
    [sync, resolvedTheme]
  );

  return (
    <ThemeContext.Provider value={{ preference, resolvedTheme, setPreference }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  return useContext(ThemeContext);
}
