"use client";
import { FormEvent } from "react";
import { useParams } from "next/navigation";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { PortalTop } from "@/components/portal-shell";
import { PageError } from "@/components/status";
type Q = {
  id: number;
  text: string;
  type: string;
  choices: string[];
  required: boolean;
};
type Detail = {
  id: number;
  title: string;
  description: string;
  completed: boolean;
  questions: Q[];
};
export default function SurveyDetail() {
  const { id } = useParams<{ id: string }>();
  const query = useQuery({
    queryKey: ["survey", id],
    queryFn: () => api<{ data: Detail }>(`/surveys/${id}/`),
  });
  const send = useMutation({
    mutationFn: (answers: Record<string, string | string[]>) =>
      api(`/surveys/${id}/`, {
        method: "POST",
        body: JSON.stringify({ answers }),
      }),
  });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const answers: Record<string, string | string[]> = {};
    query.data?.data.questions.forEach((q) => {
      const values = fd.getAll(String(q.id)).map(String);
      answers[String(q.id)] = q.type === "checkbox" ? values : values[0] || "";
    });
    send.mutate(answers);
  }
  const d = query.data?.data;
  return (
    <>
      <PortalTop title={d?.title || "Sorğu"}>
        <p className="page-copy">{d?.description}</p>
      </PortalTop>
      {query.error ? (
        <PageError error={query.error} />
      ) : (
        d &&
        (d.completed || send.isSuccess ? (
          <div className="card empty">
            <h2>Təşəkkür edirik</h2>
            <p>Cavabınız qeydə alınıb.</p>
          </div>
        ) : (
          <form className="card panel form-grid" onSubmit={submit}>
            {d.questions.map((q, n) => (
              <fieldset className="survey-question" key={q.id}>
                <legend>
                  {n + 1}. {q.text}
                  {q.required && " *"}
                </legend>
                {q.type === "text" && (
                  <input
                    className="input"
                    name={String(q.id)}
                    required={q.required}
                  />
                )}
                {q.type === "textarea" && (
                  <textarea
                    className="input"
                    name={String(q.id)}
                    required={q.required}
                  />
                )}{" "}
                {q.type === "number" && (
                  <input
                    className="input"
                    type="number"
                    name={String(q.id)}
                    required={q.required}
                  />
                )}{" "}
                {q.type === "rating" && (
                  <div className="rating">
                    {[1, 2, 3, 4, 5].map((v) => (
                      <label key={v}>
                        <input
                          type="radio"
                          name={String(q.id)}
                          value={v}
                          required={q.required}
                        />
                        <span>{v}</span>
                      </label>
                    ))}
                  </div>
                )}{" "}
                {["radio", "checkbox"].includes(q.type) &&
                  q.choices.map((c) => (
                    <label className="choice" key={c}>
                      <input
                        type={q.type}
                        name={String(q.id)}
                        value={c}
                        required={q.required && q.type === "radio"}
                      />
                      {c}
                    </label>
                  ))}
              </fieldset>
            ))}
            {send.error && <div className="error">{send.error.message}</div>}
            <button className="btn btn-primary">Cavabları göndər</button>
          </form>
        ))
      )}
    </>
  );
}
