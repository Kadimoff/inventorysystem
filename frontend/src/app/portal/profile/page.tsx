"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { ArrowRight, Download, Plus, Trash2 } from "lucide-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, downloadFile } from "@/lib/api";
import type { Profile } from "@/lib/types";
import { AccountBadge, PortalTop } from "@/components/portal-shell";
import { LoadingRows, PageError } from "@/components/status";
import { useAuth } from "@/components/providers";
import { RemoteImage } from "@/components/remote-image";
import { FileChip, FilePicker, fileProblem, MB } from "../_parts/files";
import { useMe } from "../_parts/queries";
import {
  apiFieldErrors,
  describedBy,
  errorText,
  Field,
  FormError,
  Section,
} from "../_parts/ui";

const AVATAR_RULE = { extensions: ["jpg", "jpeg", "png", "webp"], maxBytes: 5 * MB };
/* skill levels are UPPERCASE in the API (StudentSkill.Level) */
const LEVELS = [
  ["BEGINNER", "Başlanğıc"],
  ["INTERMEDIATE", "Orta"],
  ["ADVANCED", "Yüksək"],
] as const;

export default function ProfilePage() {
  const me = useMe();
  const [pdfError, setPdfError] = useState("");
  const profile = me.data;

  return (
    <div className="portal-page">
      <PortalTop
        title="Profil"
        actions={
          <>
            <AccountBadge />
            <button
              type="button"
              className="btn"
              onClick={() => {
                setPdfError("");
                downloadFile("/me/export/pdf/", "telebe-profili.pdf").catch((error) =>
                  setPdfError(errorText(error)),
                );
              }}
            >
              <Download size={18} aria-hidden="true" />
              PDF kimi endir
            </button>
          </>
        }
      >
        Ofis müraciətlərinizə baxanda bu məlumatları görür.
      </PortalTop>
      {pdfError ? (
        <p className="field-error" role="alert">
          {pdfError}
        </p>
      ) : null}

      {me.isPending ? (
        <LoadingRows rows={4} />
      ) : me.error || !profile ? (
        <PageError error={me.error} onRetry={() => void me.refetch()} />
      ) : (
        <div className="p-split">
          <div className="p-col">
            <PersonalForm key={profile.id} profile={profile} />
          </div>
          <div className="p-col">
            <SkillsEditor key={profile.id} profile={profile} />
            <Section id="teams" title="Komandalarım" count={profile.teams.length}>
              {profile.teams.length ? (
                <ul className="mini-list">
                  {profile.teams.map((team) => (
                    <li key={team.id}>
                      <Link className="mini-row" href={`/portal/teams/${team.id}`}>
                        <span className="note-knot" aria-hidden="true" />
                        <span>
                          <span className="row-title">{team.name}</span>
                          <span className="row-sub">
                            {team.role || "Üzv"}
                            {team.is_primary ? " · əsas komanda" : ""}
                          </span>
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="p-calm">Hələ komanda üzvü deyilsiniz.</p>
              )}
            </Section>
            <Section id="security" title="Hesab təhlükəsizliyi">
              <p className="soft">
                Şifrəni dəyişəndə bütün cihazlardakı sessiyalar bağlanır.
              </p>
              <Link className="link-arrow" href="/portal/account">
                Şifrəni dəyiş <ArrowRight size={16} aria-hidden="true" />
              </Link>
            </Section>
          </div>
        </div>
      )}
    </div>
  );
}

function PersonalForm({ profile }: { profile: Profile }) {
  const qc = useQueryClient();
  const { reload } = useAuth();
  const [avatar, setAvatar] = useState<File | null>(null);
  const [avatarError, setAvatarError] = useState("");
  const [saved, setSaved] = useState(false);
  const save = useMutation({
    mutationFn: (form: FormData) =>
      api<{ data: Profile }>("/me/", { method: "PATCH", body: form }),
    onMutate: () => setSaved(false),
    onSuccess: (result) => {
      qc.setQueryData(["me"], result);
      setAvatar(null);
      setSaved(true);
      void reload();
    },
  });
  const errors = apiFieldErrors(save.error);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (avatarError) return;
    const data = new FormData(event.currentTarget);
    const form = new FormData();
    form.append("phone", String(data.get("phone") || "").trim());
    form.append("bio", String(data.get("bio") || "").trim());
    if (avatar) form.append("avatar", avatar);
    save.mutate(form);
  }

  const facts: Array<[string, string]> = [
    ["Email", profile.email],
    ["Ata adı", profile.father_name],
    ["Fakültə", profile.faculty],
    ["İxtisas", profile.specialty],
    ["Qrup", profile.group_number],
  ];

  return (
    <Section id="personal" title="Şəxsi məlumat">
      <div className="id-card">
        <span className="avatar" aria-hidden="true">
          {profile.avatar_url ? (
            <RemoteImage src={profile.avatar_url} alt="" />
          ) : (
            (profile.full_name || "T").charAt(0).toUpperCase()
          )}
        </span>
        <div>
          <h2>{profile.full_name}</h2>
          <p className="faint">
            Tələbə bileti: <span className="ref">{profile.student_card_number || "—"}</span>
          </p>
        </div>
      </div>
      <dl className="facts facts-tight">
        {facts.map(([label, value]) => (
          <div key={label} style={{ display: "contents" }}>
            <dt>{label}</dt>
            <dd>{value || "—"}</dd>
          </div>
        ))}
      </dl>
      <p className="faint">
        Akademik məlumatlar qeydiyyat zamanı yoxlanılıb; dəyişmək lazımdırsa,
        ofisə müraciət edin.
      </p>
      <form className="form" onSubmit={submit} noValidate>
        <Field
          id="phone"
          label="Telefon"
          hint="Ofis sizinlə bu nömrə ilə əlaqə saxlaya bilər."
          error={errors.phone}
        >
          <input
            id="phone"
            name="phone"
            type="tel"
            inputMode="tel"
            autoComplete="tel"
            className="input num"
            placeholder="+994501234567"
            maxLength={40}
            defaultValue={profile.phone}
            aria-invalid={errors.phone ? true : undefined}
            aria-describedby={describedBy("phone", true, errors.phone)}
          />
        </Field>
        <Field id="bio" label="Haqqımda" optional>
          <textarea
            id="bio"
            name="bio"
            className="textarea"
            rows={4}
            defaultValue={profile.bio}
          />
        </Field>
        <Field
          id="avatar"
          label="Profil şəkli"
          optional
          hint="JPG, PNG və ya WebP, ən çox 5 MB."
          error={avatarError || errors.avatar}
        >
          {avatar ? (
            <FileChip
              name={avatar.name}
              size={avatar.size}
              onRemove={() => setAvatar(null)}
            />
          ) : (
            <FilePicker
              id="avatar"
              accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
              invalid={Boolean(avatarError || errors.avatar)}
              describedBy={describedBy("avatar", true, avatarError || errors.avatar)}
              label="Şəkil seç"
              onPick={(file, input) => {
                const problem = file ? fileProblem(file, AVATAR_RULE) : null;
                setAvatarError(problem || "");
                if (problem) input.value = "";
                setAvatar(problem ? null : file);
              }}
            />
          )}
        </Field>
        {save.isError && !Object.keys(errors).length ? (
          <FormError error={save.error} />
        ) : null}
        <div className="step-actions">
          <button type="submit" className="btn btn-primary" disabled={save.isPending}>
            {save.isPending ? "Saxlanılır…" : "Profili saxla"}
          </button>
          <span className="faint" role="status">
            {saved ? "Profil yeniləndi." : ""}
          </span>
        </div>
      </form>
    </Section>
  );
}

function SkillsEditor({ profile }: { profile: Profile }) {
  const qc = useQueryClient();
  const [rows, setRows] = useState(
    profile.skills.map((skill) => ({ name: skill.name, level: skill.level })),
  );
  const [saved, setSaved] = useState(false);
  const save = useMutation({
    mutationFn: () =>
      api<{ data: Profile }>("/me/skills/", {
        method: "PUT",
        body: JSON.stringify({
          skills: rows
            .map((row) => ({ ...row, name: row.name.trim() }))
            .filter((row) => row.name),
        }),
      }),
    onMutate: () => setSaved(false),
    onSuccess: (result) => {
      qc.setQueryData(["me"], result);
      setSaved(true);
    },
  });
  const edit = (index: number, patch: Partial<{ name: string; level: string }>) => {
    setSaved(false);
    setRows((current) =>
      current.map((row, i) => (i === index ? { ...row, ...patch } : row)),
    );
  };

  return (
    <Section id="skills" title="Bacarıqlar" count={rows.filter((row) => row.name.trim()).length}>
      {rows.length ? (
        <div className="skill-list">
          <div className="skill-head" aria-hidden="true">
            <span>Bacarıq</span>
            <span>Səviyyə</span>
            <span />
          </div>
          {rows.map((row, index) => (
            <div className="skill-row" key={index}>
              <input
                className="input"
                aria-label={`Bacarıq ${index + 1}`}
                placeholder="Məsələn: Python"
                maxLength={100}
                value={row.name}
                onChange={(event) => edit(index, { name: event.target.value })}
              />
              <select
                className="select"
                aria-label={`Bacarıq ${index + 1}: səviyyə`}
                value={row.level}
                onChange={(event) => edit(index, { level: event.target.value })}
              >
                {LEVELS.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="btn btn-danger"
                aria-label={`Bacarıq ${index + 1}: sil`}
                onClick={() => {
                  setSaved(false);
                  setRows((current) => current.filter((_, i) => i !== index));
                }}
              >
                <Trash2 size={16} aria-hidden="true" />
              </button>
            </div>
          ))}
        </div>
      ) : (
        <p className="p-calm">
          Bacarıq əlavə edilməyib. Əlavə etdiyiniz bacarıqlar komanda
          səhifəsində adınızın altında görünür.
        </p>
      )}
      {save.isError ? <FormError error={save.error} /> : null}
      <div className="step-actions">
        <button
          type="button"
          className="btn"
          disabled={rows.length >= 30}
          onClick={() => {
            setSaved(false);
            setRows((current) => [...current, { name: "", level: "INTERMEDIATE" }]);
          }}
        >
          <Plus size={18} aria-hidden="true" />
          Əlavə et
        </button>
        <button
          type="button"
          className="btn btn-ink"
          disabled={save.isPending}
          onClick={() => save.mutate()}
        >
          {save.isPending ? "Saxlanılır…" : "Bacarıqları saxla"}
        </button>
        <span className="faint" role="status">
          {saved ? "Saxlanıldı." : ""}
        </span>
      </div>
    </Section>
  );
}
