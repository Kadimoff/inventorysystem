"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { ArrowLeft, ExternalLink, MailCheck } from "lucide-react";
import { api } from "@/lib/api";
import {
  AuthField,
  AuthShell,
  errorMessage,
  fieldErrors,
  FormError,
} from "../register/auth-shell";

export default function ForgotPasswordPage() {
  const [message, setMessage] = useState("");
  const [debugResetUrl, setDebugResetUrl] = useState("");
  const [error, setError] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setErrors({});
    const f = new FormData(e.currentTarget);
    try {
      const r = await api<{
        data: { message: string; debug_reset_url?: string };
      }>("/auth/password/forgot/", {
        method: "POST",
        body: JSON.stringify({ identifier: f.get("identifier") }),
      });
      setMessage(r.data.message);
      setDebugResetUrl(r.data.debug_reset_url || "");
    } catch (err) {
      setError(errorMessage(err, "Sorğu alınmadı."));
      setErrors(fieldErrors(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      seed="sifre-berpa"
      title="Şifrə emaildəki linklə yenilənir"
      note={
        <p>
          Hesabınıza bağlı emailə birdəfəlik link göndərilir. Link 30 dəqiqə
          etibarlıdır; yeni şifrəni həmin linkin açdığı səhifədə təyin
          edirsiniz.
        </p>
      }
    >
      <header className="pub-auth-head">
        <h1>Şifrəni bərpa et</h1>
        <p className="soft">
          Hesaba bağlı email və ya tələbə bileti nömrəsini yazın.
        </p>
      </header>

      <form className="form" onSubmit={submit}>
        <AuthField
          name="identifier"
          label="Email və ya tələbə bileti"
          autoComplete="username"
          spellCheck={false}
          required
          error={errors.identifier}
        />
        {message ? (
          <div className="notice" data-tone="done" role="status">
            <MailCheck size={20} aria-hidden="true" />
            <div>
              <strong>Sorğu qəbul edildi</strong>
              <p>{message} Emaili görmürsünüzsə, spam qovluğunu da yoxlayın.</p>
            </div>
          </div>
        ) : null}
        {debugResetUrl ? (
          <Link className="btn" href={debugResetUrl}>
            <ExternalLink size={18} aria-hidden="true" /> Development yeniləmə
            linkini aç
          </Link>
        ) : null}
        <FormError message={error} />
        <button className="btn btn-primary btn-lg" disabled={busy}>
          {busy
            ? "Göndərilir…"
            : message
              ? "Linki yenidən göndər"
              : "Yeniləmə linki göndər"}
        </button>
      </form>

      <p className="pub-auth-switch">
        <Link className="pub-back" href="/login">
          <ArrowLeft size={18} aria-hidden="true" /> Girişə qayıt
        </Link>
      </p>
    </AuthShell>
  );
}
