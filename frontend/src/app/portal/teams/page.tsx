"use client";
import Link from "next/link";
import { FormEvent, Suspense, useState } from "react";
import { Plus, Users } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import type { Paginated, Team } from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { PageError, Status } from "@/components/status";
function TeamsContent() {
  const params = useSearchParams();
  const [modal, setModal] = useState(params.get("request") === "1");
  const qc = useQueryClient();
  const { data, error } = useQuery({
    queryKey: ["teams"],
    queryFn: () => api<Paginated<Team>>("/teams/"),
  });
  const mutation = useMutation({
    mutationFn: (body: object) =>
      api("/me/team-requests/", { method: "POST", body: JSON.stringify(body) }),
    onSuccess: () => {
      setModal(false);
      void qc.invalidateQueries({ queryKey: ["team-requests"] });
    },
  });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    mutation.mutate(Object.fromEntries(new FormData(e.currentTarget)));
  }
  return (
    <>
      <PortalTop title="Komandalar">
        <p className="page-copy">
          Aktiv startap komandalarını və onların resurslarını araşdırın.
        </p>
      </PortalTop>
      <div
        style={{
          display: "flex",
          justifyContent: "flex-end",
          marginBottom: 20,
        }}
      >
        <button className="btn btn-primary" onClick={() => setModal(true)}>
          <Plus />
          Komanda sorğusu
        </button>
      </div>
      {error ? (
        <PageError error={error} />
      ) : (
        <div className="grid grid-3">
          {data?.data.map((team) => (
            <Link
              className="card panel"
              href={`/portal/teams/${team.id}`}
              key={team.id}
            >
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <div
                  className="icon-box"
                  style={{ background: team.color_hex || "var(--sky)" }}
                >
                  <Users />
                </div>
                {team.is_member && <Status value="active" />}
              </div>
              <h3>{team.name}</h3>
              <p>
                {team.tagline ||
                  team.description ||
                  "Komanda haqqında məlumat əlavə edilməyib."}
              </p>
              <small className="muted">
                {team.member_count} üzv · {team.category || team.industry}
              </small>
            </Link>
          ))}
        </div>
      )}
      {modal && (
        <div
          className="modal-backdrop"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setModal(false);
          }}
        >
          <form className="modal form-grid" onSubmit={submit}>
            <div className="panel-head">
              <h2>Yeni komanda sorğusu</h2>
              <button
                type="button"
                className="btn"
                onClick={() => setModal(false)}
              >
                Bağla
              </button>
            </div>
            <div className="field">
              <label>Komanda adı</label>
              <input className="input" name="name" required />
            </div>
            <div className="field">
              <label>Startap adı</label>
              <input className="input" name="startup_names" />
            </div>
            <div className="field">
              <label>Təsvir</label>
              <textarea className="input" name="description" required />
            </div>
            {mutation.error && (
              <div className="error">{mutation.error.message}</div>
            )}
            <button className="btn btn-primary" disabled={mutation.isPending}>
              Sorğunu göndər
            </button>
          </form>
        </div>
      )}
    </>
  );
}

export default function Teams() {
  return (
    <Suspense fallback={<div className="empty">Komandalar yüklənir…</div>}>
      <TeamsContent />
    </Suspense>
  );
}
