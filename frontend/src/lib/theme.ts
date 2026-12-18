/**
 * Site theme: dark (default) or light glass. The choice lives in
 * localStorage under THEME_KEY and on <html data-theme>; the CSS reads only
 * the attribute (globals.css `:root[data-theme="light"]`).
 *
 * Kept outside the "use client" toggle so the server layout can inline
 * THEME_INIT_SCRIPT in <head> (it applies the stored theme before first paint).
 */

export type Theme = "dark" | "light";

export const THEME_KEY = "innovation-theme";

/** Browser chrome colour per theme (= --background, as hex). */
export const THEME_COLOR: Record<Theme, string> = {
  dark: "#050a13",
  light: "#f1f7fb",
};

export const THEME_INIT_SCRIPT = `(function(){try{var t=localStorage.getItem(${JSON.stringify(
  THEME_KEY,
)});if(t!=="light"&&t!=="dark")return;document.documentElement.dataset.theme=t;var c=${JSON.stringify(
  THEME_COLOR,
)}[t];var s=function(){var m=document.querySelector('meta[name="theme-color"]');if(m)m.setAttribute("content",c)};s();document.addEventListener("DOMContentLoaded",s)}catch(e){}})();`;

export function readTheme(): Theme {
  return document.documentElement.dataset.theme === "light" ? "light" : "dark";
}

export function applyTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  document
    .querySelector('meta[name="theme-color"]')
    ?.setAttribute("content", THEME_COLOR[theme]);
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch {
    // storage blocked (private mode): the choice holds for this page only
  }
}
