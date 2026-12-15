import type { Metadata } from "next";

export const metadata: Metadata = { title: "Yeni şifrə" };

export default function ResetPasswordLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
