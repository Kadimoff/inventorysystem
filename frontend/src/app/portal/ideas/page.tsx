"use client";
import { FormEvent, useState } from "react";
import { Lightbulb, Plus, Send } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Idea, Paginated, Team } from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { PageError, Status } from "@/components/status";
export default function Ideas() {
  const [modal, setModal] = useState(false);
  const qc = useQueryClient();
  const ideas = useQuery({
    queryKey: ["ideas"],
    queryFn: () => api<Paginated<Idea>>("/ideas/"),
  });
  const teams = useQuery({
    queryKey: ["teams"],
    queryFn: () => api<Paginated<Team>>("/teams/?limit=100"),
  });
  const create = useMutation({
    mutationFn: (body: object) =>
      api("/ideas/", { method: "POST", body: JSON.stringify(body) }),
    onSuccess: () => {
      setModal(false);
      void qc.invalidateQueries({ queryKey: ["ideas"] });
    },
  });
  const submitIdea = useMutation({
    mutationFn: (id: number) =>
      api(`/ideas/${id}/submit/`, { method: "POST", body: "{}" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["ideas"] }),
  });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    create.mutate(Object.fromEntries(new FormData(e.currentTarget)));
  }
  return (
    <>
      <PortalTop title="İdeyalar">
        <p className="page-copy">
          Problemi, həll yanaşmasını və dəyər təklifini sistemli qaralama kimi
          inkişaf etdirin.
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
          Yeni ideya
        </button>
      </div>
      {ideas.error ? (
        <PageError error={ideas.error} />
      ) : (
        <div className="grid grid-3">
          {ideas.data?.data.map((i) => (
            <article className="card panel" key={i.id}>
              <div className="panel-head">
                <div className="icon-box">
                  <Lightbulb />
                </div>
                <Status value={i.status} />
              </div>
              <h3>{i.title}</h3>
              <p>{i.description || i.problem}</p>
              <small className="muted">
                {i.team?.name || "Şəxsi ideya"} · bal {i.score}
              </small>
              {i.status === "DRAFT" && (
                <button
                  className="btn btn-green"
                  style={{ marginTop: 16 }}
                  onClick={() => submitIdea.mutate(i.id)}
                >
                  <Send size={16} />
                  Təqdim et
                </button>
              )}
            </article>
          ))}
        </div>
      )}
      {modal && (
        <div className="modal-backdrop">
          <form className="modal form-grid" onSubmit={submit}>
            <div className="panel-head">
              <h2>İdeya qaralaması</h2>
              <button
                className="btn"
                type="button"
                onClick={() => setModal(false)}
              >
                Bağla
              </button>
            </div>
            <div className="field">
              <label>Başlıq</label>
              <input className="input" name="title" required />
            </div>
            <div className="field">
              <label>Komanda</label>
              <select className="input" name="team_id">
                <option value="">Şəxsi</option>
                {teams.data?.data
                  .filter((t) => t.is_member)
                  .map((t) => (
                    <option value={t.id} key={t.id}>
                      {t.name}
                    </option>
                  ))}
              </select>
            </div>
            <div className="field">
              <label>Qısa təsvir</label>
              <textarea className="input" name="description" />
            </div>
            <div className="field">
              <label>Problem</label>
              <textarea className="input" name="problem" required />
            </div>
            <div className="field">
              <label>Həll</label>
              <textarea className="input" name="solution" required />
            </div>
            <div className="field">
              <label>Hədəf auditoriya</label>
              <input className="input" name="target_audience" />
            </div>
            <div className="field">
              <label>Dəyər təklifi</label>
              <textarea className="input" name="value_proposition" />
            </div>
            <div className="field">
              <label>Teqlər</label>
              <input className="input" name="tags" />
            </div>
            {create.error && (
              <div className="error">{create.error.message}</div>
            )}
            <button className="btn btn-primary">Qaralamanı saxla</button>
          </form>
        </div>
      )}
    </>
  );
}
