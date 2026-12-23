import type { Metadata, Viewport } from "next";
import "./globals.css";
import AppShell from "@/components/AppShell";
import { ThemeProvider } from "@/components/ThemeProvider";
import { PopupProvider } from "@/components/PopupProvider";
import { themeInitScript } from "@/lib/theme";

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL || "https://ragify.rajgohel.tech"),
  title: "Ragify — AI Assistant Built From Your Files",
  description:
    "Ragify — Turn your PDFs, spreadsheets, Word files, and website links into an AI assistant you can share.",
  keywords: [
    "Ragify",
    "AI Assistant",
    "Knowledge Base",
    "Document Chat",
  ],
  authors: [{ name: "Ragify Team" }],
  icons: {
    icon: [
      { url: "/favicon.ico?v=2" },
      { url: "/favicon-16x16.png?v=2", sizes: "16x16", type: "image/png" },
      { url: "/favicon-32x32.png?v=2", sizes: "32x32", type: "image/png" },
      { url: "/ragify-icon.svg?v=2", type: "image/svg+xml" },
    ],
    apple: [{ url: "/apple-touch-icon.png?v=2", sizes: "180x180" }],
  },
  manifest: "/site.webmanifest",
  openGraph: {
    title: "Ragify — AI Assistant Built From Your Files",
    description:
      "Turn your PDFs, spreadsheets, Word files, and website links into an AI assistant you can share.",
    url: process.env.NEXT_PUBLIC_SITE_URL || "https://ragify.rajgohel.tech",
    siteName: "Ragify",
    images: [
      {
        url: "/apple-touch-icon.png?v=2",
        width: 180,
        height: 180,
        alt: "Ragify Logo",
      },
    ],
    locale: "en_US",
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: "Ragify — AI Assistant Built From Your Files",
    description:
      "Turn your PDFs, spreadsheets, Word files, and website links into an AI assistant you can share.",
    images: ["/apple-touch-icon.png?v=2"],
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="scroll-smooth" suppressHydrationWarning>
      <head>
        {/* Applies the saved theme before first paint (no flash of the wrong theme) */}
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&family=Niconne&family=Sora:wght@600;700&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="font-body bg-obsidian text-fg min-h-screen antialiased selection:bg-primary selection:text-primary-foreground">
        <ThemeProvider>
          <PopupProvider>
            <AppShell>{children}</AppShell>
          </PopupProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
