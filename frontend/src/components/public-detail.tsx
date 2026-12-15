"use client";

import Link from "next/link";
import { useEffect } from "react";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api, ApiClientError } from "@/lib/api";
import { formatDate } from "@/lib/format";
import type { Paginated, PublicItem } from "@/lib/types";
import { PublicFooter, PublicHeader } from "./public-header";
import { Empty, LoadingRows, PageError } from "./status";
import { RemoteImage } from "./remote-image";
import {
  Cover,
  DateBlock,
  EventStatus,
  eventTime,
  fitTitle,
  eventWeekday,
  KIND,
  PublicRow,
  type PublicKind,
  whenLabel,
} from "./public-list";
import { Band } from "./ui/motif";

/** Sets the tab title once the record has loaded. */
export function useDocumentTitle(title?: string) {
  useEffect(() => {
    if (title) document.title = `${title} · Innovation Hub`;
  }, [title]);
}

/** Plain text from the CMS: blank lines split paragraphs, single breaks stay. */
export function Paragraphs({ text }: { text: string }) {
  const blocks = text
    .replace(/\r\n/g, "\n")
    .split(/\n{2,}/)
    .map((block) => block.trim())
    .filter(Boolean);
  return (
    <>
      {blocks.map((block, index) => (
        <p key={index}>
          {block.split("\n").map((line, lineIndex) => (
            <span key={lineIndex}>
              {lineIndex ? <br /> : null}
              {line}
            </span>
          ))}
        </p>
      ))}
    </>
  );
}

export function BackLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <nav className="wrap pub-crumb" aria-label="Geri">
      <Link className="pub-back" href={href}>
        <ArrowLeft size={18} aria-hidden="true" />
        {children}
      </Link>
    </nav>
  );
}

export function DetailSkeleton() {
  return (
    <div className="wrap pub-detail-head" aria-busy="true">
      <span className="sr-only">Yüklənir…</span>
      <div className="skeleton" style={{ height: 20, width: 180 }} />
      <div className="skeleton" style={{ height: 64, width: "min(100%, 720px)" }} />
      <div className="skeleton" style={{ height: 24, width: "min(100%, 520px)" }} />
      <LoadingRows rows={2} />
    </div>
  );
}

export function NotFound({
  what,
  href,
  action,
  error,
}: {
  what: string;
  href: string;
  action: string;
  error: unknown;
}) {
  if (error instanceof ApiClientError && error.status === 404) {
    return (
      <div className="wrap pub-detail-head">
        <Empty
          title={`Bu ${what} tapılmadı`}
          action={
            <Link className="btn" href={href}>
              {action} <ArrowRight size={18} aria-hidden="true" />
            </Link>
          }
        >
          Silinib, dərcdən çıxarılıb və ya ünvanı dəyişib.
        </Empty>
      </div>
    );
  }
  return (
    <div className="wrap pub-detail-head">
      <PageError error={error} />
    </div>
  );
}

function Facts({ kind, item }: { kind: PublicKind; item: PublicItem }) {
  if (kind === "events") {
    const time = eventTime(item.event_date);
    const when = whenLabel(item.event_date);
    return (
      <dl className="facts">
        <dt>Tarix</dt>
        <dd>
          {formatDate(item.event_date, "Açıqlanmayıb")}
          {item.event_date ? (
            <span className="pub-dd-note">{eventWeekday(item.event_date)}</span>
          ) : null}
        </dd>
        {time ? (
          <>
            <dt>Vaxt</dt>
            <dd className="num">{time}</dd>
          </>
        ) : null}
        <dt>Məkan</dt>
        <dd>{item.event_location || "Açıqlanmayıb"}</dd>
        {when ? (
          <>
            <dt>Qalıb</dt>
            <dd>{when}</dd>
          </>
        ) : null}
        <dt>Vəziyyət</dt>
        <dd>
          <EventStatus item={item} />
        </dd>
        {item.category ? (
          <>
            <dt>Kateqoriya</dt>
            <dd>{item.category}</dd>
          </>
        ) : null}
      </dl>
    );
  }
  return (
    <dl className="facts">
      <dt>Dərc olunub</dt>
      <dd>{formatDate(item.published_at)}</dd>
      {item.category ? (
        <>
          <dt>Kateqoriya</dt>
          <dd>{item.category}</dd>
        </>
      ) : null}
    </dl>
  );
}

export function PublicDetail({
  kind,
  slug,
}: {
  kind: PublicKind;
  slug: string;
}) {
  const copy = KIND[kind];
  const { data, error, isPending } = useQuery({
    queryKey: ["public-item", kind, slug],
    queryFn: () => api<{ data: PublicItem }>(`/public/${kind}/${slug}/`),
  });
  const item = data?.data;
  useDocumentTitle(item?.title);

  const related = useQuery({
    queryKey: ["public-related", kind],
    queryFn: () => api<Paginated<PublicItem>>(`/public/${kind}/?limit=4`),
    enabled: Boolean(item),
  });
  const others = (related.data?.data ?? [])
    .filter((row) => row.slug !== slug)
    .slice(0, 3);

  const content = item?.content?.trim() || "";
  const hasCover = Boolean(item?.cover_url);

  return (
    <>
      <PublicHeader />
      <main id="main">
        <BackLink href={`/${kind}`}>{copy.all}</BackLink>
        {error ? (
          <NotFound
            what={copy.one}
            href={`/${kind}`}
            action={copy.all}
            error={error}
          />
        ) : isPending || !item ? (
          <DetailSkeleton />
        ) : (
          <>
            <article className="wrap">
              <header className="pub-detail-head">
                {kind === "events" ? (
                  <div className="pub-lead-date">
                    <DateBlock value={item.event_date} size="lg" />
                    <EventStatus item={item} />
                  </div>
                ) : (
                  <p className="pub-meta">
                    {item.published_at ? (
                      <time className="num" dateTime={item.published_at}>
                        {formatDate(item.published_at)}
                      </time>
                    ) : null}
                    {item.category ? <span>{item.category}</span> : null}
                  </p>
                )}
                <h1 className="pub-title pub-fit" style={fitTitle(item.title)}>
                  {item.title}
                </h1>
                {content && item.summary ? (
                  <p className="lead">{item.summary}</p>
                ) : null}
              </header>
              <div className="pub-detail-grid">
                <div className="pub-detail-main">
                  {hasCover ? (
                    <figure className="pub-figure">
                      <RemoteImage
                        src={item.cover_url!}
                        alt=""
                        priority
                        sizes="(max-width: 860px) 100vw, 760px"
                      />
                    </figure>
                  ) : null}
                  <div className="prose">
                    <Paragraphs text={content || item.summary || ""} />
                  </div>
                </div>
                <aside
                  className="pub-aside"
                  data-cover={hasCover ? "image" : "motif"}
                  aria-label="Qısa məlumat"
                >
                  {hasCover ? null : (
                    <Cover seed={item.slug} k={7} animate />
                  )}
                  <Facts kind={kind} item={item} />
                </aside>
              </div>
            </article>
            {others.length ? (
              <section
                className="wrap pub-related"
                aria-labelledby="related-title"
              >
                <Band id={`${kind}-related`} className="pub-band-inline" />
                <div className="pub-ledger-head">
                  <h2 id="related-title">{copy.other}</h2>
                  <Link className="link-arrow" href={`/${kind}`}>
                    {copy.all} <ArrowRight size={18} aria-hidden="true" />
                  </Link>
                </div>
                <ul className="ledger">
                  {others.map((row) => (
                    <PublicRow key={row.id} kind={kind} item={row} />
                  ))}
                </ul>
              </section>
            ) : null}
          </>
        )}
      </main>
      <PublicFooter />
    </>
  );
}
