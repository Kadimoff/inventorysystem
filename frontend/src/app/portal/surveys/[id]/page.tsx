"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Send } from "lucide-react";
import { api } from "@/lib/api";
import type { SurveyDetail, SurveyQuestion } from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { LoadingRows, PageError } from "@/components/status";
import { deadlineLabel, formatDate } from "@/lib/format";
import {
  apiFieldErrors,
  describedBy,
  FormError,
  Notice,
  Section,
  Stations,
} from "../../_parts/ui";
import { useApproved, useSurveys } from "../../_parts/queries";

type Answers = Record<string, string | string[]>;

export default function SurveyPage() {
  const approved = useApproved();
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const [missing, setMissing] = useState<Record<string, string>>({});
  const [answered, setAnswered] = useState<Record<string, boolean>>({});
  // program and deadline come with the list, not the detail
  const list = useSurveys();
  const meta = list.data?.data.find((item) => String(item.id) === String(id));
  const query = useQuery({
    enabled: approved,
    queryKey: ["survey", id],
    queryFn: () => api<{ data: SurveyDetail }>(`/surveys/${id}/`),
  });
  const send = useMutation({
    mutationFn: (answers: Answers) =>
      api(`/surveys/${id}/`, { method: "POST", body: JSON.stringify({ answers }) }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["surveys"] });
      void qc.invalidateQueries({ queryKey: ["survey", id] });
    },
  });
  const survey = query.data?.data;
  const serverErrors = apiFieldErrors(send.error);
  const errors = { ...serverErrors, ...missing };

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!survey) return;
    const data = new FormData(event.currentTarget);
    const answers: Answers = {};
    const gaps: Record<string, string> = {};
    for (const question of survey.questions) {
      const key = String(question.id);
      const values = data.getAll(key).map(String).map((value) => value.trim());
      const value = question.type === "checkbox" ? values.filter(Boolean) : values[0] || "";
      answers[key] = value;
      if (question.required && (Array.isArray(value) ? !value.length : !value))
        gaps[key] = "Bu sual mütləqdir.";
    }
    setMissing(gaps);
    const first = Object.keys(gaps)[0];
    if (first) {
      document.getElementById(`q-${first}`)?.focus();
      return;
    }
    send.mutate(answers);
  }

  const back = (
    <Link className="btn btn-quiet" href="/portal/surveys">
      <ArrowLeft size={18} aria-hidden="true" />
      Sorğular
    </Link>
  );

  if (query.isPending)
    return (
      <div className="portal-page">
        <PortalTop title="Sorğu" actions={back} />
        <LoadingRows rows={4} />
      </div>
    );
  if (query.error || !survey)
    return (
      <div className="portal-page">
        <PortalTop title="Sorğu" actions={back} />
        <PageError error={query.error} onRetry={() => void query.refetch()} />
      </div>
    );

  const finished = survey.completed || send.isSuccess;
  const requiredCount = survey.questions.filter((q) => q.required).length;
  const answeredCount = survey.questions.filter((q) => answered[String(q.id)]).length;
  const requiredLeft = survey.questions.filter(
    (q) => q.required && !answered[String(q.id)],
  ).length;

  function track(form: HTMLFormElement) {
    if (!survey) return;
    const data = new FormData(form);
    const next: Record<string, boolean> = {};
    for (const question of survey.questions) {
      const key = String(question.id);
      next[key] = data.getAll(key).some((value) => String(value).trim() !== "");
    }
    setAnswered(next);
  }

  return (
    <div className="portal-page">
      <PortalTop title={survey.title} actions={back}>
        {survey.description ||
          `${survey.questions.length} sual${requiredCount ? `, ${requiredCount} mütləq` : ""}.`}
      </PortalTop>

      <div className="p-split">
        <div className="p-col">
          {finished ? (
            <Notice tone="done" title="Cavabınız qeydə alındı" live>
              Təşəkkür edirik. Sorğunu yalnız bir dəfə cavablandırmaq olur.{" "}
              <Link href="/portal/surveys">Digər sorğulara qayıdın.</Link>
            </Notice>
          ) : (
            <form
              className="form survey-form"
              onSubmit={submit}
              onChange={(event) => track(event.currentTarget)}
              noValidate
            >
              <p className="faint">
                “mütləq” qeyd olunan suallara cavab vermədən sorğunu göndərmək olmur.
              </p>
              <div className="q-list">
                {survey.questions.map((question, index) => (
                  <Question
                    key={question.id}
                    question={question}
                    index={index}
                    error={errors[String(question.id)]}
                    onAnswer={() =>
                      setMissing((current) => {
                        if (!current[String(question.id)]) return current;
                        const next = { ...current };
                        delete next[String(question.id)];
                        return next;
                      })
                    }
                  />
                ))}
              </div>
              {send.isError && !Object.keys(serverErrors).length ? (
                <FormError error={send.error} />
              ) : null}
              {Object.keys(missing).length ? (
                <p className="field-error" role="alert">
                  {Object.keys(missing).length} mütləq sual cavabsız qalıb.
                </p>
              ) : null}
              <div className="step-actions">
                <button type="submit" className="btn btn-primary" disabled={send.isPending}>
                  <Send size={18} aria-hidden="true" />
                  {send.isPending ? "Göndərilir…" : "Cavabları göndər"}
                </button>
              </div>
            </form>
          )}
        </div>

        <aside
          className="p-col p-aside-sticky p-aside-first"
          aria-label="Sorğunun məlumatları"
        >
          <Section id="about" title="Sorğu haqqında">
            <dl className="facts facts-tight">
              <dt>Aid olduğu</dt>
              <dd>{meta?.program || "Ümumi sorğu"}</dd>
              <dt>Son tarix</dt>
              <dd>
                {meta?.deadline ? (
                  <>
                    <span className="block">{formatDate(meta.deadline)}</span>
                    <span className="faint">{deadlineLabel(meta.deadline)}</span>
                  </>
                ) : (
                  "Son tarix yoxdur"
                )}
              </dd>
              <dt>Suallar</dt>
              <dd>
                {survey.questions.length} sual
                {requiredCount ? `, ${requiredCount} mütləq` : ""}
              </dd>
            </dl>
          </Section>
          {!finished && survey.questions.length ? (
            <Section id="answers" title="Cavablar" className="p-wide-only">
              <div className="answer-track">
                <Stations
                  compact
                  label="Cavablandırılan suallar"
                  steps={survey.questions.map((question, index) => {
                    const key = String(question.id);
                    return {
                      label: `Sual ${index + 1}${answered[key] ? ": cavablandırılıb" : ""}`,
                      state: answered[key] ? "done" : errors[key] ? "stop" : "todo",
                    };
                  })}
                />
                <p className="answer-count">
                  <strong>{answeredCount}</strong> / {survey.questions.length} sual
                  cavablandırılıb
                  {requiredLeft ? (
                    <span className="block faint">
                      {requiredLeft} mütləq sual qalıb
                    </span>
                  ) : null}
                </p>
              </div>
            </Section>
          ) : null}
        </aside>
      </div>
    </div>
  );
}

function Question({
  question,
  index,
  error,
  onAnswer,
}: {
  question: SurveyQuestion;
  index: number;
  error?: string;
  onAnswer: () => void;
}) {
  const name = String(question.id);
  const id = `q-${name}`;
  const errorId = error ? `${id}-error` : undefined;
  const legend = (
    <legend className="sr-only">
      {index + 1}. {question.text}
      {question.required ? " (mütləq)" : ""}
    </legend>
  );
  const head = (
    <span className="q-text" aria-hidden="true">
      {question.text}
      {question.required ? <span className="q-req">mütləq</span> : null}
    </span>
  );

  let control: React.ReactNode = null;
  switch (question.type) {
    case "textarea":
      control = (
        <textarea
          id={id}
          name={name}
          className="textarea"
          rows={4}
          required={question.required}
          aria-invalid={error ? true : undefined}
          aria-describedby={errorId}
          onChange={onAnswer}
        />
      );
      break;
    case "number":
      control = (
        <input
          id={id}
          name={name}
          className="input num"
          type="number"
          inputMode="decimal"
          style={{ maxWidth: 220 }}
          required={question.required}
          aria-invalid={error ? true : undefined}
          aria-describedby={errorId}
          onChange={onAnswer}
        />
      );
      break;
    case "rating":
      control = (
        <div className="stack" style={{ "--gap": "6px" } as React.CSSProperties}>
          <div className="rating" id={id} tabIndex={-1}>
            {[1, 2, 3, 4, 5].map((value) => (
              <label key={value}>
                <input
                  type="radio"
                  name={name}
                  value={value}
                  required={question.required}
                  aria-describedby={errorId}
                  onChange={onAnswer}
                />
                <span>{value}</span>
              </label>
            ))}
          </div>
          <span className="rating-scale" aria-hidden="true">
            <span>1 — zəif</span>
            <span>5 — əla</span>
          </span>
        </div>
      );
      break;
    case "radio":
    case "checkbox":
      control = (
        <div id={id} tabIndex={-1} className="choices">
          {question.choices.map((choice) => (
            <label className={question.type === "radio" ? "radio-row" : "check"} key={choice}>
              <input
                type={question.type}
                className={question.type === "radio" ? "knot-radio" : undefined}
                name={name}
                value={choice}
                required={question.required && question.type === "radio"}
                aria-describedby={errorId}
                onChange={onAnswer}
              />
              <span>{choice}</span>
            </label>
          ))}
        </div>
      );
      break;
    default:
      control = (
        <input
          id={id}
          name={name}
          className="input"
          required={question.required}
          aria-invalid={error ? true : undefined}
          aria-describedby={errorId}
          onChange={onAnswer}
        />
      );
  }

  const grouped = ["rating", "radio", "checkbox"].includes(question.type);
  const body = (
    <div className="q-body">
      {grouped ? head : (
        <label htmlFor={id} className="q-text">
          {question.text}
          {question.required ? <span className="q-req">mütləq</span> : null}
        </label>
      )}
      {control}
      {error ? (
        <p className="field-error" id={errorId}>
          {error}
        </p>
      ) : null}
    </div>
  );

  return grouped ? (
    <fieldset className="q" aria-describedby={describedBy(id, false, error)}>
      {legend}
      <span className="q-num" aria-hidden="true">{index + 1}</span>
      {body}
    </fieldset>
  ) : (
    <div className="q">
      <span className="q-num" aria-hidden="true">{index + 1}</span>
      {body}
    </div>
  );
}
