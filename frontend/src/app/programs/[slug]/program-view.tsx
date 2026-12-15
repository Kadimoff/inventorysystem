"use client";

import { useQuery } from "@tanstack/react-query";
import {
  BackLink,
  DetailSkeleton,
  NotFound,
  Paragraphs,
  useDocumentTitle,
} from "@/components/public-detail";
import { PublicFooter, PublicHeader } from "@/components/public-header";
import { Cover, fitTitle } from "@/components/public-list";
import { Band } from "@/components/ui/motif";
import { api } from "@/lib/api";
import { deadlineLabel, formatDateTime } from "@/lib/format";
import {
  ApplyAction,
  Deadline,
  isUrgent,
  ProgramState,
  programPeriod,
  type PublicProgram,
} from "../program-parts";

/** How a programme application moves, station by station. */
const STATIONS: Array<{ title: string; text: string; irreversible?: boolean }> = [
  {
    title: "Qaralama",
    text: "Motivasiya, qısa icmal, biznes-plan (PDF) və pitch deck (PDF və ya PPTX) əlavə edirsiniz. Qaralama saxlanır, istədiyiniz vaxt dəyişə bilərsiniz.",
  },
  {
    title: "Göndərildi",
    text: "Göndərəndən sonra müraciət dəyişdirilmir. Qərar verilənə qədər onu yalnız geri çəkə bilərsiniz.",
    irreversible: true,
  },
  {
    title: "Baxılır",
    text: "Ofis əməkdaşları müraciəti proqramın şərtlərinə görə yoxlayır.",
  },
  {
    title: "Qərar",
    text: "Təsdiq, gözləmə siyahısı və ya rədd. Cavab kabinetdə bildiriş kimi gəlir.",
  },
];

function Stations() {
  return (
    <ol className="pub-stations">
      {STATIONS.map((station) => (
        <li
          key={station.title}
          data-irreversible={station.irreversible ? "true" : undefined}
        >
          <span className="pub-station-knot" aria-hidden="true" />
          <strong>{station.title}</strong>
          {station.irreversible ? (
            <span className="pub-irrev">Geri dönüşü olmayan addım</span>
          ) : null}
          <p>{station.text}</p>
        </li>
      ))}
    </ol>
  );
}

export function ProgramView({ slug }: { slug: string }) {
  const { data, error, isPending } = useQuery({
    queryKey: ["public-program", slug],
    queryFn: () => api<{ data: PublicProgram }>(`/public/programs/${slug}/`),
  });
  const program = data?.data;
  useDocumentTitle(program?.name);
  const period = program ? programPeriod(program) : "";

  return (
    <>
      <PublicHeader />
      <main id="main">
        <BackLink href="/programs">Bütün proqramlar</BackLink>
        {error ? (
          <NotFound
            what="proqram"
            href="/programs"
            action="Bütün proqramlar"
            error={error}
          />
        ) : isPending || !program ? (
          <DetailSkeleton />
        ) : (
          <>
            <section className="wrap pub-program-head" aria-labelledby="program-title">
              <div className="pub-lead-copy">
                <div className="pub-state-line">
                  <ProgramState program={program} />
                  <Deadline program={program} />
                </div>
                <h1
                  id="program-title"
                  className="pub-title pub-fit"
                  style={fitTitle(program.name)}
                >
                  {program.name}
                </h1>
                {program.summary ? (
                  <p className="lead">{program.summary}</p>
                ) : null}
                <ApplyAction program={program} large />
              </div>
              <Cover
                src={program.cover_url}
                seed={program.slug}
                k={9}
                animate
                priority
              />
            </section>
            <Band id="program-detail" className="pub-band" />
            <div className="wrap pub-detail-grid">
              <div className="pub-detail-main pub-chapters">
                <section aria-labelledby="program-about">
                  <h2 id="program-about" className="pub-chapter-title">
                    Proqram haqqında
                  </h2>
                  <div className="prose">
                    <Paragraphs
                      text={
                        program.description ||
                        program.summary ||
                        "Ətraflı təsvir hələ dərc olunmayıb."
                      }
                    />
                  </div>
                </section>
                {program.eligibility ? (
                  <section aria-labelledby="program-eligibility">
                    <h2 id="program-eligibility" className="pub-chapter-title">
                      Kimlər müraciət edə bilər
                    </h2>
                    <div className="prose">
                      <Paragraphs text={program.eligibility} />
                    </div>
                  </section>
                ) : null}
                <section aria-labelledby="program-flow">
                  <h2 id="program-flow" className="pub-chapter-title">
                    Müraciət necə keçir
                  </h2>
                  <Stations />
                </section>
              </div>
              <aside className="pub-aside" data-cover="none" aria-label="Proqramın şərtləri">
                <dl className="facts">
                  <dt>Son tarix</dt>
                  <dd>
                    {program.application_deadline
                      ? formatDateTime(program.application_deadline)
                      : "Son tarix yoxdur"}
                  </dd>
                  {program.application_open && program.application_deadline ? (
                    <>
                      <dt>Qalıb</dt>
                      <dd>
                        <span
                          className="pub-deadline"
                          data-urgent={isUrgent(program) ? "true" : undefined}
                        >
                          {deadlineLabel(program.application_deadline)}
                        </span>
                      </dd>
                    </>
                  ) : null}
                  {period ? (
                    <>
                      <dt>Dövr</dt>
                      <dd>{period}</dd>
                    </>
                  ) : null}
                  <dt>Format</dt>
                  <dd>{program.format || "Açıqlanmayıb"}</dd>
                  <dt>Məkan</dt>
                  <dd>{program.location || "Açıqlanmayıb"}</dd>
                  <dt>Vəziyyət</dt>
                  <dd>
                    <ProgramState program={program} />
                  </dd>
                </dl>
              </aside>
            </div>
          </>
        )}
      </main>
      <PublicFooter />
    </>
  );
}
