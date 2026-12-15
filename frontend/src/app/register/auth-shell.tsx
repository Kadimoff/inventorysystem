import { AlertTriangle } from "lucide-react";
import { Brand } from "@/components/public-header";
import { CartoonField } from "@/components/ui/motif";
import { ApiClientError } from "@/lib/api";

/**
 * Split auth layout shared by register, forgot-password and reset-password:
 * indigo art panel (brand, göl, what happens next) + the form panel.
 */
export function AuthShell({
  seed,
  title,
  note,
  wide = false,
  children,
}: {
  seed: string;
  title: string;
  note: React.ReactNode;
  wide?: boolean;
  children: React.ReactNode;
}) {
  return (
    <div className="auth pub-auth">
      <aside className="auth-art" aria-label="Innovation Hub">
        <Brand />
        <div className="auth-art-body pub-auth-body">
          <div className="auth-art-motif pub-auth-goel">
            <CartoonField seeds={[seed]} tone="night" />
          </div>
          <h2>{title}</h2>
          {note}
        </div>
        <p className="pub-auth-foot">
          Azərbaycan Dövlət Neft və Sənaye Universiteti · Startap və TTO
        </p>
      </aside>
      <main id="main" className="auth-panel">
        <div className={`auth-form${wide ? " pub-auth-wide" : ""}`}>
          {children}
        </div>
      </main>
    </div>
  );
}

type FieldProps = {
  name: string;
  label: string;
  hint?: string;
  error?: string;
  optional?: boolean;
} & Omit<React.InputHTMLAttributes<HTMLInputElement>, "name">;

/** Labelled input with hint and server error wired to aria-describedby. */
export function AuthField({
  name,
  label,
  hint,
  error,
  optional = false,
  className,
  ...input
}: FieldProps) {
  const id = `f-${name}`;
  const describedBy =
    [hint ? `${id}-hint` : "", error ? `${id}-error` : ""]
      .filter(Boolean)
      .join(" ") || undefined;
  return (
    <div className="field">
      <label htmlFor={id}>
        {label}
        {optional ? <span className="pub-optional"> · istəyə bağlı</span> : null}
      </label>
      <input
        id={id}
        name={name}
        className={`input${className ? ` ${className}` : ""}`}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        {...input}
      />
      {hint ? (
        <span id={`${id}-hint`} className="field-hint">
          {hint}
        </span>
      ) : null}
      {error ? (
        <span id={`${id}-error`} className="field-error">
          {error}
        </span>
      ) : null}
    </div>
  );
}

export function FormError({ message }: { message: string }) {
  if (!message) return null;
  return (
    <div className="notice" data-tone="stop" role="alert">
      <AlertTriangle size={20} aria-hidden="true" />
      <p>{message}</p>
    </div>
  );
}

/** First message per field from an API validation error. */
export function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiClientError)) return {};
  return Object.fromEntries(
    Object.entries(error.fields || {})
      .filter(([, messages]) => messages?.length)
      .map(([field, messages]) => [field, messages[0]]),
  );
}

export function errorMessage(error: unknown, fallback: string) {
  return error instanceof Error && error.message ? error.message : fallback;
}
