"use client";

import Link from "next/link";
import { Eye, EyeOff, LogIn } from "lucide-react";
import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/providers";

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const f = new FormData(e.currentTarget);
    try {
      const auth = await login(
        String(f.get("identifier")),
        String(f.get("password")),
      );
      router.push(
        auth.user.account_status === "approved"
          ? "/portal/dashboard"
          : "/portal/pending",
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Giriş alınmadı");
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="auth-page">
      <section className="auth-art">
        <div>
          <div className="eyebrow">Innovation Hub</div>
          <h1>Yenidən xoş gəldiniz</h1>
          <p>
            Tələbə komandalarına, universitet resurslarına və inkubasiya
            proqramlarına vahid hesabla qoşulun.
          </p>
        </div>
      </section>
      <section className="auth-form">
        <form className="form-shell form-grid" onSubmit={submit}>
          <div>
            <div className="eyebrow">Tələbə portalı</div>
            <h2>Daxil ol</h2>
            <p className="muted">
              Email, tələbə bileti və ya istifadəçi adından istifadə edin.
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
            />
          </div>
          <div className="field">
            <div style={{ display: "flex", justifyContent: "space-between" }}>
              <label htmlFor="password">Şifrə</label>
              <Link
                href="/forgot-password"
                style={{ color: "var(--blue)", fontSize: 14 }}
              >
                Şifrəni unutmusunuz?
              </Link>
            </div>
            <div style={{ position: "relative" }}>
              <input
                className="input"
                id="password"
                name="password"
                required
                type={show ? "text" : "password"}
                autoComplete="current-password"
              />
              <button
                type="button"
                aria-label="Şifrəni göstər"
                onClick={() => setShow(!show)}
                style={{
                  position: "absolute",
                  right: 10,
                  top: 11,
                  border: 0,
                  background: "transparent",
                }}
              >
                {show ? <EyeOff size={20} /> : <Eye size={20} />}
              </button>
            </div>
          </div>
          {error && (
            <div className="error" role="alert">
              {error}
            </div>
          )}
          <button className="btn btn-primary" disabled={busy}>
            {busy ? (
              "Yoxlanılır…"
            ) : (
              <>
                Daxil ol <LogIn size={18} />
              </>
            )}
          </button>
          <p className="muted" style={{ textAlign: "center" }}>
            Hesabınız yoxdur?{" "}
            <Link
              href="/register"
              style={{ color: "var(--blue)", fontWeight: 700 }}
            >
              Qeydiyyatdan keçin
            </Link>
          </p>
          <Link href="/" style={{ textAlign: "center", fontSize: 14 }}>
            ← Ana səhifə
          </Link>
        </form>
      </section>
    </main>
  );
}
