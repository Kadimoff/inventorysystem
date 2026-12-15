import type { Metadata } from "next";
import { publicMetadata } from "../../news/public-meta";
import { ProgramView } from "./program-view";

type Props = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  return publicMetadata(
    `/public/programs/${encodeURIComponent(slug)}/`,
    "Proqram",
  );
}

export default async function ProgramDetailPage({ params }: Props) {
  const { slug } = await params;
  return <ProgramView slug={slug} />;
}
