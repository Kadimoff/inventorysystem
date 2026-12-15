"use client";

import Link from "next/link";
import { PortalTop } from "@/components/portal-shell";
import { LoadingRows, PageError, Status } from "@/components/status";
import { Goel } from "@/components/ui/motif";
import { RemoteImage } from "@/components/remote-image";
import { daysUntil, deadlineLabel, formatShortDate } from "@/lib/format";
import type { Program } from "@/lib/types";
import {
  fromProgramApplication,
  RecordTable,
} from "../_parts/application-table";
import {
  useProgramApplications,
  usePrograms,
  useStartProgramApplication,
} from "../_parts/queries";
import { errorText, Section } from "../_parts/ui";

type ProgramRow = Program & { start_date?: string | null; end_date?: string | null };

function period(program: ProgramRow) {
  if (program.start_date && program.end_date)
    return `${formatShortDate(program.start_date)} – ${formatShortDate(program.end_date)}`;
  if (program.start_date) return `Başlayır: ${formatShortDate(program.start_date)}`;
  return "";
}

export default function ProgramsPage() {
  const programs = usePrograms();
  const apps = useProgramApplications();
  const start = useStartProgramApplication();
  const rows = (programs.data?.data ?? []) as ProgramRow[];
  const open = rows.filter((program) => program.application_open);
  const other = rows.filter((program) => !program.application_open);
  const myApps = (apps.data?.data ?? []).map(fromProgramApplication);

  return (
    <div className="portal-page">
      <PortalTop title="Proqramlar">
        Universitetin inkubasiya proqramları. Müraciəti qaralama kimi başlayın,
        son tarixə qədər tamamlayıb göndərin.
      </PortalTop>

      <Section id="open" title="Qəbulu açıq proqramlar" count={programs.isPending ? undefined : open.length}>
        {programs.isPending ? (
          <LoadingRows rows={3} />
        ) : programs.error ? (
          <PageError error={programs.error} />
        ) : open.length ? (
          <ul className="ledger prog-table">
            {open.map((program) => {
              const days = daysUntil(program.application_deadline);
              const own = program.own_application_id;
              const meta = [program.format, program.location, period(program)]
                .filter(Boolean)
                .join(" · ");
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
                    {program.summary ? (
                      <span className="row-sub">{program.summary}</span>
                    ) : null}
                    {meta ? <span className="row-sub num">{meta}</span> : null}
                    {program.eligibility ? (
                      <span className="row-sub">Kimlər üçün: {program.eligibility}</span>
                    ) : null}
                  </span>
                  <span className="c-due deadline" data-urgent={days !== null && days <= 3}>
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
                          {(program.own_application_status || "").toLowerCase() === "draft"
                            ? "Davam et"
                            : "Müraciətə bax"}
                          <span className="sr-only">: {program.name}</span>
                        </Link>
                      </>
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
                    <Link className="btn btn-sm btn-quiet" href={`/programs/${program.slug}`}>
                      Ətraflı
                      <span className="sr-only">: {program.name}</span>
                    </Link>
                  </span>
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="p-calm">
            Hazırda qəbulu açıq proqram yoxdur. Yeni proqram elan olunanda
            bildiriş alacaqsınız.
          </p>
        )}
        {start.isError ? (
          <p className="field-error" role="alert">
            {errorText(start.error)}
          </p>
        ) : null}
      </Section>

      <Section id="mine" title="Proqram müraciətlərim" count={apps.isPending ? undefined : myApps.length}>
        {apps.isPending ? (
          <LoadingRows rows={2} />
        ) : apps.error ? (
          <PageError error={apps.error} />
        ) : myApps.length ? (
          <RecordTable rows={myApps} />
        ) : (
          <p className="p-calm">
            Hələ proqrama müraciət etməmisiniz. Yuxarıdakı proqramlardan birini
            seçib “Müraciət et” düyməsini basın.
          </p>
        )}
      </Section>

      {other.length ? (
        <Section id="other" title="Digər proqramlar">
          <ul className="ledger prog-table">
            {other.map((program) => (
              <li className="ledger-row" key={program.id}>
                <span className="c-mark mark">
                  {program.cover_url ? (
                    <RemoteImage src={program.cover_url} alt="" />
                  ) : (
                    <Goel seed={program.slug} k={4} hollow />
                  )}
                </span>
                <span className="c-title">
                  <span className="row-title">{program.name}</span>
                  <span className="row-sub num">
                    {period(program) || program.summary}
                  </span>
                </span>
                <span className="c-due deadline">
                  {program.application_deadline ? (
                    <>
                      <strong>{formatShortDate(program.application_deadline)}</strong>
                      <span>qəbul bitib</span>
                    </>
                  ) : null}
                </span>
                <span className="c-action row-actions">
                  <Status value={program.status} />
                  {program.own_application_id ? (
                    <Link
                      className="btn btn-sm"
                      href={`/portal/programs/applications/${program.own_application_id}`}
                    >
                      Müraciətə bax
                    </Link>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
    </div>
  );
}
