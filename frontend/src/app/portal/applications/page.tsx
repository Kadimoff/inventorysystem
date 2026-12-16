"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Plus } from "lucide-react";
import { PortalTop } from "@/components/portal-shell";
import { Empty, LoadingRows, PageError } from "@/components/status";
import type { StudentApplication } from "@/lib/types";
import { APP_ACTIVE, APP_DECIDED, useStudentApplications } from "../_parts/queries";
import { ApplicationTable } from "../_parts/application-table";

type TabKey = "all" | "active" | "decided" | "draft";

const TABS: Array<{ key: TabKey; label: string; match: (a: StudentApplication) => boolean }> = [
  { key: "all", label: "Hamısı", match: () => true },
  { key: "active", label: "Aktiv", match: (a) => APP_ACTIVE.includes(a.status) },
  { key: "decided", label: "Qərar verilib", match: (a) => APP_DECIDED.includes(a.status) },
  { key: "draft", label: "Qaralama", match: (a) => a.status === "draft" },
];

const EMPTY_TAB: Record<TabKey, string> = {
  all: "",
  active: "Hazırda ofisdə baxılan müraciətiniz yoxdur.",
  decided: "Hələ heç bir müraciətinizə qərar verilməyib.",
  draft: "Göndərilməmiş qaralamanız yoxdur.",
};

export default function ApplicationsPage() {
  const query = useStudentApplications();
  const [tab, setTab] = useState<TabKey>("all");
  const rows = useMemo(() => query.data?.data ?? [], [query.data]);
  const counts = useMemo(
    () =>
      Object.fromEntries(
        TABS.map((item) => [item.key, rows.filter(item.match).length]),
      ) as Record<TabKey, number>,
    [rows],
  );
  const current = TABS.find((item) => item.key === tab) ?? TABS[0];
  const visible = rows.filter(current.match);
  const total = query.data?.meta.total ?? 0;

  const newButton = (
    <Link className="btn btn-primary" href="/portal/applications/new">
      <Plus size={18} aria-hidden="true" />
      Yeni müraciət
    </Link>
  );

  return (
    <div className="portal-page">
      <PortalTop title="Müraciətlər" actions={rows.length ? newButton : null}>
        Ofisə göndərdiyiniz hər müraciət nömrə alır; cavab və status dəyişikliyi
        burada görünür.
      </PortalTop>

      {query.isPending ? (
        <LoadingRows rows={4} />
      ) : query.error ? (
        <PageError error={query.error} onRetry={() => void query.refetch()} />
      ) : !rows.length ? (
        <Empty
          title="Hələ müraciətiniz yoxdur"
          action={newButton}
        >
          Startap dəstəyi, patent, laboratoriya, mentorluq və ya sənəd üçün
          müraciət yaradın. Göndərdikdən sonra ofisin cavabını burada
          izləyəcəksiniz.
        </Empty>
      ) : (
        <div className="stack" style={{ "--gap": "20px" } as React.CSSProperties}>
          <div className="tabs" role="tablist" aria-label="Müraciətləri süz">
            {TABS.map((item) => (
              <button
                key={item.key}
                type="button"
                role="tab"
                id={`tab-${item.key}`}
                aria-controls="applications-panel"
                aria-selected={tab === item.key}
                className="tab"
                onClick={() => setTab(item.key)}
              >
                {item.label}
                <span className="tab-count">{counts[item.key]}</span>
              </button>
            ))}
          </div>

          <div
            id="applications-panel"
            role="tabpanel"
            aria-labelledby={`tab-${tab}`}
          >
            {visible.length ? (
              <ApplicationTable rows={visible} />
            ) : (
              <p className="p-calm">{EMPTY_TAB[tab]}</p>
            )}
            {total > rows.length ? (
              <p className="faint" style={{ marginTop: 12 }}>
                Son {rows.length} müraciət göstərilir (cəmi {total}).
              </p>
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
}
