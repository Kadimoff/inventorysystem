"use client";
import { FormEvent } from "react";
import { useParams, useRouter } from "next/navigation";
import { FileCheck2, Send, Trash2, UploadCloud } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, downloadFile } from "@/lib/api";
import type { Application } from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { PageError, Status } from "@/components/status";
export default function ApplicationDetail() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const query = useQuery({
    queryKey: ["application", id],
    queryFn: () =>
      api<{ data: Application }>(`/me/program-applications/${id}/`),
  });
  const save = useMutation({
    mutationFn: (fd: FormData) =>
      api<{ data: Application }>(`/me/program-applications/${id}/`, {
        method: "PATCH",
        body: fd,
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["application", id] });
      void qc.invalidateQueries({ queryKey: ["applications"] });
    },
  });
  const submit = useMutation({
    mutationFn: () =>
      api(`/me/program-applications/${id}/submit/`, {
        method: "POST",
        body: "{}",
      }),
    onSuccess: () =>
      void qc.invalidateQueries({ queryKey: ["application", id] }),
  });
  const withdraw = useMutation({
    mutationFn: () =>
      api(`/me/program-applications/${id}/withdraw/`, {
        method: "POST",
        body: "{}",
      }),
    onSuccess: () => router.push("/portal/programs"),
  });
  function onSave(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    save.mutate(new FormData(e.currentTarget));
  }
  const a = query.data?.data;
  return (
    <>
      <PortalTop title={a?.program.name || "Müraciət"}>
        <p className="page-copy">
          Məlumatlar qaralama mərhələsində istənilən vaxt yenilənə bilər.
        </p>
      </PortalTop>
      {query.error ? (
        <PageError error={query.error} />
      ) : (
        a && (
          <div className="split">
            <form className="card panel form-grid" onSubmit={onSave}>
              <div className="panel-head">
                <h2>Müraciət məlumatları</h2>
                <Status value={a.status} />
              </div>
              <div className="field">
                <label>Motivasiya</label>
                <textarea
                  className="input"
                  name="motivation"
                  defaultValue={a.motivation}
                  disabled={a.status !== "DRAFT"}
                />
              </div>
              <div className="field">
                <label>İcraçı xülasəsi *</label>
                <textarea
                  className="input"
                  name="executive_summary"
                  defaultValue={a.executive_summary}
                  disabled={a.status !== "DRAFT"}
                />
              </div>
              <div className="field">
                <label>Video linki</label>
                <input
                  className="input"
                  type="url"
                  name="video_url"
                  defaultValue={a.video_url}
                  disabled={a.status !== "DRAFT"}
                />
              </div>
              <div className="field">
                <label>Biznes plan — PDF, maksimum 10 MB *</label>
                <div className="upload">
                  <UploadCloud />
                  <input
                    type="file"
                    name="business_plan"
                    accept="application/pdf"
                    disabled={a.status !== "DRAFT"}
                  />
                  {a.has_business_plan && (
                    <div className="badge badge-green">
                      <FileCheck2 size={14} />
                      Yüklənib
                    </div>
                  )}
                </div>
              </div>
              <div className="field">
                <label>Pitch deck — PDF/PPTX, maksimum 25 MB *</label>
                <div className="upload">
                  <UploadCloud />
                  <input
                    type="file"
                    name="pitch_deck"
                    accept="application/pdf,application/vnd.openxmlformats-officedocument.presentationml.presentation"
                    disabled={a.status !== "DRAFT"}
                  />
                  {a.has_pitch_deck && (
                    <div className="badge badge-green">
                      <FileCheck2 size={14} />
                      Yüklənib
                    </div>
                  )}
                </div>
              </div>
              {save.error && <div className="error">{save.error.message}</div>}
              {save.isSuccess && (
                <div className="toast">Qaralama saxlanıldı.</div>
              )}
              {a.status === "DRAFT" && (
                <button className="btn btn-primary" disabled={save.isPending}>
                  Qaralamanı saxla
                </button>
              )}
            </form>
            <aside className="card panel">
              <h2>Növbəti addım</h2>
              <p>
                Əvvəl qaralamanı saxlayın. Xülasə və hər iki sənəd hazır olduqda
                müraciəti təqdim edin.
              </p>
              {a.has_business_plan && (
                <button
                  className="btn"
                  onClick={() =>
                    void downloadFile(
                      `/me/program-applications/${a.id}/files/business_plan/`,
                      `business-plan-${a.id}.pdf`,
                    )
                  }
                >
                  Biznes planı endir
                </button>
              )}
              {a.has_pitch_deck && (
                <button
                  className="btn"
                  style={{ marginTop: 10 }}
                  onClick={() =>
                    void downloadFile(
                      `/me/program-applications/${a.id}/files/pitch_deck/`,
                      `pitch-deck-${a.id}`,
                    )
                  }
                >
                  Pitch deck-i endir
                </button>
              )}
              {a.admin_note && (
                <div className="card panel">
                  <strong>Root qeydi</strong>
                  <p>{a.admin_note}</p>
                </div>
              )}
              {submit.error && <p className="error">{submit.error.message}</p>}
              {a.status === "DRAFT" && (
                <button
                  className="btn btn-green"
                  style={{ width: "100%", marginTop: 14 }}
                  onClick={() => submit.mutate()}
                  disabled={submit.isPending}
                >
                  <Send />
                  Müraciəti təqdim et
                </button>
              )}
              {["DRAFT", "PENDING"].includes(a.status) && (
                <button
                  className="btn btn-danger"
                  style={{ width: "100%", marginTop: 10 }}
                  onClick={() => withdraw.mutate()}
                >
                  <Trash2 />
                  Geri çək
                </button>
              )}
            </aside>
          </div>
        )
      )}
    </>
  );
}
