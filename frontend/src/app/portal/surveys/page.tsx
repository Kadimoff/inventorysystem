"use client";

import Link from "next/link";
import { PortalTop } from "@/components/portal-shell";
import { LoadingRows, PageError } from "@/components/status";
import { daysUntil, deadlineLabel, formatShortDate } from "@/lib/format";
import type { Survey } from "@/lib/types";
import { useSurveys } from "../_parts/queries";
import { Section } from "../_parts/ui";

function SurveyTable({ rows, done }: { rows: Survey[]; done?: boolean }) {
  return (
    <div className="survey-table">
      <div className="ledger-head" aria-hidden="true">
        <span>Sorğu</span>
        <span>Son tarix</span>
        <span>Vəziyyət</span>
      </div>
      <ul className="ledger">
        {rows.map((survey) => {
          const days = daysUntil(survey.deadline);
          const closed = days !== null && days < 0;
          return (
            <li key={survey.id}>
              <Link className="ledger-row" href={`/portal/surveys/${survey.id}`}>
                <span>
                  <span className="row-title">{survey.title}</span>
                  {survey.description ? (
                    <span className="row-sub clamp-2">{survey.description}</span>
                  ) : null}
                  <span className="row-sub">{survey.program || "Ümumi sorğu"}</span>
                </span>
                <span className="deadline" data-urgent={!done && days !== null && days <= 3}>
                  {survey.deadline ? (
                    <>
                      <strong>{formatShortDate(survey.deadline)}</strong>
                      <span>{done ? "son tarix" : deadlineLabel(survey.deadline)}</span>
                    </>
                  ) : (
                    <span>Son tarix yoxdur</span>
                  )}
                </span>
                <span className="row-actions">
                  {done ? (
                    <span className="tag" data-tone="done">
                      Cavablandırılıb
                    </span>
                  ) : closed ? (
                    <span className="tag" data-tone="draft">
                      Müddət bitib
                    </span>
                  ) : (
                    <span className="tag" data-tone="turn">
                      Cavab gözlənilir
                    </span>
                  )}
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export default function SurveysPage() {
  const query = useSurveys();
  const rows = query.data?.data ?? [];
  const open = rows.filter((survey) => !survey.completed);
  const done = rows.filter((survey) => survey.completed);

  return (
    <div className="portal-page">
      <PortalTop title="Sorğular">
        Ofisin rəy sorğuları. Cavablarınız proqram və xidmətləri yaxşılaşdırmaq
        üçün istifadə olunur.
      </PortalTop>
      {query.isPending ? (
        <LoadingRows rows={3} />
      ) : query.error ? (
        <PageError error={query.error} onRetry={() => void query.refetch()} />
      ) : (
        <>
          <Section id="open" title="Cavab gözləyən" count={open.length}>
            {open.length ? (
              <SurveyTable rows={open} />
            ) : (
              <p className="p-calm">
                Cavab gözləyən sorğu yoxdur. Ofis yeni sorğu göndərəndə burada
                görünəcək və bildiriş alacaqsınız.
              </p>
            )}
          </Section>
          {done.length ? (
            <Section id="done" title="Cavablandırılmış" count={done.length}>
              <SurveyTable rows={done} done />
            </Section>
          ) : null}
        </>
      )}
    </div>
  );
}
