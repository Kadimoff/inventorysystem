"use client";

import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertOctagon,
  ArrowLeft,
  KeyRound,
  MailCheck,
  RotateCw,
} from "lucide-react";
import { api, setAccessToken } from "@/lib/api";
import type { AuthPayload } from "@/lib/types";
import { useAuth } from "@/components/providers";
import {
  AuthField,
  AuthShell,
  errorMessage,
  fieldErrors,
  FormError,
} from "./auth-shell";

type Details = {
  first_name: string;
  last_name: string;
  father_name: string;
  student_card_number: string;
  email: string;
  phone?: string;
  faculty?: string;
  specialty?: string;
  group_number?: string;
};

type OtpResponse = {
  data: {
    challenge_id: number;
    expires_at?: string;
    debug_otp?: string;
    email_delivery?: string;
  };
};

const REQUIRED = [
  "first_name",
  "last_name",
  "father_name",
  "student_card_number",
  "email",
] as const;
const OPTIONAL = ["phone", "faculty", "specialty", "group_number"] as const;

const STATIONS = [
  { label: "Məlumatlar" },
  { label: "Email kodu" },
  { label: "Şifrə", irreversible: true },
  { label: "Ofis təsdiqi" },
];

function readDetails(form: HTMLFormElement): Details {
  const data = new FormData(form);
  const details: Record<string, string> = {};
  for (const key of REQUIRED) details[key] = String(data.get(key) ?? "").trim();
  for (const key of OPTIONAL) {
    const value = String(data.get(key) ?? "").trim();
    if (value) details[key] = value;
  }
  return details as Details;
}

function minutesLeft(expiresAt?: string) {
  if (!expiresAt) return null;
  const ms = Date.parse(expiresAt) - Date.now();
  return Number.isFinite(ms) ? Math.max(1, Math.round(ms / 60_000)) : null;
}

export default function RegisterPage() {
  const router = useRouter();
  const { reload } = useAuth();
  const [step, setStep] = useState(1);
  const [details, setDetails] = useState<Details | null>(null);
  const [challenge, setChallenge] = useState<number>();
  const [codeMinutes, setCodeMinutes] = useState<number | null>(null);
  const [registrationToken, setRegistrationToken] = useState("");
  const [debugOtp, setDebugOtp] = useState("");
  const [emailFallback, setEmailFallback] = useState(false);
  const [resent, setResent] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const shownStep = useRef(step);

  useEffect(() => {
    // Move focus to the new step's heading so screen readers follow along.
    if (shownStep.current === step) return;
    shownStep.current = step;
    headingRef.current?.focus();
  }, [step]);

  function fail(err: unknown, fallback: string) {
    setError(errorMessage(err, fallback));
    setErrors(fieldErrors(err));
  }

  async function requestCode(payload: Details) {
    const r = await api<OtpResponse>("/auth/register/otp/request/", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setDetails(payload);
    setChallenge(r.data.challenge_id);
    setCodeMinutes(minutesLeft(r.data.expires_at));
    setDebugOtp(r.data.debug_otp || "");
    setEmailFallback(r.data.email_delivery === "debug_fallback");
  }

  async function detailsSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setErrors({});
    setResent(false);
    try {
      await requestCode(readDetails(e.currentTarget));
      setStep(2);
    } catch (err) {
      fail(err, "Təsdiq kodu göndərilmədi.");
    } finally {
      setBusy(false);
    }
  }

  async function resend() {
    if (!details) return;
    setBusy(true);
    setError("");
    setErrors({});
    setResent(false);
    try {
      await requestCode(details);
      setResent(true);
    } catch (err) {
      fail(err, "Yeni kod göndərilmədi.");
    } finally {
      setBusy(false);
    }
  }

  async function otpSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setErrors({});
    const f = new FormData(e.currentTarget);
    try {
      const r = await api<{ data: { registration_token: string } }>(
        "/auth/register/otp/verify/",
        {
          method: "POST",
          body: JSON.stringify({ challenge_id: challenge, otp: f.get("otp") }),
        },
      );
      setRegistrationToken(r.data.registration_token);
      setStep(3);
    } catch (err) {
      fail(err, "Kod yoxlanmadı.");
    } finally {
      setBusy(false);
    }
  }

  async function passwordSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setErrors({});
    const f = new FormData(e.currentTarget);
    try {
      const r = await api<{ data: AuthPayload }>("/auth/register/complete/", {
        method: "POST",
        body: JSON.stringify({
          registration_token: registrationToken,
          password: f.get("password"),
          password_confirm: f.get("password_confirm"),
        }),
      });
      setAccessToken(r.data.access_token);
      await reload();
      router.push("/portal/pending");
    } catch (err) {
      fail(err, "Qeydiyyat tamamlanmadı.");
      setBusy(false);
    }
  }

  function backToDetails() {
    setError("");
    setErrors({});
    setResent(false);
    setStep(1);
  }

  return (
    <AuthShell
      seed="qeydiyyat"
      title="Hesab ofisin təsdiqi ilə açılır"
      wide
      note={
        <>
          <p>
            Tələbə bileti nömrənizi və emailinizi yazırsınız, emailə gələn 6
            rəqəmli kodla ünvanı təsdiqləyirsiniz, sonra şifrə təyin edirsiniz.
          </p>
          <p>
            Bundan sonra hesab Startap və TTO ofisinə gedir. Ofis tələbə
            statusunuzu yoxlayıb təsdiqləyəndə kabinet açılır və müraciət edə
            bilirsiniz.
          </p>
        </>
      }
    >
      <header className="pub-auth-head">
        <h1>Qeydiyyat</h1>
        <p className="soft">
          Tələbə hesabı dörd mərhələdə açılır. Hansı mərhələdə olduğunuzu
          aşağıdakı xətt göstərir.
        </p>
      </header>

      <ol
        className="knot-track pub-track"
        style={{ "--steps": STATIONS.length } as React.CSSProperties}
        aria-label="Qeydiyyat mərhələləri"
      >
        {STATIONS.map((station, index) => {
          const n = index + 1;
          const state = n < step ? "done" : n === step ? "current" : "todo";
          return (
            <li
              key={station.label}
              data-state={state}
              data-irreversible={station.irreversible ? "true" : undefined}
              aria-current={n === step ? "step" : undefined}
              style={{ "--i": index } as React.CSSProperties}
            >
              <span className="knot" />
              <span>{station.label}</span>
              {station.irreversible ? (
                <span className="pub-track-mark">geri qaytarılmır</span>
              ) : null}
            </li>
          );
        })}
      </ol>

      {step === 1 && (
        <form className="form" onSubmit={detailsSubmit}>
          <h2 className="pub-step-title" ref={headingRef} tabIndex={-1}>
            Məlumatlarınız
          </h2>
          <div className="form-row">
            <AuthField
              name="first_name"
              label="Ad"
              required
              maxLength={120}
              autoComplete="given-name"
              defaultValue={details?.first_name}
              error={errors.first_name}
            />
            <AuthField
              name="last_name"
              label="Soyad"
              required
              maxLength={120}
              autoComplete="family-name"
              defaultValue={details?.last_name}
              error={errors.last_name}
            />
          </div>
          <AuthField
            name="father_name"
            label="Ata adı"
            required
            maxLength={160}
            autoComplete="additional-name"
            defaultValue={details?.father_name}
            error={errors.father_name}
          />
          <AuthField
            name="student_card_number"
            label="Tələbə bileti nömrəsi"
            required
            maxLength={64}
            autoComplete="off"
            spellCheck={false}
            hint="Ofis hesabı bu nömrə ilə tələbə siyahısında yoxlayır."
            defaultValue={details?.student_card_number}
            error={errors.student_card_number}
          />
          <AuthField
            name="email"
            label="Email"
            type="email"
            required
            maxLength={254}
            autoComplete="email"
            spellCheck={false}
            hint="Təsdiq kodu və ofisin cavabları bu ünvana gəlir."
            defaultValue={details?.email}
            error={errors.email}
          />

          <fieldset className="pub-fieldset">
            <legend>Təhsil və əlaqə</legend>
            <p className="field-hint">
              Ofis müraciətlərinizə baxanda bu məlumatlar işi sürətləndirir.
              İndi boş qoysanız, sonra profildən doldura bilərsiniz.
            </p>
            <div className="form-row">
              <AuthField
                name="phone"
                label="Telefon"
                type="tel"
                optional
                maxLength={40}
                autoComplete="tel"
                inputMode="tel"
                pattern="\+?[0-9][0-9\s\-\(\)]{4,38}"
                placeholder="+994 50 123 45 67"
                defaultValue={details?.phone}
                error={errors.phone}
              />
              <AuthField
                name="group_number"
                label="Qrup nömrəsi"
                optional
                maxLength={80}
                autoComplete="off"
                defaultValue={details?.group_number}
                error={errors.group_number}
              />
            </div>
            <AuthField
              name="faculty"
              label="Fakültə"
              optional
              maxLength={160}
              autoComplete="off"
              defaultValue={details?.faculty}
              error={errors.faculty}
            />
            <AuthField
              name="specialty"
              label="İxtisas"
              optional
              maxLength={180}
              autoComplete="off"
              defaultValue={details?.specialty}
              error={errors.specialty}
            />
          </fieldset>

          <FormError message={error} />
          <button className="btn btn-primary btn-lg" disabled={busy}>
            {busy ? "Göndərilir…" : "Təsdiq kodu göndər"}
          </button>
        </form>
      )}

      {step === 2 && (
        <form className="form" onSubmit={otpSubmit}>
          <h2 className="pub-step-title" ref={headingRef} tabIndex={-1}>
            Emaildəki kodu daxil edin
          </h2>
          {emailFallback ? (
            <p className="soft">
              Email göndərilmədi: server test rejimindədir. Aşağıdakı test
              kodundan istifadə edin.
            </p>
          ) : (
            <div className="notice" data-tone="done" role="status">
              <MailCheck size={20} aria-hidden="true" />
              <div>
                <strong>
                  {resent ? "Yeni kod göndərildi" : "Kod göndərildi"}
                </strong>
                <p>
                  6 rəqəmli kod <span className="pub-email">{details?.email}</span>{" "}
                  ünvanına göndərildi
                  {codeMinutes ? `; ${codeMinutes} dəqiqə etibarlıdır.` : "."}
                </p>
              </div>
            </div>
          )}
          {debugOtp ? (
            <div className="notice" data-tone="turn">
              <KeyRound size={20} aria-hidden="true" />
              <div>
                <strong>Test rejimi</strong>
                <p>
                  Development kodu: <span className="ref">{debugOtp}</span>
                </p>
              </div>
            </div>
          ) : null}
          <AuthField
            name="otp"
            label="Təsdiq kodu"
            className="pub-otp"
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9]{6}"
            minLength={6}
            maxLength={6}
            required
            error={errors.otp}
          />
          <FormError message={error} />
          <div className="pub-form-actions">
            <button className="btn" type="button" onClick={backToDetails}>
              <ArrowLeft size={18} aria-hidden="true" /> Geri
            </button>
            <button className="btn btn-primary" disabled={busy}>
              Kodu yoxla
            </button>
          </div>
          <button
            type="button"
            className="btn btn-quiet btn-sm pub-resend"
            onClick={() => void resend()}
            disabled={busy}
          >
            <RotateCw size={16} aria-hidden="true" /> Kod gəlmədi? Yenidən göndər
          </button>
        </form>
      )}

      {step === 3 && (
        <form className="form" onSubmit={passwordSubmit}>
          <h2 className="pub-step-title" ref={headingRef} tabIndex={-1}>
            Şifrə təyin edin
          </h2>
          {details ? (
            <div className="sheet pub-preview">
              <p className="pub-preview-title">
                Hesab bu məlumatlarla yaradılacaq
              </p>
              <dl className="facts">
                <dt>Ad, soyad</dt>
                <dd>
                  {details.first_name} {details.last_name} {details.father_name}
                </dd>
                <dt>Tələbə bileti</dt>
                <dd className="num">{details.student_card_number}</dd>
                <dt>Email</dt>
                <dd className="pub-email">{details.email}</dd>
                {details.phone ? (
                  <>
                    <dt>Telefon</dt>
                    <dd className="num">{details.phone}</dd>
                  </>
                ) : null}
                {details.faculty ? (
                  <>
                    <dt>Fakültə</dt>
                    <dd>{details.faculty}</dd>
                  </>
                ) : null}
                {details.specialty ? (
                  <>
                    <dt>İxtisas</dt>
                    <dd>{details.specialty}</dd>
                  </>
                ) : null}
                {details.group_number ? (
                  <>
                    <dt>Qrup</dt>
                    <dd className="num">{details.group_number}</dd>
                  </>
                ) : null}
              </dl>
              <button
                type="button"
                className="btn btn-quiet btn-sm"
                onClick={backToDetails}
              >
                Məlumatları düzəlt
              </button>
            </div>
          ) : null}
          <AuthField
            name="password"
            label="Şifrə"
            type={showPassword ? "text" : "password"}
            autoComplete="new-password"
            required
            hint="Ən azı 8 simvol. Yalnız rəqəmlərdən ibarət, çox yayılmış və ya adınıza, emailinizə bənzəyən şifrə qəbul olunmur."
            error={errors.password}
          />
          <AuthField
            name="password_confirm"
            label="Şifrəni təkrar edin"
            type={showPassword ? "text" : "password"}
            autoComplete="new-password"
            required
            error={errors.password_confirm}
          />
          <label className="check">
            <input
              type="checkbox"
              checked={showPassword}
              onChange={(event) => setShowPassword(event.target.checked)}
            />
            Şifrəni göstər
          </label>
          <div className="notice pub-irrev-notice">
            <AlertOctagon size={20} aria-hidden="true" />
            <div>
              <strong>Bu addım geri qaytarılmır</strong>
              <p>
                Düyməni basanda hesab yaradılır və ofisin təsdiqinə göndərilir.
                Ad, tələbə bileti və email sonra portalda dəyişdirilmir. Şifrəni
                10 dəqiqə ərzində təyin edin, əks halda kodu yenidən almaq
                lazım olacaq.
              </p>
            </div>
          </div>
          <FormError message={error} />
          <button className="btn btn-primary btn-lg" disabled={busy}>
            {busy ? "Hesab yaradılır…" : "Qeydiyyatı tamamla"}
          </button>
        </form>
      )}

      <p className="pub-auth-switch">
        Hesabınız var? <Link href="/login">Daxil olun</Link>
      </p>
    </AuthShell>
  );
}
