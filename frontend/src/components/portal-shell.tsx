"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Bell,
  Boxes,
  ClipboardList,
  Gauge,
  GraduationCap,
  Lightbulb,
  LogOut,
  Settings,
  Users,
} from "lucide-react";
import { useEffect } from "react";
import { useAuth } from "./providers";
import { RemoteImage } from "./remote-image";

const links = [
  ["/portal/dashboard", "İcmal", Gauge],
  ["/portal/teams", "Komandalar", Users],
  ["/portal/ideas", "İdeyalar", Lightbulb],
  ["/portal/resources", "Məhsul sorğuları", Boxes],
  ["/portal/programs", "Proqramlar", ClipboardList],
  ["/portal/surveys", "Sorğular", GraduationCap],
  ["/portal/notifications", "Bildirişlər", Bell],
  ["/portal/profile", "Profil", Settings],
] as const;

export function PortalShell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const { user, ready, logout } = useAuth();
  useEffect(() => {
    if (!ready) return;
    if (!user) router.replace("/login");
    else if (user.account_status !== "approved" && path !== "/portal/pending")
      router.replace("/portal/pending");
  }, [ready, user, router, path]);
  if (!ready || !user) return <div className="empty">Portal hazırlanır…</div>;
  return (
    <div className="portal">
      <aside className="sidebar">
        <div className="sidebar-brand">
          Innovation Hub<small>Tələbə portalı</small>
        </div>
        <nav className="nav">
          {links.map(([href, label, Icon]) => (
            <Link
              key={href}
              className={`nav-link ${path.startsWith(href) ? "active" : ""}`}
              href={href}
            >
              <Icon size={20} />
              {label}
            </Link>
          ))}
        </nav>
        <div className="sidebar-foot">
          <button
            className="nav-link"
            onClick={() => void logout()}
            style={{ border: 0, background: "transparent" }}
          >
            <LogOut size={20} />
            Çıxış
          </button>
        </div>
      </aside>
      <main className="portal-main">{children}</main>
      <nav className="mobile-nav" aria-label="Mobil naviqasiya">
        {links.slice(0, 5).map(([href, label, Icon]) => (
          <Link key={href} className="nav-link" href={href}>
            <Icon size={21} />
            {label}
          </Link>
        ))}
      </nav>
    </div>
  );
}

export function PortalTop({
  title,
  children,
}: {
  title: string;
  children?: React.ReactNode;
}) {
  const { user } = useAuth();
  return (
    <div className="portal-top">
      <div>
        <h1>{title}</h1>
        {children}
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
        <span
          className={`badge ${user?.account_status === "approved" ? "badge-green" : "badge-orange"}`}
        >
          {user?.account_status}
        </span>
        <div className="avatar">
          {user?.avatar_url ? (
            <RemoteImage src={user.avatar_url} alt="Profil" />
          ) : (
            user?.full_name?.[0] || "T"
          )}
        </div>
      </div>
    </div>
  );
}
