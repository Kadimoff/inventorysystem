"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CalendarDays, ClipboardList } from "lucide-react";
import { api } from "@/lib/api";
import type { Application, Paginated, Program } from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { PageError, Status } from "@/components/status";
import { RemoteImage } from "@/components/remote-image";
export default function Programs() {
  const router = useRouter();
  const programs = useQuery({
    queryKey: ["portal-programs"],
    queryFn: () => api<Paginated<Program>>("/programs/"),
  });
  const apps = useQuery({
    queryKey: ["applications"],
    queryFn: () => api<Paginated<Application>>("/me/program-applications/"),
  });
  const create = useMutation({
    mutationFn: (program_id: number) =>
      api<{ data: Application }>("/me/program-applications/", {
        method: "POST",
        body: JSON.stringify({ program_id }),
      }),
    onSuccess: (r) => router.push(`/portal/programs/applications/${r.data.id}`),
  });
  return (
    <>
      <PortalTop title="Proqramlar">
        <p className="page-copy">
          İnkubasiya imkanlarını araşdırın, müraciətinizi qaralama kimi
          hazırlayın və təqdim edin.
        </p>
      </PortalTop>
      {programs.error ? (
        <PageError error={programs.error} />
      ) : (
        <section>
          <div className="section-head">
            <h2>Aktiv proqramlar</h2>
          </div>
          <div className="grid grid-3">
            {programs.data?.data.map((p) => (
              <article className="card" key={p.id}>
                {p.cover_url ? (
                  <div className="media">
                    <RemoteImage src={p.cover_url} alt="" />
                  </div>
                ) : (
                  <div className="media">
                    <ClipboardList size={50} />
                  </div>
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
                      : "Tarix məhdudiyyəti yoxdur"}
                  </small>
                  {p.own_application_id ? (
                    <Link
                      className="btn"
                      style={{ marginTop: 16 }}
                      href={`/portal/programs/applications/${p.own_application_id}`}
                    >
                      Müraciətə bax
                    </Link>
                  ) : (
                    <button
                      className="btn btn-primary"
                      style={{ marginTop: 16 }}
                      disabled={!p.application_open || create.isPending}
                      onClick={() => create.mutate(p.id)}
                    >
                      Müraciət yarat
                    </button>
                  )}
                </div>
              </article>
            ))}
          </div>
        </section>
      )}
      <section className="section">
        <div className="section-head">
          <h2>Müraciətlərim</h2>
        </div>
        {apps.error ? (
          <PageError error={apps.error} />
        ) : (
          <div className="grid grid-2">
            {apps.data?.data.map((a) => (
              <Link
                className="card panel"
                key={a.id}
                href={`/portal/programs/applications/${a.id}`}
              >
                <div className="panel-head">
                  <strong>{a.program.name}</strong>
                  <Status value={a.status} />
                </div>
                <small className="muted">
                  Son yeniləmə:{" "}
                  {new Date(a.draft_updated_at).toLocaleString("az-AZ")}
                </small>
              </Link>
            ))}
          </div>
        )}
      </section>
    </>
  );
}
