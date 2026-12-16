"use client";

import Link from "next/link";
import { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Lock, Save, Send } from "lucide-react";
import { api } from "@/lib/api";
import type {
  ApplicationCategory,
  Profile,
  StudentApplication,
} from "@/lib/types";
import { PortalTop } from "@/components/portal-shell";
import { LoadingRows, PageError } from "@/components/status";
import {
  ApplicationFields,
  applicationBody,
  applicationSchema,
  applyApplicationErrors,
  type ApplicationValues,
} from "../../_parts/application-form";
import { formatBytes } from "../../_parts/files";
import { FormError, Stations, type StationState } from "../../_parts/ui";
import { useCategories, useMe } from "../../_parts/queries";

type Step = "category" | "form" | "preview";

const STEP_ORDER: Step[] = ["category", "form", "preview"];
const STEP_LABEL: Record<Step, string> = {
  category: "Kateqoriya",
  form: "Məlumat",
  preview: "Yoxlama və göndəriş",
};

export default function NewApplicationPage() {
  return (
    <Suspense
      fallback={
        <div className="portal-page">
          <LoadingRows rows={4} />
        </div>
      }
    >
      <NewApplication />
    </Suspense>
  );
}

function NewApplication() {
  const params = useSearchParams();
  const categories = useCategories();
  const me = useMe();
  const loading = categories.isPending || me.isPending;

  return (
    <div className="portal-page">
      <PortalTop
        title="Yeni müraciət"
        actions={
          <Link className="btn btn-quiet" href="/portal/applications">
            <ArrowLeft size={18} aria-hidden="true" />
            Müraciətlər
          </Link>
        }
      >
        Kateqoriyanı seçin, məlumatı yazın, göndərmədən əvvəl hamısını bir daha
        yoxlayın.
      </PortalTop>
      {loading ? (
        <LoadingRows rows={5} />
      ) : categories.error ? (
        <PageError error={categories.error} onRetry={() => void categories.refetch()} />
      ) : (
        <Wizard
          categories={categories.data ?? []}
          profile={me.data}
          initialCategory={params.get("category") || ""}
        />
      )}
    </div>
  );
}

function Wizard({
  categories,
  profile,
  initialCategory,
}: {
  categories: ApplicationCategory[];
  profile?: Profile;
  initialCategory: string;
}) {
  const router = useRouter();
  const qc = useQueryClient();
  const [step, setStep] = useState<Step>("category");
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState("");
  const headingRef = useRef<HTMLHeadingElement>(null);
  const shownStep = useRef<Step>("category");
  const teams = profile?.teams ?? [];

  const form = useForm<ApplicationValues>({
    resolver: zodResolver(applicationSchema),
    mode: "onTouched",
    defaultValues: {
      category: categories.some((item) => item.value === initialCategory)
        ? initialCategory
        : "",
      title: "",
      description: "",
      expected_outcome: "",
      team_id: "",
      contact_email: profile?.email || "",
      contact_phone: profile?.phone || "",
    },
  });
  const values = useWatch({ control: form.control });
  const category = categories.find((item) => item.value === values.category);

  // move focus to the new step's heading only when the step actually changes
  useEffect(() => {
    if (shownStep.current === step) return;
    shownStep.current = step;
    headingRef.current?.focus({ preventScroll: true });
    headingRef.current?.scrollIntoView({ block: "start", behavior: "smooth" });
  }, [step]);

  const create = useMutation({
    mutationFn: (submit: boolean) =>
      api<{ data: StudentApplication }>("/me/applications/", {
        method: "POST",
        body: applicationBody(form.getValues(), { file, submit }),
      }),
    onSuccess: (result, submit) => {
      qc.setQueryData(["student-application", String(result.data.id)], result);
      void qc.invalidateQueries({ queryKey: ["student-applications"] });
      router.push(
        `/portal/applications/${result.data.id}?just=${submit ? "sent" : "draft"}`,
      );
    },
    onError: (error) => {
      const hit = applyApplicationErrors(error, form.setError, setFileError);
      if (hit.includes("category")) setStep("category");
      else if (hit.length) setStep("form");
    },
  });

  const stepIndex = STEP_ORDER.indexOf(step);
  const stations = STEP_ORDER.map((key, index) => ({
    label: STEP_LABEL[key],
    state: (index < stepIndex
      ? "done"
      : index === stepIndex
        ? "current"
        : "todo") as StationState,
  }));

  async function saveDraft() {
    const ok = await form.trigger([
      "category",
      "title",
      "expected_outcome",
      "contact_email",
      "contact_phone",
    ]);
    if (!ok || fileError) return;
    create.mutate(false);
  }

  const toPreview = form.handleSubmit(() => {
    if (fileError) return;
    create.reset();
    setStep("preview");
  });

  const teamName =
    teams.find((team) => String(team.id) === values.team_id)?.name ||
    "Şəxsi müraciət";

  return (
    <div className="p-split new-app">
      <div className="p-col">
        <Stations
          steps={stations}
          label="Müraciətin hazırlanma addımları"
          className="wizard-steps"
        />

        {step === "category" ? (
          <section className="p-section" aria-labelledby="step-title">
            <div className="p-section-head">
              <h2 id="step-title" ref={headingRef} tabIndex={-1}>
                Müraciət nə barədədir?
              </h2>
            </div>
            <fieldset className="choice-list">
              <legend className="sr-only">Müraciətin kateqoriyası</legend>
              {categories.map((item) => (
                <label className="choice" key={item.value}>
                  <input
                    type="radio"
                    className="knot-radio"
                    value={item.value}
                    {...form.register("category")}
                  />
                  <span>
                    <span className="row-title">{item.label}</span>
                    <span className="row-sub">{item.description}</span>
                  </span>
                </label>
              ))}
            </fieldset>
            {form.formState.errors.category ? (
              <p className="field-error" role="alert">
                {form.formState.errors.category.message}
              </p>
            ) : null}
            <div className="step-actions sticky-actions">
              <button
                type="button"
                className="btn btn-primary"
                disabled={!values.category}
                onClick={() => {
                  form.clearErrors("category");
                  setStep("form");
                }}
              >
                Davam et
                <ArrowRight size={18} aria-hidden="true" />
              </button>
              <span className="faint">
                {category ? `Seçilib: ${category.label}` : "Bir kateqoriya seçin"}
              </span>
            </div>
          </section>
        ) : null}

        {step === "form" ? (
          <section className="p-section" aria-labelledby="step-title">
            <div className="p-section-head">
              <h2 id="step-title" ref={headingRef} tabIndex={-1}>
                Müraciətin məlumatı
              </h2>
            </div>
            <div className="picked">
              <span>
                <span className="faint">Kateqoriya</span>
                <strong>{category?.label}</strong>
              </span>
              <button
                type="button"
                className="btn btn-quiet btn-sm"
                onClick={() => setStep("category")}
              >
                Dəyiş
              </button>
            </div>
            <form
              className="form form-narrow"
              noValidate
              onSubmit={(event) => {
                event.preventDefault();
                void toPreview();
              }}
            >
              <ApplicationFields
                idPrefix="new"
                register={form.register}
                errors={form.formState.errors}
                teams={teams}
                file={file}
                fileError={fileError}
                onFile={(picked, problem) => {
                  setFile(picked);
                  setFileError(problem || "");
                }}
              />
              {create.isError &&
              !Object.keys(form.formState.errors).length &&
              !fileError ? (
                <FormError error={create.error} />
              ) : null}
              <div className="step-actions">
                <button type="submit" className="btn btn-primary">
                  Yoxla
                  <ArrowRight size={18} aria-hidden="true" />
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => void saveDraft()}
                  disabled={create.isPending}
                >
                  <Save size={18} aria-hidden="true" />
                  {create.isPending ? "Saxlanılır…" : "Qaralama kimi saxla"}
                </button>
              </div>
            </form>
          </section>
        ) : null}

        {step === "preview" ? (
          <section className="p-section" aria-labelledby="step-title">
            <div className="p-section-head">
              <h2 id="step-title" ref={headingRef} tabIndex={-1}>
                Göndəriləcək müraciət
              </h2>
              <button
                type="button"
                className="btn btn-quiet btn-sm"
                onClick={() => setStep("form")}
              >
                Düzəliş et
              </button>
            </div>

            <article className="sheet ticks doc" aria-label="Müraciətin önbaxışı">
              <dl className="facts">
                <dt>Kateqoriya</dt>
                <dd>{category?.label}</dd>
                <dt>Mövzu</dt>
                <dd>{values.title}</dd>
                <dt>Komanda</dt>
                <dd>{teamName}</dd>
                <dt>Əlaqə emaili</dt>
                <dd>{values.contact_email || "Göstərilməyib"}</dd>
                <dt>Əlaqə telefonu</dt>
                <dd className="num">{values.contact_phone || "Göstərilməyib"}</dd>
                <dt>Əlavə fayl</dt>
                <dd>
                  {file ? (
                    <>
                      {file.name}{" "}
                      <span className="faint num">({formatBytes(file.size)})</span>
                    </>
                  ) : (
                    "Yoxdur"
                  )}
                </dd>
              </dl>
              <div className="doc-block">
                <h3>Təsvir</h3>
                <p className="long-text">{values.description}</p>
              </div>
              {values.expected_outcome ? (
                <div className="doc-block">
                  <h3>Gözlənilən nəticə</h3>
                  <p className="long-text">{values.expected_outcome}</p>
                </div>
              ) : null}
            </article>

            <div className="notice" role="note">
              <Lock size={20} aria-hidden="true" />
              <div>
                <strong>Göndərdikdən sonra müraciəti dəyişmək olmur.</strong>
                <div className="notice-body">
                  Müraciət nömrə alıb ofisə çatacaq. Ofis əlavə məlumat istəsə,
                  redaktə yenidən açılacaq. Hələ hazır deyilsə, qaralama kimi
                  saxlayın.
                </div>
              </div>
            </div>

            {create.isError ? <FormError error={create.error} /> : null}

            <div className="step-actions">
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => create.mutate(true)}
                disabled={create.isPending}
              >
                <Send size={18} aria-hidden="true" />
                {create.isPending && create.variables
                  ? "Göndərilir…"
                  : "Göndər"}
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => create.mutate(false)}
                disabled={create.isPending}
              >
                <Save size={18} aria-hidden="true" />
                {create.isPending && !create.variables
                  ? "Saxlanılır…"
                  : "Qaralama kimi saxla"}
              </button>
            </div>
          </section>
        ) : null}
      </div>

      <aside
        className={`p-aside-sticky ${step === "category" ? "" : "hide-sm"}`}
        aria-labelledby="route-title"
      >
        <RouteLegend />
      </aside>
    </div>
  );
}

function RouteLegend() {
  const items = [
    ["Qaralama", "Yalnız siz görürsünüz və istənilən vaxt dəyişə bilərsiniz."],
    [
      "Göndərildi",
      "Müraciət MRC nömrəsi alır və ofisə çatır. Bundan sonra dəyişmək olmur.",
    ],
    [
      "Baxılır",
      "Məsul əməkdaş baxır. Əlavə məlumat lazım olsa, müraciət sizə qayıdır və redaktə açılır.",
    ],
    [
      "Qərar",
      "Təsdiq, rədd və ya tamamlanma. Cavab müraciətin səhifəsində və bildirişlərdə görünür.",
    ],
  ];
  return (
    <div className="p-section">
      <div className="p-section-head">
        <h2 id="route-title">Müraciətin yolu</h2>
      </div>
      <ol className="legend">
        {items.map(([label, text], index) => (
          <li key={label}>
            <span className="q-num">{index + 1}</span>
            <span>
              <strong>{label}</strong>
              <span className="row-sub">{text}</span>
            </span>
          </li>
        ))}
      </ol>
    </div>
  );
}
