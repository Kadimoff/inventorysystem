"use client";

import Link from "next/link";
import { CalendarDays, Newspaper } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { PublicFooter, PublicHeader } from "./public-header";
import { PageError } from "./status";
import { RemoteImage } from "./remote-image";

type Item = {
  id: number;
  slug: string;
  title: string;
  summary: string;
  cover_url: string;
  event_date: string | null;
  event_location: string;
};
export function PublicList({ kind }: { kind: "news" | "events" }) {
  const { data, error } = useQuery({
    queryKey: ["public", kind],
    queryFn: () => api<{ data: Item[] }>(`/public/${kind}/`),
  });
  const isEvent = kind === "events";
  return (
    <>
      <PublicHeader />
      <main className="container section">
        <div className="section-head">
          <div>
            <div className="eyebrow">Innovation Hub</div>
            <h1>{isEvent ? "Tədbirlər" : "Xəbərlər"}</h1>
            <p className="page-copy">
              {isEvent
                ? "Görüşlər, təqdimatlar və innovasiya tədbirləri."
                : "Universitet innovasiya ekosistemindən son yeniliklər."}
            </p>
          </div>
        </div>
        {error ? (
          <PageError error={error} />
        ) : (
          <div className="grid grid-3">
            {data?.data.map((item) => (
              <Link
                className="card"
                href={`/${kind}/${item.slug}`}
                key={item.id}
              >
                <div className="media">
                  {item.cover_url ? (
                    <RemoteImage src={item.cover_url} alt="" />
                  ) : isEvent ? (
                    <CalendarDays />
                  ) : (
                    <Newspaper />
                  )}
                </div>
                <div className="card-body">
                  <h3>{item.title}</h3>
                  <p>{item.summary}</p>
                  {isEvent && (
                    <small className="muted">{item.event_location}</small>
                  )}
                </div>
              </Link>
            ))}
          </div>
        )}
      </main>
      <PublicFooter />
    </>
  );
}
