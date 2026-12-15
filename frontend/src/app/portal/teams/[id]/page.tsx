"use client";
import { useParams } from "next/navigation";
import { Boxes, Lightbulb, Users } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Team } from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { PageError, Status } from "@/components/status";
import { RemoteImage } from "@/components/remote-image";
type Member = {
  id: number;
  full_name: string;
  avatar_url: string;
  faculty: string;
  specialty: string;
  role: string;
  responsibilities: string;
  skills: string[];
};
type Device = {
  id: number;
  product_name: string;
  inventory_code: string;
  quantity: number;
  status: string;
  assigned_at: string;
};
type TeamDetail = Omit<Team, "members" | "devices" | "ideas"> & {
  members: Member[];
  devices: Device[];
  ideas: Array<{ id: number; title: string; status: string; score: number }>;
};
export default function TeamPage() {
  const p = useParams<{ id: string }>();
  const { data, error } = useQuery({
    queryKey: ["team", p.id],
    queryFn: () => api<{ data: TeamDetail }>(`/teams/${p.id}/`),
  });
  const team = data?.data;
  return (
    <>
      <PortalTop title={team?.name || "Komanda"}>
        <p className="page-copy">{team?.tagline || team?.description}</p>
      </PortalTop>
      {error ? (
        <PageError error={error} />
      ) : (
        team && (
          <>
            <div className="card panel">
              <div className="grid grid-3">
                <div>
                  <div className="eyebrow">Sahə</div>
                  <h3>{team.industry || "—"}</h3>
                </div>
                <div>
                  <div className="eyebrow">İnkişaf mərhələsi</div>
                  <h3>{team.development_stage || "—"}</h3>
                </div>
                <div>
                  <div className="eyebrow">Kateqoriya</div>
                  <h3>{team.category || "—"}</h3>
                </div>
              </div>
            </div>
            <div className="grid grid-2" style={{ marginTop: 24 }}>
              <section className="card panel">
                <div className="panel-head">
                  <h2>
                    <Users size={22} /> Üzvlər
                  </h2>
                </div>
                {team.members.map((m) => (
                  <div className="list-row" key={m.id}>
                    <div className="avatar">
                      {m.avatar_url ? (
                        <RemoteImage src={m.avatar_url} alt="" />
                      ) : (
                        m.full_name[0]
                      )}
                    </div>
                    <div>
                      <strong>{m.full_name}</strong>
                      <div style={{ color: "var(--blue)" }}>{m.role}</div>
                      <small className="muted">{m.specialty}</small>
                      <div>
                        {m.skills.map((s) => (
                          <span
                            className="badge badge-blue"
                            key={s}
                            style={{ margin: "5px 4px 0 0" }}
                          >
                            {s}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>
                ))}
              </section>
              <section className="card panel">
                <div className="panel-head">
                  <h2>
                    <Boxes size={22} /> Təhvil verilən cihazlar
                  </h2>
                </div>
                {team.devices.length ? (
                  team.devices.map((d) => (
                    <div className="list-row" key={d.id}>
                      <div className="icon-box">
                        <Boxes />
                      </div>
                      <div style={{ flex: 1 }}>
                        <strong>{d.product_name}</strong>
                        <div className="muted">
                          {d.inventory_code} · {d.quantity}
                        </div>
                      </div>
                      <Status value={d.status} />
                    </div>
                  ))
                ) : (
                  <div className="empty">Cihaz təhvili yoxdur.</div>
                )}
              </section>
            </div>
            <section className="card panel" style={{ marginTop: 24 }}>
              <div className="panel-head">
                <h2>
                  <Lightbulb size={22} /> İdeyalar
                </h2>
              </div>
              <div className="grid grid-3">
                {team.ideas.map((i) => (
                  <div className="card panel" key={i.id}>
                    <h3>{i.title}</h3>
                    <Status value={i.status} />
                  </div>
                ))}
              </div>
            </section>
          </>
        )
      )}
    </>
  );
}
