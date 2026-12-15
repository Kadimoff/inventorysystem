import type { Metadata } from "next";
import { PublicList } from "@/components/public-list";

export const metadata: Metadata = {
  title: "Elanlar",
  description: "Startap və TTO ofisinin qəbul, müsabiqə və son tarix elanları.",
};

export default function AnnouncementsPage() {
  return <PublicList kind="announcements" />;
}
