import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { Providers } from "@/components/providers";
import "./globals.css";
import "./portal.css";

const inter = Inter({ subsets: ["latin"], display: "swap" });
export const metadata: Metadata = {
  title: "Innovation Hub",
  description: "Tələbə innovasiya və inkubasiya portalı",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="az">
      <body className={inter.className}>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
