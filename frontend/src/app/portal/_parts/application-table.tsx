"use client";

import Link from "next/link";
import { Status } from "@/components/status";
import { KnotTrack } from "@/components/ui/knot-track";
import { formatShortDate } from "@/lib/format";
import type { Application, StudentApplication } from "@/lib/types";

export type RecordRow = {
  key: string;
  href: string;
  reference: string;
  title: string;
  sub: string;
  status: string;
  statusLabel?: string;
  date: string | null;
};

export function fromStudentApplication(row: StudentApplication): RecordRow {
  return {
    key: `mrc-${row.id}`,
    href: `/portal/applications/${row.id}`,
    reference: row.reference,
    title: row.title || "Adsız qaralama",
    sub: row.category_label,
    status: row.status,
    statusLabel: row.status_label,
    date: row.updated_at,
  };
}

export function fromProgramApplication(row: Application): RecordRow {
  return {
    key: `prg-${row.id}`,
    href: `/portal/programs/applications/${row.id}`,
    reference: "Proqram",
    title: row.program.name,
    sub: row.team ? `Komanda: ${row.team.name}` : "İnkubasiya proqramına müraciət",
    status: (row.status || "").toLowerCase(),
    date: row.draft_updated_at || row.submitted_at,
  };
}

/** Records as a ledger: reference, subject, knot track, status, last change. */
export function RecordTable({
  rows,
  dateLabel = "Yenilənib",
}: {
  rows: RecordRow[];
  dateLabel?: string;
}) {
  return (
    <div className="apps-table">
      <div className="ledger-head" aria-hidden="true">
        <span>Nömrə</span>
        <span>Mövzu</span>
        <span>Mərhələ</span>
        <span>Status</span>
        <span className="t-end">{dateLabel}</span>
      </div>
      <ul className="ledger">
        {rows.map((row) => (
          <li key={row.key}>
            <Link className="ledger-row" href={row.href}>
              <span className="c-ref ledger-key">{row.reference}</span>
              <span className="c-title">
                <span className="row-title">{row.title}</span>
                <span className="row-sub">{row.sub}</span>
              </span>
              <span className="c-track">
                <KnotTrack status={row.status} compact />
              </span>
              <span className="c-status">
                <Status value={row.status} label={row.statusLabel} />
              </span>
              <span className="c-date row-date">
                <span className="sr-only">{dateLabel}: </span>
                {formatShortDate(row.date)}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ApplicationTable({ rows }: { rows: StudentApplication[] }) {
  return <RecordTable rows={rows.map(fromStudentApplication)} />;
}
