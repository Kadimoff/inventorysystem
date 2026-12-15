/* eslint-disable react-hooks/set-state-in-effect */
"use client";
import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { Camera, Plus, Trash2 } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, downloadFile } from "@/lib/api";
import type { Profile } from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { PageError } from "@/components/status";
import { useAuth } from "@/components/providers";
import { RemoteImage } from "@/components/remote-image";
type SkillRow = { name: string; level: string };
export default function ProfilePage() {
  const qc = useQueryClient();
  const { reload } = useAuth();
  const query = useQuery({
    queryKey: ["me"],
    queryFn: () => api<{ data: Profile }>("/me/"),
  });
  const [skills, setSkills] = useState<SkillRow[]>([]);
  useEffect(() => {
    if (query.data)
      setSkills(
        query.data.data.skills.map((s) => ({ name: s.name, level: s.level })),
      );
  }, [query.data]);
  const save = useMutation({
    mutationFn: (fd: FormData) => api("/me/", { method: "PATCH", body: fd }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["me"] });
      void reload();
    },
  });
  const saveSkills = useMutation({
    mutationFn: () =>
      api("/me/skills/", { method: "PUT", body: JSON.stringify({ skills }) }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["me"] }),
  });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    save.mutate(new FormData(e.currentTarget));
  }
  const p = query.data?.data;
  return (
    <>
      <PortalTop title="Profil">
        <p className="page-copy">
          Şəxsi məlumatlarınız, bacarıqlarınız və komanda əlaqələriniz.
        </p>
      </PortalTop>
      {query.error ? (
        <PageError error={query.error} />
      ) : (
        p && (
          <div className="split">
            <form className="card panel form-grid" onSubmit={submit}>
              <div className="profile-hero">
                <div className="avatar avatar-large">
                  {p.avatar_url ? (
                    <RemoteImage src={p.avatar_url} alt="Profil" />
                  ) : (
                    p.full_name[0]
                  )}
                </div>
                <div>
                  <h2>{p.full_name}</h2>
                  <p className="muted">{p.student_card_number}</p>
                </div>
              </div>
              <div className="field">
                <label>
                  <Camera size={16} /> Profil şəkli
                </label>
                <input
                  className="input"
                  name="avatar"
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                />
              </div>
              <div className="grid grid-2">
                <div className="field">
                  <label>Email</label>
                  <input className="input" value={p.email} disabled />
                </div>
                <div className="field">
                  <label>Telefon</label>
                  <input
                    className="input"
                    name="phone"
                    defaultValue={p.phone}
                  />
                </div>
                <div className="field">
                  <label>Fakültə</label>
                  <input className="input" value={p.faculty} disabled />
                </div>
                <div className="field">
                  <label>İxtisas / qrup</label>
                  <input
                    className="input"
                    value={`${p.specialty} / ${p.group_number}`}
                    disabled
                  />
                </div>
              </div>
              <div className="field">
                <label>Haqqımda</label>
                <textarea className="input" name="bio" defaultValue={p.bio} />
              </div>
              {save.error && <div className="error">{save.error.message}</div>}
              {save.isSuccess && <div className="toast">Profil yeniləndi.</div>}
              <button className="btn btn-primary">Profili saxla</button>
              <button
                className="btn"
                type="button"
                onClick={() =>
                  void downloadFile("/me/export/pdf/", "telebe-profili.pdf")
                }
              >
                Profili PDF kimi endir
              </button>
              <Link className="btn" href="/portal/account">
                Hesab təhlükəsizliyi
              </Link>
            </form>
            <div style={{ display: "grid", gap: 22, alignContent: "start" }}>
              <section className="card panel">
                <div className="panel-head">
                  <h2>Bacarıqlar</h2>
                  <button
                    className="btn"
                    onClick={() =>
                      setSkills((s) => [
                        ...s,
                        { name: "", level: "INTERMEDIATE" },
                      ])
                    }
                  >
                    <Plus />
                    Əlavə et
                  </button>
                </div>
                <div className="form-grid">
                  {skills.map((s, i) => (
                    <div className="skill-row" key={i}>
                      <input
                        className="input"
                        aria-label="Bacarıq"
                        value={s.name}
                        onChange={(e) =>
                          setSkills((rows) =>
                            rows.map((r, j) =>
                              j === i ? { ...r, name: e.target.value } : r,
                            ),
                          )
                        }
                      />
                      <select
                        className="input"
                        aria-label="Səviyyə"
                        value={s.level}
                        onChange={(e) =>
                          setSkills((rows) =>
                            rows.map((r, j) =>
                              j === i ? { ...r, level: e.target.value } : r,
                            ),
                          )
                        }
                      >
                        <option value="BEGINNER">Başlanğıc</option>
                        <option value="INTERMEDIATE">Orta</option>
                        <option value="ADVANCED">Yüksək</option>
                      </select>
                      <button
                        className="btn btn-danger"
                        aria-label="Sil"
                        onClick={() =>
                          setSkills((rows) => rows.filter((_, j) => j !== i))
                        }
                      >
                        <Trash2 size={16} />
                      </button>
                    </div>
                  ))}
                </div>
                {saveSkills.error && (
                  <p className="error">{saveSkills.error.message}</p>
                )}
                <button
                  className="btn btn-green"
                  style={{ marginTop: 18 }}
                  onClick={() => saveSkills.mutate()}
                >
                  Bacarıqları saxla
                </button>
              </section>
              <section className="card panel">
                <h2>Komandalar</h2>
                {p.teams.map((t) => (
                  <Link
                    className="list-row"
                    href={`/portal/teams/${t.id}`}
                    key={t.id}
                  >
                    <div>
                      <strong>{t.name}</strong>
                      <div className="muted">{t.role || "Üzv"}</div>
                    </div>
                  </Link>
                ))}
              </section>
            </div>
          </div>
        )
      )}
    </>
  );
}
