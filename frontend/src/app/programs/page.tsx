"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { CalendarDays, MapPin } from "lucide-react";
import { PublicHeader, PublicFooter } from "@/components/public-header";
import { PageError, Status } from "@/components/status";
import { api } from "@/lib/api";
import type { Paginated, Program } from "@/lib/types";
import { RemoteImage } from "@/components/remote-image";
export default function Programs() {
  const { data, error } = useQuery({
    queryKey: ["public-programs"],
    queryFn: () => api<Paginated<Program>>("/public/programs/"),
  });
  return (
    <>
      <PublicHeader />
      <main className="container section">
        <div className="section-head">
          <div>
            <span className="eyebrow">İnkubasiya</span>
            <h1>Proqramlar</h1>
            <p className="page-copy">
              İdeyanızın mərhələsinə uyğun proqramı seçin və tələbə kabinetindən
              müraciət edin.
            </p>
          </div>
        </div>
        {error ? (
          <PageError error={error} />
        ) : (
          <div className="grid grid-3">
            {data?.data.map((p) => (
              <Link className="card" href={`/programs/${p.slug}`} key={p.id}>
                {p.cover_url ? (
                  <div className="media">
                    <RemoteImage src={p.cover_url} alt="" />
                  </div>
                ) : (
                  <div className="media">Innovation Hub</div>
                )}
                <div className="card-body">
                  <Status value={p.status} />
                  <h3>{p.name}</h3>
                  <p>{p.summary}</p>
                  <small className="muted">
                    <CalendarDays size={14} />{" "}
                    {p.application_deadline
                      ? new Date(p.application_deadline).toLocaleDateString(
                          "az-AZ",
                        )
                      : "Açıq tarix"}{" "}
                    · <MapPin size={14} /> {p.location || p.format}
                  </small>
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
