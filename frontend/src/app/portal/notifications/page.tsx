"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { CheckCheck } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Notification, Paginated } from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { Empty, LoadingRows, PageError } from "@/components/status";
import { dayHeading, formatTime } from "@/lib/format";
import { KeepRefs } from "@/components/ui/refs";
import { FormError } from "../_parts/ui";
import { useApproved } from "../_parts/queries";

export default function NotificationsPage() {
  const approved = useApproved();
  const qc = useQueryClient();
  const router = useRouter();
  const query = useQuery({
    enabled: approved,
    queryKey: ["notifications", "all"],
    queryFn: () => api<Paginated<Notification>>("/notifications/?limit=100"),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["notifications"] });
  const read = useMutation({
    mutationFn: (id: number) =>
      api(`/notifications/${id}/read/`, { method: "PATCH", body: "{}" }),
    onSuccess: () => void refresh(),
  });
  const readAll = useMutation({
    mutationFn: () => api("/notifications/read-all/", { method: "POST", body: "{}" }),
    onSuccess: () => void refresh(),
  });
  const rows = query.data?.data ?? [];
  const unread = query.data?.meta.unread ?? 0;
  const days = groupByDay(rows);

  async function open(note: Notification) {
    if (!note.is_read) {
      try {
        await read.mutateAsync(note.id);
      } catch {
        /* opening still works when marking fails */
      }
    }
    if (note.action_url.startsWith("/")) router.push(note.action_url);
    else window.open(note.action_url, "_blank", "noopener");
  }

  return (
    <div className="portal-page">
      <PortalTop
        title="Bildirişlər"
        actions={
          <button
            type="button"
            className="btn"
            disabled={!unread || readAll.isPending}
            onClick={() => readAll.mutate()}
          >
            <CheckCheck size={18} aria-hidden="true" />
            Hamısını oxunmuş et
          </button>
        }
      >
        {query.data
          ? unread
            ? `${unread} oxunmamış bildiriş var.`
            : "Bütün bildirişlər oxunub."
          : "Müraciət nəticələri, təsdiqlər və ofisin xəbərləri."}
      </PortalTop>

      {readAll.isError ? <FormError error={readAll.error} /> : null}

      {query.isPending ? (
        <LoadingRows rows={4} />
      ) : query.error ? (
        <PageError error={query.error} onRetry={() => void query.refetch()} />
      ) : rows.length ? (
        <div className="note-days">
          {days.map((day) => (
            <div className="note-day" key={day.key}>
              <h2 className="note-day-head">
                {day.label}
                <span className="p-count">{day.rows.length}</span>
              </h2>
              <ul className="ledger note-list">
                {day.rows.map((note) => (
                  <li
                    key={note.id}
                    className="ledger-row note-row"
                    data-unread={!note.is_read}
                  >
                    <span className="note-knot" aria-hidden="true" />
                    <span>
                      <span className="row-title">
                        {!note.is_read ? <span className="sr-only">Oxunmamış: </span> : null}
                        <KeepRefs text={note.title} />
                      </span>
                      {note.message && note.message !== note.title ? (
                        <span className="row-sub">
                          <KeepRefs text={note.message} />
                        </span>
                      ) : null}
                      <time className="note-meta" dateTime={note.created_at}>
                        {formatTime(note.created_at)}
                      </time>
                    </span>
                    <span className="row-actions">
                      {!note.is_read ? (
                        <button
                          type="button"
                          className="btn btn-sm btn-quiet"
                          disabled={read.isPending && read.variables === note.id}
                          onClick={() => read.mutate(note.id)}
                        >
                          Oxundu<span className="sr-only">: {note.title}</span>
                        </button>
                      ) : null}
                      {note.action_url ? (
                        <button
                          type="button"
                          className={note.is_read ? "btn btn-sm" : "btn btn-sm btn-ink"}
                          onClick={() => void open(note)}
                        >
                          Aç<span className="sr-only">: {note.title}</span>
                        </button>
                      ) : null}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      ) : (
        <Empty
          title="Bildiriş yoxdur"
          action={
            <Link className="btn" href="/portal/applications">
              Müraciətlərə keç
            </Link>
          }
        >
          Müraciətinizin statusu dəyişəndə və ya ofis cavab yazanda burada
          görəcəksiniz.
        </Empty>
      )}
    </div>
  );
}

/** Newest first, one group per calendar day. */
function groupByDay(rows: Notification[]) {
  const groups: Array<{ key: string; label: string; rows: Notification[] }> = [];
  for (const note of rows) {
    const date = new Date(note.created_at);
    const key = `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`;
    const last = groups[groups.length - 1];
    if (last && last.key === key) last.rows.push(note);
    else groups.push({ key, label: dayHeading(note.created_at), rows: [note] });
  }
  return groups;
}
