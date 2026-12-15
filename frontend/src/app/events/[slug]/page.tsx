"use client";
import { useParams } from "next/navigation";
import { PublicDetail } from "@/components/public-detail";
export default function Page() {
  const p = useParams<{ slug: string }>();
  return <PublicDetail kind="events" slug={p.slug} />;
}
