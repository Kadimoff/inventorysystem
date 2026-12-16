"use client";

import Link from "next/link";
import { FormEvent, Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Plus } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Paginated, Team, TeamRequest } from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { LoadingRows, PageError, Status } from "@/components/status";
import { KnotTrack } from "@/components/ui/knot-track";
import { Goel } from "@/components/ui/motif";
import { RemoteImage } from "@/components/remote-image";
import { formatShortDate } from "@/lib/format";
import {
  apiFieldErrors,
  describedBy,
  Field,
  FormError,
  Notice,
  Section,
} from "../_parts/ui";
import { useApproved } from "../_parts/queries";

export default function TeamsPage() {
  return (
    <Suspense
      fallback={
        <div className="portal-page">
          <LoadingRows rows={4} />
        </div>
      }
    >
      <Teams />
    </Suspense>
  );
}

function TeamMark({ team }: { team: Pick<Team, "id" | "name" | "logo_url"> }) {
  return (
    <span className="mark">
      {team.logo_url ? (
        <RemoteImage src={team.logo_url} alt="" />
      ) : (
        <Goel seed={`team-${team.id}-${team.name}`} k={4} />
      )}
    </span>
  );
}

function TeamTable({ teams }: { teams: Team[] }) {
  return (
    <ul className="ledger team-table">
      {teams.map((team) => (
        <li key={team.id}>
          <Link className="ledger-row" href={`/portal/teams/${team.id}`}>
            <TeamMark team={team} />
            <span>
              <span className="row-title">{team.name}</span>
              {team.tagline ? <span className="row-sub">{team.tagline}</span> : null}
              <span className="row-sub">
                {[team.category, team.industry, team.development_stage]
                  .filter(Boolean)
                  .join(" · ") || "Məlumat əlavə edilməyib"}
              </span>
            </span>
            <span className="member-count">{team.member_count} üzv</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function Teams() {
  const approved = useApproved();
  const params = useSearchParams();
  const qc = useQueryClient();
  const [formOpen, setFormOpen] = useState(params.get("request") === "1");
  const [sent, setSent] = useState("");
  const teams = useQuery({
    enabled: approved,
    queryKey: ["teams", "all"],
    queryFn: () => api<Paginated<Team>>("/teams/?limit=100"),
  });
  const requests = useQuery({
    enabled: approved,
    queryKey: ["team-requests"],
    queryFn: () => api<Paginated<TeamRequest>>("/me/team-requests/?limit=100"),
  });
  const create = useMutation({
    mutationFn: (body: Record<string, string>) =>
      api<{ data: { id: number; status: string } }>("/me/team-requests/", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: (_result, body) => {
      setFormOpen(false);
      setSent(body.name);
      void qc.invalidateQueries({ queryKey: ["team-requests"] });
    },
  });
  const errors = apiFieldErrors(create.error);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    create.mutate({
      name: String(data.get("name") || "").trim(),
      startup_names: String(data.get("startup_names") || "").trim(),
      description: String(data.get("description") || "").trim(),
    });
  }

  const rows = teams.data?.data ?? [];
  const mine = rows.filter((team) => team.is_member);
  const others = rows.filter((team) => !team.is_member);
  const myRequests = requests.data?.data ?? [];

  return (
    <div className="portal-page">
      <PortalTop
        title="Komandalar"
        actions={
          formOpen ? null : (
            <button
              type="button"
              className="btn btn-primary"
              aria-expanded={formOpen}
              aria-controls="team-request"
              onClick={() => {
                setFormOpen(true);
                setSent("");
              }}
            >
              <Plus size={18} aria-hidden="true" />
              Komanda sorğusu
            </button>
          )
        }
      >
        Universitetin startap komandaları. Komandanız hələ yoxdursa, ofisə yeni
        komanda sorğusu göndərin.
      </PortalTop>

      {sent ? (
        <Notice tone="done" title="Komanda sorğusu göndərildi" live>
          “{sent}” üçün sorğunuz ofisə çatdı. Təsdiqlənəndən sonra komanda
          yaradılacaq və bildiriş alacaqsınız.
        </Notice>
      ) : null}

      {formOpen ? (
        <Section id="team-request" title="Yeni komanda sorğusu" className="p-reveal">
          <form className="form form-narrow" onSubmit={submit} noValidate>
            <Field id="team-name" label="Komandanın adı" error={errors.name}>
              <input
                id="team-name"
                name="name"
                className="input"
                required
                maxLength={120}
                autoFocus
                aria-invalid={errors.name ? true : undefined}
                aria-describedby={describedBy("team-name", false, errors.name)}
              />
            </Field>
            <Field
              id="team-startups"
              label="Startap adı"
              optional
              hint="Bir neçə ad varsa, vergüllə ayırın."
            >
              <input
                id="team-startups"
                name="startup_names"
                className="input"
                maxLength={255}
                aria-describedby="team-startups-hint"
              />
            </Field>
            <Field
              id="team-description"
              label="Komanda haqqında"
              hint="Nə üzərində işlədiyinizi və komandada kimlərin olduğunu yazın."
              error={errors.description}
            >
              <textarea
                id="team-description"
                name="description"
                className="textarea"
                rows={5}
                required
                aria-describedby={describedBy("team-description", true, errors.description)}
              />
            </Field>
            {create.isError && !Object.keys(errors).length ? (
              <FormError error={create.error} />
            ) : null}
            <div className="step-actions">
              <button type="submit" className="btn btn-primary" disabled={create.isPending}>
                {create.isPending ? "Göndərilir…" : "Sorğunu göndər"}
              </button>
              <button
                type="button"
                className="btn btn-quiet"
                onClick={() => {
                  setFormOpen(false);
                  create.reset();
                }}
              >
                Ləğv et
              </button>
            </div>
          </form>
        </Section>
      ) : null}

      {teams.isPending ? (
        <LoadingRows rows={3} />
      ) : teams.error ? (
        <PageError error={teams.error} onRetry={() => void teams.refetch()} />
      ) : (
        <Section id="mine" title="Mənim komandalarım" count={mine.length}>
          {mine.length ? (
            <TeamTable teams={mine} />
          ) : (
            <p className="p-calm">
              Hələ heç bir komandanın üzvü deyilsiniz. Yeni komanda yaratmaq
              üçün ofisə komanda sorğusu göndərin.
            </p>
          )}
        </Section>
      )}

      {myRequests.length ? (
        <Section id="requests" title="Komanda sorğularım" count={myRequests.length}>
          <div className="treq-table">
            <div className="ledger-head" aria-hidden="true">
              <span>Komanda</span>
              <span>Mərhələ</span>
              <span>Status</span>
              <span className="t-end">Göndərilib</span>
            </div>
            <ul className="ledger">
              {myRequests.map((row) => (
                <li className="ledger-row" key={row.id}>
                  <span className="c-title">
                    <span className="row-title">{row.name}</span>
                    {row.description ? (
                      <span className="row-sub clamp-2">{row.description}</span>
                    ) : null}
                    {row.review_note ? (
                      <span className="row-sub">
                        <strong>Ofisin qeydi:</strong> {row.review_note}
                      </span>
                    ) : null}
                  </span>
                  <span className="c-track">
                    <KnotTrack status={row.status} compact label="Sorğunun mərhələləri" />
                  </span>
                  <span className="c-status">
                    <Status value={row.status} />
                  </span>
                  <span className="c-date row-date">
                    <span className="sr-only">Göndərilib: </span>
                    {formatShortDate(row.created_at)}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </Section>
      ) : null}

      {teams.data ? (
        <Section id="others" title="Digər komandalar" count={others.length}>
          {others.length ? (
            <TeamTable teams={others} />
          ) : (
            <p className="p-calm">Başqa aktiv komanda yoxdur.</p>
          )}
        </Section>
      ) : null}
    </div>
  );
}
