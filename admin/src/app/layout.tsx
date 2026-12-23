import type { Metadata } from "next";
import "./globals.css";
import AdminShell from "@/components/AdminShell";
import { ThemeProvider } from "@/components/ThemeProvider";
import { PopupProvider } from "@/components/PopupProvider";
import { themeInitScript } from "@/lib/theme";

export const metadata: Metadata = {
  title: "Ragify Admin — Platform Control Plane",
  description: "Production platform administration, tenant governance, telemetry, and security audit for Ragify.",
  icons: {
    icon: [
      { url: "/favicon.ico?v=2" },
      { url: "/favicon-16x16.png?v=2", sizes: "16x16", type: "image/png" },
      { url: "/favicon-32x32.png?v=2", sizes: "32x32", type: "image/png" },
      { url: "/ragify-icon.svg?v=2", type: "image/svg+xml" },
    ],
    apple: [{ url: "/apple-touch-icon.png?v=2", sizes: "180x180" }],
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
      </head>
      <body className="bg-obsidian text-fg antialiased">
        <ThemeProvider>
          <PopupProvider>
            <AdminShell>{children}</AdminShell>
          </PopupProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
