import type { Metadata } from "next";
import { PublicList } from "@/components/public-list";

export const metadata: Metadata = {
  title: "Tədbirlər",
  description: "Startap və TTO ofisinin görüşləri, təqdimatları və təlimləri.",
};

export default function EventsPage() {
  return <PublicList kind="events" />;
}
