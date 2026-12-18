"use client";

import Link from "next/link";
import { ArrowLeft, Eye, EyeOff, LogIn } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/providers";
import { Brand } from "@/components/public-header";
import { Goel } from "@/components/ui/motif";
import { KnotTrackDemo } from "@/components/ui/knot-track-demo";

/** Only same-site portal paths are honoured as a return target. */
function nextTarget() {
  if (typeof window === "undefined") return null;
  const next = new URLSearchParams(window.location.search).get("next");
  return next && next.startsWith("/portal/") && !next.startsWith("//")
    ? next
    : null;
}

export default function LoginPage() {
  const { login, user, ready } = useAuth();
  const router = useRouter();
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (ready && user)
      router.replace(
        user.account_status === "approved"
          ? nextTarget() || "/portal/dashboard"
          : "/portal/pending",
      );
  }, [ready, user, router]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData(event.currentTarget);
    try {
      const auth = await login(
        String(form.get("identifier")).trim(),
        String(form.get("password")),
      );
      router.push(
        auth.user.account_status === "approved"
          ? nextTarget() || "/portal/dashboard"
          : "/portal/pending",
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Giriş alınmadı. Məlumatları yoxlayıb yenidən cəhd edin.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth">
      <aside className="auth-art">
        <Brand />
        <div className="auth-art-body stack" style={{ "--gap": "24px" } as React.CSSProperties}>
          <div className="auth-art-motif" aria-hidden="true">
            <Goel seed="kabinet" k={8} />
          </div>
          <h2>Müraciətlərin, komandan və qərarlar bir yerdə.</h2>
          <p>
            Göndərdiyin hər müraciətin hansı düyündə olduğunu, ofisin cavabını
            və proqram qərarlarını kabinetində görürsən.
          </p>
          <KnotTrackDemo label="Bir müraciətin yolu" />
        </div>
        <Link className="auth-back" href="/">
          <ArrowLeft size={16} /> Ana səhifə
        </Link>
      </aside>

      <main id="main" className="auth-panel">
        <form className="auth-form" onSubmit={submit} noValidate={false}>
          <div className="stack" style={{ "--gap": "8px" } as React.CSSProperties}>
            <h1>Daxil ol</h1>
            <p className="soft">
              Email, tələbə bileti nömrəsi və ya istifadəçi adı ilə.
            </p>
          </div>

          <div className="field">
            <label htmlFor="identifier">Email və ya tələbə bileti</label>
            <input
              className="input"
              id="identifier"
              name="identifier"
              required
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              aria-invalid={error ? true : undefined}
            />
          </div>

          <div className="field">
            <div className="spread" style={{ alignItems: "baseline" }}>
              <label htmlFor="password">Şifrə</label>
              <Link className="faint" href="/forgot-password">
                Şifrəni unutmusan?
              </Link>
            </div>
            <div className="password-field">
              <input
                className="input"
                id="password"
                name="password"
                required
                type={show ? "text" : "password"}
                autoComplete="current-password"
                aria-invalid={error ? true : undefined}
              />
              <button
                type="button"
                className="password-toggle"
                aria-label={show ? "Şifrəni gizlət" : "Şifrəni göstər"}
                aria-pressed={show}
                onClick={() => setShow((value) => !value)}
              >
                {show ? <EyeOff size={19} /> : <Eye size={19} />}
              </button>
            </div>
          </div>

          {error ? (
            <div className="notice" data-tone="stop" role="alert">
              <LogIn size={18} aria-hidden="true" />
              <div>
                <strong>Giriş alınmadı</strong>
                <p>{error}</p>
              </div>
            </div>
          ) : null}

          <button className="btn btn-primary btn-lg btn-block" disabled={busy}>
            {busy ? "Yoxlanılır…" : "Daxil ol"}
          </button>

          <p className="auth-alt">
            Hesabın yoxdur? <Link href="/register">Qeydiyyatdan keç</Link>
            <span className="faint">
              Tələbə bileti və universitet emaili kifayətdir; hesabı ofis
              təsdiqləyir.
            </span>
          </p>
        </form>
      </main>
    </div>
  );
}
