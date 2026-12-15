"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ClipboardCheck } from "lucide-react";
import { api } from "@/lib/api";
import type { Survey } from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { PageError, Status } from "@/components/status";
export default function Surveys() {
  const { data, error } = useQuery({
    queryKey: ["surveys"],
    queryFn: () => api<{ data: Survey[] }>("/surveys/"),
  });
  return (
    <>
      <PortalTop title="Sorğular">
        <p className="page-copy">
          Aktiv proqram və ümumi rəy sorğularını vaxtında cavablandırın.
        </p>
      </PortalTop>
      {error ? (
        <PageError error={error} />
      ) : (
        <div className="grid grid-2">
          {data?.data.map((s) => (
            <Link
              className="card panel"
              href={`/portal/surveys/${s.id}`}
              key={s.id}
            >
              <div className="panel-head">
                <div className="icon-box">
                  <ClipboardCheck />
                </div>
                <Status value={s.completed ? "completed" : "active"} />
              </div>
              <h3>{s.title}</h3>
              <p>{s.description}</p>
              <small className="muted">
                {s.program || "Ümumi"}
                {s.deadline
                  ? ` · ${new Date(s.deadline).toLocaleDateString("az-AZ")}`
                  : ""}
              </small>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
