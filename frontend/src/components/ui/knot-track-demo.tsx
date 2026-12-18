"use client";

import { useEffect, useState } from "react";
import { KnotTrack } from "@/components/ui/knot-track";

const DEMO_FLOW = ["draft", "submitted", "in_review", "approved"];

/**
 * A request travelling the knot track on a loop: says what "a knot" means
 * next to the göl. Decorative (the copy beside it says the same in words).
 */
export function KnotTrackDemo({ label }: { label: string }) {
  const [index, setIndex] = useState(0);
  useEffect(() => {
    // reduced motion: hold one meaningful frame instead of looping
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const hold = window.setTimeout(() => setIndex(2), 0);
      return () => window.clearTimeout(hold);
    }
    const timer = window.setInterval(
      () => setIndex((value) => (value + 1) % (DEMO_FLOW.length + 1)),
      1500,
    );
    return () => window.clearInterval(timer);
  }, []);
  const status = DEMO_FLOW[Math.min(index, DEMO_FLOW.length - 1)];
  return (
    <div className="knot-demo" aria-hidden="true">
      <span className="knot-demo-label">{label}</span>
      <KnotTrack status={status} />
    </div>
  );
}
