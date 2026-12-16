"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Team } from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { LoadingRows, PageError, Status } from "@/components/status";
import { Goel } from "@/components/ui/motif";
import { RemoteImage } from "@/components/remote-image";
import { formatShortDate } from "@/lib/format";
import { IdeaTrack } from "../../_parts/idea-track";
import { Section } from "../../_parts/ui";
import { useApproved } from "../../_parts/queries";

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

const DEVICE_STATUS: Record<string, [string, string]> = {
  active: ["İstifadədə", "live"],
  returned: ["Qaytarılıb", "done"],
  partial: ["Qismən qaytarılıb", "live"],
  damaged: ["Zədəli", "stop"],
};

function quantity(value: number) {
  return Number.isInteger(value) ? String(value) : value.toFixed(2).replace(".", ",");
}

export default function TeamPage() {
  const approved = useApproved();
  const { id } = useParams<{ id: string }>();
  const query = useQuery({
    enabled: approved,
    queryKey: ["team", id],
    queryFn: () => api<{ data: TeamDetail }>(`/teams/${id}/`),
  });
  const team = query.data?.data;
  const back = (
    <Link className="btn btn-quiet" href="/portal/teams">
      <ArrowLeft size={18} aria-hidden="true" />
      Komandalar
    </Link>
  );

  if (query.isPending)
    return (
      <div className="portal-page">
        <PortalTop title="Komanda" actions={back} />
        <LoadingRows rows={4} />
      </div>
    );
  if (query.error || !team)
    return (
      <div className="portal-page">
        <PortalTop title="Komanda" actions={back} />
        <PageError error={query.error} onRetry={() => void query.refetch()} />
      </div>
    );

  const facts: Array<[string, string]> = [
    ["Startap", team.startup_names],
    ["Sahə", team.industry],
    ["Mərhələ", team.development_stage],
    ["Kateqoriya", team.category],
    ["Üzvlər", `${team.member_count} nəfər`],
  ].filter(([, value]) => Boolean(value)) as Array<[string, string]>;

  return (
    <div className="portal-page">
      <PortalTop title={team.name} actions={back}>
        {team.tagline || "Startap komandası"}
      </PortalTop>

      <div className="team-id">
        <span className="mark" style={{ "--mark": "112px" } as React.CSSProperties}>
          {team.logo_url ? (
            <RemoteImage src={team.logo_url} alt={`${team.name} loqosu`} />
          ) : (
            <Goel seed={`team-${team.id}-${team.name}`} k={5} title={team.name} />
          )}
        </span>
        <p className="long-text">
          {team.description || "Komanda haqqında təsvir hələ əlavə edilməyib."}
        </p>
      </div>

      <div className="p-split">
        <div className="p-col">
          <Section id="members" title="Üzvlər" count={team.members.length}>
            {team.members.length ? (
              <ul className="ledger member-table">
                {team.members.map((member) => (
                  <li className="ledger-row" key={member.id}>
                    <span className="avatar" aria-hidden="true">
                      {member.avatar_url ? (
                        <RemoteImage src={member.avatar_url} alt="" />
                      ) : (
                        member.full_name.charAt(0).toUpperCase()
                      )}
                    </span>
                    <span>
                      <span className="row-title">
                        {member.full_name}
                        {member.role ? <span className="member-role">{member.role}</span> : null}
                      </span>
                      <span className="row-sub">
                        {[member.specialty, member.faculty].filter(Boolean).join(" · ")}
                      </span>
                      {member.responsibilities ? (
                        <span className="row-sub">{member.responsibilities}</span>
                      ) : null}
                      {member.skills.length ? (
                        <span className="row-sub">
                          <span className="sr-only">Bacarıqlar: </span>
                          {member.skills.join(" · ")}
                        </span>
                      ) : null}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="p-calm">Komandada aktiv üzv yoxdur.</p>
            )}
          </Section>

          <Section id="ideas" title="İdeyalar" count={team.ideas.length}>
            {team.ideas.length ? (
              <div className="idea-table">
                <div className="ledger-head" aria-hidden="true">
                  <span>İdeya</span>
                  <span>Mərhələ</span>
                  <span>Status</span>
                  <span>Bal</span>
                </div>
                <ul className="ledger">
                  {team.ideas.map((idea) => (
                    <li className="ledger-row" key={idea.id}>
                      <span className="c-title row-title">{idea.title}</span>
                      <span className="c-track">
                        <IdeaTrack status={idea.status} />
                      </span>
                      <span className="c-status">
                        <Status value={idea.status} />
                      </span>
                      <span className="c-score row-date">
                        {idea.score} <span className="faint">bal</span>
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <p className="p-calm">
                <span>
                  Komandanın təqdim olunmuş ideyası yoxdur. İdeyanı{" "}
                  <Link href="/portal/ideas?new=1">İdeyalar</Link> bölməsində
                  qaralama kimi yaza bilərsiniz.
                </span>
              </p>
            )}
          </Section>
        </div>

        <aside
          className="p-col p-aside-sticky p-aside-flow"
          aria-label="Komandanın məlumatları"
        >
          <Section id="facts" title="Komanda haqqında" className="p-first">
            <dl className="facts facts-tight">
              {facts.map(([label, value]) => (
                <div key={label} style={{ display: "contents" }}>
                  <dt>{label}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
          </Section>

          <Section id="devices" title="Təhvil verilən cihazlar" count={team.devices.length}>
            {team.devices.length ? (
              <ul className="ledger device-table">
                {team.devices.map((device) => {
                  const [label, tone] = DEVICE_STATUS[device.status?.toLowerCase()] || [
                    device.status,
                    "live",
                  ];
                  return (
                    <li className="ledger-row" key={device.id}>
                      <span>
                        <span className="row-title">{device.product_name}</span>
                        <span className="row-sub">
                          <span className="ref">{device.inventory_code}</span>
                          {[`${quantity(device.quantity)} ədəd`, formatShortDate(device.assigned_at)]
                            .filter(Boolean)
                            .map((part) => ` · ${part}`)
                            .join("")}
                        </span>
                      </span>
                      <span className="tag" data-tone={tone}>
                        {label}
                      </span>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="p-calm">
                <span>
                  Komandaya cihaz təhvil verilməyib. Avadanlıq lazımdırsa,{" "}
                  <Link href="/portal/resources">avadanlıq sorğusu</Link> göndərin.
                </span>
              </p>
            )}
          </Section>
        </aside>
      </div>
    </div>
  );
}
