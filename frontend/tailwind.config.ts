import type { Config } from "tailwindcss";
import defaultColors from "tailwindcss/colors";
import plugin from "tailwindcss/plugin";

/** Theme-aware color backed by an RGB-channel CSS variable (see globals.css). */
const token = (name: string) => `rgb(var(--${name}) / <alpha-value>)`;

const hexToChannels = (hex: string) => {
  const h = hex.replace("#", "");
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)).join(" ");
};

/*
 * Status palettes (red, sky, …) used for errors and informational states.
 * Their light text shades and dark tint shades are swapped in light mode so
 * semantic colors stay readable on light surfaces. Other shades are untouched.
 */
const STATUS_PALETTES = ["red", "sky", "purple", "cyan", "blue", "green"] as const;
const LIGHT_SHADE_MAP: Record<string, string> = {
  "200": "800",
  "300": "700",
  "400": "700",
  "800": "300",
  "900": "200",
  "950": "100",
};

type Palette = Record<string, string>;
const palette = (name: (typeof STATUS_PALETTES)[number]) =>
  (defaultColors as unknown as Record<string, Palette>)[name];

const statusColors = Object.fromEntries(
  STATUS_PALETTES.map((name) => [
    name,
    {
      ...palette(name),
      ...Object.fromEntries(
        Object.keys(LIGHT_SHADE_MAP).map((shade) => [shade, token(`${name}-${shade}`)])
      ),
    },
  ])
);

const statusVars = (mode: "dark" | "light") =>
  Object.fromEntries(
    STATUS_PALETTES.flatMap((name) =>
      Object.entries(LIGHT_SHADE_MAP).map(([shade, lightShade]) => [
        `--${name}-${shade}`,
        hexToChannels(palette(name)[mode === "dark" ? shade : lightShade]),
      ])
    )
  );

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  darkMode: ["class", '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        // Surfaces
        obsidian: token("background"),
        absolute: token("background"),
        locusBg: token("background"),
        carbon: token("sidebar"),
        card: token("card"),
        slate: token("surface"),
        elevated: token("surface-elevated"),
        input: token("input"),
        // Lines
        graphite: token("border"),
        steel: token("border-strong"),
        ring: token("ring"),
        // Text
        fg: token("foreground"),
        muted: token("secondary-foreground"),
        subtle: token("muted-foreground"),
        faint: token("faint-foreground"),
        // Brand — Wine Burgundy
        primary: {
          DEFAULT: token("primary"),
          hover: token("primary-hover"),
          soft: token("primary-soft"),
          foreground: token("primary-foreground"),
        },
        chart: {
          1: "#541B30",
          2: "#8F2948",
          3: "#A83E5D",
          4: "#C05272",
          5: "#D98BA1",
        },
        // Semantic status
        emerald: token("success"),
        amber: token("warning"),
        crimson: token("danger"),
        ...statusColors,
      },
      textColor: {
        // `text-primary` uses the readable accent shade (Dusty Rose on dark,
        // Burgundy on light) so small text and icons keep AA contrast.
        primary: {
          DEFAULT: token("primary-text"),
        },
      },
      fontFamily: {
        heading: ["var(--font-sora)", "sans-serif"],
        body: ["var(--font-inter)", "sans-serif"],
        mono: ["var(--font-mono)", "monospace"],
        "locus-l": ["var(--font-locus-l)", "Niconne", "cursive"],
        "locus-serif": ["var(--font-locus-serif)", "Instrument Serif", "Georgia", "serif"],
        "locus-sans": ["var(--font-locus-sans)", "Satoshi", "sans-serif"],
      },
      borderRadius: {
        DEFAULT: "10px",
        card: "12px",
        chip: "8px",
      },
      boxShadow: {
        subtle: "var(--shadow-subtle)",
        card: "var(--shadow-card)",
      },
    },
  },
  plugins: [
    plugin(({ addBase }) => {
      addBase({
        ':root, [data-theme="dark"]': statusVars("dark"),
        '[data-theme="light"]': statusVars("light"),
      });
    }),
  ],
};
export default config;
