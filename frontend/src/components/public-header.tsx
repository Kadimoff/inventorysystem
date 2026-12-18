"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Menu, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useAuth } from "./providers";
import { ThemeToggle } from "./theme-toggle";
import { BrandMark } from "./ui/motif";

const NAV = [
  ["/rezervasiya", "Rezervasiya"],
  ["/programs", "Proqramlar"],
  ["/announcements", "Elanlar"],
  ["/news", "Xəbərlər"],
  ["/events", "Tədbirlər"],
] as const;

export function Brand({ sub = "Startap və Texnologiya Transferi Ofisi" }: { sub?: string }) {
  return (
    <Link className="brand" href="/" aria-label="ADNSU İnnovasiya Platforması, ana səhifə">
      <BrandMark />
      <span className="brand-name">
        <strong>ADNSU İnnovasiya</strong>
        <span>{sub}</span>
      </span>
    </Link>
  );
}

export function PublicHeader() {
  const { user } = useAuth();
  const path = usePathname();
  const [open, setOpen] = useState(false);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setOpen(false);
  }, [path]);
  const approved = user?.account_status === "approved";
  return (
    <header className="site-header">
      <a className="skip-link" href="#main">
        Məzmuna keç
      </a>
      <div className="wrap site-header-row">
        <Brand />
        <nav
          id="site-nav"
          className="site-nav"
          aria-label="Əsas naviqasiya"
          data-open={open}
        >
          {NAV.map(([href, label]) => (
            <Link
              key={href}
              href={href}
              aria-current={path.startsWith(href) ? "page" : undefined}
            >
              {label}
            </Link>
          ))}
          <ThemeToggle variant="menu" />
        </nav>
        <div className="site-actions">
          <ThemeToggle />
          <Link
            className="btn btn-quiet btn-hide-sm"
            href={user ? "/portal/dashboard" : "/login"}
          >
            {user ? "Kabinet" : "Daxil ol"}
          </Link>
          <Link
            className="btn btn-primary"
            href={
              user
                ? approved
                  ? "/portal/applications/new"
                  : "/portal/pending"
                : "/register"
            }
          >
            {user ? "Müraciət et" : "Qeydiyyat"}
          </Link>
          <button
            type="button"
            className="btn btn-quiet menu-toggle"
            aria-expanded={open}
            aria-controls="site-nav"
            onClick={() => setOpen((value) => !value)}
          >
            {open ? <X size={20} /> : <Menu size={20} />}
            <span className="sr-only">Menyu</span>
          </button>
        </div>
      </div>
    </header>
  );
}

const CATEGORY_LINKS = [
  ["startup_support", "Startap dəstəyi"],
  ["ip_patent", "Əqli mülkiyyət və patent"],
  ["tech_transfer", "Texnologiya transferi"],
  ["prototype_lab", "Prototip və laboratoriya"],
  ["mentorship", "Mentorluq"],
] as const;

export function PublicFooter() {
  const year = new Date().getFullYear();
  return (
    <footer className="site-footer">
      <div className="wrap site-footer-grid">
        <div className="stack">
          <Brand />
          <p>
            Azərbaycan Dövlət Neft və Sənaye Universitetinin Startap və
            Texnologiya Transferi Ofisi. Hər müraciət nömrələnir, cavabı
            portalda gəlir.
          </p>
        </div>
        <div>
          <h2>Portal</h2>
          <ul>
            {NAV.map(([href, label]) => (
              <li key={href}>
                <Link href={href}>{label}</Link>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h2>Müraciət növləri</h2>
          <ul>
            {CATEGORY_LINKS.map(([value, label]) => (
              <li key={value}>
                <Link href={`/portal/applications/new?category=${value}`}>
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h2>Hesab</h2>
          <ul>
            <li>
              <Link href="/login">Daxil ol</Link>
            </li>
            <li>
              <Link href="/register">Qeydiyyat</Link>
            </li>
            <li>
              <Link href="/forgot-password">Şifrəni bərpa et</Link>
            </li>
          </ul>
        </div>
      </div>
      <div className="wrap site-footer-base">
        <span>© {year} ADNSU Startap və Texnologiya Transferi Ofisi</span>
        <span>ADNSU İnnovasiya Platforması</span>
      </div>
    </footer>
  );
}
