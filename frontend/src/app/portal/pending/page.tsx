"use client";
import { Clock3, ShieldCheck, XCircle } from "lucide-react";
import { useAuth } from "@/components/providers";
import { PortalTop } from "@/components/portal-shell";
export default function Pending() {
  const { user, logout } = useAuth();
  const rejected = user?.account_status === "rejected";
  return (
    <>
      <PortalTop title="Hesab statusu" />
      <div
        className="card panel"
        style={{
          maxWidth: 700,
          margin: "70px auto",
          textAlign: "center",
          padding: 50,
        }}
      >
        {rejected ? (
          <XCircle size={58} color="var(--red)" />
        ) : (
          <Clock3 size={58} color="var(--orange)" />
        )}
        <h2>
          {rejected ? "Qeydiyyat sorğusu rədd edilib" : "Təsdiq gözlənilir"}
        </h2>
        <p className="page-copy" style={{ margin: "auto" }}>
          {rejected
            ? "Məlumatların dəqiqləşdirilməsi üçün Innovation Hub administratoru ilə əlaqə saxlayın."
            : "Emailiniz təsdiqlənib. Root administrator akademik məlumatlarınızı yoxladıqdan sonra portal funksiyaları açılacaq."}
        </p>
        <div style={{ marginTop: 25 }}>
          <span className={`badge ${rejected ? "badge-red" : "badge-orange"}`}>
            <ShieldCheck size={15} />
            {user?.account_status}
          </span>
        </div>
        <button
          className="btn"
          style={{ marginTop: 30 }}
          onClick={() => void logout()}
        >
          Çıxış
        </button>
      </div>
    </>
  );
}
