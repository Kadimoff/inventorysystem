"use client";

import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowRight, Send } from "lucide-react";
import { PublicFooter, PublicHeader } from "@/components/public-header";
import { PageHead } from "@/components/public-list";
import { LoadingRows, PageError } from "@/components/status";
import { Field, FormError, Notice } from "@/app/portal/_parts/ui";
import { reservationsApi, type Center } from "@/lib/reservations";
import "@/styles/reserve.css";

export function ReserveLanding() {
  const centers = useQuery({
    queryKey: ["reservation-centers"],
    queryFn: reservationsApi.centers,
  });
  return (
    <>
      <PublicHeader />
      <main id="main">
        <PageHead
          title="Məkan və avadanlıq rezervasiyası"
          lead="Layihəniz üçün cihaz, iş zonası və ya material lazımdırsa, məkanı seçin və müraciət edin. Hesab tələb olunmur: e-poçtunuzu kodla təsdiqləyirsiniz, nəticə və izləmə linki e-poçtunuza gəlir."
        />
        <div className="wrap rz-page">
          {centers.isPending ? (
            <LoadingRows rows={3} />
          ) : centers.error ? (
            <PageError
              error={centers.error}
              onRetry={() => void centers.refetch()}
            />
          ) : (
            <section className="rz-centers" aria-label="Məkanlar">
              {centers.data.centers.map((center) => (
                <CenterCard key={center.slug} center={center} />
              ))}
            </section>
          )}
          <ul className="rz-hint-grid" aria-label="Necə işləyir">
            <li>
              <strong>1. Müraciət</strong>
              <span>
                Fərdi və ya komanda kimi; cihaz, zona, material və üstün
                tutduğunuz vaxtı seçin.
              </span>
            </li>
            <li>
              <strong>2. Baxış</strong>
              <span>
                TTO koordinatoru yoxlayır, lazım olsa əlavə məlumat istəyir.
              </span>
            </li>
            <li>
              <strong>3. Təsdiq</strong>
              <span>
                Təsdiqlənmiş tarix və saat e-poçtunuza yazılır, link ilə izləyirsiniz.
              </span>
            </li>
          </ul>
          <ResendLink />
        </div>
      </main>
      <PublicFooter />
    </>
  );
}

function CenterCard({ center }: { center: Center }) {
  const place = [center.address, center.room].filter(Boolean).join(", ");
  return (
    <article className="rz-center" aria-labelledby={`center-${center.slug}`}>
      <h2 id={`center-${center.slug}`}>{center.name}</h2>
      {center.description ? <p>{center.description}</p> : null}
      {place || center.working_hours || center.contact_email ? (
        <dl className="facts">
          {place ? (
            <>
              <dt>Ünvan</dt>
              <dd>{place}</dd>
            </>
          ) : null}
          {center.working_hours ? (
            <>
              <dt>İş saatları</dt>
              <dd className="long-text">{center.working_hours}</dd>
            </>
          ) : null}
          {center.contact_email ? (
            <>
              <dt>Əlaqə</dt>
              <dd>
                <a href={`mailto:${center.contact_email}`}>
                  {center.contact_email}
                </a>
              </dd>
            </>
          ) : null}
        </dl>
      ) : null}
      <Link className="btn btn-primary" href={`/rezervasiya/${center.slug}`}>
        Müraciət et
        <ArrowRight size={18} aria-hidden="true" />
      </Link>
    </article>
  );
}

function ResendLink() {
  const [email, setEmail] = useState("");
  const [reference, setReference] = useState("");
  const resend = useMutation({
    mutationFn: () => reservationsApi.resend(email.trim(), reference.trim()),
  });
  return (
    <section className="p-section" aria-labelledby="resend-title">
      <div className="p-section-head">
        <h2 id="resend-title">Müraciətimi izləmək istəyirəm</h2>
      </div>
      <p className="faint">
        İzləmə linkini itirmisinizsə, müraciətdəki e-poçtu və nömrəni (məs.
        MRC-2026-00021) yazın, yeni link göndərək.
      </p>
      {resend.isSuccess ? (
        <Notice tone="done" title="Sorğu qəbul olundu" live>
          Məlumatlar uyğundursa, yeni link bir neçə dəqiqəyə e-poçtunuza gələcək.
        </Notice>
      ) : (
        <form
          className="form"
          onSubmit={(event) => {
            event.preventDefault();
            if (email.trim() && reference.trim()) resend.mutate();
          }}
        >
          <div className="form-row">
            <Field id="resend-email" label="E-poçt">
              <input
                id="resend-email"
                className="input"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </Field>
            <Field id="resend-ref" label="Müraciət nömrəsi">
              <input
                id="resend-ref"
                className="input"
                required
                placeholder="MRC-2026-00021"
                value={reference}
                onChange={(event) => setReference(event.target.value.toUpperCase())}
              />
            </Field>
          </div>
          {resend.isError ? <FormError error={resend.error} /> : null}
          <div className="cluster">
            <button
              type="submit"
              className="btn"
              disabled={resend.isPending}
            >
              <Send size={18} aria-hidden="true" />
              {resend.isPending ? "Göndərilir…" : "Linki göndər"}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
