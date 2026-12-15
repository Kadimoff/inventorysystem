"use client";
import Link from "next/link";
import { Bell, CheckCheck } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Notification, Paginated } from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { PageError } from "@/components/status";
export default function Notifications() {
  const qc = useQueryClient();
  const query = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api<Paginated<Notification>>("/notifications/?limit=100"),
  });
  const read = useMutation({
    mutationFn: (id: number) =>
      api(`/notifications/${id}/read/`, { method: "PATCH", body: "{}" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["notifications"] }),
  });
  const all = useMutation({
    mutationFn: () =>
      api("/notifications/read-all/", { method: "POST", body: "{}" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["notifications"] }),
  });
  return (
    <>
      <PortalTop title="Bildirişlər">
        <p className="page-copy">
          Təsdiqlər, müraciət nəticələri və proqram yenilikləri.
        </p>
      </PortalTop>
      <div
        style={{
          display: "flex",
          justifyContent: "flex-end",
          marginBottom: 20,
        }}
      >
        <button className="btn" onClick={() => all.mutate()}>
          <CheckCheck />
          Hamısını oxunmuş et
        </button>
      </div>
      {query.error ? (
        <PageError error={query.error} />
      ) : (
        <section className="card panel">
          <div className="list">
            {query.data?.data.map((n) => (
              <div
                className={`list-row notification ${n.is_read ? "" : "unread"}`}
                key={n.id}
              >
                <div className="icon-box">
                  <Bell />
                </div>
                <div style={{ flex: 1 }}>
                  <strong>{n.title}</strong>
                  <p className="muted" style={{ margin: "5px 0" }}>
                    {n.message}
                  </p>
                  <small className="muted">
                    {new Date(n.created_at).toLocaleString("az-AZ")}
                  </small>
                </div>
                <div style={{ display: "grid", gap: 8 }}>
                  {n.action_url && (
                    <Link className="btn" href={n.action_url}>
                      Aç
                    </Link>
                  )}
                  {!n.is_read && (
                    <button className="btn" onClick={() => read.mutate(n.id)}>
                      Oxundu
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </>
  );
}
