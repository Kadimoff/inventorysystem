"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowRight,
  Minus,
  Plus,
  Send,
  Trash2,
} from "lucide-react";
import { PublicFooter, PublicHeader } from "@/components/public-header";
import { PageHead } from "@/components/public-list";
import { useAuth } from "@/components/providers";
import { LoadingRows, PageError } from "@/components/status";
import { ApiClientError } from "@/lib/api";
import {
  bakuLocal,
  reservationsApi,
  type CatalogProduct,
  type CatalogWorkArea,
  type CenterOptions,
  type CenterResources,
  type Choice,
  type ReservationCreated,
  type ReservationInput,
  type SlotKind,
} from "@/lib/reservations";
import {
  Field,
  FormError,
  Notice,
  Stations,
  apiFieldErrors,
  describedBy,
  type StationState,
} from "@/app/portal/_parts/ui";
import "@/styles/reserve.css";

/* ---------- state ---------- */

type Step = "you" | "project" | "resources" | "time" | "confirm";
const STEPS: Step[] = ["you", "project", "resources", "time", "confirm"];
const STEP_LABEL: Record<Step, string> = {
  you: "Siz",
  project: "Layihə",
  resources: "Resurslar",
  time: "Vaxt",
  confirm: "Təsdiq",
};

type Member = { full_name: string; contact: string };
type Slot = { kind: SlotKind; date: string; start: string; end: string };
type Picks = Record<string, number>; // "p:12" product, "a:3" work area -> quantity

type Values = {
  mode: string;
  participant_category: string;
  full_name: string;
  phone: string;
  affiliation: string;
  faculty: string;
  program: string;
  course: string;
  group_number: string;
  team_name: string;
  members: Member[];
  purpose: string;
  title: string;
  objective: string;
  description: string;
  expected_outcome: string;
  project_link: string;
  other_needs: string;
  slots: Slot[];
  experience: string;
  support_need: string;
  accept_rules: boolean;
  accept_privacy: boolean;
  email: string;
};

type Errors = Record<string, string>;

const STEP_OF_FIELD: Array<[RegExp, Step]> = [
  [/^(mode|participant_category|full_name|phone|affiliation|faculty|program|course|group_number|team_name|team_size|members)/, "you"],
  [/^(purpose|title|objective|description|expected_outcome|project_link)/, "project"],
  [/^(items|other_needs|center)/, "resources"],
  [/^(slots|experience|support_need)/, "time"],
];

function stepOf(field: string): Step {
  return STEP_OF_FIELD.find(([pattern]) => pattern.test(field))?.[1] ?? "confirm";
}

function bakuToday() {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Baku" }).format(new Date());
}

function initialValues(name: string): Values {
  return {
    mode: "individual",
    participant_category: "student",
    full_name: name,
    phone: "",
    affiliation: "",
    faculty: "",
    program: "",
    course: "",
    group_number: "",
    team_name: "",
    members: [{ full_name: "", contact: "" }],
    purpose: "",
    title: "",
    objective: "",
    description: "",
    expected_outcome: "",
    project_link: "",
    other_needs: "",
    slots: [{ kind: "preferred", date: "", start: "10:00", end: "12:00" }],
    experience: "",
    support_need: "",
    accept_rules: false,
    accept_privacy: false,
    email: "",
  };
}

const REQUIRED = "Bu sahə məcburidir.";
const PHONE = /^\+?[0-9 ()-]{7,20}$/;

function validate(step: Step, v: Values, picks: Picks): Errors {
  const e: Errors = {};
  const need = (key: keyof Values) => {
    if (!String(v[key] ?? "").trim()) e[key] = REQUIRED;
  };
  if (step === "you") {
    need("full_name");
    need("phone");
    if (v.phone.trim() && !PHONE.test(v.phone.trim()))
      e.phone = "Telefon nömrəsi yanlışdır (məs: +994501234567).";
    if (v.participant_category === "student") {
      need("faculty");
      need("program");
      need("group_number");
      if (!v.course) e.course = "Kursu seçin.";
    } else need("affiliation");
    if (v.mode === "team") {
      need("team_name");
      v.members.forEach((member, index) => {
        if (!member.full_name.trim()) e[`members.${index + 1}.full_name`] = REQUIRED;
      });
    }
  }
  if (step === "project") {
    need("purpose");
    need("title");
    need("objective");
    need("description");
    need("expected_outcome");
    if (v.project_link.trim() && !/^https?:\/\/\S+$/i.test(v.project_link.trim()))
      e.project_link = "Link https://… ilə başlamalıdır.";
  }
  if (step === "resources") {
    if (!Object.values(picks).some((n) => n > 0) && !v.other_needs.trim())
      e.items = "Ən azı bir avadanlıq, zona və ya material seçin, ya da ehtiyacınızı yazın.";
  }
  if (step === "time") {
    v.slots.forEach((slot, index) => {
      if (!slot.date || !slot.start || !slot.end) e[`slots.${index}`] = "Tarix və saatları seçin.";
      else if (slot.end <= slot.start) e[`slots.${index}`] = "Bitmə saatı başlamadan sonra olmalıdır.";
    });
    need("experience");
    need("support_need");
  }
  if (step === "confirm") {
    if (!v.accept_rules) e.accept_rules = "Qaydalarla razılıq məcburidir.";
    if (!v.accept_privacy) e.accept_privacy = "Şəxsi məlumatların emalına razılıq məcburidir.";
  }
  return e;
}

function toInput(v: Values, picks: Picks, center: string, applicantName: string): ReservationInput {
  const team = v.mode === "team";
  const student = v.participant_category === "student";
  const members = team
    ? [
        { full_name: applicantName, contact: "", is_leader: true },
        ...v.members.map((m) => ({ full_name: m.full_name.trim(), contact: m.contact.trim() })),
      ]
    : [];
  return {
    center,
    mode: v.mode,
    purpose: v.purpose,
    participant_category: v.participant_category,
    full_name: v.full_name.trim(),
    phone: v.phone.trim(),
    affiliation: v.affiliation.trim(),
    faculty: student ? v.faculty.trim() : "",
    program: student ? v.program.trim() : "",
    course: student && v.course ? Number(v.course) : null,
    group_number: student ? v.group_number.trim() : "",
    team_name: team ? v.team_name.trim() : "",
    team_size: team ? members.length : null,
    members,
    title: v.title.trim(),
    description: v.description.trim(),
    objective: v.objective.trim(),
    expected_outcome: v.expected_outcome.trim(),
    project_link: v.project_link.trim(),
    other_needs: v.other_needs.trim(),
    items: Object.entries(picks)
      .filter(([, n]) => n > 0)
      .map(([key, quantity]) =>
        key.startsWith("a:")
          ? { work_area_id: Number(key.slice(2)), quantity }
          : { product_id: Number(key.slice(2)), quantity },
      ),
    slots: v.slots.map((slot) => ({
      kind: slot.kind,
      start_at: bakuLocal(slot.date, slot.start),
      end_at: bakuLocal(slot.date, slot.end),
    })),
    experience: v.experience,
    support_need: v.support_need,
    accept_rules: v.accept_rules,
    accept_privacy: v.accept_privacy,
  };
}

/* ---------- page ---------- */

export function ReserveWizard({ slug }: { slug: string }) {
  const resources = useQuery({
    queryKey: ["reservation-resources", slug],
    queryFn: () => reservationsApi.resources(slug),
    retry: (count, error) => !(error instanceof ApiClientError && error.status === 404) && count < 2,
  });
  const centers = useQuery({
    queryKey: ["reservation-centers"],
    queryFn: reservationsApi.centers,
  });
  const [created, setCreated] = useState<ReservationCreated | null>(null);
  const name = resources.data?.center.name;
  return (
    <>
      <PublicHeader />
      <main id="main">
        <PageHead
          title={created ? "Müraciət göndərildi" : name ? name : "Rezervasiya müraciəti"}
          lead={
            created
              ? "Müraciətiniz qeydə alındı. Nəticəni e-poçtla və izləmə linki ilə görəcəksiniz."
              : "Beş qısa addım: özünüz, layihə, lazım olan resurslar, vaxt və təsdiq. Göndərmədən əvvəl hamısını yoxlaya bilərsiniz."
          }
          aside={
            <Link className="btn btn-quiet" href="/rezervasiya">
              <ArrowLeft size={18} aria-hidden="true" />
              Məkanlar
            </Link>
          }
        />
        <div className="wrap rz-page">
          {resources.isPending || centers.isPending ? (
            <LoadingRows rows={5} />
          ) : resources.error || centers.error ? (
            <PageError
              error={resources.error || centers.error}
              onRetry={() => {
                void resources.refetch();
                void centers.refetch();
              }}
            />
          ) : created ? (
            <Done created={created} />
          ) : (
            <Wizard
              slug={slug}
              resources={resources.data}
              options={centers.data.options}
              onCreated={setCreated}
            />
          )}
        </div>
      </main>
      <PublicFooter />
    </>
  );
}

function Wizard({
  slug,
  resources,
  options,
  onCreated,
}: {
  slug: string;
  resources: CenterResources;
  options: CenterOptions;
  onCreated: (created: ReservationCreated) => void;
}) {
  const { user } = useAuth();
  const portal = user?.account_status === "approved";
  const [step, setStep] = useState<Step>("you");
  const [values, setValues] = useState<Values>(() => initialValues(portal ? user?.full_name || "" : ""));
  const [picks, setPicks] = useState<Picks>({});
  const [errors, setErrors] = useState<Errors>({});
  const [verification, setVerification] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const shown = useRef<Step>("you");

  useEffect(() => {
    if (shown.current === step) return;
    shown.current = step;
    heading.current?.focus({ preventScroll: true });
    heading.current?.scrollIntoView({ block: "start", behavior: "smooth" });
  }, [step]);

  const set = <K extends keyof Values>(key: K, value: Values[K]) => {
    setValues((current) => ({ ...current, [key]: value }));
    setErrors((current) => {
      if (!current[key as string]) return current;
      const next = { ...current };
      delete next[key as string];
      return next;
    });
  };

  const create = useMutation({
    mutationFn: () =>
      reservationsApi.create({
        ...toInput(values, picks, slug, values.full_name.trim()),
        verification_token: portal ? undefined : verification,
      }),
    onSuccess: (result) => {
      onCreated(result);
      window.scrollTo({ top: 0, behavior: "smooth" });
    },
    onError: (error) => {
      if (error instanceof ApiClientError && error.code.startsWith("verification")) {
        setVerification("");
        return;
      }
      const fields = apiFieldErrors(error);
      const keys = Object.keys(fields);
      if (!keys.length) return;
      setErrors(fields);
      const first = STEPS.find((s) => keys.some((key) => stepOf(key) === s));
      if (first) setStep(first);
    },
  });

  const index = STEPS.indexOf(step);
  const stations = STEPS.map((key, i) => ({
    label: STEP_LABEL[key],
    state: (i < index ? "done" : i === index ? "current" : "todo") as StationState,
  }));

  function next() {
    const found = validate(step, values, picks);
    setErrors(found);
    if (Object.keys(found).length) {
      const first = Object.keys(found)[0];
      document.getElementById(`rz-${first.replaceAll(".", "-")}`)?.focus();
      return;
    }
    if (step === "confirm") {
      if (!portal && !verification) {
        setErrors({ email: "E-poçtunuzu kodla təsdiqləyin." });
        document.getElementById("rz-email")?.focus();
        return;
      }
      create.mutate();
      return;
    }
    setStep(STEPS[index + 1]);
  }

  const pickedCount = Object.values(picks).filter((n) => n > 0).length;

  return (
    <div className="rz-wizard">
      <Stations steps={stations} label="Müraciətin addımları" className="wizard-steps" />
      <section className="p-section" aria-labelledby="rz-step-title">
        <div className="p-section-head">
          <h2 id="rz-step-title" ref={heading} tabIndex={-1}>
            {
              {
                you: "Siz kimsiniz?",
                project: "Layihə haqqında",
                resources: "Nə lazımdır?",
                time: "Nə vaxt?",
                confirm: "Yoxlama və təsdiq",
              }[step]
            }
          </h2>
          <span className="faint num">
            {index + 1}/{STEPS.length}
          </span>
        </div>
        <form
          className="form"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            next();
          }}
        >
          {step === "you" ? (
            <YouStep values={values} errors={errors} options={options} set={set} />
          ) : null}
          {step === "project" ? (
            <ProjectStep values={values} errors={errors} options={options} set={set} />
          ) : null}
          {step === "resources" ? (
            <ResourcesStep
              resources={resources}
              picks={picks}
              setPicks={(next) => {
                setPicks(next);
                setErrors((current) => {
                  const rest = { ...current };
                  for (const key of Object.keys(rest)) if (key.startsWith("items")) delete rest[key];
                  return rest;
                });
              }}
              values={values}
              errors={errors}
              set={set}
            />
          ) : null}
          {step === "time" ? (
            <TimeStep
              values={values}
              errors={errors}
              options={options}
              set={set}
              workingHours={resources.center.working_hours}
            />
          ) : null}
          {step === "confirm" ? (
            <ConfirmStep
              values={values}
              errors={errors}
              set={set}
              resources={resources}
              picks={picks}
              options={options}
              portalEmail={portal ? user?.email || "" : ""}
              verified={Boolean(verification)}
              onVerified={(token) => {
                setVerification(token);
                setErrors((current) => {
                  const rest = { ...current };
                  delete rest.email;
                  return rest;
                });
              }}
              onEdit={setStep}
            />
          ) : null}

          {Object.keys(errors).length && step !== "confirm" ? (
            <p className="field-error" role="alert">
              Qırmızı ilə işarələnmiş sahələri düzəldin.
            </p>
          ) : null}
          {create.isError &&
          (!Object.keys(apiFieldErrors(create.error)).length ||
            (create.error instanceof ApiClientError && create.error.code.startsWith("verification"))) ? (
            <FormError error={create.error} />
          ) : null}

          <div className="step-actions">
            {index > 0 ? (
              <button type="button" className="btn btn-quiet" onClick={() => setStep(STEPS[index - 1])}>
                <ArrowLeft size={18} aria-hidden="true" />
                Geri
              </button>
            ) : null}
            <button type="submit" className="btn btn-primary" disabled={create.isPending}>
              {step === "confirm" ? (
                <>
                  <Send size={18} aria-hidden="true" />
                  {create.isPending ? "Göndərilir…" : "Müraciəti göndər"}
                </>
              ) : (
                <>
                  Davam et
                  <ArrowRight size={18} aria-hidden="true" />
                </>
              )}
            </button>
            {step === "resources" ? (
              <span className="faint">{pickedCount ? `${pickedCount} resurs seçilib` : "Hələ resurs seçilməyib"}</span>
            ) : null}
          </div>
        </form>
      </section>
    </div>
  );
}

/* ---------- steps ---------- */

type StepProps = {
  values: Values;
  errors: Errors;
  set: <K extends keyof Values>(key: K, value: Values[K]) => void;
};

function TextInput({
  name,
  label,
  values,
  errors,
  set,
  hint,
  optional,
  type = "text",
  autoComplete,
  placeholder,
  maxLength = 200,
}: StepProps & {
  name: keyof Values;
  label: string;
  hint?: string;
  optional?: boolean;
  type?: string;
  autoComplete?: string;
  placeholder?: string;
  maxLength?: number;
}) {
  const id = `rz-${name}`;
  const error = errors[name as string];
  return (
    <Field id={id} label={label} hint={hint} error={error} optional={optional}>
      <input
        id={id}
        className="input"
        type={type}
        autoComplete={autoComplete}
        placeholder={placeholder}
        maxLength={maxLength}
        value={String(values[name] ?? "")}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(id, hint, error)}
        onChange={(event) => set(name, event.target.value as Values[typeof name])}
      />
    </Field>
  );
}

function TextArea({
  name,
  label,
  values,
  errors,
  set,
  hint,
  optional,
  rows = 4,
  maxLength = 3000,
}: StepProps & {
  name: keyof Values;
  label: string;
  hint?: string;
  optional?: boolean;
  rows?: number;
  maxLength?: number;
}) {
  const id = `rz-${name}`;
  const error = errors[name as string];
  return (
    <Field id={id} label={label} hint={hint} error={error} optional={optional}>
      <textarea
        id={id}
        className="textarea"
        rows={rows}
        maxLength={maxLength}
        value={String(values[name] ?? "")}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy(id, hint, error)}
        onChange={(event) => set(name, event.target.value as Values[typeof name])}
      />
    </Field>
  );
}

function Options({
  name,
  legend,
  choices,
  values,
  errors,
  set,
  descriptions,
}: StepProps & {
  name: keyof Values;
  legend: string;
  choices: Choice[];
  descriptions?: Record<string, string>;
}) {
  const error = errors[name as string];
  return (
    <fieldset
      className="rz-segment"
      aria-describedby={error ? `rz-${name}-error` : undefined}
    >
      <legend>{legend}</legend>
      {choices.map((choice, i) => (
        <label className="rz-option" key={choice.value}>
          <input
            id={i === 0 ? `rz-${name}` : undefined}
            type="radio"
            className="knot-radio"
            name={name}
            value={choice.value}
            checked={values[name] === choice.value}
            onChange={() => set(name, choice.value as Values[typeof name])}
          />
          <span>
            <span className="row-title">{choice.label}</span>
            {descriptions?.[choice.value] ? (
              <span className="row-sub">{descriptions[choice.value]}</span>
            ) : null}
          </span>
        </label>
      ))}
      {error ? (
        <p className="field-error" id={`rz-${name}-error`}>
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}

function YouStep({ options, ...props }: StepProps & { options: CenterOptions }) {
  const { values, errors, set } = props;
  const student = values.participant_category === "student";
  return (
    <>
      <Options
        {...props}
        name="mode"
        legend="Format"
        choices={options.modes}
        descriptions={{
          individual: "Tək işləyirsiniz.",
          team: "Komanda üzvlərini aşağıda yazırsınız.",
        }}
      />
      <Options
        {...props}
        name="participant_category"
        legend="Siz"
        choices={options.participant_categories}
      />
      <div className="form-row">
        <TextInput {...props} name="full_name" label="Ad, soyad" autoComplete="name" />
        <TextInput
          {...props}
          name="phone"
          label="Telefon"
          type="tel"
          autoComplete="tel"
          placeholder="+994 50 123 45 67"
          maxLength={40}
        />
      </div>
      {student ? (
        <>
          <div className="form-row">
            <TextInput {...props} name="faculty" label="Fakültə" maxLength={160} />
            <TextInput {...props} name="program" label="İxtisas" maxLength={180} />
          </div>
          <div className="form-row">
            <Field id="rz-course" label="Kurs" error={errors.course}>
              <select
                id="rz-course"
                className="select"
                value={values.course}
                aria-invalid={errors.course ? true : undefined}
                aria-describedby={describedBy("rz-course", undefined, errors.course)}
                onChange={(event) => set("course", event.target.value)}
              >
                <option value="">Seçin</option>
                {[1, 2, 3, 4, 5, 6].map((n) => (
                  <option key={n} value={n}>
                    {n}-ci kurs
                  </option>
                ))}
              </select>
            </Field>
            <TextInput {...props} name="group_number" label="Qrup" maxLength={80} />
          </div>
        </>
      ) : (
        <TextInput
          {...props}
          name="affiliation"
          label="Universitet və ya təşkilat"
          hint="Məsələn: ADNSU, BMU, şirkətin adı."
        />
      )}
      {values.mode === "team" ? (
        <Team {...props} />
      ) : null}
    </>
  );
}

function Team(props: StepProps) {
  const { values, errors, set } = props;
  const members = values.members;
  const update = (index: number, patch: Partial<Member>) =>
    set(
      "members",
      members.map((member, i) => (i === index ? { ...member, ...patch } : member)),
    );
  return (
    <>
      <TextInput {...props} name="team_name" label="Komandanın adı" maxLength={160} />
      <div className="field">
        <span className="field-label" id="rz-members-label">
          Komanda üzvləri ({members.length + 1} nəfər)
        </span>
        <p className="field-hint">
          Siz rəhbər kimi birinci yazılırsınız. Digər üzvləri əlavə edin; əlaqə
          istəyə bağlıdır.
        </p>
        <ol className="rz-members" aria-labelledby="rz-members-label">
          <li className="rz-member">
            <span className="num">1</span>
            <span>
              <strong>{values.full_name || "Siz"}</strong> <span className="faint">· rəhbər</span>
            </span>
          </li>
          {members.map((member, index) => {
            const id = `rz-members-${index + 1}-full_name`;
            const error = errors[`members.${index + 1}.full_name`];
            return (
              <li className="rz-member" key={index}>
                <span className="num">{index + 2}</span>
                <span className="field">
                  <input
                    id={id}
                    className="input"
                    placeholder="Ad, soyad"
                    aria-label={`${index + 2}-ci üzvün adı`}
                    maxLength={200}
                    value={member.full_name}
                    aria-invalid={error ? true : undefined}
                    aria-describedby={error ? `${id}-error` : undefined}
                    onChange={(event) => update(index, { full_name: event.target.value })}
                  />
                  {error ? (
                    <span className="field-error" id={`${id}-error`}>
                      {error}
                    </span>
                  ) : null}
                </span>
                <input
                  className="input"
                  placeholder="E-poçt və ya telefon"
                  aria-label={`${index + 2}-ci üzvün əlaqəsi`}
                  maxLength={200}
                  value={member.contact}
                  onChange={(event) => update(index, { contact: event.target.value })}
                />
                <button
                  type="button"
                  className="btn btn-quiet btn-sm"
                  aria-label={`${index + 2}-ci üzvü sil`}
                  disabled={members.length === 1}
                  onClick={() => set("members", members.filter((_, i) => i !== index))}
                >
                  <Trash2 size={16} aria-hidden="true" />
                </button>
              </li>
            );
          })}
        </ol>
        {errors.members || errors.team_size ? (
          <p className="field-error" role="alert">
            {errors.members || errors.team_size}
          </p>
        ) : null}
        <div>
          <button
            type="button"
            className="btn btn-sm"
            disabled={members.length >= 49}
            onClick={() => set("members", [...members, { full_name: "", contact: "" }])}
          >
            <Plus size={16} aria-hidden="true" />
            Üzv əlavə et
          </button>
        </div>
      </div>
    </>
  );
}

function ProjectStep({ options, ...props }: StepProps & { options: CenterOptions }) {
  return (
    <>
      <Options {...props} name="purpose" legend="Müraciətin məqsədi" choices={options.purposes} />
      <TextInput {...props} name="title" label="Layihənin adı" />
      <TextArea
        {...props}
        name="objective"
        label="Məqsəd"
        rows={3}
        hint="Bir-iki cümlə: nəyi həll edirsiniz?"
      />
      <TextArea
        {...props}
        name="description"
        label="Nə edəcəksiniz?"
        rows={5}
        maxLength={5000}
        hint="Rezervasiya müddətində görüləcək iş: mərhələlər, istifadə qaydası."
      />
      <TextArea
        {...props}
        name="expected_outcome"
        label="Gözlənilən nəticə"
        rows={3}
        hint="Məsələn: işlək prototip, test nəticəsi, təqdimat."
      />
      <TextInput
        {...props}
        name="project_link"
        label="Layihə linki"
        type="url"
        optional
        placeholder="https://"
        maxLength={500}
        hint="GitHub, Drive, Figma və s."
      />
    </>
  );
}

type Tab = "devices" | "work_areas" | "consumables";

function ResourcesStep({
  resources,
  picks,
  setPicks,
  ...props
}: StepProps & {
  resources: CenterResources;
  picks: Picks;
  setPicks: (next: Picks) => void;
}) {
  const tabs: Array<[Tab, string, number]> = [
    ["devices", "Cihazlar", resources.devices.length],
    ["work_areas", "İş zonaları", resources.work_areas.length],
    ["consumables", "Materiallar", resources.consumables.length],
  ];
  const [tab, setTab] = useState<Tab>(tabs.find(([, , n]) => n > 0)?.[0] ?? "devices");
  const [query, setQuery] = useState("");
  const change = (key: string, quantity: number) => {
    const next = { ...picks };
    if (quantity > 0) next[key] = quantity;
    else delete next[key];
    setPicks(next);
  };
  const needle = query.trim().toLocaleLowerCase("az");
  const match = (name: string) => !needle || name.toLocaleLowerCase("az").includes(needle);
  const itemErrors = Object.entries(props.errors).filter(([key]) => key.startsWith("items"));

  return (
    <>
      <p className="field-hint">
        Cihazlar və iş zonaları seçdiyiniz vaxt üçün rezerv olunur, materiallar
        miqdarla verilir. Mövcud sayı anbar qalığıdır.
      </p>
      <div className="rz-tabs" role="group" aria-label="Resurs növü">
        {tabs.map(([key, label, count]) => (
          <button key={key} type="button" aria-pressed={tab === key} onClick={() => setTab(key)}>
            {label}
            <span className="p-count">{count}</span>
          </button>
        ))}
      </div>
      <Field id="rz-search" label="Axtarış" optional>
        <input
          id="rz-search"
          className="input"
          type="search"
          placeholder="Məs: osiloskop, sensor"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </Field>
      {tab === "work_areas" ? (
        <AreaList areas={resources.work_areas.filter((a) => match(a.name))} picks={picks} change={change} />
      ) : (
        <ProductList
          products={(tab === "devices" ? resources.devices : resources.consumables).filter((p) => match(p.name))}
          picks={picks}
          change={change}
        />
      )}
      {itemErrors.length ? (
        <div className="field-error" role="alert" id="rz-items">
          {itemErrors.map(([key, message]) => (
            <p key={key}>{message}</p>
          ))}
        </div>
      ) : null}
      <TextArea
        {...props}
        name="other_needs"
        label="Siyahıda olmayan ehtiyac"
        optional
        rows={3}
        hint="Kataloqda tapmadığınız avadanlıq və ya xüsusi tələb."
      />
    </>
  );
}

function Stepper({
  label,
  value,
  max,
  onChange,
}: {
  label: string;
  value: number;
  max: number;
  onChange: (value: number) => void;
}) {
  return (
    <span className="qty" data-active={value > 0}>
      <button type="button" aria-label={`${label}: azalt`} disabled={value === 0} onClick={() => onChange(value - 1)}>
        <Minus size={16} aria-hidden="true" />
      </button>
      <output aria-live="polite" aria-label={`${label}: seçilən say`}>
        {value}
      </output>
      <button type="button" aria-label={`${label}: artır`} disabled={value >= max} onClick={() => onChange(value + 1)}>
        <Plus size={16} aria-hidden="true" />
      </button>
    </span>
  );
}

function ProductList({
  products,
  picks,
  change,
}: {
  products: CatalogProduct[];
  picks: Picks;
  change: (key: string, quantity: number) => void;
}) {
  if (!products.length) return <p className="faint">Bu bölmədə uyğun resurs yoxdur.</p>;
  return (
    <ul className="rz-catalog">
      {products.map((product) => {
        const key = `p:${product.id}`;
        const qty = picks[key] || 0;
        const name = product.name.replace(/\s+/g, " ").trim();
        return (
          <li className="rz-item" key={product.id} data-picked={qty > 0}>
            <span>
              <span className="row-title">{name}</span>
              {product.training_required ? <span className="rz-badge">Təlim tələb olunur</span> : null}
              <span className="row-sub">
                <br />
                Mövcud: {product.available} {product.unit || "ədəd"}
                {product.category ? ` · ${product.category}` : ""}
              </span>
            </span>
            <Stepper label={name} value={qty} max={product.available} onChange={(n) => change(key, n)} />
            {qty > 0 && (product.usage_instructions || product.training_required) ? (
              <p className="rz-note">
                {product.usage_instructions ||
                  "İlk istifadədən əvvəl qısa brifinq keçiləcək; TTO koordinatoru vaxtı sizinlə razılaşdıracaq."}
              </p>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

function AreaList({
  areas,
  picks,
  change,
}: {
  areas: CatalogWorkArea[];
  picks: Picks;
  change: (key: string, quantity: number) => void;
}) {
  if (!areas.length)
    return <p className="faint">Bu məkanda hələ rezerv üçün iş zonası əlavə olunmayıb. Ehtiyacınızı aşağıda yazın.</p>;
  return (
    <ul className="rz-catalog">
      {areas.map((area) => {
        const key = `a:${area.id}`;
        const qty = picks[key] || 0;
        return (
          <li className="rz-item" key={area.id} data-picked={qty > 0}>
            <span>
              <span className="row-title">{area.name}</span>
              <span className="row-sub">
                <br />
                {area.kind_label} · {area.capacity} nəfərlik
                {area.description ? ` · ${area.description}` : ""}
              </span>
            </span>
            <Stepper label={`${area.name}, yer sayı`} value={qty} max={area.capacity} onChange={(n) => change(key, n)} />
          </li>
        );
      })}
    </ul>
  );
}

function TimeStep({
  options,
  workingHours,
  ...props
}: StepProps & { options: CenterOptions; workingHours: string }) {
  const { values, errors, set } = props;
  const today = bakuToday();
  const update = (index: number, patch: Partial<Slot>) =>
    set(
      "slots",
      values.slots.map((slot, i) => (i === index ? { ...slot, ...patch } : slot)),
    );
  return (
    <>
      {workingHours ? (
        <Notice title="Məkanın iş saatları">
          <span className="long-text">{workingHours}</span>
        </Notice>
      ) : null}
      <div className="field">
        <span className="field-label">Vaxt seçimi</span>
        <p className="field-hint">
          Üstün tutduğunuz vaxtı yazın; uyğun gəlməsə deyə alternativ əlavə edin.
          Hər interval bir gün daxilində, ən çox 12 saat ola bilər (Bakı vaxtı).
        </p>
      </div>
      {values.slots.map((slot, index) => {
        const error = errors[`slots.${index}`] || (index === 0 ? errors.slots : "");
        const label = index === 0 ? "Üstün tutulan vaxt" : `Alternativ vaxt ${index}`;
        return (
          <fieldset className="field" key={index} aria-describedby={error ? `rz-slots-${index}-error` : undefined}>
            <legend className="field-label">{label}</legend>
            <div className="rz-slot">
              <input
                id={`rz-slots-${index}`}
                className="input"
                type="date"
                min={today}
                aria-label={`${label}: tarix`}
                value={slot.date}
                aria-invalid={error ? true : undefined}
                onChange={(event) => update(index, { date: event.target.value })}
              />
              <input
                className="input"
                type="time"
                step={900}
                aria-label={`${label}: başlama`}
                value={slot.start}
                onChange={(event) => update(index, { start: event.target.value })}
              />
              <input
                className="input"
                type="time"
                step={900}
                aria-label={`${label}: bitmə`}
                value={slot.end}
                onChange={(event) => update(index, { end: event.target.value })}
              />
              {index > 0 ? (
                <button
                  type="button"
                  className="btn btn-quiet btn-sm"
                  aria-label={`${label}: sil`}
                  onClick={() => set("slots", values.slots.filter((_, i) => i !== index))}
                >
                  <Trash2 size={16} aria-hidden="true" />
                </button>
              ) : (
                <span />
              )}
            </div>
            {error ? (
              <p className="field-error" id={`rz-slots-${index}-error`}>
                {error}
              </p>
            ) : null}
          </fieldset>
        );
      })}
      <div>
        <button
          type="button"
          className="btn btn-sm"
          disabled={values.slots.length >= 3}
          onClick={() =>
            set("slots", [
              ...values.slots,
              { kind: "alternative", date: "", start: values.slots[0]?.start || "10:00", end: values.slots[0]?.end || "12:00" },
            ])
          }
        >
          <Plus size={16} aria-hidden="true" />
          Alternativ vaxt
        </button>
      </div>
      <Options {...props} name="experience" legend="Bu avadanlıqla təcrübəniz" choices={options.experience} />
      <Options {...props} name="support_need" legend="Dəstək lazımdır?" choices={options.support_needs} />
    </>
  );
}

function ConfirmStep({
  resources,
  picks,
  options,
  portalEmail,
  verified,
  onVerified,
  onEdit,
  ...props
}: StepProps & {
  resources: CenterResources;
  picks: Picks;
  options: CenterOptions;
  portalEmail: string;
  verified: boolean;
  onVerified: (token: string) => void;
  onEdit: (step: Step) => void;
}) {
  const { values, errors, set } = props;
  const label = (choices: Choice[], value: string) => choices.find((c) => c.value === value)?.label || "—";
  const products = useMemo(
    () => new Map([...resources.devices, ...resources.consumables].map((p) => [`p:${p.id}`, p])),
    [resources],
  );
  const areas = useMemo(() => new Map(resources.work_areas.map((a) => [`a:${a.id}`, a])), [resources]);
  const picked = Object.entries(picks).filter(([, n]) => n > 0);
  return (
    <>
      <article className="sheet doc" aria-label="Müraciətin xülasəsi">
        <dl className="facts">
          <dt>Məkan</dt>
          <dd>{resources.center.name}</dd>
          <dt>Format</dt>
          <dd>
            {label(options.modes, values.mode)}
            {values.mode === "team" ? ` · ${values.team_name} (${values.members.length + 1} nəfər)` : ""}
          </dd>
          <dt>Müraciətçi</dt>
          <dd>
            {values.full_name} · {values.phone}
          </dd>
          <dt>Layihə</dt>
          <dd>
            {values.title} <span className="faint">· {label(options.purposes, values.purpose)}</span>
          </dd>
          <dt>Resurslar</dt>
          <dd>
            {picked.length ? (
              <ul className="rz-list">
                {picked.map(([key, n]) => {
                  const product = products.get(key);
                  const area = areas.get(key);
                  return (
                    <li key={key}>
                      {product
                        ? `${product.name.replace(/\s+/g, " ")} · ${n} ${product.unit || "ədəd"}`
                        : `${area?.name} · ${n} yer`}
                    </li>
                  );
                })}
              </ul>
            ) : (
              "—"
            )}
            {values.other_needs ? <p className="long-text">{values.other_needs}</p> : null}
          </dd>
          <dt>Vaxt</dt>
          <dd>
            <ul className="rz-list">
              {values.slots.map((slot, i) => (
                <li key={i} className="num">
                  {i === 0 ? "Üstün: " : "Alternativ: "}
                  {slot.date.split("-").reverse().join(".")} {slot.start}–{slot.end}
                </li>
              ))}
            </ul>
          </dd>
        </dl>
        <div className="cluster">
          {(["you", "project", "resources", "time"] as Step[]).map((s) => (
            <button key={s} type="button" className="btn btn-quiet btn-sm" onClick={() => onEdit(s)}>
              {STEP_LABEL[s]}: düzəliş
            </button>
          ))}
        </div>
      </article>

      <div className="field">
        <span className="field-label">Qaydalar</span>
        <ul className="rz-rules">
          <li>Avadanlıqdan yalnız təsdiqlənmiş vaxtda və koordinatorun icazəsi ilə istifadə olunur.</li>
          <li>Təlim tələb olunan cihazlara brifinqdən sonra icazə verilir.</li>
          <li>Təhlükəsizlik qaydalarına (eynək, əlcək, havalandırma) əməl olunur, iş yeri təmiz təhvil verilir.</li>
          <li>Gələ bilməsəniz, müraciəti izləmə linkindən geri çəkin.</li>
        </ul>
      </div>
      <label className="rz-consent">
        <input
          id="rz-accept_rules"
          type="checkbox"
          checked={values.accept_rules}
          aria-invalid={errors.accept_rules ? true : undefined}
          onChange={(event) => set("accept_rules", event.target.checked)}
        />
        <span>
          İstifadə və təhlükəsizlik qaydaları ilə tanış oldum, əməl edəcəyəm.
          {errors.accept_rules ? <span className="field-error"><br />{errors.accept_rules}</span> : null}
        </span>
      </label>
      <label className="rz-consent">
        <input
          id="rz-accept_privacy"
          type="checkbox"
          checked={values.accept_privacy}
          aria-invalid={errors.accept_privacy ? true : undefined}
          onChange={(event) => set("accept_privacy", event.target.checked)}
        />
        <span>
          Şəxsi məlumatlarımın müraciətə baxılması üçün emalına razıyam (versiya{" "}
          {options.consent_version}).
          {errors.accept_privacy ? <span className="field-error"><br />{errors.accept_privacy}</span> : null}
        </span>
      </label>

      {portalEmail ? (
        <Notice tone="done" title="Hesabınızla göndərilir">
          Nəticə {portalEmail} ünvanına və kabinetinizdəki müraciətlərə gələcək.
        </Notice>
      ) : (
        <EmailCode
          email={values.email}
          setEmail={(email) => set("email", email)}
          error={errors.email}
          verified={verified}
          onVerified={onVerified}
        />
      )}
    </>
  );
}

function EmailCode({
  email,
  setEmail,
  error,
  verified,
  onVerified,
}: {
  email: string;
  setEmail: (email: string) => void;
  error?: string;
  verified: boolean;
  onVerified: (token: string) => void;
}) {
  const [challenge, setChallenge] = useState<{ id: number; debug?: string } | null>(null);
  const [otp, setOtp] = useState("");
  const request = useMutation({
    mutationFn: () => reservationsApi.requestCode(email.trim()),
    onSuccess: (result) => {
      setChallenge({ id: result.challenge_id, debug: result.debug_otp });
      setOtp("");
    },
  });
  const verify = useMutation({
    mutationFn: () => reservationsApi.verifyCode(challenge!.id, otp.trim()),
    onSuccess: (result) => onVerified(result.verification_token),
  });

  if (verified)
    return (
      <Notice tone="done" title="E-poçt təsdiqləndi" live>
        Nəticə və izləmə linki {email} ünvanına göndəriləcək.
      </Notice>
    );

  return (
    <div className="field">
      <span className="field-label">E-poçtun təsdiqi</span>
      <p className="field-hint">
        Hesab tələb olunmur. E-poçtunuza 6 rəqəmli kod göndəririk; nəticə də bu
        ünvana gələcək.
      </p>
      <div className="rz-otp">
        <Field id="rz-email" label="E-poçt" error={error || (request.isError ? request.error.message : undefined)}>
          <input
            id="rz-email"
            className="input"
            type="email"
            autoComplete="email"
            value={email}
            disabled={Boolean(challenge)}
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy("rz-email", undefined, error || request.isError)}
            onChange={(event) => setEmail(event.target.value)}
          />
        </Field>
        {challenge ? (
          <button
            type="button"
            className="btn btn-quiet"
            onClick={() => {
              setChallenge(null);
              verify.reset();
            }}
          >
            Dəyiş
          </button>
        ) : (
          <button
            type="button"
            className="btn"
            disabled={!/^\S+@\S+\.\S+$/.test(email.trim()) || request.isPending}
            onClick={() => request.mutate()}
          >
            {request.isPending ? "Göndərilir…" : "Kod göndər"}
          </button>
        )}
      </div>
      {challenge ? (
        <div className="rz-otp">
          <Field
            id="rz-otp"
            label="Kod"
            hint={challenge.debug ? `Test rejimi: kod ${challenge.debug}` : "Kod 10 dəqiqə etibarlıdır."}
            error={verify.isError ? verify.error.message : undefined}
          >
            <input
              id="rz-otp"
              className="input num"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              value={otp}
              onChange={(event) => setOtp(event.target.value.replace(/\D/g, ""))}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  if (otp.length === 6) verify.mutate();
                }
              }}
            />
          </Field>
          <button
            type="button"
            className="btn btn-primary"
            disabled={otp.length !== 6 || verify.isPending}
            onClick={() => verify.mutate()}
          >
            {verify.isPending ? "Yoxlanılır…" : "Təsdiqlə"}
          </button>
        </div>
      ) : null}
    </div>
  );
}

/* ---------- success ---------- */

function Done({ created }: { created: ReservationCreated }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), []);
  return (
    <section className="p-section rz-done" aria-labelledby="rz-done-title">
      <h2 id="rz-done-title" ref={heading} tabIndex={-1}>
        Müraciət nömrəniz
      </h2>
      <span className="rz-ref">{created.reference}</span>
      <Notice tone="done" title={created.status_label}>
        {created.next_step}
      </Notice>
      {created.portal ? (
        <Link className="btn btn-primary" href={`/portal/applications/${created.id}`}>
          Kabinetdə izlə
          <ArrowRight size={18} aria-hidden="true" />
        </Link>
      ) : (
        <>
          <p className="faint">
            İzləmə linkini e-poçtunuza da göndərdik. Link 30 gün etibarlıdır; nömrəni
            yadda saxlayın.
          </p>
          <Link className="btn btn-primary" href={`/track/${created.tracking_token}`}>
            Müraciəti izlə
            <ArrowRight size={18} aria-hidden="true" />
          </Link>
        </>
      )}
    </section>
  );
}
