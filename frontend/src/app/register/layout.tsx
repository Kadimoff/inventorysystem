import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Qeydiyyat",
  description:
    "Startap və TTO portalında tələbə hesabı açın: məlumatlar, email kodu, şifrə və ofisin təsdiqi.",
};

export default function RegisterLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
