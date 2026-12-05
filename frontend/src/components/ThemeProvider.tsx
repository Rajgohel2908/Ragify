"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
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

interface ThemeContextValue {
  /** What the user picked: light, dark or system. */
  preference: ThemePreference;
  /** The theme actually on screen. */
  resolvedTheme: ResolvedTheme;
  setPreference: (preference: ThemePreference) => void;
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
    (next: ThemePreference) => {
      storeThemePreference(next);
      sync(next);
    },
    [sync]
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
