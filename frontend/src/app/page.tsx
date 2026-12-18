"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowRight, ArrowUpRight, CalendarDays, MapPin } from "lucide-react";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/providers";
import { PublicFooter, PublicHeader } from "@/components/public-header";
import { CartoonField, Goel } from "@/components/ui/motif";
import { KnotTrack } from "@/components/ui/knot-track";
import { Empty, LoadingRows, PageError } from "@/components/status";
import { RemoteImage } from "@/components/remote-image";
import {
  dayOfMonth,
  daysUntil,
  deadlineLabel,
  monthShort,
  formatDate,
  formatShortDate,
} from "@/lib/format";
import type { ApplicationCategory, Program, PublicItem } from "@/lib/types";
import "../styles/home.css";

type Bootstrap = {
  spotlight: Spotlight | null;
  news: PublicItem[];
  events: PublicItem[];
  announcements?: PublicItem[];
  programs: Program[];
};

type Spotlight = {
  eyebrow: string;
  title: string;
  summary: string;
  content: string;
  media_url: string;
  link_url: string;
  link_label: string;
};

const FALLBACK_CATEGORIES: ApplicationCategory[] = [
  { value: "startup_support", label: "Startap dəstəyi", description: "" },
  { value: "ip_patent", label: "Əqli mülkiyyət / patent", description: "" },
  { value: "tech_transfer", label: "Texnologiya transferi", description: "" },
  { value: "prototype_lab", label: "Prototip və laboratoriya", description: "" },
  { value: "mentorship", label: "Mentorluq", description: "" },
  { value: "funding", label: "Maliyyələşmə", description: "" },
];

const STATIONS = [
  {
    status: "draft",
    title: "Qaralama",
    text: "Müraciəti yaz, faylları əlavə et. İstədiyin vaxt saxlayıb sonra davam edə bilərsən.",
  },
  {
    status: "submitted",
    title: "Göndərildi",
    text: "Göndərəndə müraciət MRC nömrəsi alır və mətn artıq dəyişmir.",
  },
  {
    status: "in_review",
    title: "Baxılır",
    text: "Ofis əməkdaşı müraciətə baxır. Məlumat çatmasa, düzəliş üçün sənə qaytarır.",
  },
  {
    status: "approved",
    title: "Qərar",
    text: "Qərar səbəbi ilə birlikdə kabinetində və emailində görünür.",
  },
];

function SpotlightLink({ href, label }: { href: string; label: string }) {
  const external = /^https:\/\//i.test(href);
  if (external)
    return (
      <a className="btn btn-primary" href={href} target="_blank" rel="noopener noreferrer">
        {label} <ArrowUpRight size={18} aria-hidden="true" />
        <span className="sr-only"> (yeni pəncərədə açılır)</span>
      </a>
    );
  return (
    <Link className="btn btn-primary" href={href}>
      {label} <ArrowRight size={18} aria-hidden="true" />
    </Link>
  );
}

function SpotlightBlock({ spotlight }: { spotlight: Spotlight }) {
  return (
    <section id="spotlight" className="wrap section-after-band" aria-labelledby="spotlight-title">
      <article className="spotlight">
        <div className="spotlight-copy">
          {spotlight.eyebrow ? (
            <span className="tag" data-tone="live">{spotlight.eyebrow}</span>
          ) : null}
          <h2 id="spotlight-title">{spotlight.title}</h2>
          {spotlight.summary ? <p className="lead">{spotlight.summary}</p> : null}
          {spotlight.content ? <p className="soft long-text">{spotlight.content}</p> : null}
          {spotlight.link_url ? (
            <div className="hero-actions">
              <SpotlightLink href={spotlight.link_url} label={spotlight.link_label || "Ətraflı"} />
            </div>
          ) : null}
        </div>
      </article>
    </section>
  );
}

function openPrograms(programs: Program[]) {
  return programs
    .filter((program) => program.application_open)
    .sort((a, b) => {
      const da = daysUntil(a.application_deadline) ?? 9999;
      const db = daysUntil(b.application_deadline) ?? 9999;
      return da - db;
    });
}

function StartApplication({ categories }: { categories: ApplicationCategory[] }) {
  const router = useRouter();
  const { user } = useAuth();
  const [category, setCategory] = useState(categories[0]?.value || "");
  const approved = user?.account_status === "approved";
  return (
    <form
      className="start-form"
      onSubmit={(event) => {
        event.preventDefault();
        const target = `/portal/applications/new?category=${encodeURIComponent(category)}`;
        if (approved) router.push(target);
        else if (user) router.push("/portal/pending");
        else router.push(`/register?next=${encodeURIComponent(target)}`);
      }}
    >
      <fieldset>
        <legend>Nə üçün müraciət edirsən?</legend>
        <div className="start-options">
          {categories.slice(0, 6).map((item) => (
            <label key={item.value} className="start-option">
              <input
                type="radio"
                name="category"
                value={item.value}
                checked={category === item.value}
                onChange={() => setCategory(item.value)}
              />
              <span>{item.label}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <div className="hero-actions">
        <button className="btn btn-primary btn-lg" type="submit">
          Müraciətə başla <ArrowRight size={18} />
        </button>
        <Link className="btn btn-lg" href="#programs">
          Açıq proqramlar
        </Link>
      </div>
      {!user ? (
        <p className="faint">
          Hesabın varsa, <Link href="/login">daxil ol</Link>. Yeni hesab tələbə
          bileti və universitet emaili ilə açılır.
        </p>
      ) : null}
    </form>
  );
}

function ProgramLedger({ programs }: { programs: Program[] }) {
  if (!programs.length)
    return (
      <Empty title="Hazırda qəbul açıq olan proqram yoxdur">
        Yeni proqram elan ediləndə burada və elanlar bölməsində görünəcək.
        Bu arada startap dəstəyi və ya mentorluq üçün müraciət edə bilərsən.
      </Empty>
    );
  return (
    <ul className="ledger program-ledger">
      {programs.map((program) => {
        const days = daysUntil(program.application_deadline);
        const urgent = days !== null && days >= 0 && days <= 7;
        return (
          <li key={program.id}>
            <Link className="ledger-row" href={`/programs/${program.slug}`}>
              <span className="program-mark" aria-hidden="true">
                <Goel seed={program.slug} k={4} />
              </span>
              <span className="program-main">
                <h3>{program.name}</h3>
                <p>{program.summary || program.description}</p>
                <span className="program-meta faint">
                  {[program.format, program.location].filter(Boolean).join(" · ")}
                </span>
              </span>
              <span className="program-deadline">
                <span className="num deadline-date">
                  {formatShortDate(program.application_deadline, "Müddətsiz")}
                </span>
                <span
                  className="tag"
                  data-tone={urgent ? "turn" : "live"}
                >
                  {deadlineLabel(program.application_deadline)}
                </span>
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

function StoryList({
  items,
  base,
  empty,
  dateOf,
}: {
  items: PublicItem[];
  base: string;
  empty: string;
  dateOf: (item: PublicItem) => string | null | undefined;
}) {
  if (!items.length) return <p className="soft">{empty}</p>;
  return (
    <ul className="ledger story-ledger">
      {items.slice(0, 4).map((item) => (
        <li key={item.id}>
          <Link
            className="ledger-row"
            href={`${base}/${item.slug}`}
            style={{ "--cols": "max-content minmax(0,1fr)" } as React.CSSProperties}
          >
            <span className="ledger-key">{formatShortDate(dateOf(item))}</span>
            <span>
              <h3>{item.title}</h3>
              {item.summary ? <p>{item.summary}</p> : null}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export default function Home() {
  const boot = useQuery({
    queryKey: ["public-bootstrap"],
    queryFn: () => api<{ data: Bootstrap }>("/public/bootstrap/"),
  });
  const categories = useQuery({
    queryKey: ["application-categories"],
    queryFn: () =>
      api<{ data: ApplicationCategory[] }>("/application-categories/"),
    retry: 0,
  });

  const data = boot.data?.data;
  const programs = openPrograms(data?.programs || []);
  const nearest = programs[0];
  const cats = categories.data?.data?.length
    ? categories.data.data
    : FALLBACK_CATEGORIES;
  const announcements = data?.announcements || [];
  const events = data?.events || [];
  const news = data?.news || [];
  const spotlight = data?.spotlight?.title ? data.spotlight : null;

  return (
    <>
      <PublicHeader />
      <main id="main">
        <section className="hero" aria-labelledby="hero-title">
          <div className="hero-copy">
            <h1 id="hero-title">
              Hər şey bir <span className="animated-gradient-text">ideyadan</span> başlayır.
            </h1>
            <p className="lead">
              Startap, patent, prototip və mentorluq üçün müraciətini onlayn
              göndər. Hər müraciət nömrə alır, ofisin cavabını burada
              görürsən.
            </p>
            <StartApplication categories={cats} />
          </div>
          {spotlight?.media_url ? (
            // the current campaign's poster is the first thing seen (user, 2026-12-18)
            <figure className="hero-poster">
              <a href={spotlight.media_url} target="_blank" rel="noopener noreferrer">
                <RemoteImage
                  src={spotlight.media_url}
                  alt={`${spotlight.title}: afişa`}
                  sizes="(max-width: 1024px) 100vw, 40vw"
                  priority
                />
                <span className="sr-only"> (tam ölçüdə, yeni pəncərədə)</span>
              </a>
              <figcaption>
                {spotlight.eyebrow ? <strong>{spotlight.eyebrow}</strong> : null}
                <a href="#spotlight">
                  Ətraflı <ArrowDown size={15} aria-hidden="true" />
                </a>
              </figcaption>
            </figure>
          ) : (
            <figure
              className="medallion-field"
              aria-label={
                programs.length
                  ? `Açıq proqramlar: ${programs.map((program) => program.name).join(", ")}`
                  : "Hazırda açıq proqram yoxdur"
              }
            >
              {boot.isLoading ? null : (
                <CartoonField seeds={programs.map((program) => program.slug)} />
              )}
              <figcaption className="medallion-legend">
                {boot.isLoading ? (
                  <span>Proqramlar yüklənir…</span>
                ) : nearest ? (
                  <>
                    <Link href={`/programs/${nearest.slug}`}>
                      <strong>{nearest.name}</strong>
                    </Link>
                    <span className="num">
                      {deadlineLabel(nearest.application_deadline)}
                    </span>
                  </>
                ) : (
                  <span>Açıq proqram yoxdur</span>
                )}
              </figcaption>
            </figure>
          )}
        </section>

        {spotlight ? <SpotlightBlock spotlight={spotlight} /> : null}

        <section
          id="programs"
          className={`wrap section${spotlight ? "" : " section-after-band"}`}
          aria-labelledby="programs-title"
        >
          <div className="section-head">
            <div>
              <h2 id="programs-title">Qəbulu açıq proqramlar</h2>
              <p>Son tarixi ən yaxın olan yuxarıdadır.</p>
            </div>
            <Link className="link-arrow" href="/programs">
              Bütün proqramlar <ArrowRight size={16} />
            </Link>
          </div>
          {boot.isLoading ? (
            <LoadingRows rows={2} />
          ) : boot.error ? (
            <PageError error={boot.error} onRetry={() => void boot.refetch()} />
          ) : (
            <ProgramLedger programs={programs} />
          )}
        </section>

        <section className="process" aria-labelledby="process-title">
          <div className="wrap section">
            <div className="section-head">
              <div>
                <h2 id="process-title">Müraciətin yolu</h2>
                <p>
                  Hər müraciət dörd mərhələdən keçir. Hansı mərhələdə olduğunu
                  kabinetində görürsən.
                </p>
              </div>
            </div>
            <ol className="stations">
              {STATIONS.map((station, index) => (
                <li key={station.status}>
                  <KnotTrack status={STATIONS[index].status} compact />
                  <h3>{station.title}</h3>
                  <p>{station.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="wrap section" aria-label="Elanlar, xəbərlər və tədbirlər">
          <div className="boards">
            <div className="board">
              <div className="section-head">
                <h2>Elanlar</h2>
                <Link className="link-arrow" href="/announcements">
                  Hamısı <ArrowRight size={16} />
                </Link>
              </div>
              {boot.isLoading ? (
                <LoadingRows rows={2} />
              ) : (
                <StoryList
                  items={announcements}
                  base="/announcements"
                  empty="Hələ elan yoxdur. Qəbul, müsabiqə və son tarixlər burada dərc olunacaq."
                  dateOf={(item) => item.published_at}
                />
              )}
            </div>
            <div className="board">
              <div className="section-head">
                <h2>Tədbirlər</h2>
                <Link className="link-arrow" href="/events">
                  Təqvim <ArrowRight size={16} />
                </Link>
              </div>
              {boot.isLoading ? (
                <LoadingRows rows={2} />
              ) : events.length ? (
                <ul className="ledger story-ledger">
                  {events.slice(0, 4).map((item) => (
                    <li key={item.id}>
                      <Link
                        className="ledger-row event-row"
                        href={`/events/${item.slug}`}
                      >
                        <span className="event-date num">
                          <strong>{dayOfMonth(item.event_date)}</strong>
                          <span>{monthShort(item.event_date)}</span>
                        </span>
                        <span>
                          <h3>{item.title}</h3>
                          <p className="cluster" style={{ "--gap": "12px" } as React.CSSProperties}>
                            {item.event_location ? (
                              <span className="cluster" style={{ "--gap": "4px" } as React.CSSProperties}>
                                <MapPin size={14} aria-hidden="true" />
                                {item.event_location}
                              </span>
                            ) : null}
                            <span className="cluster" style={{ "--gap": "4px" } as React.CSSProperties}>
                              <CalendarDays size={14} aria-hidden="true" />
                              {formatDate(item.event_date)}
                            </span>
                          </p>
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="soft">Yaxın günlərdə tədbir planlaşdırılmayıb.</p>
              )}
            </div>
          </div>
        </section>

        <section className="wrap section news-band" aria-labelledby="news-title">
          <div className="section-head">
            <h2 id="news-title">Xəbərlər</h2>
            <Link className="link-arrow" href="/news">
              Bütün xəbərlər <ArrowRight size={16} />
            </Link>
          </div>
          {boot.isLoading ? (
            <LoadingRows rows={2} />
          ) : news.length ? (
            <div className={`news-lead ${news[0].cover_url ? "" : "news-lead-text"}`}>
              {news[0].cover_url ? (
                <Link
                  className="news-lead-media"
                  href={`/news/${news[0].slug}`}
                  tabIndex={-1}
                  aria-hidden="true"
                >
                  <RemoteImage src={news[0].cover_url} alt="" />
                </Link>
              ) : null}
              <div className="stack">
                <span className="ledger-key">{formatDate(news[0].published_at)}</span>
                <h3 className="title-2">
                  <Link href={`/news/${news[0].slug}`}>{news[0].title}</Link>
                </h3>
                {news[0].summary ? <p className="lead">{news[0].summary}</p> : null}
              </div>
              {news.length > 1 ? (
                <StoryList
                  items={news.slice(1)}
                  base="/news"
                  empty=""
                  dateOf={(item) => item.published_at}
                />
              ) : null}
            </div>
          ) : (
            <p className="soft">Hələ xəbər dərc olunmayıb.</p>
          )}
        </section>

      </main>
      <PublicFooter />
    </>
  );
}
