import type { Metadata } from "next";
import { ProgramsView } from "./programs-view";

export const metadata: Metadata = {
  title: "Proqramlar",
  description:
    "Startap və TTO ofisinin qəbulu açıq proqramları, son tarixləri və müraciət qaydası.",
};

export default function ProgramsPage() {
  return <ProgramsView />;
}
