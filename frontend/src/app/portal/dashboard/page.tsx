"use client";

import Link from "next/link";
import { useMemo } from "react";
import { ArrowRight, Plus } from "lucide-react";
import { PortalTop } from "@/components/portal-shell";
import { useAuth } from "@/components/providers";
import { LoadingRows, PageError, Status } from "@/components/status";
import { Band, Goel } from "@/components/ui/motif";
import { RemoteImage } from "@/components/remote-image";
import {
  daysUntil,
  deadlineLabel,
  formatDateTime,
  formatShortDate,
} from "@/lib/format";
import type { Application, Program, StudentApplication, Survey } from "@/lib/types";
import {
  fromProgramApplication,
  fromStudentApplication,
  RecordTable,
} from "../_parts/application-table";
import {
  APP_ACTIVE,
  useLatestNotifications,
  useProgramApplications,
  usePrograms,
  useStartProgramApplication,
  useStudentApplications,
  useSurveys,
} from "../_parts/queries";
import { errorText, firstName, Section } from "../_parts/ui";

type TurnItem = {
  key: string;
  rank: number;
  title: string;
  reason: string;
  href: string;
  action: string;
  date: string | null;
  dateNote: string;
  urgent: boolean;
};

function buildTurn(
  apps: StudentApplication[],
  progApps: Application[],
  programs: Program[],
  surveys: Survey[],
): TurnItem[] {
  const items: TurnItem[] = [];
  for (const app of apps) {
    if (app.status === "needs_info") {
      items.push({
        key: `mrc-${app.id}`,
        rank: 0,
        title: app.title,
        reason: `${app.reference} · ofis əlavə məlumat istəyir`,
        href: `/portal/applications/${app.id}`,
        action: "Cavab ver",
        date: app.reviewed_at || app.updated_at,
        dateNote: "istənilib",
        urgent: true,
      });
    } else if (app.status === "draft") {
      items.push({
        key: `mrc-${app.id}`,
        rank: 2,
        title: app.title || "Adsız qaralama",
        reason: `${app.reference} · qaralama, hələ göndərilməyib`,
        href: `/portal/applications/${app.id}`,
        action: "Davam et",
        date: app.updated_at,
        dateNote: "son dəyişiklik",
        urgent: false,
      });
    }
  }
  for (const app of progApps) {
    if ((app.status || "").toLowerCase() !== "draft") continue;
    const program = programs.find((item) => item.id === app.program.id);
    const deadline = program?.application_deadline ?? null;
    const days = daysUntil(deadline);
    items.push({
      key: `prg-${app.id}`,
      rank: 1,
      title: app.program.name,
      reason: "Proqram müraciəti · qaralama, hələ göndərilməyib",
      href: `/portal/programs/applications/${app.id}`,
      action: "Tamamla",
      date: deadline,
      dateNote: deadline ? deadlineLabel(deadline) : "son tarix yoxdur",
      urgent: days !== null && days <= 3,
    });
  }
  for (const survey of surveys) {
    if (survey.completed) continue;
    const days = daysUntil(survey.deadline);
    if (days !== null && days < 0) continue;
    items.push({
      key: `srv-${survey.id}`,
      rank: 1,
      title: survey.title,
      reason: `${survey.program || "Ümumi sorğu"} · cavabınız gözlənilir`,
      href: `/portal/surveys/${survey.id}`,
      action: "Cavabla",
      date: survey.deadline,
      dateNote: survey.deadline ? deadlineLabel(survey.deadline) : "son tarix yoxdur",
      urgent: days !== null && days <= 3,
    });
  }
  const time = (value: string | null) =>
    value ? new Date(value).getTime() : Number.MAX_SAFE_INTEGER;
  return items.sort((a, b) => a.rank - b.rank || time(a.date) - time(b.date));
}

export default function Dashboard() {
  const { user } = useAuth();
  const apps = useStudentApplications();
  const progApps = useProgramApplications();
  const programs = usePrograms();
  const surveys = useSurveys();
  const notes = useLatestNotifications(5);
  const start = useStartProgramApplication();

  const appRows = useMemo(() => apps.data?.data ?? [], [apps.data]);
  const progRows = useMemo(() => progApps.data?.data ?? [], [progApps.data]);
  const programRows = useMemo(() => programs.data?.data ?? [], [programs.data]);
  const surveyRows = useMemo(() => surveys.data?.data ?? [], [surveys.data]);

  const turn = useMemo(
    () => buildTurn(appRows, progRows, programRows, surveyRows),
    [appRows, progRows, programRows, surveyRows],
  );
  const active = useMemo(
    () => [
      ...appRows
        .filter((row) => APP_ACTIVE.includes(row.status))
        .map(fromStudentApplication),
      ...progRows
        .filter((row) =>
          ["pending", "waitlisted"].includes((row.status || "").toLowerCase()),
        )
        .map(fromProgramApplication),
    ]
      .sort(
        (a, b) =>
          new Date(b.date || 0).getTime() - new Date(a.date || 0).getTime(),
      )
      .slice(0, 6),
    [appRows, progRows],
  );
  const open = programRows.filter((program) => program.application_open);

  const turnLoading =
    apps.isPending || progApps.isPending || surveys.isPending || programs.isPending;
  const turnErrors = [apps.error, progApps.error, surveys.error].filter(Boolean);
  const name = firstName(user?.full_name);

  const lead = turnLoading
    ? "Müraciətləriniz, proqramlar və ofisin cavabları bir yerdə."
    : turn.length
      ? `Sizdən ${turn.length} addım gözlənilir.`
      : "Hazırda sizdən gözlənilən addım yoxdur.";

  return (
    <div className="portal-page dash">
      <PortalTop
        title={name ? `Salam, ${name}` : "İcmal"}
        actions={
          <Link className="btn btn-primary" href="/portal/applications/new">
            <Plus size={18} aria-hidden="true" />
            Yeni müraciət
          </Link>
        }
      >
        {lead}
      </PortalTop>

      <Section id="turn" title="Sizdən gözlənilir" count={turnLoading ? undefined : turn.length}>
        {turnLoading ? (
          <LoadingRows rows={2} />
        ) : turn.length ? (
          <ul className="turn-list">
            {turn.map((item) => (
              <li className="turn-row" key={item.key}>
                <span className="turn-knot" aria-hidden="true" />
                <span className="turn-body">
                  <span className="row-title">{item.title}</span>
                  <span className="row-sub">{item.reason}</span>
                </span>
                <span className="turn-due" data-urgent={item.urgent}>
                  {item.date ? (
                    <>
                      <strong>{formatShortDate(item.date)}</strong>
                      <span>{item.dateNote}</span>
                    </>
                  ) : (
                    <span>{item.dateNote}</span>
                  )}
                </span>
                <span className="turn-action">
                  <Link className="btn btn-sm btn-ink" href={item.href}>
                    {item.action}
                    <span className="sr-only">: {item.title}</span>
                  </Link>
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="p-calm">
            Cavab gözləyən müraciət, qaralama və ya sorğu yoxdur.
          </p>
        )}
        {turnErrors.length ? <PageError error={turnErrors[0]} /> : null}
      </Section>

      <Section
        id="active"
        title="Gedişatda olan müraciətlər"
        action={
          <Link className="link-arrow" href="/portal/applications">
            Bütün müraciətlər <ArrowRight size={16} aria-hidden="true" />
          </Link>
        }
      >
        {apps.isPending || progApps.isPending ? (
          <LoadingRows rows={2} />
        ) : active.length ? (
          <RecordTable rows={active} />
        ) : (
          <p className="p-calm">
            Ofisdə baxılan müraciətiniz yoxdur. Göndərdiyiniz müraciətlər burada
            mərhələ-mərhələ görünəcək.
          </p>
        )}
      </Section>

      <Band id="dashboard" />

      <div className="p-split">
        <Section
          id="programs"
          title="Qəbulu açıq proqramlar"
          action={
            <Link className="link-arrow" href="/portal/programs">
              Proqramlar <ArrowRight size={16} aria-hidden="true" />
            </Link>
          }
        >
          {programs.isPending ? (
            <LoadingRows rows={2} />
          ) : programs.error ? (
            <PageError error={programs.error} />
          ) : open.length ? (
            <ul className="ledger prog-table">
              {open.map((program) => {
                const days = daysUntil(program.application_deadline);
                const own = program.own_application_id;
                return (
                  <li className="ledger-row" key={program.id}>
                    <span className="c-mark mark">
                      {program.cover_url ? (
                        <RemoteImage src={program.cover_url} alt="" />
                      ) : (
                        <Goel seed={program.slug} k={4} />
                      )}
                    </span>
                    <span className="c-title">
                      <span className="row-title">{program.name}</span>
                      <span className="row-sub">
                        {[program.format, program.location].filter(Boolean).join(" · ") ||
                          program.summary}
                      </span>
                    </span>
                    <span
                      className="c-due deadline"
                      data-urgent={days !== null && days <= 3}
                    >
                      {program.application_deadline ? (
                        <>
                          <strong>{formatShortDate(program.application_deadline)}</strong>
                          <span>{deadlineLabel(program.application_deadline)}</span>
                        </>
                      ) : (
                        <span>Son tarix yoxdur</span>
                      )}
                    </span>
                    <span className="c-action row-actions">
                      {own ? (
                        <>
                          <Status value={program.own_application_status} />
                          <Link
                            className="btn btn-sm"
                            href={`/portal/programs/applications/${own}`}
                          >
                            Müraciətə bax
                          </Link>
                        </>
                      ) : (
                        <button
                          type="button"
                          className="btn btn-sm btn-primary"
                          disabled={start.isPending}
                          onClick={() => start.mutate(program.id)}
                        >
                          Müraciət et
                          <span className="sr-only">: {program.name}</span>
                        </button>
                      )}
                    </span>
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="p-calm">Hazırda qəbulu açıq proqram yoxdur.</p>
          )}
          {start.isError ? (
            <p className="field-error" role="alert">
              {errorText(start.error)}
            </p>
          ) : null}
        </Section>

        <Section
          id="notes"
          title="Son bildirişlər"
          count={notes.data?.meta.unread || undefined}
          action={
            <Link className="link-arrow" href="/portal/notifications">
              Hamısı <ArrowRight size={16} aria-hidden="true" />
            </Link>
          }
        >
          {notes.isPending ? (
            <LoadingRows rows={3} />
          ) : notes.error ? (
            <PageError error={notes.error} />
          ) : notes.data?.data.length ? (
            <ul className="mini-list">
              {notes.data.data.map((note) => (
                <li key={note.id}>
                  <Link
                    className="mini-row note-row"
                    data-unread={!note.is_read}
                    href={
                      note.action_url && note.action_url.startsWith("/")
                        ? note.action_url
                        : "/portal/notifications"
                    }
                  >
                    <span className="note-knot" aria-hidden="true" />
                    <span>
                      <span className="row-title">
                        {!note.is_read ? <span className="sr-only">Oxunmamış: </span> : null}
                        {note.title}
                      </span>
                      <span className="note-meta">{formatDateTime(note.created_at)}</span>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className="p-calm">Bildiriş yoxdur.</p>
          )}
        </Section>
      </div>
    </div>
  );
}
