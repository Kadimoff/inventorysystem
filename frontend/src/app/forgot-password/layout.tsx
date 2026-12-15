import type { Metadata } from "next";

export const metadata: Metadata = { title: "Şifrəni bərpa et" };

export default function ForgotPasswordLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
