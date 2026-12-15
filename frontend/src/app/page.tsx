"use client";

import Link from "next/link";
import { CalendarDays, Newspaper, Rocket } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { PublicFooter, PublicHeader } from "@/components/public-header";
import { RemoteImage } from "@/components/remote-image";
import type { Program } from "@/lib/types";

type Story = {
  id: number;
  slug: string;
  title: string;
  summary: string;
  cover_url: string;
  event_date: string | null;
  event_location: string;
};
type Bootstrap = {
  spotlight: {
    title: string;
    summary: string;
    content: string;
    media_url: string;
  };
  news: Story[];
  events: Story[];
  programs: Program[];
};

function Media({ src, children }: { src: string; children: React.ReactNode }) {
  return (
    <div className="media">
      {src ? <RemoteImage src={src} alt="" /> : children}
    </div>
  );
}

export default function Home() {
  const { data } = useQuery({
    queryKey: ["public-bootstrap"],
    queryFn: () => api<{ data: Bootstrap }>("/public/bootstrap/"),
  });
  const content = data?.data;
  return (
    <>
      <PublicHeader />
      <main>
        <section
          className="container hero"
          style={
            content?.spotlight.media_url
              ? {
                  backgroundImage: `linear-gradient(105deg,rgba(5,29,61,.94),rgba(15,73,102,.45)),url(${content.spotlight.media_url})`,
                  backgroundSize: "cover",
                  backgroundPosition: "center",
                }
              : {}
          }
        >
          <div className="hero-copy">
            <div className="eyebrow">Innovation Hub</div>
            <h1>{content?.spotlight.title || "İdeyanı gələcəyə çevir"}</h1>
            <p>
              {content?.spotlight.summary ||
                "Tələbə ideyaları, komandalar və innovasiya proqramları üçün vahid məkan."}
            </p>
            <Link href="/programs" className="btn">
              Aktiv proqramlara bax <Rocket size={18} />
            </Link>
          </div>
        </section>
        <section className="container section">
          <div className="section-head">
            <h2>Son xəbərlər</h2>
            <Link href="/news">Hamısına bax →</Link>
          </div>
          <div className="grid grid-2">
            {content?.news.map((item) => (
              <Link className="card" href={`/news/${item.slug}`} key={item.id}>
                <Media src={item.cover_url}>
                  <Newspaper size={48} />
                </Media>
                <div className="card-body">
                  <div className="eyebrow">Xəbər</div>
                  <h3>{item.title}</h3>
                  <p>{item.summary}</p>
                </div>
              </Link>
            ))}
          </div>
        </section>
        <section className="container section">
          <div className="section-head">
            <h2>Yaxın tədbirlər</h2>
            <Link href="/events">Təqvim →</Link>
          </div>
          <div className="grid grid-3">
            {content?.events.map((item) => (
              <Link
                className="card panel"
                href={`/events/${item.slug}`}
                key={item.id}
              >
                <div className="icon-box">
                  <CalendarDays />
                </div>
                <h3>{item.title}</h3>
                <p>{item.event_location}</p>
              </Link>
            ))}
          </div>
        </section>
        <section className="container section">
          <div className="section-head">
            <div>
              <h2>Aktiv inkubasiya proqramları</h2>
              <p className="page-copy">
                İdeyanızın mərhələsinə uyğun proqramı seçin və portal üzərindən
                müraciət edin.
              </p>
            </div>
          </div>
          <div className="grid grid-3">
            {content?.programs.map((item) => (
              <article className="card" key={item.id}>
                <Media src={item.cover_url}>
                  <Rocket size={48} />
                </Media>
                <div className="card-body">
                  <div className="eyebrow">{item.format || "İnkubasiya"}</div>
                  <h3>{item.name}</h3>
                  <p>{item.summary}</p>
                  <Link
                    className="btn btn-primary"
                    href={`/programs/${item.slug}`}
                  >
                    Ətraflı
                  </Link>
                </div>
              </article>
            ))}
          </div>
        </section>
      </main>
      <PublicFooter />
    </>
  );
}
