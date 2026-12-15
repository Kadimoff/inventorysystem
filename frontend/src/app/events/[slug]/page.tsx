import type { Metadata } from "next";
import { PublicDetail } from "@/components/public-detail";
import { publicMetadata } from "../../news/public-meta";

type Props = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  return publicMetadata(`/public/events/${encodeURIComponent(slug)}/`, "Tədbir");
}

export default async function EventsDetailPage({ params }: Props) {
  const { slug } = await params;
  return <PublicDetail kind="events" slug={slug} />;
}
