"use client";

import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation } from "@tanstack/react-query";
import { ArrowLeft, LockKeyhole } from "lucide-react";
import { api } from "@/lib/api";
import { PortalTop } from "@/components/portal-shell";
import { useAuth } from "@/components/providers";
import { apiFieldErrors, describedBy, Field, FormError } from "../_parts/ui";

const schema = z
  .object({
    current_password: z.string().min(1, "Cari şifrəni yazın."),
    password: z.string().min(8, "Yeni şifrə ən azı 8 simvol olmalıdır."),
    password_confirm: z.string().min(1, "Yeni şifrəni təkrar yazın."),
  })
  .refine((values) => values.password === values.password_confirm, {
    path: ["password_confirm"],
    message: "Şifrələr eyni deyil.",
  })
  .refine((values) => values.password !== values.current_password, {
    path: ["password"],
    message: "Yeni şifrə cari şifrədən fərqli olmalıdır.",
  });
type Values = z.infer<typeof schema>;

export default function AccountPage() {
  const router = useRouter();
  const { logout } = useAuth();
  const [show, setShow] = useState(false);
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    mode: "onTouched",
    defaultValues: { current_password: "", password: "", password_confirm: "" },
  });
  const change = useMutation({
    mutationFn: (values: Values) =>
      api("/auth/password/change/", { method: "POST", body: JSON.stringify(values) }),
    onSuccess: async () => {
      await logout();
      router.push("/login?password=changed");
    },
    onError: (error) => {
      const fields = apiFieldErrors(error);
      for (const key of ["current_password", "password", "password_confirm"] as const)
        if (fields[key]) form.setError(key, { type: "server", message: fields[key] });
    },
  });
  const errors = form.formState.errors;
  const err = (key: keyof Values) => errors[key]?.message;
  const type = show ? "text" : "password";

  return (
    <div className="portal-page">
      <PortalTop
        title="Hesab təhlükəsizliyi"
        actions={
          <Link className="btn btn-quiet" href="/portal/profile">
            <ArrowLeft size={18} aria-hidden="true" />
            Profil
          </Link>
        }
      >
        Şifrəni dəyişdikdən sonra bütün cihazlardakı sessiyalar bağlanır və
        yenidən daxil olmalı olacaqsınız.
      </PortalTop>

      <form
        className="form form-narrow account-form"
        noValidate
        onSubmit={form.handleSubmit((values) => change.mutate(values))}
      >
        <div className="cluster">
          <LockKeyhole size={20} aria-hidden="true" />
          <strong>Şifrəni dəyiş</strong>
        </div>
        <Field id="current_password" label="Cari şifrə" error={err("current_password")}>
          <input
            id="current_password"
            className="input"
            type={type}
            autoComplete="current-password"
            aria-invalid={err("current_password") ? true : undefined}
            aria-describedby={describedBy("current_password", false, err("current_password"))}
            {...form.register("current_password")}
          />
        </Field>
        <Field
          id="password"
          label="Yeni şifrə"
          hint="Ən azı 8 simvol; çox sadə və ya yalnız rəqəmdən ibarət şifrə qəbul edilmir."
          error={err("password")}
        >
          <input
            id="password"
            className="input"
            type={type}
            autoComplete="new-password"
            aria-invalid={err("password") ? true : undefined}
            aria-describedby={describedBy("password", true, err("password"))}
            {...form.register("password")}
          />
        </Field>
        <Field id="password_confirm" label="Yeni şifrə təkrar" error={err("password_confirm")}>
          <input
            id="password_confirm"
            className="input"
            type={type}
            autoComplete="new-password"
            aria-invalid={err("password_confirm") ? true : undefined}
            aria-describedby={describedBy("password_confirm", false, err("password_confirm"))}
            {...form.register("password_confirm")}
          />
        </Field>
        <label className="check">
          <input type="checkbox" checked={show} onChange={(event) => setShow(event.target.checked)} />
          <span>Şifrələri göstər</span>
        </label>
        {change.isError && !Object.keys(errors).length ? (
          <FormError error={change.error} />
        ) : null}
        <div className="step-actions">
          <button type="submit" className="btn btn-primary" disabled={change.isPending}>
            {change.isPending ? "Yenilənir…" : "Şifrəni yenilə"}
          </button>
        </div>
      </form>
    </div>
  );
}
