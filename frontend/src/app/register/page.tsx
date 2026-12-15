"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { api, setAccessToken } from "@/lib/api";
import type { AuthPayload } from "@/lib/types";
import { useAuth } from "@/components/providers";

type Details = {
  first_name: string;
  last_name: string;
  father_name: string;
  student_card_number: string;
  email: string;
};
export default function RegisterPage() {
  const router = useRouter();
  const { reload } = useAuth();
  const [step, setStep] = useState(1);
  const [details, setDetails] = useState<Details | null>(null);
  const [challenge, setChallenge] = useState<number>();
  const [registrationToken, setRegistrationToken] = useState("");
  const [debugOtp, setDebugOtp] = useState("");
  const [emailFallback, setEmailFallback] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function detailsSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const f = new FormData(e.currentTarget);
    const payload = Object.fromEntries(f) as unknown as Details;
    try {
      const r = await api<{
        data: {
          challenge_id: number;
          debug_otp?: string;
          email_delivery?: string;
        };
      }>("/auth/register/otp/request/", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setDetails(payload);
      setChallenge(r.data.challenge_id);
      setDebugOtp(r.data.debug_otp || "");
      setEmailFallback(r.data.email_delivery === "debug_fallback");
      setStep(2);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Email göndərilmədi");
    } finally {
      setBusy(false);
    }
  }
  async function otpSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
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
      setError(err instanceof Error ? err.message : "Kod yoxlanmadı");
    } finally {
      setBusy(false);
    }
  }
  async function passwordSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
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
      setError(err instanceof Error ? err.message : "Qeydiyyat tamamlanmadı");
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="auth-page">
      <section className="auth-art">
        <div>
          <div className="eyebrow">Innovation Hub</div>
          <h1>Potensialını işə sal.</h1>
          <p>
            İdeyanızı təqdim edin, komanda qurun, universitet resurslarına və
            proqramlara müraciət edin.
          </p>
        </div>
      </section>
      <section className="auth-form">
        <div className="form-shell">
          <div className="eyebrow">Yeni hesab</div>
          <h2>Qeydiyyat</h2>
          <p className="muted">
            Email təsdiqindən sonra hesabınız root təsdiqinə göndəriləcək.
          </p>
          <div className="steps">
            {["Məlumat", "Təsdiq", "Şifrə"].map((x, i) => (
              <div className={`step ${step >= i + 1 ? "active" : ""}`} key={x}>
                <span>{i + 1}</span>
                <small>{x}</small>
              </div>
            ))}
          </div>
          {step === 1 && (
            <form className="form-grid" onSubmit={detailsSubmit}>
              <div className="grid grid-2">
                <div className="field">
                  <label>Ad</label>
                  <input className="input" name="first_name" required />
                </div>
                <div className="field">
                  <label>Soyad</label>
                  <input className="input" name="last_name" required />
                </div>
              </div>
              <div className="field">
                <label>Ata adı</label>
                <input className="input" name="father_name" required />
              </div>
              <div className="field">
                <label>Tələbə bileti</label>
                <input className="input" name="student_card_number" required />
              </div>
              <div className="field">
                <label>Email</label>
                <input className="input" name="email" type="email" required />
              </div>
              <button className="btn btn-primary" disabled={busy}>
                Təsdiq kodu göndər
              </button>
            </form>
          )}
          {step === 2 && (
            <form className="form-grid" onSubmit={otpSubmit}>
              <p className="muted">
                {emailFallback ? (
                  <>SMTP development rejimində əlçatan deyil. Aşağıdakı test kodundan istifadə edin.</>
                ) : (
                  <>6 rəqəmli kod <strong>{details?.email}</strong> ünvanına göndərildi.</>
                )}
              </p>
              {debugOtp && (
                <div className="toast">
                  Development kodu: <strong>{debugOtp}</strong>
                </div>
              )}
              <div className="field">
                <label>Təsdiq kodu</label>
                <input
                  className="input"
                  name="otp"
                  inputMode="numeric"
                  minLength={6}
                  maxLength={6}
                  required
                  style={{
                    textAlign: "center",
                    letterSpacing: ".5em",
                    fontSize: 24,
                  }}
                />
              </div>
              <div className="grid grid-2">
                <button
                  className="btn"
                  type="button"
                  onClick={() => setStep(1)}
                >
                  Geri
                </button>
                <button className="btn btn-primary" disabled={busy}>
                  Kodu yoxla
                </button>
              </div>
            </form>
          )}
          {step === 3 && (
            <form className="form-grid" onSubmit={passwordSubmit}>
              <div className="field">
                <label>Şifrə</label>
                <input
                  className="input"
                  name="password"
                  type="password"
                  autoComplete="new-password"
                  required
                />
              </div>
              <div className="field">
                <label>Şifrəni təkrar edin</label>
                <input
                  className="input"
                  name="password_confirm"
                  type="password"
                  autoComplete="new-password"
                  required
                />
              </div>
              <button className="btn btn-primary" disabled={busy}>
                Qeydiyyatı tamamla
              </button>
            </form>
          )}
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <p className="muted" style={{ textAlign: "center", marginTop: 24 }}>
            Hesabınız var?{" "}
            <Link
              href="/login"
              style={{ color: "var(--blue)", fontWeight: 700 }}
            >
              Daxil olun
            </Link>
          </p>
        </div>
      </section>
    </main>
  );
}
