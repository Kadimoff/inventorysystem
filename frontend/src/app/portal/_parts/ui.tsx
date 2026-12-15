"use client";

import { useEffect, useRef } from "react";
import { AlertTriangle, CircleCheck, Info } from "lucide-react";
import { ApiClientError } from "@/lib/api";

/* ---------- sections ---------- */

export function Section({
  id,
  title,
  count,
  action,
  children,
  className,
}: {
  id: string;
  title: string;
  count?: number;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section
      id={id}
      className={`p-section ${className || ""}`}
      aria-labelledby={`${id}-title`}
    >
      <div className="p-section-head">
        <h2 id={`${id}-title`}>
          {title}
          {typeof count === "number" ? (
            <span className="p-count">{count}</span>
          ) : null}
        </h2>
        {action}
      </div>
      {children}
    </section>
  );
}

/* ---------- form fields ---------- */

export function describedBy(id: string, hint?: unknown, error?: unknown) {
  const ids = [hint ? `${id}-hint` : "", error ? `${id}-error` : ""].filter(
    Boolean,
  );
  return ids.length ? ids.join(" ") : undefined;
}

export function Field({
  id,
  label,
  hint,
  error,
  optional,
  children,
}: {
  id: string;
  label: string;
  hint?: React.ReactNode;
  error?: string;
  optional?: boolean;
  children: React.ReactNode;
}) {
  return (
    <div className="field">
      <label htmlFor={id}>
        {label}
        {optional ? (
          <>
            {" "}
            <span className="field-opt">istəyə bağlı</span>
          </>
        ) : null}
      </label>
      {children}
      {hint ? (
        <p className="field-hint" id={`${id}-hint`}>
          {hint}
        </p>
      ) : null}
      {error ? (
        <p className="field-error" id={`${id}-error`}>
          {error}
        </p>
      ) : null}
    </div>
  );
}

/* ---------- errors and notices ---------- */

/** Field errors from an API error, first message per field. */
export function apiFieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiClientError)) return {};
  const out: Record<string, string> = {};
  for (const [key, value] of Object.entries(error.fields || {})) {
    out[key] = Array.isArray(value) ? String(value[0] ?? "") : String(value);
  }
  return out;
}

export function errorText(
  error: unknown,
  fallback = "Əməliyyat alınmadı. Bağlantını yoxlayıb yenidən cəhd edin.",
) {
  return error instanceof Error && error.message ? error.message : fallback;
}

export function FormError({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <div className="notice" data-tone="stop" role="alert">
      <AlertTriangle size={20} aria-hidden="true" />
      <p>{errorText(error)}</p>
    </div>
  );
}

export function Notice({
  tone,
  title,
  children,
  live,
}: {
  tone?: "done" | "turn" | "stop";
  title?: string;
  children?: React.ReactNode;
  live?: boolean;
}) {
  const Icon =
    tone === "stop" ? AlertTriangle : tone === "done" ? CircleCheck : Info;
  return (
    <div
      className="notice"
      data-tone={tone}
      role={live ? "status" : undefined}
    >
      <Icon size={20} aria-hidden="true" />
      <div>
        {title ? <strong>{title}</strong> : null}
        {children ? <div className="notice-body">{children}</div> : null}
      </div>
    </div>
  );
}

/* ---------- inline confirm (no modal) ---------- */

export function ConfirmRow({
  message,
  confirmLabel,
  pendingLabel,
  pending,
  onConfirm,
  onCancel,
  children,
}: {
  message: React.ReactNode;
  confirmLabel: string;
  pendingLabel?: string;
  pending?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
  children?: React.ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    ref.current?.focus();
  }, []);
  return (
    <div className="confirm-row" role="group" tabIndex={-1} ref={ref}>
      <p>{message}</p>
      {children}
      <div className="cluster">
        <button
          type="button"
          className="btn btn-danger"
          onClick={onConfirm}
          disabled={pending}
        >
          {pending ? pendingLabel || confirmLabel : confirmLabel}
        </button>
        <button
          type="button"
          className="btn btn-quiet"
          onClick={onCancel}
          disabled={pending}
        >
          İmtina
        </button>
      </div>
    </div>
  );
}

/* ---------- stations: any ordered progress drawn as knots ---------- */

export type StationState = "done" | "current" | "turn" | "stop" | "todo";

export function Stations({
  steps,
  label,
  compact = false,
  className,
}: {
  steps: Array<{ label: string; state: StationState }>;
  label: string;
  compact?: boolean;
  className?: string;
}) {
  return (
    <ol
      className={`knot-track ${compact ? "knot-track-compact" : ""} ${className || ""}`}
      style={{ "--steps": steps.length } as React.CSSProperties}
      aria-label={label}
    >
      {steps.map((step, index) => (
        <li
          key={`${step.label}-${index}`}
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

/* ---------- small helpers ---------- */

export function firstName(fullName?: string | null) {
  return (fullName || "").trim().split(/\s+/)[0] || "";
}

/** Plain-language count: "1 müraciət", "3 müraciət" (Azerbaijani nouns do not pluralise after numbers). */
export function countOf(n: number, noun: string) {
  return `${n} ${noun}`;
}
