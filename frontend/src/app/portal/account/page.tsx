"use client";
import { FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { LockKeyhole } from "lucide-react";
import { api } from "@/lib/api";
import { PortalTop } from "@/components/portal-shell";
import { useAuth } from "@/components/providers";
export default function Account() {
  const router = useRouter();
  const { logout } = useAuth();
  const mutation = useMutation({
    mutationFn: (body: object) =>
      api("/auth/password/change/", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: async () => {
      await logout();
      router.push("/login?password=changed");
    },
  });
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    mutation.mutate(Object.fromEntries(new FormData(e.currentTarget)));
  }
  return (
    <>
      <PortalTop title="Hesab təhlükəsizliyi">
        <p className="page-copy">
          Şifrə dəyişdikdə bütün aktiv sessiyalar bağlanır.
        </p>
      </PortalTop>
      <form className="form-shell form-grid" onSubmit={submit}>
        <div className="icon-box">
          <LockKeyhole />
        </div>
        <div className="field">
          <label>Cari şifrə</label>
          <input
            className="input"
            type="password"
            name="current_password"
            autoComplete="current-password"
            required
          />
        </div>
        <div className="field">
          <label>Yeni şifrə</label>
          <input
            className="input"
            type="password"
            name="password"
            autoComplete="new-password"
            minLength={8}
            required
          />
        </div>
        <div className="field">
          <label>Yeni şifrə təkrar</label>
          <input
            className="input"
            type="password"
            name="password_confirm"
            autoComplete="new-password"
            minLength={8}
            required
          />
        </div>
        {mutation.error && (
          <div className="error">{mutation.error.message}</div>
        )}
        <button className="btn btn-primary" disabled={mutation.isPending}>
          Şifrəni yenilə
        </button>
      </form>
    </>
  );
}
