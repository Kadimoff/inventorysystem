"use client";
import Link from "next/link";
import { FormEvent, useState } from "react";
import { api } from "@/lib/api";
export default function Forgot() {
  const [message, setMessage] = useState("");
  const [debugResetUrl, setDebugResetUrl] = useState("");
  const [error, setError] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    try {
      const r = await api<{
        data: { message: string; debug_reset_url?: string };
      }>(
        "/auth/password/forgot/",
        {
          method: "POST",
          body: JSON.stringify({ identifier: f.get("identifier") }),
        },
      );
      setMessage(r.data.message);
      setDebugResetUrl(r.data.debug_reset_url || "");
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sorğu alınmadı");
    }
  }
  return (
    <main className="auth-page">
      <section className="auth-art">
        <div>
          <h1>Şifrəni bərpa et</h1>
          <p>
            Təhlükəsiz, birdəfəlik yeniləmə linki hesabınıza bağlı emailə
            göndəriləcək.
          </p>
        </div>
      </section>
      <section className="auth-form">
        <form className="form-shell form-grid" onSubmit={submit}>
          <h2>Şifrəni unutmusunuz?</h2>
          <p className="muted">
            Email və ya tələbə bileti nömrəsini daxil edin.
          </p>
          <div className="field">
            <label>Hesab identifikatoru</label>
            <input className="input" name="identifier" required />
          </div>
          {message && <div className="toast">{message}</div>}
          {debugResetUrl && (
            <Link className="btn" href={debugResetUrl}>
              Development yeniləmə linkini aç
            </Link>
          )}
          {error && <div className="error">{error}</div>}
          <button className="btn btn-primary">Yeniləmə linki göndər</button>
          <Link href="/login" style={{ textAlign: "center" }}>
            ← Girişə qayıt
          </Link>
        </form>
      </section>
    </main>
  );
}
