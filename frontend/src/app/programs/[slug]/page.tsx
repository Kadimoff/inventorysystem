"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { PublicHeader, PublicFooter } from "@/components/public-header";
import { PageError, Status } from "@/components/status";
import { api } from "@/lib/api";
import type { Program } from "@/lib/types";
export default function ProgramDetail() {
  const { slug } = useParams<{ slug: string }>();
  const { data, error } = useQuery({
    queryKey: ["public-program", slug],
    queryFn: () => api<{ data: Program }>(`/public/programs/${slug}/`),
  });
  const p = data?.data;
  return (
    <>
      <PublicHeader />
      <main className="container section">
        {error ? (
          <PageError error={error} />
        ) : (
          p && (
            <>
              <div
                className="hero"
                style={
                  p.cover_url
                    ? {
                        backgroundImage: `linear-gradient(105deg,rgba(5,29,61,.95),rgba(15,73,102,.65)),url(${p.cover_url})`,
                        backgroundSize: "cover",
                        backgroundPosition: "center",
                      }
                    : undefined
                }
              >
                <div className="hero-copy">
                  <Status value={p.status} />
                  <h1>{p.name}</h1>
                  <p>{p.summary}</p>
                  <Link className="btn btn-green" href="/portal/programs">
                    Kabinetdən müraciət et
                  </Link>
                </div>
              </div>
              <div className="split section">
                <article className="card panel">
                  <h2>Proqram haqqında</h2>
                  <p style={{ whiteSpace: "pre-wrap", lineHeight: 1.7 }}>
                    {p.description}
                  </p>
                </article>
                <aside className="card panel">
                  <h3>İştirak şərtləri</h3>
                  <p>
                    {p.eligibility ||
                      "Bütün uyğun tələbələr müraciət edə bilər."}
                  </p>
                  <p>
                    <strong>Format:</strong> {p.format || "—"}
                  </p>
                  <p>
                    <strong>Məkan:</strong> {p.location || "—"}
                  </p>
                </aside>
              </div>
            </>
          )
        )}
      </main>
      <PublicFooter />
    </>
  );
}
