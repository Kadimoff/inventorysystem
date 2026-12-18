"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { useAuth } from "@/components/providers";
import { AccountBadge, PortalTop } from "@/components/portal-shell";
import { Notice, Section, Stations, type StationState } from "../_parts/ui";

const OPENS: Array<[string, string]> = [
  [
    "Müraciətlər",
    "Startap dəstəyi, patent, laboratoriya, mentorluq və sənəd üçün elektron müraciət; hər biri nömrə alır və cavabı burada görünür.",
  ],
  [
    "Proqramlar",
    "Universitetin inkubasiya proqramlarına qaralama kimi başlanan və son tarixə qədər göndərilən müraciət.",
  ],
  [
    "Komanda və ideya",
    "Komanda sorğusu, ideya qaralamaları və onların validasiya mərhələləri.",
  ],
  [
    "Avadanlıq",
    "Ofisin inventarından cihaz və material sorğusu.",
  ],
];

export default function PendingPage() {
  const { user } = useAuth();
  const status = user?.account_status;
  const rejected = status === "rejected";
  const approved = status === "approved";

  const steps: Array<{ label: string; state: StationState }> = [
    { label: "Email təsdiqləndi", state: "done" },
    {
      label: rejected ? "Ofis rədd etdi" : approved ? "Ofis təsdiqlədi" : "Ofis yoxlayır",
      state: rejected ? "stop" : approved ? "done" : "current",
    },
    { label: "Kabinet açılır", state: approved ? "done" : "todo" },
  ];

  return (
    <div className="portal-page pending">
      <PortalTop
        title={
          rejected
            ? "Qeydiyyat təsdiqlənmədi"
            : approved
              ? "Hesabınız təsdiqlənib"
              : "Hesabınız yoxlanılır"
        }
        actions={<AccountBadge />}
      >
        {user?.full_name ? `${user.full_name}, ` : ""}
        {rejected
          ? "ofis qeydiyyat məlumatlarınızı təsdiq etmədi."
          : approved
            ? "kabinetin bütün bölmələri açıqdır."
            : "emailiniz təsdiqlənib, indi ofis akademik məlumatlarınızı yoxlayır."}
      </PortalTop>

      <div className="track-lg">
        <Stations steps={steps} label="Qeydiyyatın mərhələləri" />
      </div>

      {rejected ? (
        <Notice tone="stop" title="Nə etməli?">
          Məlumatları dəqiqləşdirmək üçün Startap və Texnologiya Transferi Ofisi
          ilə əlaqə saxlayın. Qeydiyyat zamanı göstərdiyiniz tələbə bileti nömrəsini və
          emaili yanınızda saxlayın.
        </Notice>
      ) : approved ? (
        <div>
          <Link className="btn btn-primary" href="/portal/dashboard">
            Kabinetə keç <ArrowRight size={18} aria-hidden="true" />
          </Link>
        </div>
      ) : (
        <div className="stack">
          <p className="soft">
            Yoxlama bitəndə hesabınız açılacaq və bu səhifə əvəzinə kabinet
            görünəcək. Bu müddətdə açıq proqramlar və ofisin xəbərləri ilə
            tanış ola bilərsiniz.
          </p>
          <div className="cluster">
            <Link className="btn" href="/programs">
              Proqramlar
            </Link>
            <Link className="btn btn-quiet" href="/news">
              Xəbərlər
            </Link>
          </div>
        </div>
      )}

      {rejected ? null : (
        <Section id="opens" title={approved ? "Kabinetdə" : "Kabinet açılanda"}>
          <ul className="legend legend-knots">
            {OPENS.map(([label, text]) => (
              <li key={label} data-done={approved}>
                <span className="check-knot" aria-hidden="true" />
                <span>
                  <strong>{label}</strong>
                  <span className="row-sub">{text}</span>
                </span>
              </li>
            ))}
          </ul>
        </Section>
      )}
    </div>
  );
}
