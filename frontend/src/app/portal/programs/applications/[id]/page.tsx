"use client";

import Link from "next/link";
import { useState } from "react";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Download, Save, Send, Undo2 } from "lucide-react";
import { api, downloadFile } from "@/lib/api";
import type { Application } from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { LoadingRows, PageError, Status } from "@/components/status";
import { KnotTrack } from "@/components/ui/knot-track";
import { deadlineLabel, formatDateTime, formatShortDate } from "@/lib/format";
import { FileChip, FilePicker, fileProblem, MB } from "../../../_parts/files";
import {
  apiFieldErrors,
  ConfirmRow,
  describedBy,
  errorText,
  Field,
  FormError,
  Notice,
  Section,
} from "../../../_parts/ui";
import { usePrograms, useApproved } from "../../../_parts/queries";

const PLAN_RULE = { extensions: ["pdf"], maxBytes: 10 * MB };
const DECK_RULE = { extensions: ["pdf", "pptx"], maxBytes: 25 * MB };

export default function ProgramApplicationPage() {
  const approved = useApproved();
  const { id } = useParams<{ id: string }>();
  const query = useQuery({
    enabled: approved,
    queryKey: ["program-application", id],
    queryFn: () => api<{ data: Application }>(`/me/program-applications/${id}/`),
  });
  const app = query.data?.data;
  if (query.isPending)
    return (
      <div className="portal-page">
        <PortalTop title="Proqram müraciəti" />
        <LoadingRows rows={4} />
      </div>
    );
  if (query.error || !app)
    return (
      <div className="portal-page">
        <PortalTop title="Proqram müraciəti" actions={<BackLink />} />
        <PageError error={query.error} />
      </div>
    );
  return <Editor key={app.id} app={app} />;
}

function BackLink() {
  return (
    <Link className="btn btn-quiet" href="/portal/programs">
      <ArrowLeft size={18} aria-hidden="true" />
      Proqramlar
    </Link>
  );
}

function Editor({ app }: { app: Application }) {
  const qc = useQueryClient();
  const programs = usePrograms();
  const status = (app.status || "").toLowerCase();
  const editable = status === "draft";
  const withdrawable = status === "draft" || status === "pending";
  const program = programs.data?.data.find((item) => item.id === app.program.id);

  const [motivation, setMotivation] = useState(app.motivation || "");
  const [summary, setSummary] = useState(app.executive_summary || "");
  const [video, setVideo] = useState(app.video_url || "");
  const [plan, setPlan] = useState<File | null>(null);
  const [deck, setDeck] = useState<File | null>(null);
  const [fileErrors, setFileErrors] = useState<Record<string, string>>({});
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});
  const [dirty, setDirty] = useState(false);
  const [savedAt, setSavedAt] = useState<string>("");
  const [flash, setFlash] = useState<"" | "sent" | "withdrawn">("");
  const [confirmWithdraw, setConfirmWithdraw] = useState(false);
  const [downloadError, setDownloadError] = useState("");

  const store = (result: { data: Application }) => {
    qc.setQueryData(["program-application", String(app.id)], result);
    void qc.invalidateQueries({ queryKey: ["program-applications"] });
    void qc.invalidateQueries({ queryKey: ["portal-programs"] });
  };

  const save = useMutation({
    mutationFn: () => {
      const form = new FormData();
      form.append("motivation", motivation);
      form.append("executive_summary", summary);
      form.append("video_url", video);
      if (plan) form.append("business_plan", plan);
      if (deck) form.append("pitch_deck", deck);
      return api<{ data: Application }>(`/me/program-applications/${app.id}/`, {
        method: "PATCH",
        body: form,
      });
    },
    onMutate: () => setServerErrors({}),
    onSuccess: (result) => {
      store(result);
      setPlan(null);
      setDeck(null);
      setDirty(false);
      setSavedAt(new Date().toISOString());
    },
    onError: (error) => setServerErrors(apiFieldErrors(error)),
  });

  const submit = useMutation({
    mutationFn: async () => {
      if (dirty || plan || deck) await save.mutateAsync();
      return api<{ data: Application }>(
        `/me/program-applications/${app.id}/submit/`,
        { method: "POST", body: "{}" },
      );
    },
    onSuccess: (result) => {
      store(result);
      setFlash("sent");
    },
  });

  const withdraw = useMutation({
    mutationFn: () =>
      api<{ data: Application }>(
        `/me/program-applications/${app.id}/withdraw/`,
        { method: "POST", body: "{}" },
      ),
    onSuccess: (result) => {
      store(result);
      setConfirmWithdraw(false);
      setFlash("withdrawn");
    },
  });

  const hasPlan = app.has_business_plan || Boolean(plan);
  const hasDeck = app.has_pitch_deck || Boolean(deck);
  const checklist = [
    { label: "İcraçı xülasəsi yazılıb", done: summary.trim().length > 0 },
    { label: "Biznes plan əlavə olunub (PDF)", done: hasPlan },
    { label: "Pitch deck əlavə olunub (PDF və ya PPTX)", done: hasDeck },
  ];
  const ready = checklist.every((item) => item.done);

  function pick(
    field: "business_plan" | "pitch_deck",
    file: File | null,
    rule: { extensions: string[]; maxBytes: number },
  ) {
    const problem = file ? fileProblem(file, rule) : null;
    setFileErrors((current) => ({ ...current, [field]: problem || "" }));
    const value = problem ? null : file;
    if (field === "business_plan") setPlan(value);
    else setDeck(value);
    if (value) setDirty(true);
  }

  const download = (field: "business_plan" | "pitch_deck", name: string) => {
    setDownloadError("");
    downloadFile(`/me/program-applications/${app.id}/files/${field}/`, name).catch(
      (error) => setDownloadError(errorText(error)),
    );
  };

  const noteTone =
    status === "rejected" ? "stop" : status === "approved" ? "done" : undefined;
  const err = (key: string) => serverErrors[key] || fileErrors[key] || "";

  return (
    <div className="portal-page">
      <PortalTop
        title={app.program.name}
        actions={<Status value={status} />}
      >
        Proqram müraciəti · son dəyişiklik{" "}
        <span className="num">{formatDateTime(app.draft_updated_at)}</span>
      </PortalTop>

      {flash === "sent" ? (
        <Notice tone="done" title="Müraciət göndərildi" live>
          Ofis müraciətə baxdıqdan sonra nəticə burada və bildirişlərdə görünəcək.
        </Notice>
      ) : flash === "withdrawn" ? (
        <Notice tone="done" title="Müraciət geri çəkildi" live>
          Bu proqrama müraciətiniz artıq baxılmayacaq.
        </Notice>
      ) : null}

      <div className="track-lg">
        <KnotTrack status={status} />
      </div>

      {app.admin_note ? (
        <Notice tone={noteTone} title="Ofisin qeydi">
          <p className="long-text">{app.admin_note}</p>
        </Notice>
      ) : null}

      <div className="p-split">
        <div className="p-col">
          {editable ? (
            <Section id="form" title="Müraciətin məlumatı">
              <form
                className="form form-narrow"
                noValidate
                onSubmit={(event) => {
                  event.preventDefault();
                  save.mutate();
                }}
              >
                <Field
                  id="motivation"
                  label="Motivasiya"
                  optional
                  hint="Niyə bu proqrama qoşulmaq istəyirsiniz və ondan nə gözləyirsiniz?"
                  error={err("motivation")}
                >
                  <textarea
                    id="motivation"
                    className="textarea"
                    rows={5}
                    value={motivation}
                    onChange={(event) => {
                      setMotivation(event.target.value);
                      setDirty(true);
                    }}
                    aria-describedby={describedBy("motivation", true, err("motivation"))}
                  />
                </Field>
                <Field
                  id="executive_summary"
                  label="İcraçı xülasəsi"
                  hint="Problem, həll, hədəf bazar və komanda — qısa və aydın. Göndərmək üçün mütləqdir."
                  error={err("executive_summary")}
                >
                  <textarea
                    id="executive_summary"
                    className="textarea"
                    rows={7}
                    value={summary}
                    onChange={(event) => {
                      setSummary(event.target.value);
                      setDirty(true);
                    }}
                    aria-invalid={err("executive_summary") ? true : undefined}
                    aria-describedby={describedBy(
                      "executive_summary",
                      true,
                      err("executive_summary"),
                    )}
                  />
                </Field>
                <Field
                  id="video_url"
                  label="Video keçidi"
                  optional
                  hint="YouTube, Google Drive və ya digər açıq keçid."
                  error={err("video_url")}
                >
                  <input
                    id="video_url"
                    className="input"
                    type="url"
                    inputMode="url"
                    placeholder="https://"
                    value={video}
                    onChange={(event) => {
                      setVideo(event.target.value);
                      setDirty(true);
                    }}
                    aria-describedby={describedBy("video_url", true, err("video_url"))}
                  />
                </Field>
                <FileField
                  id="business_plan"
                  label="Biznes plan"
                  hint="PDF, ən çox 10 MB."
                  accept=".pdf,application/pdf"
                  stored={app.has_business_plan}
                  file={plan}
                  error={err("business_plan")}
                  onPick={(file) => pick("business_plan", file, PLAN_RULE)}
                  onDownload={() => download("business_plan", `biznes-plan-${app.id}.pdf`)}
                />
                <FileField
                  id="pitch_deck"
                  label="Pitch deck"
                  hint="PDF və ya PPTX, ən çox 25 MB."
                  accept=".pdf,.pptx,application/pdf,application/vnd.openxmlformats-officedocument.presentationml.presentation"
                  stored={app.has_pitch_deck}
                  file={deck}
                  error={err("pitch_deck")}
                  onPick={(file) => pick("pitch_deck", file, DECK_RULE)}
                  onDownload={() => download("pitch_deck", `pitch-deck-${app.id}`)}
                />
                {save.isError && !Object.keys(serverErrors).length ? (
                  <FormError error={save.error} />
                ) : null}
                <div className="step-actions">
                  <button type="submit" className="btn" disabled={save.isPending || !dirty}>
                    <Save size={18} aria-hidden="true" />
                    {save.isPending ? "Saxlanılır…" : "Qaralamanı saxla"}
                  </button>
                  <span className="faint" role="status">
                    {dirty
                      ? "Saxlanılmamış dəyişikliklər var"
                      : savedAt
                        ? `Saxlanıldı · ${formatDateTime(savedAt)}`
                        : ""}
                  </span>
                </div>
              </form>
            </Section>
          ) : (
            <Section id="content" title="Göndərilən məlumat">
              <div className="stack">
                <div className="doc-block doc-block-first">
                  <h3>Motivasiya</h3>
                  <p className="long-text">{app.motivation || "Yazılmayıb."}</p>
                </div>
                <div className="doc-block">
                  <h3>İcraçı xülasəsi</h3>
                  <p className="long-text">{app.executive_summary || "Yazılmayıb."}</p>
                </div>
                {app.video_url ? (
                  <div className="doc-block">
                    <h3>Video keçidi</h3>
                    <a href={app.video_url} target="_blank" rel="noreferrer">
                      {app.video_url}
                    </a>
                  </div>
                ) : null}
                <div className="doc-block">
                  <h3>Sənədlər</h3>
                  <div className="cluster">
                    {app.has_business_plan ? (
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={() => download("business_plan", `biznes-plan-${app.id}.pdf`)}
                      >
                        <Download size={16} aria-hidden="true" />
                        Biznes plan
                      </button>
                    ) : null}
                    {app.has_pitch_deck ? (
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={() => download("pitch_deck", `pitch-deck-${app.id}`)}
                      >
                        <Download size={16} aria-hidden="true" />
                        Pitch deck
                      </button>
                    ) : null}
                    {!app.has_business_plan && !app.has_pitch_deck ? (
                      <span className="soft">Sənəd əlavə olunmayıb.</span>
                    ) : null}
                  </div>
                </div>
              </div>
            </Section>
          )}
          {downloadError ? (
            <p className="field-error" role="alert">
              {downloadError}
            </p>
          ) : null}
        </div>

        <aside className="p-col p-aside-sticky" aria-label="Müraciətin vəziyyəti">
          {editable || withdrawable ? (
            <Section id="next" title="Növbəti addım">
              <div className="stack">
                {editable ? (
                  <>
                    <ul className="checklist">
                      {checklist.map((item) => (
                        <li key={item.label} data-done={item.done}>
                          <span className="check-knot" aria-hidden="true" />
                          {item.label}
                          <span className="sr-only">
                            {item.done ? " — hazırdır" : " — hələ yoxdur"}
                          </span>
                        </li>
                      ))}
                    </ul>
                    <p className="soft">
                      {ready
                        ? "Hər şey hazırdır. Göndərdikdən sonra müraciəti dəyişmək olmur."
                        : "Göndərmək üçün yuxarıdakı üç bəndi tamamlayın."}
                    </p>
                    {submit.isError ? <FormError error={submit.error} /> : null}
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={!ready || submit.isPending}
                      onClick={() => submit.mutate()}
                    >
                      <Send size={18} aria-hidden="true" />
                      {submit.isPending ? "Göndərilir…" : "Göndər"}
                    </button>
                  </>
                ) : null}
                {withdrawable ? (
                  confirmWithdraw ? (
                    <ConfirmRow
                      message="Müraciəti geri çəkmək istəyirsiniz? Bu proqrama yenidən müraciət etmək mümkün olmaya bilər."
                      confirmLabel="Bəli, geri çək"
                      pendingLabel="Geri çəkilir…"
                      pending={withdraw.isPending}
                      onConfirm={() => withdraw.mutate()}
                      onCancel={() => {
                        setConfirmWithdraw(false);
                        withdraw.reset();
                      }}
                    >
                      {withdraw.isError ? <FormError error={withdraw.error} /> : null}
                    </ConfirmRow>
                  ) : (
                    <button
                      type="button"
                      className="btn btn-danger"
                      onClick={() => setConfirmWithdraw(true)}
                    >
                      <Undo2 size={18} aria-hidden="true" />
                      Geri çək
                    </button>
                  )
                ) : null}
              </div>
            </Section>
          ) : null}

          <Section id="facts" title="Qeydiyyat">
            <dl className="facts facts-tight">
              <dt>Proqram</dt>
              <dd>
                <Link href={`/programs/${app.program.slug}`}>{app.program.name}</Link>
              </dd>
              {program?.application_deadline ? (
                <>
                  <dt>Son tarix</dt>
                  <dd>
                    <span className="block num">
                      {formatShortDate(program.application_deadline)}
                    </span>
                    <span className="faint">{deadlineLabel(program.application_deadline)}</span>
                  </dd>
                </>
              ) : null}
              <dt>Komanda</dt>
              <dd>
                {app.team ? (
                  <Link href={`/portal/teams/${app.team.id}`}>{app.team.name}</Link>
                ) : (
                  "Şəxsi müraciət"
                )}
              </dd>
              <dt>Göndərilib</dt>
              <dd>{formatDateTime(app.submitted_at, "Hələ göndərilməyib")}</dd>
              <dt>Son dəyişiklik</dt>
              <dd>{formatDateTime(app.draft_updated_at)}</dd>
            </dl>
          </Section>
        </aside>
      </div>
    </div>
  );
}

function FileField({
  id,
  label,
  hint,
  accept,
  stored,
  file,
  error,
  onPick,
  onDownload,
}: {
  id: string;
  label: string;
  hint: string;
  accept: string;
  stored: boolean;
  file: File | null;
  error: string;
  onPick: (file: File | null) => void;
  onDownload: () => void;
}) {
  return (
    <Field id={id} label={label} hint={hint} error={error}>
      <div className="stack" style={{ "--gap": "8px" } as React.CSSProperties}>
        {stored && !file ? (
          <div className="file-state">
            <span className="tag" data-tone="done">
              Yüklənib
            </span>
            <button type="button" className="link-button" onClick={onDownload}>
              <Download size={16} aria-hidden="true" />
              Endir
            </button>
            <span className="faint">Yeni fayl seçsəniz, köhnəsi əvəz olunacaq.</span>
          </div>
        ) : null}
        {file ? (
          <FileChip name={file.name} size={file.size} onRemove={() => onPick(null)} />
        ) : (
          <FilePicker
            id={id}
            accept={accept}
            invalid={Boolean(error)}
            describedBy={describedBy(id, true, error)}
            onPick={(picked, input) => {
              if (!picked) return;
              const problem = fileProblem(
                picked,
                id === "business_plan" ? PLAN_RULE : DECK_RULE,
              );
              if (problem) input.value = "";
              onPick(picked);
            }}
          />
        )}
      </div>
    </Field>
  );
}
