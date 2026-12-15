"use client";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { PublicFooter, PublicHeader } from "./public-header";
import { PageError } from "./status";
import { RemoteImage } from "./remote-image";
type Item = {
  title: string;
  summary: string;
  content: string;
  cover_url: string;
  published_at: string | null;
  event_date: string | null;
  event_location: string;
};
export function PublicDetail({
  kind,
  slug,
}: {
  kind: "news" | "events";
  slug: string;
}) {
  const { data, error } = useQuery({
    queryKey: [kind, slug],
    queryFn: () => api<{ data: Item }>(`/public/${kind}/${slug}/`),
  });
  const item = data?.data;
  return (
    <>
      <PublicHeader />
      <main className="container section">
        {error ? (
          <PageError error={error} />
        ) : (
          item && (
            <article style={{ maxWidth: 900, margin: "auto" }}>
              {item.cover_url && (
                <div
                  className="media"
                  style={{ height: 430, borderRadius: 16 }}
                >
                  <RemoteImage src={item.cover_url} alt="" />
                </div>
              )}
              <div className="eyebrow" style={{ marginTop: 25 }}>
                {kind === "news" ? "Xəbər" : "Tədbir"}
              </div>
              <h1
                style={{ fontSize: "clamp(36px,6vw,65px)", lineHeight: 1.05 }}
              >
                {item.title}
              </h1>
              <p className="page-copy">{item.summary}</p>
              {item.event_location && (
                <p>
                  <strong>Məkan:</strong> {item.event_location}
                </p>
              )}
              <div
                style={{
                  fontSize: 18,
                  lineHeight: 1.8,
                  whiteSpace: "pre-wrap",
                }}
              >
                {item.content}
              </div>
            </article>
          )
        )}
      </main>
      <PublicFooter />
    </>
  );
}
