import type { Metadata, Viewport } from "next";
import { Onest, Unbounded } from "next/font/google";
import { Providers } from "@/components/providers";
import "./globals.css";
import "../styles/public.css";
import "../styles/portal.css";

const display = Unbounded({
  subsets: ["latin", "latin-ext"],
  weight: ["500", "600", "700"],
  display: "swap",
  variable: "--font-display",
});

const text = Onest({
  subsets: ["latin", "latin-ext"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
  variable: "--font-text",
});

export const metadata: Metadata = {
  title: {
    default: "Innovation Hub · ASOIU Startap və TTO",
    template: "%s · Innovation Hub",
  },
  description:
    "ASOIU Startap və TTO-nun tələbə portalı: açıq proqramlar, elanlar və elektron müraciətlər.",
};

export const viewport: Viewport = {
  themeColor: "#F5F2EA",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="az" className={`${display.variable} ${text.variable}`}>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
