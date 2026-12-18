import type { Metadata } from "next";
import { ReserveWizard } from "./reserve-wizard";

type Props = { params: Promise<{ slug: string }> };

export const metadata: Metadata = {
  title: "Rezervasiya müraciəti",
  description: "Avadanlıq, iş zonası və material üçün müraciət forması.",
};

export default async function ReserveCenterPage({ params }: Props) {
  const { slug } = await params;
  return <ReserveWizard slug={slug} />;
}
