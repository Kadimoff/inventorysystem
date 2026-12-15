import type { Metadata } from "next";
import { PublicDetail } from "@/components/public-detail";
import { publicMetadata } from "../../news/public-meta";

type Props = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  return publicMetadata(`/public/announcements/${encodeURIComponent(slug)}/`, "Elan");
}

export default async function AnnouncementsDetailPage({ params }: Props) {
  const { slug } = await params;
  return <PublicDetail kind="announcements" slug={slug} />;
}
