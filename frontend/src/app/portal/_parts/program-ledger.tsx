"use client";

import Link from "next/link";
import { Status } from "@/components/status";
import { Goel } from "@/components/ui/motif";
import { RemoteImage } from "@/components/remote-image";
import { daysUntil, deadlineLabel, formatShortDate } from "@/lib/format";
import type { Program } from "@/lib/types";
import type { useStartProgramApplication } from "./queries";

export type ProgramRow = Program & {
  start_date?: string | null;
  end_date?: string | null;
};

export function programPeriod(program: ProgramRow) {
  if (program.start_date && program.end_date)
    return `${formatShortDate(program.start_date)} – ${formatShortDate(program.end_date)}`;
  if (program.start_date) return `Başlayır: ${formatShortDate(program.start_date)}`;
  return "";
}

function ProgramMark({ program, hollow }: { program: ProgramRow; hollow?: boolean }) {
  return (
    <span className="c-mark mark">
      {program.cover_url ? (
        <RemoteImage src={program.cover_url} alt="" />
      ) : (
        <Goel seed={program.slug} k={4} hollow={hollow} />
      )}
    </span>
  );
}

/** Programs open for applications: mark, name, deadline, one action.
 *  The student's own application shows as a line under the name, so the
 *  action column holds buttons only. */
export function OpenProgramLedger({
  programs,
  start,
  detail = false,
}: {
  programs: ProgramRow[];
  start: ReturnType<typeof useStartProgramApplication>;
  /** the programs page shows summary, period, eligibility and a link out */
  detail?: boolean;
}) {
  return (
    <ul className="ledger prog-table">
      {programs.map((program) => {
        const days = daysUntil(program.application_deadline);
        const own = program.own_application_id;
        const ownStatus = (program.own_application_status || "").toLowerCase();
        const meta = detail
          ? [program.format, program.location, programPeriod(program)]
              .filter(Boolean)
              .join(" · ")
          : [program.format, program.location].filter(Boolean).join(" · ") ||
            program.summary;
        return (
          <li className="ledger-row" key={program.id}>
            <ProgramMark program={program} />
            <span className="c-title">
              <span className="row-title">{program.name}</span>
              {detail && program.summary ? (
                <span className="row-sub">{program.summary}</span>
              ) : null}
              {meta ? <span className="row-sub">{meta}</span> : null}
              {detail && program.eligibility ? (
                <span className="row-sub">Kimlər üçün: {program.eligibility}</span>
              ) : null}
              {own ? (
                <span className="row-own">
                  Müraciətiniz
                  <Status value={program.own_application_status} />
                </span>
              ) : null}
            </span>
            <span
              className="c-due deadline"
              data-urgent={days !== null && days <= 3}
            >
              {program.application_deadline ? (
                <>
                  <strong className="num">
                    {formatShortDate(program.application_deadline)}
                  </strong>
                  <span>{deadlineLabel(program.application_deadline)}</span>
                </>
              ) : (
                <span>Son tarix yoxdur</span>
              )}
            </span>
            <span className="c-action row-actions">
              {own ? (
                <Link
                  className={`btn btn-sm ${ownStatus === "draft" ? "btn-ink" : ""}`}
                  href={`/portal/programs/applications/${own}`}
                >
                  {ownStatus === "draft" ? "Davam et" : "Müraciətə bax"}
                  <span className="sr-only">: {program.name}</span>
                </Link>
              ) : (
                <button
                  type="button"
                  className="btn btn-sm btn-primary"
                  disabled={start.isPending}
                  onClick={() => start.mutate(program.id)}
                >
                  {start.isPending && start.variables === program.id
                    ? "Yaradılır…"
                    : "Müraciət et"}
                  <span className="sr-only">: {program.name}</span>
                </button>
              )}
              {detail ? (
                <Link className="btn btn-sm btn-quiet" href={`/programs/${program.slug}`}>
                  Ətraflı
                  <span className="sr-only">: {program.name}</span>
                </Link>
              ) : null}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** Programs whose intake has closed. */
export function ClosedProgramLedger({ programs }: { programs: ProgramRow[] }) {
  return (
    <ul className="ledger prog-table">
      {programs.map((program) => (
        <li className="ledger-row" key={program.id}>
          <ProgramMark program={program} hollow />
          <span className="c-title">
            <span className="row-title">{program.name}</span>
            <span className="row-sub">{programPeriod(program) || program.summary}</span>
            {program.own_application_id ? (
              <span className="row-own">
                Müraciətiniz
                <Status value={program.own_application_status} />
              </span>
            ) : null}
          </span>
          <span className="c-due deadline">
            {program.application_deadline ? (
              <>
                <strong className="num">
                  {formatShortDate(program.application_deadline)}
                </strong>
                <span>qəbul bitib</span>
              </>
            ) : (
              <span>Son tarix yoxdur</span>
            )}
          </span>
          <span className="c-action row-actions">
            {program.own_application_id ? (
              <Link
                className="btn btn-sm"
                href={`/portal/programs/applications/${program.own_application_id}`}
              >
                Müraciətə bax
                <span className="sr-only">: {program.name}</span>
              </Link>
            ) : (
              <Status value={program.status} />
            )}
          </span>
        </li>
      ))}
    </ul>
  );
}
