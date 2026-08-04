import type { Metadata } from "next";
import { IBM_Plex_Mono, IBM_Plex_Sans, Space_Grotesk } from "next/font/google";
import { AppChrome } from "@/components/AppChrome";
import { GlobalThemeToggle, THEME_SCRIPT } from "@/components/theme";
import "./globals.css";

// next/font self-hosts these at build time — no runtime request to Google.
const spaceGrotesk = Space_Grotesk({
  subsets: ["latin"],
  weight: ["500", "600", "700"],
  variable: "--font-space-grotesk",
  display: "swap",
});

const plexSans = IBM_Plex_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-plex-sans",
  display: "swap",
});

const plexMono = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-plex-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Enterprise AI Workshop",
  description:
    "Research, build and run customer-specific Enterprise AI workshops as a web-native experience.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // The inline script writes data-theme before React hydrates, so the server
    // markup and the DOM legitimately differ on that one attribute.
    <html
      lang="en"
      suppressHydrationWarning
      className={`${spaceGrotesk.variable} ${plexSans.variable} ${plexMono.variable}`}
    >
      <head>
        {/* Must be blocking and in <head>: anything later paints the wrong theme first. */}
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="min-h-dvh bg-surface text-text-lo antialiased">
        <AppChrome />
        {children}
        <GlobalThemeToggle />
      </body>
    </html>
  );
}
