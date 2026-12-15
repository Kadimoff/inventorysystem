"use client";
import Link from "next/link";
import { FormEvent, Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
function ResetContent() {
  const params = useSearchParams();
  const token = params.get("token") || "";
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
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
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Şifrə yenilənmədi");
    }
  }
  return (
    <main className="auth-page">
      <section className="auth-art">
        <div>
          <h1>Yeni şifrə</h1>
          <p>Başqa sistemlərdə istifadə etmədiyiniz güclü şifrə seçin.</p>
        </div>
      </section>
      <section className="auth-form">
        {done ? (
          <div className="form-shell">
            <h2>Şifrə yeniləndi</h2>
            <p className="toast">İndi yeni şifrənizlə daxil ola bilərsiniz.</p>
            <Link className="btn btn-primary" href="/login">
              Daxil ol
            </Link>
          </div>
        ) : (
          <form className="form-shell form-grid" onSubmit={submit}>
            <h2>Şifrəni yenilə</h2>
            <div className="field">
              <label>Yeni şifrə</label>
              <input
                className="input"
                type="password"
                name="password"
                required
              />
            </div>
            <div className="field">
              <label>Təkrar</label>
              <input
                className="input"
                type="password"
                name="password_confirm"
                required
              />
            </div>
            {!token && <div className="error">Yeniləmə tokeni yoxdur.</div>}
            {error && <div className="error">{error}</div>}
            <button className="btn btn-primary" disabled={!token}>
              Şifrəni saxla
            </button>
          </form>
        )}
      </section>
    </main>
  );
}

export default function Reset() {
  return (
    <Suspense fallback={<div className="empty">Yüklənir…</div>}>
      <ResetContent />
    </Suspense>
  );
}
