import { AlertTriangle } from "lucide-react";

export type Tone = "done" | "live" | "turn" | "stop" | "draft";

/** Every status the API can return, with its Azerbaijani label and tone. */
const STATUS: Record<string, [label: string, tone: Tone]> = {
  // generic review flow
  draft: ["Qaralama", "draft"],
  pending: ["Gözləyir", "live"],
  submitted: ["Göndərildi", "live"],
  in_review: ["Baxılır", "live"],
  needs_info: ["Əlavə məlumat tələb olunur", "turn"],
  approved: ["Təsdiqləndi", "done"],
  rejected: ["Rədd edildi", "stop"],
  waitlisted: ["Gözləmə siyahısı", "turn"],
  withdrawn: ["Geri çəkildi", "draft"],
  completed: ["Tamamlandı", "done"],
  // programs, surveys
  active: ["Aktiv", "done"],
  closed: ["Bağlı", "stop"],
  archived: ["Arxiv", "draft"],
  // inventory
  available: ["Mövcuddur", "done"],
  limited: ["Məhduddur", "live"],
  unavailable: ["Mövcud deyil", "stop"],
  returned: ["Qaytarılıb", "done"],
  // idea stages
  validation: ["Validasiya", "live"],
  prototype: ["Prototip", "live"],
  pilot: ["Pilot", "live"],
  growth: ["İnkişaf", "done"],
  on_hold: ["Gözləmədə", "draft"],
  idea: ["İdeya", "draft"],
  // events
  upcoming: ["Gələcək", "live"],
  ongoing: ["Davam edir", "done"],
  finished: ["Başa çatıb", "draft"],
  cancelled: ["Ləğv edilib", "stop"],
};

export function statusInfo(value?: string | null) {
  const key = (value || "").toLowerCase();
  const hit = STATUS[key];
  if (hit) return { label: hit[0], tone: hit[1] };
  const label = key ? key.replaceAll("_", " ") : "—";
  return {
    label: label.charAt(0).toUpperCase() + label.slice(1),
    tone: "live" as Tone,
  };
}

export function Status({
  value,
  label,
}: {
  value?: string | null;
  /** server-provided label wins when present */
  label?: string;
}) {
  const info = statusInfo(value);
  return (
    <span className="tag" data-tone={info.tone}>
      {label || info.label}
    </span>
  );
}

export function PageError({ error }: { error: unknown }) {
  return (
    <div className="notice" data-tone="stop" role="alert">
      <AlertTriangle size={20} aria-hidden="true" />
      <div>
        <strong>Məlumat yüklənmədi</strong>
        <p>
          {error instanceof Error
            ? error.message
            : "Bağlantını yoxlayıb səhifəni yeniləyin."}
        </p>
      </div>
    </div>
  );
}

export function Empty({
  title,
  children,
  action,
}: {
  title: string;
  children?: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      {children ? <p>{children}</p> : null}
      {action}
    </div>
  );
}

export function LoadingRows({ rows = 3 }: { rows?: number }) {
  return (
    <div className="stack" aria-busy="true" aria-live="polite">
      <span className="sr-only">Yüklənir…</span>
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="skeleton" style={{ height: 64 }} />
      ))}
    </div>
  );
}
