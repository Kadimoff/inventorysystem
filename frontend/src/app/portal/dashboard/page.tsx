"use client";
import Link from "next/link";
import { Bell, Boxes, Lightbulb, Users } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { PortalTop } from "@/components/portal-shell";
import { PageError } from "@/components/status";
type Data = {
  stats: {
    teams: number;
    active_ideas: number;
    unread_notifications: number;
    pending_applications: number;
  };
  recent_activity: Array<{
    id: number;
    type: string;
    title: string;
    message: string;
    action_url: string;
    created_at: string;
  }>;
};
export default function Dashboard() {
  const { data, error } = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<{ data: Data }>("/dashboard/"),
  });
  const d = data?.data;
  const cards = [
    ["Komandalarım", d?.stats.teams || 0, Users, "/portal/teams"],
    ["Aktiv ideyalar", d?.stats.active_ideas || 0, Lightbulb, "/portal/ideas"],
    [
      "Yeni bildirişlər",
      d?.stats.unread_notifications || 0,
      Bell,
      "/portal/notifications",
    ],
  ] as const;
  return (
    <>
      <PortalTop title="İcmal">
        <p className="page-copy">
          Layihə və müraciətlərinizdə baş verən yeniliklər.
        </p>
      </PortalTop>
      {error ? (
        <PageError error={error} />
      ) : (
        <>
          <div className="grid grid-3">
            {cards.map(([label, count, Icon, href]) => (
              <Link className="card stat" href={href} key={label}>
                <span>{label}</span>
                <strong>{count}</strong>
                <Icon size={38} />
              </Link>
            ))}
          </div>
          <div className="grid grid-2" style={{ marginTop: 24 }}>
            <section className="card panel">
              <div className="panel-head">
                <h2>Son fəaliyyət</h2>
                <Link href="/portal/notifications">Hamısı</Link>
              </div>
              <div className="list">
                {d?.recent_activity.length ? (
                  d.recent_activity.map((row) => (
                    <Link
                      className="list-row"
                      href={row.action_url || "/portal/notifications"}
                      key={row.id}
                    >
                      <div className="icon-box">
                        <Bell size={20} />
                      </div>
                      <div>
                        <strong>{row.title}</strong>
                        <div className="muted">{row.message}</div>
                      </div>
                    </Link>
                  ))
                ) : (
                  <div className="empty">Hələ fəaliyyət yoxdur.</div>
                )}
              </div>
            </section>
            <section className="card panel">
              <div className="panel-head">
                <h2>Sürətli əməliyyatlar</h2>
              </div>
              <div className="list">
                <Link className="list-row" href="/portal/ideas?new=1">
                  <div className="icon-box">
                    <Lightbulb />
                  </div>
                  <div>
                    <strong>Yeni ideya</strong>
                    <div className="muted">İdeyanızı qaralama kimi yaradın</div>
                  </div>
                </Link>
                <Link className="list-row" href="/portal/resources">
                  <div className="icon-box">
                    <Boxes />
                  </div>
                  <div>
                    <strong>Məhsul tələb et</strong>
                    <div className="muted">Laboratoriya resurslarına baxın</div>
                  </div>
                </Link>
                <Link className="list-row" href="/portal/teams?request=1">
                  <div className="icon-box">
                    <Users />
                  </div>
                  <div>
                    <strong>Komanda qur</strong>
                    <div className="muted">Root-a komanda sorğusu göndərin</div>
                  </div>
                </Link>
              </div>
            </section>
          </div>
        </>
      )}
    </>
  );
}
