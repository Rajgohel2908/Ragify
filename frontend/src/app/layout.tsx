import type { Metadata } from "next";
import "./globals.css";
import AppShell from "@/components/AppShell";
import { ThemeProvider } from "@/components/ThemeProvider";
import { PopupProvider } from "@/components/PopupProvider";
import { themeInitScript } from "@/lib/theme";

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL || "https://ragify.ai"),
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
      { url: "/favicon.ico" },
      { url: "/favicon-16x16.png", sizes: "16x16", type: "image/png" },
      { url: "/favicon-32x32.png", sizes: "32x32", type: "image/png" },
      { url: "/ragify-icon.svg", type: "image/svg+xml" },
    ],
    apple: [{ url: "/apple-touch-icon.png", sizes: "180x180" }],
  },
  manifest: "/site.webmanifest",
  openGraph: {
    title: "Ragify — AI Assistant Built From Your Files",
    description:
      "Turn your PDFs, spreadsheets, Word files, and website links into an AI assistant you can share.",
    url: process.env.NEXT_PUBLIC_SITE_URL || "https://ragify.ai",
    siteName: "Ragify",
    images: [
      {
        url: "/apple-touch-icon.png",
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
    images: ["/apple-touch-icon.png"],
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
        <link rel="preconnect" href="https://api.fontshare.com" />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Montserrat:wght@400;500;600;700&family=Outfit:wght@400;500;600;700&display=swap"
          rel="stylesheet"
        />
        <link
          href="https://api.fontshare.com/v2/css?f[]=satoshi@300,400,500&display=swap"
          rel="stylesheet"
        />
        <link
          href="https://fonts.googleapis.com/css2?family=Niconne&display=swap"
          rel="stylesheet"
        />
        <link
          href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@1&display=swap"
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
