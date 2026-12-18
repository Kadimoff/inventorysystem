import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";
import { Providers } from "@/components/providers";
import { ShaderBackground } from "@/components/shader-background";
import "./globals.css";
import "../styles/public.css";
import "../styles/portal.css";

const inter = Inter({
  subsets: ["latin", "latin-ext"],
  display: "swap",
  variable: "--font-inter",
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
  themeColor: "#050a13",
  colorScheme: "dark",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="az" className={inter.variable}>
      <body>
        <ShaderBackground />
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
