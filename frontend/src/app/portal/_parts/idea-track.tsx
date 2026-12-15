"use client";

import { Stations, type StationState } from "./ui";

/** Idea stages are still UPPERCASE in the API; compare case-insensitively. */
export const IDEA_STAGES = [
  "DRAFT",
  "VALIDATION",
  "PROTOTYPE",
  "PILOT",
  "GROWTH",
  "COMPLETED",
] as const;

const LABEL: Record<string, string> = {
  DRAFT: "Qaralama",
  VALIDATION: "Validasiya",
  PROTOTYPE: "Prototip",
  PILOT: "Pilot",
  GROWTH: "İnkişaf",
  COMPLETED: "Tamamlandı",
};

export const ideaStage = (status?: string | null) => (status || "").toUpperCase();

export function IdeaTrack({ status }: { status: string }) {
  const stage = ideaStage(status);
  const index = IDEA_STAGES.indexOf(stage as (typeof IDEA_STAGES)[number]);
  const steps = IDEA_STAGES.map((key, i) => {
    let state: StationState = "todo";
    if (stage !== "ON_HOLD" && index >= 0) {
      if (i < index) state = "done";
      else if (i === index) state = key === "COMPLETED" ? "done" : "current";
    }
    return { label: LABEL[key], state };
  });
  return (
    <Stations
      steps={steps}
      compact
      className="idea-track"
      label="İdeyanın mərhələləri"
    />
  );
}
