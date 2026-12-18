"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useParams, useSearchParams } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Download, Pencil, Send, Undo2 } from "lucide-react";
import { api, downloadFile } from "@/lib/api";
import type { StudentApplication } from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { LoadingRows, PageError, Status, statusInfo } from "@/components/status";
import { KnotTrack } from "@/components/ui/knot-track";
import { formatDateTime } from "@/lib/format";
import { formatSlot } from "@/lib/reservations";
import {
  ApplicationFields,
  applicationBody,
  applicationSchema,
  applyApplicationErrors,
  type ApplicationValues,
} from "../../_parts/application-form";
import {
  ConfirmRow,
  describedBy,
  errorText,
  FormError,
  Notice,
  Section,
} from "../../_parts/ui";
import { useCategories, useMe, useApproved } from "../../_parts/queries";

type Flash = "sent" | "draft" | "saved" | "withdrawn" | "";

export default function ApplicationDetailPage() {
  return (
    <Suspense
      fallback={
        <div className="portal-page">
          <LoadingRows rows={4} />
        </div>
      }
    >
      <ApplicationDetail />
    </Suspense>
  );
}

function ApplicationDetail() {
  const approved = useApproved();
  const { id } = useParams<{ id: string }>();
  const params = useSearchParams();
  const query = useQuery({
    enabled: approved,
    queryKey: ["student-application", id],
    queryFn: () => api<{ data: StudentApplication }>(`/me/applications/${id}/`),
  });
  const app = query.data?.data;

  if (query.isPending)
    return (
      <div className="portal-page">
        <PortalTop title="Müraciət" />
        <LoadingRows rows={4} />
      </div>
    );
  if (query.error || !app)
    return (
      <div className="portal-page">
        <PortalTop
          title="Müraciət"
          actions={<BackLink />}
        />
        <PageError error={query.error} onRetry={() => void query.refetch()} />
      </div>
    );
  const just = params.get("just");
  return (
    <Record
      key={app.id}
      app={app}
      initialFlash={just === "sent" || just === "draft" ? just : ""}
    />
  );
}

function BackLink() {
  return (
    <Link className="btn btn-quiet" href="/portal/applications">
      <ArrowLeft size={18} aria-hidden="true" />
      Müraciətlər
    </Link>
  );
}

function Record({
  app,
  initialFlash,
}: {
  app: StudentApplication;
  initialFlash: Flash;
}) {
  const qc = useQueryClient();
  const [flash, setFlash] = useState<Flash>(initialFlash);
  const [editing, setEditing] = useState(false);
  const [confirmWithdraw, setConfirmWithdraw] = useState(false);
  const [withdrawNote, setWithdrawNote] = useState("");
  const [downloadError, setDownloadError] = useState("");
  const key = ["student-application", String(app.id)];

  const store = (result: { data: StudentApplication }) => {
    qc.setQueryData(key, result);
    void qc.invalidateQueries({ queryKey: ["student-applications"] });
    void qc.invalidateQueries({ queryKey: ["notifications"] });
  };

  const submit = useMutation({
    mutationFn: () =>
      api<{ data: StudentApplication }>(`/me/applications/${app.id}/submit/`, {
        method: "POST",
        body: "{}",
      }),
    onSuccess: (result) => {
      store(result);
      setFlash("sent");
    },
  });
  const withdraw = useMutation({
    mutationFn: () =>
      api<{ data: StudentApplication }>(`/me/applications/${app.id}/withdraw/`, {
        method: "POST",
        body: JSON.stringify({ note: withdrawNote.trim() }),
      }),
    onSuccess: (result) => {
      store(result);
      setConfirmWithdraw(false);
      setFlash("withdrawn");
    },
  });

  const status = app.status;
  const needsInfo = status === "needs_info";
  const events = describeTimeline(app.timeline);
  const anyAction = app.can_edit || app.can_submit || app.can_withdraw;

  return (
    <div className="portal-page">
      <PortalTop
        title={app.title || "Adsız qaralama"}
        actions={<Status value={status} label={app.status_label} />}
      >
        <span className="ref">{app.reference}</span>
        <span aria-hidden="true"> · </span>
        {app.category_label}
      </PortalTop>

      <FlashNotice flash={flash} reference={app.reference} />

      <div className="track-lg">
        <KnotTrack status={status} />
      </div>

      <OfficeNote app={app} onEdit={() => setEditing(true)} />

      <div className="p-split">
        <div className="p-col">
          {editing ? (
            <EditForm
              app={app}
              onCancel={() => setEditing(false)}
              onSaved={(result) => {
                store(result);
                setEditing(false);
                setFlash("saved");
              }}
            />
          ) : (
            <Section id="body" title="Müraciətin mətni">
              <div className="stack">
                <div className="doc-block doc-block-first">
                  <h3>Təsvir</h3>
                  <p className="long-text">
                    {app.description || "Təsvir hələ yazılmayıb."}
                  </p>
                </div>
                {app.expected_outcome ? (
                  <div className="doc-block">
                    <h3>Gözlənilən nəticə</h3>
                    <p className="long-text">{app.expected_outcome}</p>
                  </div>
                ) : null}
              </div>
            </Section>
          )}

          {app.reservation ? (
            <Section id="reservation" title="Rezervasiya">
              <dl className="facts">
                <dt>Məkan</dt>
                <dd>{app.reservation.center.name}</dd>
                <dt>Format</dt>
                <dd>
                  {app.reservation.mode_label}
                  {app.reservation.team_name
                    ? ` · ${app.reservation.team_name} (${app.reservation.team_size} nəfər)`
                    : ""}
                </dd>
                <dt>Resurslar</dt>
                <dd>
                  {app.reservation.items.length
                    ? app.reservation.items
                        .map(
                          (item) =>
                            `${item.name.replace(/\s+/g, " ")} · ${item.quantity} ${
                              item.kind === "work_area" ? "yer" : item.unit || "ədəd"
                            }`,
                        )
                        .join("; ")
                    : "—"}
                </dd>
                <dt>İstənən vaxt</dt>
                <dd>
                  {app.reservation.slots
                    .map((slot) => `${slot.kind_label}: ${formatSlot(slot.start_at, slot.end_at)}`)
                    .join("; ")}
                </dd>
                {app.reservation.approved_start_at && app.reservation.approved_end_at ? (
                  <>
                    <dt>Təsdiqlənmiş vaxt</dt>
                    <dd>
                      <strong>
                        {formatSlot(app.reservation.approved_start_at, app.reservation.approved_end_at)}
                      </strong>
                    </dd>
                  </>
                ) : null}
              </dl>
            </Section>
          ) : null}

          <Section id="history" title="Tarixçə">
            {events.length ? (
              <ol className="timeline">
                {events.map((event, index) => (
                  <li key={`${event.created_at}-${index}`}>
                    <span className="tl-knot" data-tone={event.tone} />
                    <div>
                      <div className="tl-head">
                        <strong>{event.title}</strong>
                        <time className="tl-time" dateTime={event.created_at}>
                          {formatDateTime(event.created_at)}
                        </time>
                      </div>
                      {event.note ? <p className="tl-note">{event.note}</p> : null}
                    </div>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="p-calm">Hələ qeyd yoxdur.</p>
            )}
          </Section>
        </div>

        <aside
          className="p-col p-aside-sticky p-aside-flow"
          aria-label="Müraciətin məlumatları"
        >
          {anyAction ? (
            <Section id="actions" title="Növbəti addım" className="p-first">
              <div className="stack">
                {app.can_submit ? (
                  <>
                    <p className="soft">
                      {needsInfo
                        ? "Məlumatı yenilədikdən sonra müraciəti yenidən göndərin."
                        : "Hazır olduqda göndərin. Göndərdikdən sonra dəyişmək olmur; ofis əlavə məlumat istəsə, redaktə yenidən açılır."}
                    </p>
                    {submit.isError ? <FormError error={submit.error} /> : null}
                    <button
                      type="button"
                      className="btn btn-primary"
                      onClick={() => submit.mutate()}
                      disabled={submit.isPending || editing}
                    >
                      <Send size={18} aria-hidden="true" />
                      {submit.isPending
                        ? "Göndərilir…"
                        : needsInfo
                          ? "Yenidən göndər"
                          : "Göndər"}
                    </button>
                  </>
                ) : null}
                {app.can_edit && !editing && !needsInfo ? (
                  <button
                    type="button"
                    className="btn"
                    onClick={() => setEditing(true)}
                  >
                    <Pencil size={18} aria-hidden="true" />
                    Düzəliş et
                  </button>
                ) : null}
                {app.can_withdraw ? (
                  confirmWithdraw ? (
                    <ConfirmRow
                      message="Müraciəti geri çəkmək istəyirsiniz? Bu addım geri qaytarılmır; lazım olsa, yeni müraciət yaratmalı olacaqsınız."
                      confirmLabel="Bəli, geri çək"
                      pendingLabel="Geri çəkilir…"
                      pending={withdraw.isPending}
                      onConfirm={() => withdraw.mutate()}
                      onCancel={() => {
                        setConfirmWithdraw(false);
                        withdraw.reset();
                      }}
                    >
                      <div className="field">
                        <label htmlFor="withdraw-note">
                          Səbəb <span className="field-opt">istəyə bağlı</span>
                        </label>
                        <textarea
                          id="withdraw-note"
                          className="textarea"
                          rows={3}
                          maxLength={2000}
                          value={withdrawNote}
                          onChange={(event) => setWithdrawNote(event.target.value)}
                          aria-describedby={describedBy(
                            "withdraw-note",
                            false,
                            withdraw.isError,
                          )}
                        />
                        {withdraw.isError ? (
                          <p className="field-error" id="withdraw-note-error">
                            {errorText(withdraw.error)}
                          </p>
                        ) : null}
                      </div>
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
              <dt>Nömrə</dt>
              <dd className="ref">{app.reference}</dd>
              <dt>Kateqoriya</dt>
              <dd>{app.category_label}</dd>
              <dt>Komanda</dt>
              <dd>
                {app.team ? (
                  <Link href={`/portal/teams/${app.team.id}`}>{app.team.name}</Link>
                ) : (
                  "Şəxsi müraciət"
                )}
              </dd>
              <dt>Əlaqə</dt>
              <dd>
                {app.contact_email || app.contact_phone ? (
                  <>
                    {app.contact_email ? <span className="block">{app.contact_email}</span> : null}
                    {app.contact_phone ? (
                      <span className="block num">{app.contact_phone}</span>
                    ) : null}
                  </>
                ) : (
                  "Göstərilməyib"
                )}
              </dd>
              <dt>Yaradılıb</dt>
              <dd>{formatDateTime(app.created_at)}</dd>
              <dt>Göndərilib</dt>
              <dd>{formatDateTime(app.submitted_at, "Hələ göndərilməyib")}</dd>
              {app.submitted_at ? (
                <>
                  <dt>Qəbz</dt>
                  <dd>
                    <button
                      type="button"
                      className="link-button"
                      onClick={() => {
                        setDownloadError("");
                        downloadFile(
                          `/me/applications/${app.id}/receipt/`,
                          `${app.reference}.pdf`,
                        ).catch((error) => setDownloadError(errorText(error)));
                      }}
                    >
                      <Download size={16} aria-hidden="true" />
                      <span>PDF qəbzi yüklə</span>
                    </button>
                  </dd>
                </>
              ) : null}
              <dt>Baxılıb</dt>
              <dd>{formatDateTime(app.reviewed_at, "Hələ baxılmayıb")}</dd>
              {app.closed_at ? (
                <>
                  <dt>Bağlanıb</dt>
                  <dd>{formatDateTime(app.closed_at)}</dd>
                </>
              ) : null}
              <dt>Əlavə fayl</dt>
              <dd>
                {app.attachment_name ? (
                  <button
                    type="button"
                    className="link-button"
                    onClick={() => {
                      setDownloadError("");
                      downloadFile(
                        `/me/applications/${app.id}/attachment/`,
                        app.attachment_name,
                      ).catch((error) => setDownloadError(errorText(error)));
                    }}
                  >
                    <Download size={16} aria-hidden="true" />
                    <span className="file-name">{app.attachment_name}</span>
                  </button>
                ) : (
                  "Yoxdur"
                )}
                {downloadError ? (
                  <span className="field-error block" role="alert">
                    {downloadError}
                  </span>
                ) : null}
              </dd>
            </dl>
          </Section>
        </aside>
      </div>
    </div>
  );
}

function FlashNotice({ flash, reference }: { flash: Flash; reference: string }) {
  if (!flash) return null;
  const copy: Record<Exclude<Flash, "">, [string, string]> = {
    sent: [
      "Müraciət göndərildi",
      `Nömrəsi ${reference}. Ofis baxdıqca status burada və bildirişlərdə yenilənəcək.`,
    ],
    draft: [
      "Qaralama saxlanıldı",
      "Qaralamanı yalnız siz görürsünüz. Hazır olduqda “Göndər” düyməsini basın.",
    ],
    saved: ["Dəyişikliklər saxlanıldı", "Müraciətin son halı aşağıda göstərilir."],
    withdrawn: [
      "Müraciət geri çəkildi",
      "Ofis bu müraciət üzrə işi dayandıracaq. Lazım olsa, yeni müraciət yarada bilərsiniz.",
    ],
  };
  const [title, body] = copy[flash];
  return (
    <Notice tone="done" title={title} live>
      {body}
    </Notice>
  );
}

function OfficeNote({
  app,
  onEdit,
}: {
  app: StudentApplication;
  onEdit: () => void;
}) {
  const status = app.status;
  const note = app.response_note?.trim();
  if (status === "needs_info") {
    return (
      <div className="notice" data-tone="turn">
        <span className="turn-knot" aria-hidden="true" />
        <div>
          <strong>Ofis əlavə məlumat istəyir</strong>
          <div className="notice-body">
            <p className="long-text">
              {note || "Müraciəti yeniləyib yenidən göndərin."}
            </p>
            {app.can_edit ? (
              <button
                type="button"
                className="btn btn-ink btn-sm notice-action"
                onClick={onEdit}
              >
                <Pencil size={16} aria-hidden="true" />
                Məlumatı yenilə
              </button>
            ) : null}
          </div>
        </div>
      </div>
    );
  }
  if (!note) return null;
  const tone =
    status === "rejected"
      ? "stop"
      : status === "approved" || status === "completed"
        ? "done"
        : undefined;
  return (
    <Notice tone={tone} title="Ofisin cavabı">
      <p className="long-text">{note}</p>
    </Notice>
  );
}

const EVENT_TITLE: Record<string, string> = {
  draft: "Qaralama yaradıldı",
  submitted: "Göndərildi",
  in_review: "Baxışa götürüldü",
  needs_info: "Əlavə məlumat istənildi",
  approved: "Təsdiqləndi",
  rejected: "Rədd edildi",
  completed: "Tamamlandı",
  withdrawn: "Geri çəkildi",
};

function describeTimeline(timeline: StudentApplication["timeline"]) {
  const ordered = [...(timeline || [])].sort(
    (a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime(),
  );
  let submittedBefore = false;
  const described = ordered.map((event, index) => {
    const previous = ordered[index - 1];
    let title = EVENT_TITLE[event.status] || event.status_label;
    if (previous && previous.status === event.status) title = "Ofis cavab yazdı";
    else if (event.status === "submitted" && submittedBefore)
      title = "Yenidən göndərildi";
    if (event.status === "submitted") submittedBefore = true;
    return {
      ...event,
      title,
      tone: statusInfo(event.status).tone,
    };
  });
  return described.reverse();
}

function EditForm({
  app,
  onCancel,
  onSaved,
}: {
  app: StudentApplication;
  onCancel: () => void;
  onSaved: (result: { data: StudentApplication }) => void;
}) {
  const categories = useCategories();
  const me = useMe();
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState("");
  const [removeExisting, setRemoveExisting] = useState(false);
  const form = useForm<ApplicationValues>({
    resolver: zodResolver(applicationSchema),
    mode: "onTouched",
    defaultValues: {
      category: app.category,
      title: app.title,
      description: app.description,
      expected_outcome: app.expected_outcome,
      team_id: app.team ? String(app.team.id) : "",
      contact_email: app.contact_email,
      contact_phone: app.contact_phone,
    },
  });
  const save = useMutation({
    mutationFn: (values: ApplicationValues) =>
      api<{ data: StudentApplication }>(`/me/applications/${app.id}/`, {
        method: "PATCH",
        body: applicationBody(values, {
          file,
          removeAttachment: removeExisting && !file,
        }),
      }),
    onSuccess: onSaved,
    onError: (error) => applyApplicationErrors(error, form.setError, setFileError),
  });

  // keep the student's current team selectable even if membership data lags
  const teams = me.data?.teams ?? (app.team ? [app.team] : []);
  const hasFieldErrors = Object.keys(form.formState.errors).length > 0 || fileError;

  return (
    <Section id="edit" title="Müraciəti yeniləyin" className="p-reveal">
      <form
        className="form"
        noValidate
        onSubmit={form.handleSubmit((values) => {
          if (fileError) return;
          save.mutate(values);
        })}
      >
        <ApplicationFields
          idPrefix="edit"
          register={form.register}
          errors={form.formState.errors}
          teams={teams}
          categories={categories.data}
          file={file}
          fileError={fileError}
          onFile={(picked, problem) => {
            setFile(picked);
            setFileError(problem || "");
          }}
          existingName={app.attachment_name}
          removeExisting={removeExisting}
          onRemoveExisting={setRemoveExisting}
        />
        {save.isError && !hasFieldErrors ? <FormError error={save.error} /> : null}
        <div className="step-actions">
          <button type="submit" className="btn btn-primary" disabled={save.isPending}>
            {save.isPending ? "Saxlanılır…" : "Dəyişiklikləri saxla"}
          </button>
          <button type="button" className="btn btn-quiet" onClick={onCancel}>
            Ləğv et
          </button>
        </div>
      </form>
    </Section>
  );
}
