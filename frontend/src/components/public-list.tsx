"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ArrowRight, Clock, MapPin, Search, X } from "lucide-react";
import { keepPreviousData, useInfiniteQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { daysUntil, formatDate, formatShortDate } from "@/lib/format";
import type { Paginated, PublicItem } from "@/lib/types";
import { PublicFooter, PublicHeader } from "./public-header";
import { Empty, LoadingRows, PageError, Status } from "./status";
import { RemoteImage } from "./remote-image";
import { Band } from "./ui/motif";
import { Loom } from "./ui/loom";

export type PublicKind = "news" | "events" | "announcements";

type KindCopy = {
  title: string;
  one: string;
  lead: string;
  read: string;
  all: string;
  earlier: string;
  other: string;
  emptyTitle: string;
  emptyText: string;
  emptyHref: string;
  emptyAction: string;
};

export const KIND: Record<PublicKind, KindCopy> = {
  news: {
    title: "Xəbərlər",
    one: "xəbər",
    lead: "Startap və TTO ofisinin dərc etdiyi yeniliklər. Ən sonuncusu yuxarıdadır.",
    read: "Xəbəri oxu",
    all: "Bütün xəbərlər",
    earlier: "Əvvəlki xəbərlər",
    other: "Digər xəbərlər",
    emptyTitle: "Hələ xəbər dərc olunmayıb",
    emptyText:
      "Ofis yeni xəbər dərc edəndə burada görünəcək. Bu arada qəbulu açıq proqramlara baxa bilərsiniz.",
    emptyHref: "/programs",
    emptyAction: "Proqramlara bax",
  },
  events: {
    title: "Tədbirlər",
    one: "tədbir",
    lead: "Görüşlər, təqdimatlar və təlimlər. Qarşıdakılar tarix sırası ilə yuxarıda, keçmişlər aşağıdadır.",
    read: "Tədbirə bax",
    all: "Bütün tədbirlər",
    earlier: "Keçmiş tədbirlər",
    other: "Digər tədbirlər",
    emptyTitle: "Planlaşdırılmış tədbir yoxdur",
    emptyText:
      "Yeni tədbir elan olunanda tarixi və məkanı ilə burada görünəcək. Elanlar bölməsini də izləyin.",
    emptyHref: "/announcements",
    emptyAction: "Elanlara bax",
  },
  announcements: {
    title: "Elanlar",
    one: "elan",
    lead: "Ofisin rəsmi elanları: qəbullar, müsabiqələr, son tarixlər və dəyişikliklər.",
    read: "Elanı oxu",
    all: "Bütün elanlar",
    earlier: "Əvvəlki elanlar",
    other: "Digər elanlar",
    emptyTitle: "Hazırda dərc olunmuş elan yoxdur",
    emptyText:
      "Qəbul və müsabiqə elanları burada dərc olunur. Açıq proqramların son tarixlərini Proqramlar bölməsində izləyə bilərsiniz.",
    emptyHref: "/programs",
    emptyAction: "Açıq proqramlar",
  },
};

const PAGE = 20;

/* ---------- shared public pieces ---------- */

export function PageHead({
  title,
  lead,
  aside,
}: {
  title: string;
  lead: React.ReactNode;
  aside?: React.ReactNode;
}) {
  return (
    <header className="wrap pub-head" data-aside={aside ? "true" : undefined}>
      <div className="pub-head-copy">
        <h1>{title}</h1>
        <p className="lead">{lead}</p>
      </div>
      {aside ? <div className="pub-head-aside">{aside}</div> : null}
    </header>
  );
}

/**
 * Display titles shrink to fit their longest word, so long Azerbaijani
 * compounds ("kommersiyalaşdırılmasının") wrap between words, not inside one.
 * Pair with the .pub-fit class (container query units in public.css).
 */
export function fitTitle(title: string): React.CSSProperties {
  const longest = Math.max(
    8,
    ...title.split(/\s+/).map((word) => word.length),
  );
  return { "--longest": longest } as React.CSSProperties;
}

/** Cover image when the office uploaded one, otherwise the item's own göl. */
export function Cover({
  src,
  seed,
  priority = false,
  sizes,
}: {
  src?: string;
  seed: string;
  priority?: boolean;
  sizes?: string;
}) {
  if (src) {
    return (
      <div className="pub-cover" data-kind="image">
        <RemoteImage src={src} alt="" priority={priority} sizes={sizes} />
      </div>
    );
  }
  // no picture: the item's göl, woven on the page's own ruled paper; a sweep
  // of the pointer spins it and it settles back into its cells
  return (
    <div className="pub-cover" data-kind="motif">
      <Loom grid={false} trail={false} seeds={[seed]} />
    </div>
  );
}

/* Azerbaijani names spelled out: not every ICU build ships az short forms. */
const MONTHS_SHORT = [
  "yan",
  "fev",
  "mar",
  "apr",
  "may",
  "iyn",
  "iyl",
  "avq",
  "sen",
  "okt",
  "noy",
  "dek",
];
const WEEKDAYS = [
  "bazar",
  "bazar ertəsi",
  "çərşənbə axşamı",
  "çərşənbə",
  "cümə axşamı",
  "cümə",
  "şənbə",
];
const timeFmt = new Intl.DateTimeFormat("az-AZ", {
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

export function eventTime(value?: string | null) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : timeFmt.format(date);
}

export function eventWeekday(value?: string | null) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : WEEKDAYS[date.getDay()];
}

/** Calendar block: day in the display face, month in madder, year faint. */
export function DateBlock({
  value,
  size = "md",
}: {
  value?: string | null;
  size?: "md" | "lg";
}) {
  const date = value ? new Date(value) : null;
  if (!date || Number.isNaN(date.getTime())) {
    return (
      <span className="pub-date" data-size={size} data-empty="true">
        <span className="pub-date-month">tarix</span>
        <span className="pub-date-year">açıqlanmayıb</span>
      </span>
    );
  }
  const past = (daysUntil(value) ?? 0) < 0;
  return (
    <span
      className="pub-date"
      data-size={size}
      data-past={past ? "true" : undefined}
    >
      <span className="sr-only">{formatDate(value)}</span>
      <span className="pub-date-day" aria-hidden="true">
        {date.getDate()}
      </span>
      <span className="pub-date-month" aria-hidden="true">
        {MONTHS_SHORT[date.getMonth()]}
      </span>
      <span className="pub-date-year" aria-hidden="true">
        {date.getFullYear()}
      </span>
    </span>
  );
}

/** Event state: the office's own label wins, else derived from the date. */
export function EventStatus({ item }: { item: PublicItem }) {
  if (item.event_status) return <Status value={item.event_status} />;
  const days = daysUntil(item.event_date);
  if (days === null) return null;
  return <Status value={days < 0 ? "finished" : "upcoming"} />;
}

export function whenLabel(value?: string | null) {
  const days = daysUntil(value);
  if (days === null || days < 0) return "";
  if (days === 0) return "Bu gün";
  if (days === 1) return "Sabah";
  return `${days} gün sonra`;
}

function Meta({ kind, item }: { kind: PublicKind; item: PublicItem }) {
  if (kind === "events") {
    const time = eventTime(item.event_date);
    return (
      <p className="pub-meta">
        {item.event_location ? (
          <span className="pub-meta-icon">
            <MapPin size={16} aria-hidden="true" />
            {item.event_location}
          </span>
        ) : null}
        {time ? (
          <span className="pub-meta-icon">
            <Clock size={16} aria-hidden="true" />
            <span className="num">{time}</span>
          </span>
        ) : null}
        {whenLabel(item.event_date) ? (
          <span className="pub-meta-strong">{whenLabel(item.event_date)}</span>
        ) : null}
      </p>
    );
  }
  return (
    <p className="pub-meta">
      {item.published_at ? (
        <time className="num" dateTime={item.published_at}>
          {formatDate(item.published_at)}
        </time>
      ) : null}
      {item.category ? <span>{item.category}</span> : null}
    </p>
  );
}

/* ---------- lead item and ledger rows ---------- */

function LeadItem({ kind, item }: { kind: PublicKind; item: PublicItem }) {
  const href = `/${kind}/${item.slug}`;
  return (
    <article className="pub-lead" data-media={item.cover_url ? "image" : "none"}>
      <div className="pub-lead-copy">
        {kind === "events" ? (
          <div className="pub-lead-date">
            <DateBlock value={item.event_date} size="lg" />
            <EventStatus item={item} />
          </div>
        ) : null}
        {kind !== "events" ? <Meta kind={kind} item={item} /> : null}
        <h2 className="pub-lead-title pub-fit" style={fitTitle(item.title)}>
          <Link className="pub-stretch" href={href}>
            {item.title}
          </Link>
        </h2>
        {item.summary ? <p className="lead">{item.summary}</p> : null}
        {kind === "events" ? <Meta kind={kind} item={item} /> : null}
        <span className="link-arrow" aria-hidden="true">
          {KIND[kind].read} <ArrowRight size={18} />
        </span>
      </div>
      {item.cover_url ? (
        <Cover src={item.cover_url} seed={item.slug} priority />
      ) : null}
    </article>
  );
}

export function PublicRow({
  kind,
  item,
}: {
  kind: PublicKind;
  item: PublicItem;
}) {
  return (
    <li>
      <Link
        className="ledger-row pub-row"
        data-kind={kind}
        href={`/${kind}/${item.slug}`}
      >
        <div className="ledger-key pub-row-key">
          {kind === "events" ? (
            <DateBlock value={item.event_date} />
          ) : item.published_at ? (
            <time dateTime={item.published_at}>
              {formatShortDate(item.published_at)}
            </time>
          ) : (
            "—"
          )}
        </div>
        <div className="pub-row-body">
          <h3>{item.title}</h3>
          {item.summary ? <p>{item.summary}</p> : null}
          {kind === "events" ? (
            <Meta kind={kind} item={item} />
          ) : item.category ? (
            <span className="pub-row-note">{item.category}</span>
          ) : null}
        </div>
        <div className="pub-row-end">
          {kind === "events" ? <EventStatus item={item} /> : null}
          <ArrowRight className="pub-row-arrow" size={20} aria-hidden="true" />
        </div>
      </Link>
    </li>
  );
}

function Ledger({
  id,
  title,
  kind,
  items,
  count,
}: {
  id: string;
  title: string;
  kind: PublicKind;
  items: PublicItem[];
  count?: number;
}) {
  return (
    <section className="pub-section" aria-labelledby={id}>
      <div className="pub-ledger-head">
        <h2 id={id}>{title}</h2>
        {count !== undefined ? (
          <span className="pub-count num">{count}</span>
        ) : null}
      </div>
      <ul className="ledger">
        {items.map((item) => (
          <PublicRow key={item.id} kind={kind} item={item} />
        ))}
      </ul>
    </section>
  );
}

function Editorial({ kind, items }: { kind: PublicKind; items: PublicItem[] }) {
  const [lead, ...rest] = items;
  return (
    <>
      <LeadItem kind={kind} item={lead} />
      {rest.length ? (
        <Ledger
          id={`${kind}-earlier`}
          title={KIND[kind].earlier}
          kind={kind}
          items={rest}
        />
      ) : null}
    </>
  );
}

function EventsBody({ items }: { items: PublicItem[] }) {
  const time = (item: PublicItem) =>
    item.event_date ? new Date(item.event_date).getTime() : 0;
  const upcoming = items
    .filter((item) => (daysUntil(item.event_date) ?? -1) >= 0)
    .sort((a, b) => time(a) - time(b));
  const past = items
    .filter((item) => (daysUntil(item.event_date) ?? -1) < 0)
    .sort((a, b) => time(b) - time(a));
  const [lead, ...rest] = upcoming;
  return (
    <>
      {lead ? (
        <LeadItem kind="events" item={lead} />
      ) : (
        <div className="notice pub-gap">
          <Clock size={20} aria-hidden="true" />
          <div>
            <strong>Qarşıdakı tədbir hələ elan olunmayıb</strong>
            <p className="soft">
              Keçmiş tədbirlər aşağıdadır. Yeni tədbirlər Elanlar bölməsində də
              dərc olunur.
            </p>
          </div>
        </div>
      )}
      {rest.length ? (
        <Ledger
          id="events-upcoming"
          title="Qarşıdakı tədbirlər"
          kind="events"
          items={rest}
        />
      ) : null}
      {past.length ? (
        <Ledger
          id="events-past"
          title="Keçmiş tədbirlər"
          kind="events"
          items={past}
        />
      ) : null}
    </>
  );
}

function SearchBox({
  kind,
  value,
  onChange,
}: {
  kind: PublicKind;
  value: string;
  onChange: (value: string) => void;
}) {
  const id = `search-${kind}`;
  return (
    <form
      role="search"
      className="pub-search"
      onSubmit={(event) => event.preventDefault()}
    >
      <label className="field-label" htmlFor={id}>
        {KIND[kind].title} arasında axtar
      </label>
      <div className="pub-search-box">
        <Search className="pub-search-icon" size={18} aria-hidden="true" />
        <input
          id={id}
          className="input"
          type="search"
          value={value}
          placeholder="Başlıq və ya mətndən söz"
          autoComplete="off"
          onChange={(event) => onChange(event.target.value)}
        />
        {value ? (
          <button
            type="button"
            className="btn btn-quiet btn-sm pub-search-clear"
            onClick={() => onChange("")}
          >
            <X size={16} aria-hidden="true" />
            <span className="sr-only">Axtarışı təmizlə</span>
          </button>
        ) : null}
      </div>
    </form>
  );
}

/* ---------- the list page ---------- */

export function PublicList({ kind }: { kind: PublicKind }) {
  const copy = KIND[kind];
  const [term, setTerm] = useState("");
  const [q, setQ] = useState("");
  useEffect(() => {
    const timer = window.setTimeout(() => setQ(term.trim()), 320);
    return () => window.clearTimeout(timer);
  }, [term]);

  const query = useInfiniteQuery({
    queryKey: ["public-list", kind, q],
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams({
        limit: String(PAGE),
        offset: String(pageParam),
      });
      if (q) params.set("q", q);
      return api<Paginated<PublicItem>>(`/public/${kind}/?${params}`);
    },
    initialPageParam: 0,
    getNextPageParam: (last) => {
      const next = last.meta.offset + last.meta.limit;
      return next < last.meta.total ? next : undefined;
    },
    placeholderData: keepPreviousData,
  });

  const items = useMemo(
    () => query.data?.pages.flatMap((page) => page.data) ?? [],
    [query.data],
  );
  const total = query.data?.pages[0]?.meta.total ?? 0;
  const searching = q !== "";
  const showSearch = term !== "" || searching || total >= 6;

  let body: React.ReactNode;
  if (query.error) {
    body = <PageError error={query.error} onRetry={() => void query.refetch()} />;
  } else if (query.isPending) {
    body = <LoadingRows rows={4} />;
  } else if (!items.length && searching) {
    body = (
      <Empty
        title={`«${q}» üzrə heç nə tapılmadı`}
        action={
          <button type="button" className="btn" onClick={() => setTerm("")}>
            Axtarışı təmizlə
          </button>
        }
      >
        Başqa söz yoxlayın və ya bütün siyahıya qayıdın.
      </Empty>
    );
  } else if (!items.length) {
    body = (
      <Empty
        title={copy.emptyTitle}
        action={
          <Link className="btn" href={copy.emptyHref}>
            {copy.emptyAction} <ArrowRight size={18} aria-hidden="true" />
          </Link>
        }
      >
        {copy.emptyText}
      </Empty>
    );
  } else if (searching) {
    body = (
      <section className="pub-section" aria-labelledby={`${kind}-results`}>
        <div className="pub-ledger-head">
          <h2 id={`${kind}-results`}>Axtarış nəticələri</h2>
          <span className="pub-count num" aria-live="polite">
            {total} nəticə
          </span>
        </div>
        <ul className="ledger">
          {items.map((item) => (
            <PublicRow key={item.id} kind={kind} item={item} />
          ))}
        </ul>
      </section>
    );
  } else if (kind === "events") {
    body = <EventsBody items={items} />;
  } else {
    body = <Editorial kind={kind} items={items} />;
  }

  return (
    <>
      <PublicHeader />
      <main id="main">
        <PageHead
          title={copy.title}
          lead={copy.lead}
          aside={
            showSearch ? (
              <SearchBox kind={kind} value={term} onChange={setTerm} />
            ) : undefined
          }
        />
        <Band id={`${kind}-head`} className="pub-band" />
        <div className="wrap pub-body" aria-busy={query.isFetching}>
          {body}
          {query.hasNextPage ? (
            <div className="pub-more">
              <button
                type="button"
                className="btn"
                disabled={query.isFetchingNextPage}
                onClick={() => void query.fetchNextPage()}
              >
                {query.isFetchingNextPage ? "Yüklənir…" : "Daha çox göstər"}
              </button>
              <span className="pub-count num">
                {items.length} / {total}
              </span>
            </div>
          ) : null}
        </div>
      </main>
      <PublicFooter />
    </>
  );
}
