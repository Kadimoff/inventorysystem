"use client";

import { Paperclip, X } from "lucide-react";

export const MB = 1024 * 1024;

export function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < MB) return `${Math.round(bytes / 1024)} KB`;
  const value = bytes / MB;
  return `${Number.isInteger(value) ? value : value.toFixed(1).replace(".", ",")} MB`;
}

export function extensionOf(name: string) {
  const dot = name.lastIndexOf(".");
  return dot === -1 ? "" : name.slice(dot + 1).toLowerCase();
}

/** Client-side check before upload; the server checks again. */
export function fileProblem(
  file: File,
  rule: { extensions: string[]; maxBytes: number },
) {
  const ext = extensionOf(file.name);
  if (!rule.extensions.includes(ext)) {
    return `Bu fayl tipi qəbul edilmir. İcazə verilən formatlar: ${rule.extensions
      .map((item) => item.toUpperCase())
      .join(", ")}.`;
  }
  if (file.size === 0) return "Fayl boşdur.";
  if (file.size > rule.maxBytes) {
    return `Fayl ${formatBytes(rule.maxBytes)}-dan böyük ola bilməz (seçilən: ${formatBytes(file.size)}).`;
  }
  return null;
}

export const APPLICATION_FILE_RULE = {
  extensions: [
    "pdf",
    "doc",
    "docx",
    "ppt",
    "pptx",
    "xls",
    "xlsx",
    "png",
    "jpg",
    "jpeg",
    "zip",
  ],
  maxBytes: 15 * MB,
};

export const APPLICATION_FILE_ACCEPT =
  ".pdf,.doc,.docx,.ppt,.pptx,.xls,.xlsx,.png,.jpg,.jpeg,.zip";

/** A chosen (not yet uploaded) or stored file, with a remove control. */
export function FileChip({
  name,
  size,
  onRemove,
  removeLabel = "Faylı çıxar",
}: {
  name: string;
  size?: number;
  onRemove?: () => void;
  removeLabel?: string;
}) {
  return (
    <div className="file-chip">
      <Paperclip size={16} aria-hidden="true" />
      <span className="file-name" title={name}>
        {name}
      </span>
      {typeof size === "number" ? (
        <span className="file-size">{formatBytes(size)}</span>
      ) : null}
      {onRemove ? (
        <button
          type="button"
          className="file-remove"
          onClick={onRemove}
          aria-label={`${removeLabel}: ${name}`}
        >
          <X size={16} aria-hidden="true" />
        </button>
      ) : null}
    </div>
  );
}

/** Localised file picker: the native input stays focusable but hidden,
 *  so the button text is ours, not the browser's. */
export function FilePicker({
  id,
  accept,
  invalid,
  describedBy,
  onPick,
  label = "Fayl seç",
}: {
  id: string;
  accept: string;
  invalid?: boolean;
  describedBy?: string;
  onPick: (file: File | null, input: HTMLInputElement) => void;
  label?: string;
}) {
  return (
    <label className="file-pick" htmlFor={id} data-invalid={invalid || undefined}>
      <input
        id={id}
        type="file"
        accept={accept}
        aria-invalid={invalid || undefined}
        aria-describedby={describedBy}
        onChange={(event) =>
          onPick(event.target.files?.[0] || null, event.currentTarget)
        }
      />
      <span className="file-pick-button" aria-hidden="true">
        <Paperclip size={16} aria-hidden="true" />
        {label}
      </span>
      <span className="file-pick-empty" aria-hidden="true">
        Fayl seçilməyib
      </span>
    </label>
  );
}
