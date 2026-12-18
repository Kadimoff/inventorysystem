"use client";

import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Pencil, Send, Undo2 } from "lucide-react";
import { PublicFooter, PublicHeader } from "@/components/public-header";
import { PageHead } from "@/components/public-list";
import { LoadingRows, PageError, Status } from "@/components/status";
import { ApiClientError } from "@/lib/api";
import {
  formatBakuDateTime,
  formatSlot,
  reservationsApi,
  type TrackedReservation,
} from "@/lib/reservations";
import {
  ConfirmRow,
  Field,
  FormError,
  Notice,
  apiFieldErrors,
} from "@/app/portal/_parts/ui";
import "@/styles/reserve.css";

export function TrackView({ token }: { token: string }) {
  const tracked = useQuery({
    queryKey: ["tracked-reservation", token],
    queryFn: () => reservationsApi.track(token),
    retry: (count, error) =>
      !(error instanceof ApiClientError && [404, 410].includes(error.status)) && count < 2,
  });
  const gone =
    tracked.error instanceof ApiClientError && [404, 410].includes(tracked.error.status)
      ? tracked.error
      : null;
  return (
    <>
      <PublicHeader />
      <main id="main">
        <PageHead
          title={tracked.data ? tracked.data.reference : "Müraciətin izlənməsi"}
          lead={
            tracked.data
              ? tracked.data.title
              : "Rezervasiya müraciətinizin vəziyyəti, TTO-nun cavabı və təsdiqlənmiş vaxt."
          }
          aside={tracked.data ? <Status value={tracked.data.status} label={tracked.data.status_label} /> : undefined}
        />
        <div className="wrap rz-page">
          {tracked.isPending ? (
            <LoadingRows rows={5} />
          ) : gone ? (
            <section className="p-section" aria-labelledby="gone-title">
              <h2 id="gone-title">
                {gone.status === 410 ? "Linkin müddəti bitib" : "Müraciət tapılmadı"}
              </h2>
              <p>
                {gone.status === 410
                  ? "Təhlükəsizlik üçün izləmə linkləri məhdud müddət işləyir."
                  : "Link natamam kopyalanmış və ya köhnəlmiş ola bilər."}{" "}
                Rezervasiya səhifəsində e-poçtunuzu və müraciət nömrəsini yazıb
                yeni link istəyin.
              </p>
              <Link className="btn btn-primary" href="/rezervasiya#resend-title">
                Yeni link istə
                <ArrowRight size={18} aria-hidden="true" />
              </Link>
            </section>
          ) : tracked.error ? (
            <PageError error={tracked.error} onRetry={() => void tracked.refetch()} />
          ) : (
            <Tracked token={token} data={tracked.data} />
          )}
        </div>
      </main>
      <PublicFooter />
    </>
  );
}

function Tracked({ token, data }: { token: string; data: TrackedReservation }) {
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const store = (next: TrackedReservation) => qc.setQueryData(["tracked-reservation", token], next);
  const submit = useMutation({ mutationFn: () => reservationsApi.submit(token), onSuccess: store });
  const withdraw = useMutation({
    mutationFn: () => reservationsApi.withdraw(token),
    onSuccess: (next) => {
      setConfirming(false);
      store(next);
    },
  });
  const r = data.reservation;
  const approved = r.approved_start_at && r.approved_end_at;

  return (
    <>
      <Notice tone={data.status === "needs_info" ? "turn" : data.status === "rejected" ? "stop" : "done"} title="Növbəti addım">
        {data.next_step}
      </Notice>

      {data.response_note ? (
        <section className="p-section" aria-labelledby="answer-title">
          <h2 id="answer-title">TTO-nun cavabı</h2>
          <p className="long-text">{data.response_note}</p>
        </section>
      ) : null}

      {approved ? (
        <section className="p-section" aria-labelledby="time-title">
          <h2 id="time-title">Təsdiqlənmiş vaxt</h2>
          <p className="rz-ref">{formatSlot(r.approved_start_at!, r.approved_end_at!)}</p>
          <p className="faint">{r.center.name}. Gecikəcəksinizsə və ya gələ bilməyəcəksinizsə, koordinatora xəbər verin.</p>
        </section>
      ) : null}

      {data.can_edit ? (
        editing ? (
          <EditForm token={token} data={data} onDone={(next) => { store(next); setEditing(false); }} onCancel={() => setEditing(false)} />
        ) : (
          <section className="p-section" aria-labelledby="fix-title">
            <h2 id="fix-title">Əlavə məlumat tələb olunur</h2>
            <p>Lazım olan dəyişikliyi edin və müraciəti yenidən baxışa göndərin.</p>
            <div className="cluster">
              <button type="button" className="btn" onClick={() => setEditing(true)}>
                <Pencil size={18} aria-hidden="true" />
                Məlumatı düzəlt
              </button>
              {data.can_submit ? (
                <button type="button" className="btn btn-primary" disabled={submit.isPending} onClick={() => submit.mutate()}>
                  <Send size={18} aria-hidden="true" />
                  {submit.isPending ? "Göndərilir…" : "Yenidən göndər"}
                </button>
              ) : null}
            </div>
            {submit.isError ? <FormError error={submit.error} /> : null}
          </section>
        )
      ) : null}

      <section className="p-section" aria-labelledby="details-title">
        <h2 id="details-title">Müraciət</h2>
        <dl className="facts">
          <dt>Məkan</dt>
          <dd>{r.center.name}</dd>
          <dt>Format</dt>
          <dd>
            {r.mode_label}
            {r.team_name ? ` · ${r.team_name} (${r.team_size} nəfər)` : ""}
          </dd>
          <dt>Məqsəd</dt>
          <dd>{r.purpose_label}</dd>
          <dt>Müraciətçi</dt>
          <dd>
            {r.full_name} · {r.email} · <span className="num">{r.phone}</span>
          </dd>
          <dt>Resurslar</dt>
          <dd>
            {r.items.length ? (
              <ul className="rz-list">
                {r.items.map((item, i) => (
                  <li key={i}>
                    {item.name.replace(/\s+/g, " ")} · {item.quantity}{" "}
                    {item.kind === "work_area" ? "yer" : item.unit || "ədəd"}
                  </li>
                ))}
              </ul>
            ) : (
              "—"
            )}
            {r.other_needs ? <p className="long-text">{r.other_needs}</p> : null}
          </dd>
          <dt>İstənən vaxt</dt>
          <dd>
            <ul className="rz-list">
              {r.slots.map((slot, i) => (
                <li key={i}>
                  {slot.kind_label}: {formatSlot(slot.start_at, slot.end_at)}
                </li>
              ))}
            </ul>
          </dd>
          {r.project_link ? (
            <>
              <dt>Layihə linki</dt>
              <dd>
                <a href={r.project_link} target="_blank" rel="noopener noreferrer">
                  {r.project_link}
                </a>
              </dd>
            </>
          ) : null}
        </dl>
        <div className="doc-block">
          <h3>Məqsəd</h3>
          <p className="long-text">{r.objective}</p>
          <h3>Nə ediləcək</h3>
          <p className="long-text">{data.description}</p>
          <h3>Gözlənilən nəticə</h3>
          <p className="long-text">{data.expected_outcome}</p>
        </div>
      </section>

      <section className="p-section" aria-labelledby="history-title">
        <h2 id="history-title">Tarixçə</h2>
        <ol className="rz-timeline">
          {data.timeline.map((event, i) => (
            <li key={i}>
              <strong>{event.status_label}</strong>
              <span className="faint num">
                {formatBakuDateTime(event.created_at)}
              </span>
              {event.note ? <p>{event.note}</p> : null}
            </li>
          ))}
        </ol>
      </section>

      {data.can_withdraw ? (
        <section className="p-section" aria-labelledby="withdraw-title">
          <h2 id="withdraw-title">Gələ bilməyəcəksiniz?</h2>
          {confirming ? (
            <ConfirmRow
              message="Müraciət geri çəkiləcək və yer başqalarına veriləcək. Bunu geri qaytarmaq olmur."
              confirmLabel="Geri çək"
              pendingLabel="Geri çəkilir…"
              pending={withdraw.isPending}
              onConfirm={() => withdraw.mutate()}
              onCancel={() => setConfirming(false)}
            />
          ) : (
            <div className="cluster">
              <button type="button" className="btn btn-quiet" onClick={() => setConfirming(true)}>
                <Undo2 size={18} aria-hidden="true" />
                Müraciəti geri çək
              </button>
            </div>
          )}
          {withdraw.isError ? <FormError error={withdraw.error} /> : null}
        </section>
      ) : null}
    </>
  );
}

const EDITABLE: Array<[key: string, label: string, rows: number]> = [
  ["title", "Layihənin adı", 0],
  ["objective", "Məqsəd", 3],
  ["description", "Nə ediləcək", 5],
  ["expected_outcome", "Gözlənilən nəticə", 3],
  ["other_needs", "Siyahıda olmayan ehtiyac", 3],
  ["project_link", "Layihə linki", 0],
  ["phone", "Telefon", 0],
];

function EditForm({
  token,
  data,
  onDone,
  onCancel,
}: {
  token: string;
  data: TrackedReservation;
  onDone: (next: TrackedReservation) => void;
  onCancel: () => void;
}) {
  const r = data.reservation;
  const [values, setValues] = useState<Record<string, string>>({
    title: data.title,
    objective: r.objective,
    description: data.description,
    expected_outcome: data.expected_outcome,
    other_needs: r.other_needs,
    project_link: r.project_link,
    phone: r.phone,
  });
  const save = useMutation({
    mutationFn: () => reservationsApi.update(token, values),
    onSuccess: onDone,
  });
  const errors = apiFieldErrors(save.error);
  return (
    <section className="p-section" aria-labelledby="edit-title">
      <h2 id="edit-title">Məlumatı düzəlt</h2>
      <form
        className="form"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate();
        }}
      >
        {EDITABLE.map(([key, label, rows]) => (
          <Field key={key} id={`edit-${key}`} label={label} error={errors[key]}>
            {rows ? (
              <textarea
                id={`edit-${key}`}
                className="textarea"
                rows={rows}
                value={values[key]}
                onChange={(event) => setValues({ ...values, [key]: event.target.value })}
              />
            ) : (
              <input
                id={`edit-${key}`}
                className="input"
                value={values[key]}
                onChange={(event) => setValues({ ...values, [key]: event.target.value })}
              />
            )}
          </Field>
        ))}
        {save.isError && !Object.keys(errors).length ? <FormError error={save.error} /> : null}
        <div className="cluster">
          <button type="submit" className="btn btn-primary" disabled={save.isPending}>
            {save.isPending ? "Saxlanılır…" : "Yadda saxla"}
          </button>
          <button type="button" className="btn btn-quiet" onClick={onCancel}>
            İmtina
          </button>
        </div>
      </form>
    </section>
  );
}
