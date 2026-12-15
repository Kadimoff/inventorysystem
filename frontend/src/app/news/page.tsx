import type { Metadata } from "next";
import { PublicList } from "@/components/public-list";

export const metadata: Metadata = {
  title: "Xəbərlər",
  description: "Startap və TTO ofisinin dərc etdiyi yeniliklər.",
};

export default function NewsPage() {
  return <PublicList kind="news" />;
}
