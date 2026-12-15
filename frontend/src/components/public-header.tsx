"use client";

import Link from "next/link";
import { useAuth } from "./providers";

export function PublicHeader() {
  const { user } = useAuth();
  return (
    <header className="public-header">
      <div className="container header-row">
        <Link className="brand" href="/">
          Innovation Hub
        </Link>
        <nav className="public-nav" aria-label="Əsas naviqasiya">
          <Link href="/news">Xəbərlər</Link>
          <Link href="/events">Tədbirlər</Link>
          <Link href="/programs">Proqramlar</Link>
        </nav>
        <div className="public-actions">
          <Link className="btn" href={user ? "/portal/dashboard" : "/login"}>
            {user ? "Kabinet" : "Daxil ol"}
          </Link>
          <Link
            className="btn btn-green"
            href={user ? "/portal/programs" : "/register"}
          >
            {user ? "Müraciət et" : "Qeydiyyat"}
          </Link>
        </div>
      </div>
    </header>
  );
}

export function PublicFooter() {
  return (
    <footer className="footer">
      <div className="container grid grid-3">
        <div>
          <div className="brand" style={{ color: "white" }}>
            Innovation Hub
          </div>
          <p>
            Tələbə ideyalarını dayanıqlı startaplara çevirən innovasiya məkanı.
          </p>
        </div>
        <div>
          <strong>Keçidlər</strong>
          <p>
            <Link href="/news">Xəbərlər</Link>
            <br />
            <Link href="/events">Tədbirlər</Link>
            <br />
            <Link href="/programs">Proqramlar</Link>
          </p>
        </div>
        <div>
          <strong>Hesab</strong>
          <p>
            <Link href="/login">Daxil ol</Link>
            <br />
            <Link href="/register">Yeni hesab</Link>
            <br />
            <Link href="/forgot-password">Şifrəni unutmuşam</Link>
          </p>
        </div>
      </div>
    </footer>
  );
}
