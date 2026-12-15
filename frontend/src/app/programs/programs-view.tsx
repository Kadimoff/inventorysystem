"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { PublicFooter, PublicHeader } from "@/components/public-header";
import { Cover, fitTitle, PageHead } from "@/components/public-list";
import { Empty, LoadingRows, PageError } from "@/components/status";
import { Band } from "@/components/ui/motif";
import { api } from "@/lib/api";
import type { Paginated } from "@/lib/types";
import {
  ApplyAction,
  Deadline,
  ProgramState,
  programPeriod,
  type PublicProgram,
} from "./program-parts";

function deadlineTime(program: PublicProgram) {
  return program.application_deadline
    ? new Date(program.application_deadline).getTime()
    : Number.POSITIVE_INFINITY;
}

function LeadProgram({ program }: { program: PublicProgram }) {
  const href = `/programs/${program.slug}`;
  const period = programPeriod(program);
  return (
    <article className="pub-lead" data-kind="program">
      <div className="pub-lead-copy">
        <div className="pub-state-line">
          <ProgramState program={program} />
          <Deadline program={program} />
        </div>
        <h2 className="pub-lead-title pub-fit" style={fitTitle(program.name)}>
          <Link href={href}>{program.name}</Link>
        </h2>
        {program.summary ? <p className="lead">{program.summary}</p> : null}
        <dl className="facts pub-facts-compact">
          {program.format ? (
            <>
              <dt>Format</dt>
              <dd>{program.format}</dd>
            </>
          ) : null}
          {program.location ? (
            <>
              <dt>Məkan</dt>
              <dd>{program.location}</dd>
            </>
          ) : null}
          {period ? (
            <>
              <dt>Dövr</dt>
              <dd>{period}</dd>
            </>
          ) : null}
        </dl>
        <div className="pub-lead-actions">
          <ApplyAction program={program} withNote={false} withLogin={false} />
          <Link className="link-arrow" href={href}>
            Şərtlər və ətraflı <ArrowRight size={18} aria-hidden="true" />
          </Link>
        </div>
      </div>
      <Cover src={program.cover_url} seed={program.slug} k={8} animate priority />
    </article>
  );
}

function ProgramRow({ program }: { program: PublicProgram }) {
  const meta = [program.format, program.location].filter(Boolean).join(" · ");
  return (
    <li>
      <Link
        className="ledger-row pub-row"
        data-kind="program"
        href={`/programs/${program.slug}`}
      >
        <div className="ledger-key pub-row-key">
          <Deadline program={program} short />
        </div>
        <div className="pub-row-body">
          <h3>{program.name}</h3>
          {program.summary ? <p>{program.summary}</p> : null}
          {meta ? <span className="pub-row-note">{meta}</span> : null}
        </div>
        <div className="pub-row-end">
          <ProgramState program={program} />
          <ArrowRight className="pub-row-arrow" size={20} aria-hidden="true" />
        </div>
      </Link>
    </li>
  );
}

export function ProgramsView() {
  const { data, error, isPending } = useQuery({
    queryKey: ["public-programs"],
    queryFn: () => api<Paginated<PublicProgram>>("/public/programs/?limit=100"),
  });
  const programs = data?.data ?? [];
  const open = programs
    .filter((program) => program.application_open)
    .sort((a, b) => deadlineTime(a) - deadlineTime(b));
  const closed = programs.filter((program) => !program.application_open);
  const [lead, ...rest] = open;

  return (
    <>
      <PublicHeader />
      <main id="main">
        <PageHead
          title="Proqramlar"
          lead="Startap və TTO ofisinin proqramları. Qəbulu açıq olanlara son tarixə qədər portaldan müraciət edə bilərsiniz; hər müraciətə ofis cavab verir."
        />
        <Band id="programs-head" className="pub-band" />
        <div className="wrap pub-body">
          {error ? (
            <PageError error={error} />
          ) : isPending ? (
            <LoadingRows rows={4} />
          ) : (
            <>
              {lead ? (
                <LeadProgram program={lead} />
              ) : (
                <div className="pub-gap">
                  <Empty
                    title="Hazırda qəbulu açıq proqram yoxdur"
                    action={
                      <Link className="btn" href="/announcements">
                        Elanlara bax <ArrowRight size={18} aria-hidden="true" />
                      </Link>
                    }
                  >
                    Yeni proqram elan olunanda burada və Elanlar bölməsində
                    görünəcək.
                  </Empty>
                </div>
              )}
              {rest.length ? (
                <section className="pub-section" aria-labelledby="programs-open">
                  <div className="pub-ledger-head">
                    <h2 id="programs-open">Qəbulu açıq digər proqramlar</h2>
                    <span className="pub-count num">{rest.length}</span>
                  </div>
                  <ul className="ledger">
                    {rest.map((program) => (
                      <ProgramRow key={program.id} program={program} />
                    ))}
                  </ul>
                </section>
              ) : null}
              {closed.length ? (
                <section
                  className="pub-section"
                  aria-labelledby="programs-closed"
                >
                  <div className="pub-ledger-head">
                    <h2 id="programs-closed">Qəbulu bağlı proqramlar</h2>
                    <span className="pub-count num">{closed.length}</span>
                  </div>
                  <ul className="ledger">
                    {closed.map((program) => (
                      <ProgramRow key={program.id} program={program} />
                    ))}
                  </ul>
                </section>
              ) : null}
            </>
          )}
        </div>
      </main>
      <PublicFooter />
    </>
  );
}
