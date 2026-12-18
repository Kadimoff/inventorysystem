"use client";

import { Moon, Sun } from "lucide-react";
import { applyTheme, readTheme } from "@/lib/theme";

const CLASS = {
  icon: "btn btn-quiet theme-toggle",
  rail: "rail-link theme-toggle",
  menu: "theme-toggle theme-toggle-menu",
} as const;

/**
 * Switches between the dark (default) and the light glass theme.
 *
 * Both faces are rendered and CSS shows the one for the current
 * <html data-theme> (globals.css, "theme toggle"), so the icon and the
 * accessible name are right from the first paint, before hydration, and every
 * toggle on the page stays in step without React state.
 *
 * - `icon`: an icon button with a visually hidden name (headers).
 * - `rail`: a portal rail row with icon and visible label.
 * - `menu`: a row in the public header's mobile menu (≤ 860px), where the
 *   header row has no room for one more button.
 */
export function ThemeToggle({ variant = "icon" }: { variant?: keyof typeof CLASS }) {
  const toggle = () => applyTheme(readTheme() === "light" ? "dark" : "light");
  const labelClass = variant === "icon" ? "sr-only" : undefined;
  const size = variant === "icon" ? 20 : 19;
  return (
    <button type="button" className={CLASS[variant]} onClick={toggle}>
      <span className="theme-face" data-face="dark">
        <Sun size={size} strokeWidth={1.8} aria-hidden="true" />
        <span className={labelClass}>Açıq tema</span>
      </span>
      <span className="theme-face" data-face="light">
        <Moon size={size} strokeWidth={1.8} aria-hidden="true" />
        <span className={labelClass}>Tünd tema</span>
      </span>
    </button>
  );
}
