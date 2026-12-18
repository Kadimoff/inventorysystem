"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  Bell,
  Boxes,
  ClipboardList,
  FileText,
  Gauge,
  Lightbulb,
  ListChecks,
  LogOut,
  UserRound,
  Users,
  type LucideIcon,
} from "lucide-react";
import { useEffect } from "react";
import { api } from "@/lib/api";
import type { Paginated, Notification } from "@/lib/types";
import { useAuth } from "./providers";
import { RemoteImage } from "./remote-image";
import { Brand } from "./public-header";
import { statusInfo } from "./status";
import { ThemeToggle } from "./theme-toggle";

type NavItem = { href: string; label: string; icon: LucideIcon; short?: string };

const GROUPS: Array<{ label: string; items: NavItem[] }> = [
  {
    label: "Əsas",
    items: [
      { href: "/portal/dashboard", label: "İcmal", icon: Gauge },
      { href: "/portal/applications", label: "Müraciətlər", icon: FileText },
      { href: "/portal/programs", label: "Proqramlar", icon: ClipboardList },
    ],
  },
  {
    label: "Komanda və ideya",
    items: [
      { href: "/portal/teams", label: "Komandalar", icon: Users },
      { href: "/portal/ideas", label: "İdeyalar", icon: Lightbulb },
      {
        href: "/portal/resources",
        label: "Avadanlıq sorğuları",
        short: "Avadanlıq",
        icon: Boxes,
      },
    ],
  },
  {
    label: "Hesab",
    items: [
      { href: "/portal/surveys", label: "Sorğular", icon: ListChecks },
      { href: "/portal/notifications", label: "Bildirişlər", icon: Bell },
      { href: "/portal/profile", label: "Profil", icon: UserRound },
    ],
  },
];

const MOBILE: NavItem[] = [
  { href: "/portal/dashboard", label: "İcmal", icon: Gauge },
  { href: "/portal/applications", label: "Müraciət", icon: FileText },
  { href: "/portal/programs", label: "Proqram", icon: ClipboardList },
  { href: "/portal/notifications", label: "Bildiriş", icon: Bell },
  { href: "/portal/profile", label: "Profil", icon: UserRound },
];

function useUnread(enabled: boolean) {
  return useQuery({
    queryKey: ["notifications", "unread"],
    queryFn: () => api<Paginated<Notification>>("/notifications/?limit=1"),
    enabled,
    refetchInterval: 60_000,
    select: (result) => result.meta.unread || 0,
  });
}

export function Avatar({ size = 36 }: { size?: number }) {
  const { user } = useAuth();
  return (
    <span className="avatar" style={{ width: size, height: size }}>
      {user?.avatar_url ? (
        <RemoteImage src={user.avatar_url} alt="" />
      ) : (
        (user?.full_name || user?.username || "T").charAt(0).toUpperCase()
      )}
    </span>
  );
}

export function PortalShell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const { user, ready, logout } = useAuth();
  const approved = user?.account_status === "approved";
  const unread = useUnread(Boolean(user && approved));

  useEffect(() => {
    if (!ready) return;
    if (!user) router.replace(`/login?next=${encodeURIComponent(path)}`);
    else if (!approved && path !== "/portal/pending")
      router.replace("/portal/pending");
  }, [ready, user, approved, router, path]);

  if (!ready || !user)
    return (
      <div className="portal-loading" aria-busy="true">
        Kabinet açılır…
      </div>
    );

  if (!approved) {
    return (
      <div className="portal-solo">
        <header className="wrap site-header-row">
          <Brand sub="Tələbə kabineti" />
          <ThemeToggle />
          <button
            type="button"
            className="btn btn-quiet"
            onClick={() => void logout()}
          >
            <LogOut size={18} /> Çıxış
          </button>
        </header>
        <main id="main" className="wrap">
          {children}
        </main>
      </div>
    );
  }

  const isActive = (href: string) =>
    path === href || path.startsWith(`${href}/`);

  return (
    <div className="portal">
      <aside className="portal-rail" aria-label="Kabinet menyusu">
        <Brand sub="Tələbə kabineti" />
        <nav className="rail-nav">
          {GROUPS.map((group) => (
            <div key={group.label} className="rail-section">
              <div className="rail-group">{group.label}</div>
              {group.items.map(({ href, label, icon: Icon }) => (
                <Link
                  key={href}
                  className="rail-link"
                  href={href}
                  aria-current={isActive(href) ? "page" : undefined}
                >
                  <Icon size={19} strokeWidth={1.8} />
                  {label}
                  {href === "/portal/notifications" && unread.data ? (
                    <span className="rail-count" aria-label={`${unread.data} oxunmamış`}>
                      {unread.data}
                    </span>
                  ) : null}
                </Link>
              ))}
            </div>
          ))}
        </nav>
        <div className="rail-foot">
          <Link className="rail-user" href="/portal/profile">
            <Avatar />
            <span style={{ minWidth: 0 }}>
              <strong>{user.full_name || user.username}</strong>
              <span className="faint">{user.email}</span>
            </span>
          </Link>
          <ThemeToggle variant="rail" />
          <button
            type="button"
            className="rail-link"
            onClick={() => void logout()}
          >
            <LogOut size={19} strokeWidth={1.8} />
            Çıxış
          </button>
        </div>
      </aside>
      <main id="main" className="portal-main">
        <div className="mobile-top">
          <Brand sub="Tələbə kabineti" />
          <ThemeToggle />
          <Link href="/portal/profile" aria-label="Profil">
            <Avatar size={34} />
          </Link>
        </div>
        {children}
      </main>
      <nav className="mobile-bar" aria-label="Mobil naviqasiya">
        {MOBILE.map(({ href, label, icon: Icon }) => (
          <Link
            key={href}
            href={href}
            aria-current={isActive(href) ? "page" : undefined}
          >
            <Icon size={21} strokeWidth={1.8} />
            {label}
          </Link>
        ))}
      </nav>
    </div>
  );
}

/** Page header inside the portal. */
export function PortalTop({
  title,
  children,
  actions,
}: {
  title: string;
  /** one supporting line under the title */
  children?: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <header className="portal-head">
      <div>
        <h1>{title}</h1>
        {children ? <p>{children}</p> : null}
      </div>
      {actions ? <div className="cluster">{actions}</div> : null}
    </header>
  );
}

/** Account status shown in words, never as a raw enum. */
export function AccountBadge() {
  const { user } = useAuth();
  const info = statusInfo(user?.account_status);
  return (
    <span className="tag" data-tone={info.tone}>
      {info.label}
    </span>
  );
}
