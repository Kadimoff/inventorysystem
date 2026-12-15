"use client";

import { z } from "zod";
import type {
  FieldErrors,
  UseFormRegister,
  UseFormSetError,
} from "react-hook-form";
import type { ApplicationCategory } from "@/lib/types";
import { apiFieldErrors, describedBy, Field } from "./ui";
import {
  APPLICATION_FILE_ACCEPT,
  APPLICATION_FILE_RULE,
  FileChip,
  FilePicker,
  fileProblem,
} from "./files";

const PHONE_RE = /^\+?[0-9][0-9\s\-()]{4,38}$/;
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export const applicationSchema = z.object({
  category: z.string().min(1, "Kateqoriya seçin."),
  title: z
    .string()
    .trim()
    .min(1, "Müraciətin mövzusunu yazın.")
    .max(200, "Mövzu 200 simvoldan uzun ola bilməz."),
  description: z
    .string()
    .trim()
    .min(1, "Müraciətin məzmununu yazın: nə istəyirsiniz və nə üçün.")
    .max(10000, "Təsvir 10 000 simvoldan uzun ola bilməz."),
  expected_outcome: z
    .string()
    .trim()
    .max(5000, "Bu sahə 5 000 simvoldan uzun ola bilməz."),
  team_id: z.string(),
  contact_email: z
    .string()
    .trim()
    .refine(
      (value) => !value || EMAIL_RE.test(value),
      "Email ünvanını yoxlayın, məsələn: ad.soyad@example.com.",
    ),
  contact_phone: z
    .string()
    .trim()
    .refine(
      (value) => !value || PHONE_RE.test(value),
      "Telefonu +994501234567 formatında yazın.",
    ),
});

export type ApplicationValues = z.infer<typeof applicationSchema>;

const FIELD_KEYS = [
  "category",
  "title",
  "description",
  "expected_outcome",
  "team_id",
  "contact_email",
  "contact_phone",
] as const;

/** Put server field errors on the inputs. Returns the keys that were set. */
export function applyApplicationErrors(
  error: unknown,
  setError: UseFormSetError<ApplicationValues>,
  setFileError: (message: string) => void,
) {
  const fields = apiFieldErrors(error);
  const hit: string[] = [];
  for (const key of FIELD_KEYS) {
    if (fields[key]) {
      setError(key, { type: "server", message: fields[key] });
      hit.push(key);
    }
  }
  if (fields.attachment) {
    setFileError(fields.attachment);
    hit.push("attachment");
  }
  return hit;
}

/** JSON when there is no file, multipart when there is one. */
export function applicationBody(
  values: ApplicationValues,
  options: { file?: File | null; submit?: boolean; removeAttachment?: boolean },
) {
  const fields = {
    category: values.category,
    title: values.title.trim(),
    description: values.description.trim(),
    expected_outcome: values.expected_outcome.trim(),
    team_id: values.team_id || "",
    contact_email: values.contact_email.trim(),
    contact_phone: values.contact_phone.trim(),
  };
  if (options.file) {
    const form = new FormData();
    for (const [key, value] of Object.entries(fields)) form.append(key, value);
    form.append("attachment", options.file);
    if (options.submit) form.append("submit", "true");
    return form;
  }
  return JSON.stringify({
    ...fields,
    team_id: fields.team_id ? Number(fields.team_id) : null,
    ...(options.submit ? { submit: true } : {}),
    ...(options.removeAttachment ? { remove_attachment: true } : {}),
  });
}

type Team = { id: number; name: string };

export function ApplicationFields({
  idPrefix,
  register,
  errors,
  teams,
  categories,
  file,
  fileError,
  onFile,
  existingName,
  removeExisting,
  onRemoveExisting,
}: {
  idPrefix: string;
  register: UseFormRegister<ApplicationValues>;
  errors: FieldErrors<ApplicationValues>;
  teams: Team[];
  /** pass to show the category as a select (edit mode) */
  categories?: ApplicationCategory[];
  file: File | null;
  fileError?: string;
  onFile: (file: File | null, problem: string | null) => void;
  existingName?: string;
  removeExisting?: boolean;
  onRemoveExisting?: (remove: boolean) => void;
}) {
  const id = (name: string) => `${idPrefix}-${name}`;
  const err = (name: keyof ApplicationValues) => errors[name]?.message;
  const invalid = (name: keyof ApplicationValues) =>
    errors[name] ? true : undefined;

  const titleHint =
    "Qısa və konkret yazın, məsələn: “Sensor prototipi üçün laboratoriya vaxtı”.";
  const descriptionHint =
    "Nə istədiyinizi, niyə lazım olduğunu və işin hazırkı vəziyyətini yazın.";
  const outcomeHint = "Müraciət təmin olunsa, nəyi əldə etmiş olacaqsınız?";
  const fileHint =
    "Bir fayl: PDF, DOC, DOCX, PPT, PPTX, XLS, XLSX, PNG, JPG və ya ZIP; ən çox 15 MB.";

  return (
    <>
      {categories ? (
        <Field id={id("category")} label="Kateqoriya" error={err("category")}>
          <select
            id={id("category")}
            className="select"
            aria-invalid={invalid("category")}
            aria-describedby={describedBy(id("category"), false, err("category"))}
            {...register("category")}
          >
            {categories.map((category) => (
              <option key={category.value} value={category.value}>
                {category.label}
              </option>
            ))}
          </select>
        </Field>
      ) : null}

      <Field id={id("title")} label="Mövzu" hint={titleHint} error={err("title")}>
        <input
          id={id("title")}
          className="input"
          maxLength={200}
          autoComplete="off"
          aria-invalid={invalid("title")}
          aria-describedby={describedBy(id("title"), titleHint, err("title"))}
          {...register("title")}
        />
      </Field>

      <Field
        id={id("description")}
        label="Təsvir"
        hint={descriptionHint}
        error={err("description")}
      >
        <textarea
          id={id("description")}
          className="textarea"
          rows={8}
          maxLength={10000}
          aria-invalid={invalid("description")}
          aria-describedby={describedBy(
            id("description"),
            descriptionHint,
            err("description"),
          )}
          {...register("description")}
        />
      </Field>

      <Field
        id={id("expected_outcome")}
        label="Gözlənilən nəticə"
        optional
        hint={outcomeHint}
        error={err("expected_outcome")}
      >
        <textarea
          id={id("expected_outcome")}
          className="textarea"
          rows={4}
          maxLength={5000}
          aria-invalid={invalid("expected_outcome")}
          aria-describedby={describedBy(
            id("expected_outcome"),
            outcomeHint,
            err("expected_outcome"),
          )}
          {...register("expected_outcome")}
        />
      </Field>

      <Field
        id={id("team_id")}
        label="Komanda"
        optional
        hint={
          teams.length
            ? "Müraciət komanda adından verilirsə seçin."
            : "Heç bir komandanın üzvü deyilsiniz; müraciət şəxsi qeyd olunacaq."
        }
        error={err("team_id")}
      >
        <select
          id={id("team_id")}
          className="select"
          disabled={!teams.length}
          aria-invalid={invalid("team_id")}
          aria-describedby={describedBy(id("team_id"), true, err("team_id"))}
          {...register("team_id")}
        >
          <option value="">Şəxsi müraciət</option>
          {teams.map((team) => (
            <option key={team.id} value={String(team.id)}>
              {team.name}
            </option>
          ))}
        </select>
      </Field>

      <div className="form-row">
        <Field
          id={id("contact_email")}
          label="Əlaqə emaili"
          optional
          error={err("contact_email")}
        >
          <input
            id={id("contact_email")}
            className="input"
            type="email"
            inputMode="email"
            autoComplete="email"
            maxLength={254}
            aria-invalid={invalid("contact_email")}
            aria-describedby={describedBy(
              id("contact_email"),
              false,
              err("contact_email"),
            )}
            {...register("contact_email")}
          />
        </Field>
        <Field
          id={id("contact_phone")}
          label="Əlaqə telefonu"
          optional
          error={err("contact_phone")}
        >
          <input
            id={id("contact_phone")}
            className="input num"
            type="tel"
            inputMode="tel"
            autoComplete="tel"
            maxLength={40}
            placeholder="+994501234567"
            aria-invalid={invalid("contact_phone")}
            aria-describedby={describedBy(
              id("contact_phone"),
              false,
              err("contact_phone"),
            )}
            {...register("contact_phone")}
          />
        </Field>
      </div>

      <Field
        id={id("attachment")}
        label="Əlavə fayl"
        optional
        hint={fileHint}
        error={fileError}
      >
        <div className="stack" style={{ "--gap": "8px" } as React.CSSProperties}>
          {existingName && !file ? (
            removeExisting ? (
              <div className="file-chip" data-removed="true">
                <span className="file-name">{existingName}</span>
                <span className="file-size">silinəcək</span>
                <button
                  type="button"
                  className="btn btn-quiet btn-sm"
                  onClick={() => onRemoveExisting?.(false)}
                >
                  Geri qaytar
                </button>
              </div>
            ) : (
              <FileChip
                name={existingName}
                removeLabel="Faylı sil"
                onRemove={
                  onRemoveExisting ? () => onRemoveExisting(true) : undefined
                }
              />
            )
          ) : null}
          {file ? (
            <FileChip
              name={file.name}
              size={file.size}
              onRemove={() => onFile(null, null)}
            />
          ) : (
            <FilePicker
              id={id("attachment")}
              accept={APPLICATION_FILE_ACCEPT}
              invalid={Boolean(fileError)}
              describedBy={describedBy(id("attachment"), fileHint, fileError)}
              onPick={(picked, input) => {
                if (!picked) return onFile(null, null);
                const problem = fileProblem(picked, APPLICATION_FILE_RULE);
                if (problem) {
                  input.value = "";
                  return onFile(null, problem);
                }
                onFile(picked, null);
              }}
            />
          )}
        </div>
      </Field>
    </>
  );
}
