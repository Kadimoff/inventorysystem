"use client";

import Link from "next/link";
import { FormEvent, Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { AlertTriangle, ArrowRight, CheckCircle2, LogIn } from "lucide-react";
import { api } from "@/lib/api";
import {
  AuthField,
  AuthShell,
  errorMessage,
  fieldErrors,
  FormError,
} from "../register/auth-shell";

function ResetContent() {
  const params = useSearchParams();
  const token = params.get("token") || "";
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setErrors({});
    const f = new FormData(e.currentTarget);
    try {
      await api("/auth/password/reset/", {
        method: "POST",
        body: JSON.stringify({
          token,
          password: f.get("password"),
          password_confirm: f.get("password_confirm"),
        }),
      });
      setDone(true);
    } catch (err) {
      setError(errorMessage(err, "Şifrə yenilənmədi."));
      setErrors(fieldErrors(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      seed="yeni-sifre"
      title="Yeni şifrə köhnəsini əvəz edir"
      note={
        <p>
          Saxlayandan sonra bütün cihazlardakı açıq sessiyalar bağlanır və
          portala yeni şifrə ilə daxil olursunuz. Link yalnız bir dəfə işləyir.
        </p>
      }
    >
      <header className="pub-auth-head">
        <h1>{done ? "Şifrə yeniləndi" : "Yeni şifrə"}</h1>
        {done ? null : (
          <p className="soft">
            Başqa saytlarda istifadə etmədiyiniz şifrə seçin.
          </p>
        )}
      </header>

      {done ? (
        <div className="form">
          <div className="notice" data-tone="done" role="status">
            <CheckCircle2 size={20} aria-hidden="true" />
            <div>
              <strong>Hazırdır</strong>
              <p>İndi yeni şifrənizlə daxil ola bilərsiniz.</p>
            </div>
          </div>
          <Link className="btn btn-primary btn-lg" href="/login">
            <LogIn size={18} aria-hidden="true" /> Daxil ol
          </Link>
        </div>
      ) : (
        <form className="form" onSubmit={submit}>
          {!token ? (
            <div className="notice" data-tone="stop" role="alert">
              <AlertTriangle size={20} aria-hidden="true" />
              <div>
                <strong>Yeniləmə linki natamamdır</strong>
                <p>
                  Linkdə token yoxdur. Emaildəki linki tam açın və ya yeni
                  link istəyin.
                </p>
                <Link className="link-arrow" href="/forgot-password">
                  Yeni link istə <ArrowRight size={16} aria-hidden="true" />
                </Link>
              </div>
            </div>
          ) : null}
          <AuthField
            name="password"
            label="Yeni şifrə"
            type={showPassword ? "text" : "password"}
            autoComplete="new-password"
            required
            hint="Ən azı 8 simvol. Yalnız rəqəmlərdən ibarət, çox yayılmış və ya adınıza, emailinizə bənzəyən şifrə qəbul olunmur."
            error={errors.password}
          />
          <AuthField
            name="password_confirm"
            label="Yeni şifrəni təkrar edin"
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
          <FormError message={error} />
          <button className="btn btn-primary btn-lg" disabled={!token || busy}>
            {busy ? "Saxlanılır…" : "Şifrəni saxla"}
          </button>
        </form>
      )}

      <p className="pub-auth-switch">
        <Link href="/forgot-password">Yeni link lazımdır?</Link>
        <Link href="/login">Girişə qayıt</Link>
      </p>
    </AuthShell>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense
      fallback={
        <div className="portal-loading" aria-busy="true">
          Yüklənir…
        </div>
      }
    >
      <ResetContent />
    </Suspense>
  );
}
