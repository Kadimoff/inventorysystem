import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";
import { Providers } from "@/components/providers";
import { ShaderBackground } from "@/components/shader-background";
import { THEME_COLOR, THEME_INIT_SCRIPT } from "@/lib/theme";
import "./globals.css";
import "../styles/public.css";
import "../styles/portal.css";
import "../styles/theme-light.css";

const inter = Inter({
  subsets: ["latin", "latin-ext"],
  display: "swap",
  variable: "--font-inter",
});

export const metadata: Metadata = {
  title: {
    default: "ADNSU İnnovasiya Platforması",
    template: "%s · ADNSU İnnovasiya",
  },
  description:
    "Hər şey bir ideyadan başlayır. ADNSU-nun innovasiya platforması: startap və patent müraciətləri, AİM Mərkəzi və Prototip Dizayn Lab-da rezervasiya, proqramlar, elanlar.",
};

// dark is the default; the stored light theme updates theme-color at runtime
// (THEME_INIT_SCRIPT, applyTheme in lib/theme.ts)
export const viewport: Viewport = {
  themeColor: THEME_COLOR.dark,
  colorScheme: "dark light",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    // data-theme is set by the head script before hydration
    <html lang="az" className={inter.variable} suppressHydrationWarning>
      <head>
        {/* applies the stored theme before first paint: no flash of dark */}
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body>
        <ShaderBackground />
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
