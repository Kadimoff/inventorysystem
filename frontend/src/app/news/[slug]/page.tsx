import type { Metadata } from "next";
import { PublicDetail } from "@/components/public-detail";
import { publicMetadata } from "../public-meta";

type Props = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  return publicMetadata(`/public/news/${encodeURIComponent(slug)}/`, "Xəbər");
}

export default async function NewsDetailPage({ params }: Props) {
  const { slug } = await params;
  return <PublicDetail kind="news" slug={slug} />;
}
