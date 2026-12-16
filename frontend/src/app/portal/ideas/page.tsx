"use client";

import { FormEvent, Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Pencil, Plus, Send, Trash2 } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { Idea, Paginated } from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { LoadingRows, PageError, Status } from "@/components/status";
import { IdeaTrack, ideaStage } from "../_parts/idea-track";
import { useMe, useApproved } from "../_parts/queries";
import {
  apiFieldErrors,
  ConfirmRow,
  describedBy,
  errorText,
  Field,
  FormError,
  Notice,
  Section,
} from "../_parts/ui";

type IdeaBody = Record<string, string | number | null>;

export default function IdeasPage() {
  return (
    <Suspense
      fallback={
        <div className="portal-page">
          <LoadingRows rows={4} />
        </div>
      }
    >
      <Ideas />
    </Suspense>
  );
}

function Ideas() {
  const approved = useApproved();
  const params = useSearchParams();
  const qc = useQueryClient();
  const me = useMe();
  const [creating, setCreating] = useState(params.get("new") === "1");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [flash, setFlash] = useState("");
  const ideas = useQuery({
    enabled: approved,
    queryKey: ["ideas"],
    queryFn: () => api<Paginated<Idea>>("/ideas/?limit=100"),
  });
  const refresh = () => void qc.invalidateQueries({ queryKey: ["ideas"] });

  const create = useMutation({
    mutationFn: (body: IdeaBody) =>
      api<{ data: Idea }>("/ideas/", { method: "POST", body: JSON.stringify(body) }),
    onSuccess: () => {
      setCreating(false);
      setFlash("İdeya qaralaması saxlanıldı. Hazır olduqda validasiyaya göndərin.");
      refresh();
    },
  });
  const update = useMutation({
    mutationFn: ({ id, body }: { id: number; body: IdeaBody }) =>
      api<{ data: Idea }>(`/ideas/${id}/`, { method: "PATCH", body: JSON.stringify(body) }),
    onSuccess: () => {
      setEditingId(null);
      setFlash("Dəyişikliklər saxlanıldı.");
      refresh();
    },
  });
  const submitIdea = useMutation({
    mutationFn: (id: number) =>
      api<{ data: Idea }>(`/ideas/${id}/submit/`, { method: "POST", body: "{}" }),
    onSuccess: () => {
      setFlash("İdeya validasiyaya göndərildi. Ofis baxdıqca mərhələsi yenilənəcək.");
      refresh();
    },
  });

  const myId = me.data?.id;
  const myTeams = new Set((me.data?.teams ?? []).map((team) => team.id));
  const rows = ideas.data?.data ?? [];
  const mine = rows.filter(
    (idea) => idea.owner_id === myId || (idea.team && myTeams.has(idea.team.id)),
  );
  const others = rows.filter((idea) => !mine.includes(idea));

  return (
    <div className="portal-page">
      <PortalTop
        title="İdeyalar"
        actions={
          creating ? null : (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => {
                setCreating(true);
                setEditingId(null);
                setFlash("");
              }}
            >
              <Plus size={18} aria-hidden="true" />
              Yeni ideya
            </button>
          )
        }
      >
        Problemi və həlli qaralama kimi yazın; hazır olanda validasiyaya
        göndərin və mərhələləri izləyin.
      </PortalTop>

      {flash ? (
        <Notice tone="done" title={flash} live />
      ) : null}

      {creating ? (
        <Section id="new-idea" title="Yeni ideya qaralaması" className="p-reveal">
          <IdeaForm
            idPrefix="new"
            teams={me.data?.teams ?? []}
            pending={create.isPending}
            error={create.error}
            submitLabel="Qaralamanı saxla"
            onSubmit={(body) => create.mutate(body)}
            onCancel={() => {
              setCreating(false);
              create.reset();
            }}
          />
        </Section>
      ) : null}

      {ideas.isPending ? (
        <LoadingRows rows={4} />
      ) : ideas.error ? (
        <PageError error={ideas.error} onRetry={() => void ideas.refetch()} />
      ) : (
        <>
          <Section id="mine" title="Mənim və komandamın ideyaları" count={mine.length}>
            {mine.length ? (
              <IdeaLedger>
                {mine.map((idea) => {
                  const draft = ideaStage(idea.status) === "DRAFT";
                  const own = idea.owner_id === myId;
                  if (editingId === idea.id)
                    return (
                      <li key={idea.id} className="idea-edit">
                        <IdeaForm
                          idPrefix={`edit-${idea.id}`}
                          initial={idea}
                          pending={update.isPending}
                          error={update.error}
                          submitLabel="Dəyişiklikləri saxla"
                          onSubmit={(body) => update.mutate({ id: idea.id, body })}
                          onCancel={() => {
                            setEditingId(null);
                            update.reset();
                          }}
                        />
                      </li>
                    );
                  return (
                    <IdeaRow key={idea.id} idea={idea}>
                      {draft && own ? (
                        <DraftActions
                          idea={idea}
                          submitting={submitIdea.isPending && submitIdea.variables === idea.id}
                          submitError={
                            submitIdea.isError && submitIdea.variables === idea.id
                              ? submitIdea.error
                              : null
                          }
                          onSubmit={() => submitIdea.mutate(idea.id)}
                          onEdit={() => {
                            setEditingId(idea.id);
                            setCreating(false);
                            setFlash("");
                          }}
                          onDeleted={() => {
                            setFlash("Qaralama silindi.");
                            refresh();
                          }}
                        />
                      ) : null}
                    </IdeaRow>
                  );
                })}
              </IdeaLedger>
            ) : (
              <p className="p-calm">
                Hələ ideyanız yoxdur. “Yeni ideya” ilə ilk qaralamanı yazın.
              </p>
            )}
          </Section>

          <Section id="catalog" title="Digər komandaların ideyaları" count={others.length}>
            {others.length ? (
              <IdeaLedger>
                {others.map((idea) => (
                  <IdeaRow key={idea.id} idea={idea} />
                ))}
              </IdeaLedger>
            ) : (
              <p className="p-calm">Hələ təqdim olunmuş başqa ideya yoxdur.</p>
            )}
          </Section>
        </>
      )}
    </div>
  );
}

/** Ideas as a ledger: title, stage track, status, score. */
function IdeaLedger({ children }: { children: React.ReactNode }) {
  return (
    <div className="idea-table">
      <div className="ledger-head" aria-hidden="true">
        <span>İdeya</span>
        <span>Mərhələ</span>
        <span>Status</span>
        <span>Bal</span>
      </div>
      <ul className="ledger">{children}</ul>
    </div>
  );
}

function IdeaRow({ idea, children }: { idea: Idea; children?: React.ReactNode }) {
  const tags = idea.tags
    .split(",")
    .map((tag) => tag.trim())
    .filter(Boolean);
  return (
    <li className="ledger-row">
      <span className="c-title">
        <span className="row-title">{idea.title}</span>
        {idea.description || idea.problem ? (
          <span className="row-sub clamp-2">{idea.description || idea.problem}</span>
        ) : null}
        <span className="row-sub">
          {idea.team?.name || "Şəxsi ideya"}
          {tags.length ? ` · ${tags.join(", ")}` : ""}
        </span>
        {children}
      </span>
      <span className="c-track">
        <IdeaTrack status={idea.status} />
      </span>
      <span className="c-status">
        <Status value={idea.status} />
      </span>
      <span className="c-score row-date">
        {idea.score} <span className="faint">bal</span>
      </span>
    </li>
  );
}

function DraftActions({
  idea,
  submitting,
  submitError,
  onSubmit,
  onEdit,
  onDeleted,
}: {
  idea: Idea;
  submitting: boolean;
  submitError: unknown;
  onSubmit: () => void;
  onEdit: () => void;
  onDeleted: () => void;
}) {
  const [confirm, setConfirm] = useState(false);
  const remove = useMutation({
    mutationFn: () => api(`/ideas/${idea.id}/`, { method: "DELETE" }),
    onSuccess: onDeleted,
  });
  const incomplete = !idea.problem.trim() || !idea.solution.trim();
  return (
    <span className="idea-actions">
      {incomplete ? (
        <span className="row-sub">
          Validasiyaya göndərmək üçün problem və həll sahələrini doldurun.
        </span>
      ) : null}
      <span className="cluster" style={{ "--gap": "8px" } as React.CSSProperties}>
        <button
          type="button"
          className="btn btn-sm btn-primary"
          disabled={submitting || incomplete}
          onClick={onSubmit}
        >
          <Send size={16} aria-hidden="true" />
          {submitting ? "Göndərilir…" : "Validasiyaya göndər"}
        </button>
        <button type="button" className="btn btn-sm" onClick={onEdit}>
          <Pencil size={16} aria-hidden="true" />
          Düzəliş et
        </button>
        {!confirm ? (
          <button
            type="button"
            className="btn btn-sm btn-quiet"
            onClick={() => setConfirm(true)}
          >
            <Trash2 size={16} aria-hidden="true" />
            Sil
          </button>
        ) : null}
      </span>
      {submitError ? (
        <span className="field-error block" role="alert">
          {errorText(submitError)}
        </span>
      ) : null}
      {confirm ? (
        <ConfirmRow
          message={`“${idea.title}” qaralaması silinsin? Bu addım geri qaytarılmır.`}
          confirmLabel="Bəli, sil"
          pendingLabel="Silinir…"
          pending={remove.isPending}
          onConfirm={() => remove.mutate()}
          onCancel={() => {
            setConfirm(false);
            remove.reset();
          }}
        >
          {remove.isError ? <FormError error={remove.error} /> : null}
        </ConfirmRow>
      ) : null}
    </span>
  );
}

function IdeaForm({
  idPrefix,
  initial,
  teams,
  pending,
  error,
  submitLabel,
  onSubmit,
  onCancel,
}: {
  idPrefix: string;
  initial?: Idea;
  teams?: Array<{ id: number; name: string }>;
  pending: boolean;
  error: unknown;
  submitLabel: string;
  onSubmit: (body: IdeaBody) => void;
  onCancel: () => void;
}) {
  const errors = apiFieldErrors(error);
  const id = (name: string) => `${idPrefix}-${name}`;
  const needed = "Validasiyaya göndərmək üçün mütləqdir.";

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const text = (name: string) => String(data.get(name) || "").trim();
    const body: IdeaBody = {
      title: text("title"),
      description: text("description"),
      problem: text("problem"),
      solution: text("solution"),
      target_audience: text("target_audience"),
      value_proposition: text("value_proposition"),
      tags: text("tags"),
    };
    if (!initial) body.team_id = text("team_id") ? Number(text("team_id")) : null;
    onSubmit(body);
  }

  return (
    <form className="form form-narrow" onSubmit={submit} noValidate={false}>
      <Field id={id("title")} label="Başlıq" error={errors.title}>
        <input
          id={id("title")}
          name="title"
          className="input"
          required
          maxLength={200}
          defaultValue={initial?.title}
          aria-invalid={errors.title ? true : undefined}
          aria-describedby={describedBy(id("title"), false, errors.title)}
        />
      </Field>
      {!initial ? (
        <Field
          id={id("team_id")}
          label="Komanda"
          optional
          error={errors.team_id}
          hint={teams?.length ? undefined : "Komandanız olmadığı üçün ideya şəxsi qeyd olunacaq."}
        >
          <select id={id("team_id")} name="team_id" className="select" disabled={!teams?.length}>
            <option value="">Şəxsi ideya</option>
            {teams?.map((team) => (
              <option key={team.id} value={String(team.id)}>
                {team.name}
              </option>
            ))}
          </select>
        </Field>
      ) : null}
      <Field id={id("description")} label="Qısa təsvir" optional>
        <textarea
          id={id("description")}
          name="description"
          className="textarea"
          rows={3}
          defaultValue={initial?.description}
        />
      </Field>
      <div className="form-row">
        <Field id={id("problem")} label="Problem" hint={needed} error={errors.problem}>
          <textarea
            id={id("problem")}
            name="problem"
            className="textarea"
            rows={4}
            defaultValue={initial?.problem}
            aria-describedby={describedBy(id("problem"), true, errors.problem)}
          />
        </Field>
        <Field id={id("solution")} label="Həll" hint={needed} error={errors.solution}>
          <textarea
            id={id("solution")}
            name="solution"
            className="textarea"
            rows={4}
            defaultValue={initial?.solution}
            aria-describedby={describedBy(id("solution"), true, errors.solution)}
          />
        </Field>
      </div>
      <div className="form-row">
        <Field id={id("target_audience")} label="Hədəf auditoriya" optional>
          <input
            id={id("target_audience")}
            name="target_audience"
            className="input"
            defaultValue={initial?.target_audience}
          />
        </Field>
        <Field
          id={id("tags")}
          label="Teqlər"
          optional
          hint="Vergüllə ayırın: ai, edtech"
        >
          <input
            id={id("tags")}
            name="tags"
            className="input"
            defaultValue={initial?.tags}
            aria-describedby={`${id("tags")}-hint`}
          />
        </Field>
      </div>
      <Field id={id("value_proposition")} label="Dəyər təklifi" optional>
        <textarea
          id={id("value_proposition")}
          name="value_proposition"
          className="textarea"
          rows={3}
          defaultValue={initial?.value_proposition}
        />
      </Field>
      {error && !Object.keys(errors).length ? <FormError error={error} /> : null}
      <div className="step-actions">
        <button type="submit" className="btn btn-primary" disabled={pending}>
          {pending ? "Saxlanılır…" : submitLabel}
        </button>
        <button type="button" className="btn btn-quiet" onClick={onCancel}>
          Ləğv et
        </button>
      </div>
    </form>
  );
}
