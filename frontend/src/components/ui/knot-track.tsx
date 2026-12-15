/**
 * Knot track: a request's progress drawn as a row of square knots
 * that fill in order. The signature element of the portal.
 */

type StepState = "done" | "current" | "turn" | "stop" | "todo";

const FLOW = ["draft", "submitted", "in_review", "decision"] as const;
const FLOW_LABEL: Record<(typeof FLOW)[number], string> = {
  draft: "Qaralama",
  submitted: "Göndərildi",
  in_review: "Baxılır",
  decision: "Qərar",
};

/** Map any request status onto the four-station flow. */
function stationsFor(status: string): Array<{ label: string; state: StepState }> {
  const s = status.toLowerCase();
  const base = FLOW.map((key) => ({ key, label: FLOW_LABEL[key] }));
  const at = (index: number, last: StepState, lastLabel?: string) =>
    base.map((step, i) => ({
      label: i === index && lastLabel ? lastLabel : step.label,
      state: (i < index ? "done" : i === index ? last : "todo") as StepState,
    }));

  switch (s) {
    case "draft":
      return at(0, "current");
    case "submitted":
    case "pending":
      return at(1, "current");
    case "in_review":
      return at(2, "current");
    case "needs_info":
      return at(2, "turn", "Məlumat lazımdır");
    case "waitlisted":
      return at(3, "turn", "Gözləmə siyahısı");
    case "approved":
      return at(3, "done", "Təsdiqləndi");
    case "completed":
      return at(3, "done", "Tamamlandı");
    case "rejected":
      return at(3, "stop", "Rədd edildi");
    case "withdrawn":
      return at(1, "stop", "Geri çəkildi").slice(0, 2);
    default:
      return at(1, "current");
  }
}

export function KnotTrack({
  status,
  compact = false,
  label = "Müraciətin mərhələləri",
}: {
  status: string;
  compact?: boolean;
  /** accessible name of the track */
  label?: string;
}) {
  const steps = stationsFor(status);
  return (
    <ol
      className={`knot-track ${compact ? "knot-track-compact" : ""}`}
      style={{ "--steps": steps.length } as React.CSSProperties}
      aria-label={label}
    >
      {steps.map((step, index) => (
        <li
          key={step.label}
          data-state={step.state}
          style={{ "--i": index } as React.CSSProperties}
          aria-current={
            step.state === "current" || step.state === "turn"
              ? "step"
              : undefined
          }
        >
          <span className="knot" />
          {compact ? <span className="sr-only">{step.label}</span> : step.label}
        </li>
      ))}
    </ol>
  );
}
