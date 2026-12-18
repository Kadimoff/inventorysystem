---
name: Innovation Hub
description: "SSC visual language: deep navy, emerald primary, soft gold accent, glass surfaces over a live WebGL shader. Dark by default; light glass theme opt-in."
colors:
  background: "oklch(0.145 0.022 255)"
  foreground: "oklch(0.96 0.012 240)"
  card: "oklch(0.195 0.028 255)"
  primary: "oklch(0.7 0.16 162)"
  primary-foreground: "oklch(0.12 0.03 255)"
  secondary: "oklch(0.24 0.03 255)"
  muted: "oklch(0.22 0.025 255)"
  muted-foreground: "oklch(0.7 0.02 245)"
  accent: "oklch(0.83 0.13 84)"
  accent-foreground: "oklch(0.2 0.05 84)"
  destructive: "oklch(0.62 0.22 25)"
  border: "oklch(1 0 0 / 10%)"
  input: "oklch(1 0 0 / 14%)"
  glass-bg: "oklch(0.3 0.04 255 / 45%)"
  glass-border: "oklch(1 0 0 / 12%)"
  glass-highlight: "oklch(1 0 0 / 14%)"
  text-soft: "oklch(0.8 0.018 245)"
  rule-strong: "oklch(1 0 0 / 24%)"
  action-hover: "oklch(0.76 0.15 162)"
  danger-ink: "oklch(0.76 0.14 25)"
typography:
  display:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "clamp(2.25rem, 5.2vw, 4.4rem)"
    fontWeight: 700
    lineHeight: 1.06
    letterSpacing: "-0.035em"
  headline:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "clamp(1.45rem, 2.6vw, 2.15rem)"
    fontWeight: 650
    lineHeight: 1.15
    letterSpacing: "-0.025em"
  title:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.2rem"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "-0.012em"
  lead:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "clamp(1.05rem, 1.4vw, 1.22rem)"
    fontWeight: 400
    lineHeight: 1.55
  body:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.6
  label:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.9rem"
    fontWeight: 600
  button:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.95rem"
    fontWeight: 600
    lineHeight: 1
  tag:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.8rem"
    fontWeight: 600
    lineHeight: 1.4
rounded:
  sm: "8px"
  md: "10px"
  lg: "12px"
  xl: "16px"
  pill: "999px"
  knot: "3px"
spacing:
  s-1: "4px"
  s-2: "8px"
  s-3: "12px"
  s-4: "16px"
  s-5: "24px"
  s-6: "32px"
  s-7: "48px"
  s-8: "64px"
  s-9: "96px"
  wrap: "1200px"
  tabbar-h: "62px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.primary-foreground}"
    typography: "{typography.button}"
    rounded: "{rounded.md}"
    padding: "0 24px"
    height: "44px"
    shadow: "--glow-primary"
  button-primary-hover:
    backgroundColor: "{colors.action-hover}"
  button-outline:
    backgroundColor: "oklch(1 0 0 / 6%)"
    textColor: "{colors.foreground}"
    rounded: "{rounded.md}"
    height: "44px"
  button-ink:
    backgroundColor: "{colors.secondary}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.md}"
    height: "44px"
  button-danger:
    backgroundColor: "transparent"
    textColor: "{colors.danger-ink}"
    rounded: "{rounded.md}"
    height: "44px"
  input:
    backgroundColor: "oklch(1 0 0 / 4%)"
    textColor: "{colors.foreground}"
    rounded: "{rounded.md}"
    padding: "10px 14px"
    height: "46px"
  glass-card:
    backgroundColor: "{colors.glass-bg}"
    rounded: "{rounded.xl}"
    padding: "24px"
  tag:
    rounded: "{rounded.pill}"
    padding: "3px 10px 3px 8px"
  knot-done:
    backgroundColor: "{colors.primary}"
    rounded: "{rounded.knot}"
    size: "12px"
  knot-turn:
    backgroundColor: "{colors.accent}"
    rounded: "{rounded.knot}"
    size: "12px"
  knot-stop:
    backgroundColor: "{colors.destructive}"
    rounded: "{rounded.knot}"
    size: "12px"
  rail-link-active:
    backgroundColor: "color-mix(in oklch, {colors.primary} 14%, transparent)"
    textColor: "{colors.foreground}"
    rounded: "{rounded.md}"
---

<!-- Provenance: palette, glass and shader ported from the owner's SSC project (Student Startup Community: DESIGN_SYSTEM.md §1–2, src/styles.css, src/components/shader-background.tsx), 2026-12-18. Replaces the earlier "xalça eskizi" squared-paper direction. -->

# Design System: Innovation Hub

## Overview

Innovation Hub speaks the same visual language as SSC: a deep navy night, an emerald primary, a soft gold accent, and glass surfaces floating over a slow WebGL field of navy, emerald and gold. Dark is the default. A light glass theme is opt-in through the sun/moon toggle (see "Light theme" below).

The portal's own idea survives inside that language: every request still moves knot by knot along the knot track, and programs and teams without a picture still get their göl (carpet medallion), now drawn in emerald with gold knots.

## Colors

All colour lives in `src/app/globals.css` as CSS custom properties. Two layers:

1. **SSC tokens**, same OKLCH values as SSC `.dark`: `--background`, `--foreground`, `--card`, `--primary` (emerald, hue 162), `--accent` (gold, hue 84), `--secondary`, `--muted`, `--muted-foreground`, `--destructive`, `--border`, `--input`, `--ring`, glass (`--glass-bg`, `--glass-border`, `--glass-blur`, `--glass-highlight`) and glow (`--glow-primary`, `--glow-accent`).
2. **App roles**, which components read: `--text`, `--text-soft`, `--text-faint`, `--rule`, `--rule-strong`, `--surface`, `--surface-sunk`, `--surface-field`, `--tint`, `--tint-strong` (hover fill, shimmer), `--action`, `--action-hover`, `--on-action`, `--action-ink`, `--action-soft`, `--action-tint`, `--ink` (filled knots), `--focus`, `--turn*` (gold: "your turn"), `--danger*` (stop, error, irreversible), `--goel-ink` / `--goel-accent`.

Rules: neutrals sit on hue ~255 (navy), primary on 162, accent on 84. Tints come from `color-mix(in oklch, …)`. No purple, no generic SaaS blue. Text never uses `--destructive` directly; it uses `--danger-ink`, which keeps AA on navy and glass.

## Typography

Inter everywhere, loaded with `next/font/google` in `app/layout.tsx` (`--font-inter`, latin + latin-ext for Azerbaijani). One family, hierarchy by weight and tracking: h1 700 / −0.035em, h2 650 / −0.025em, h3 600 / −0.012em, body 400 at 1rem / 1.6. Numbers in records use tabular figures (`.num`, `.ref`, `.ledger-key`).

## Layout

Unchanged from the previous contract: 8px spacing scale (`--s-1` … `--s-10`), `.wrap` = min(100% − 48px, 1200px), portal rail 264px, mobile tab bar `--tabbar-h` 62px, breakpoints 480 / 620 / 767 / 860 / 1024 / 1100px.

## Elevation, glass and the background

- **Shader** (`components/shader-background.tsx`), mounted once in the root layout, fixed behind everything. WebGL1 port of SSC's shader with the jelly mouse warp. Guards: `prefers-reduced-motion` draws one static frame; the loop pauses while the tab is hidden; DPR capped at 1.5; no WebGL means nothing is drawn and the navy `html` background shows.
- **Scrim**: `.shader-bg::after` lays `--shader-scrim` (60%) of the background colour over the canvas. With it the brightest emerald band of the shader keeps `--text-faint` at ≥ 5:1 and body text at ≥ 11:1. Lowering the scrim breaks AA for secondary text.
- **Glass**: `.glass-card` / `.glass-header` as in SSC. Applied to `.sheet`, `.p-section` (every portal section), `.notice`, the site header, the portal rail, the auth side panel, the hero göl card, göl covers and the mobile tab bar. Blur drops to 8px under 767px and is switched off under reduced motion.
- **Glow**: `--glow-primary` on primary buttons and the selected start option; small emerald glows on unread and current markers.
- **Shadows**: `--shadow-card` (glass cards), `--shadow-header` (sticky site header), `--shadow-pop` (toast, open mobile menu). Black in dark, soft navy in light.

## Light theme

Opt-in, dark stays the default. `components/theme-toggle.tsx` (Sun/Moon, accessible name "Açıq tema" in dark / "Tünd tema" in light) writes `localStorage["innovation-theme"]` and `<html data-theme>`; an inline script from `lib/theme.ts` in the root layout's `<head>` applies the stored choice before first paint and sets `theme-color` (`#050a13` / `#f1f7fb`); viewport `colorScheme` is `dark light`. The toggle sits in the public header actions, the portal rail foot (with a label), the portal mobile top bar and the pending-account header. Both faces are in the markup and CSS shows one, so there is no hydration flash.

- **Tokens**: `:root[data-theme="light"]` in `globals.css` re-maps the same roles; components change nothing. Ground `--background` oklch(0.972 0.008 240) (cool near-white); text `--foreground` oklch(0.2 0.035 255), `--text-soft` oklch(0.38 0.03 255), `--text-faint` oklch(0.48 0.025 255); `--action` oklch(0.5 0.12 162) with white `--on-action`, `--action-hover` oklch(0.45 0.11 162), `--action-ink` oklch(0.47 0.11 162); gold `--accent` oklch(0.74 0.15 78) for fills, `--turn` oklch(0.63 0.14 70) for knots, `--turn-ink` oklch(0.48 0.1 65) for text; `--danger-ink` oklch(0.5 0.19 27).
- **Frosted glass**: `--glass-bg` 62% white, `--glass-border` 13% navy hairline, `--glass-highlight` 90% white inset top line, `--shadow-card` soft navy drop. Blur stays the dark theme's (18px, 8px on phones, none under reduced motion).
- **Shader**: same field, light palette (pale sky, mint and sand blobs on near-white, mint glow under the cursor); it reads the theme every frame and a theme change redraws the reduced-motion static frame, so switching needs no reload. `--shader-scrim` is 40%.
- **Contrast** (worst case: darkest mint pixel under the scrim, 62% glass on top): text 14.6:1, soft 8.1:1, faint 5.3:1 on the page, 16.7 / 9.2 / 6.0 on glass; `--action-ink` 5.2, `--turn-ink` 5.4, `--danger-ink` 5.3; white on `--action` 5.4:1. Knot fills keep ≥ 3:1 on glass.
- **Page stylesheet fixes**: the few dark-only literals in `home.css` / `portal.css` and the hero gradient text get light corrections in `styles/theme-light.css` (`[data-theme="light"] …` overrides), so those files stay theme-agnostic.

## Shapes

`--radius` 0.75rem with SSC's family: sm 8px, md 10px (buttons, inputs, rail links), lg 12px (notices, picked rows), xl 16px (cards, covers, sections). Tags and avatars are pills. Knots keep a 3px corner so they still read as knots.

## Components

- **Buttons**: primary emerald with dark text and glow; outline = 6% white fill with a hairline; `.btn-ink` = navy secondary; quiet = no fill; danger = red ink on transparent.
- **Inputs**: 4% white field, `--rule-strong` hairline, emerald border and ring on focus, red border when invalid.
- **Tags**: pills with a dot; done = emerald, live = neutral, turn = gold, stop = red, draft = outlined.
- **Knot track**: done/current knots emerald, turn gold, stop red; the thread is `--rule-strong`.
- **Navigation**: site nav and portal rail use SSC's pill states (`--action-tint` fill, emerald marker).
- **Göl marks** (`components/ui/motif.tsx`): `Goel`, `CartoonField`, `BrandMark` and the `Band` frieze, all static SVG in `--goel-ink` / `--goel-accent`.

## Do's and Don'ts

Do:
- Read colour only through the app roles; add a role before adding a raw colour.
- Put secondary text on glass or on the scrimmed shader, never on raw emerald.
- Keep focus visible: 3px `--focus` (emerald) outline, 2px offset.
- Check a new surface with `e2e/accessibility.spec.ts` (axe, contrast included); it runs every route in both themes.
- Write shadows and white/black fills through tokens (`--shadow-*`, `--tint*`), not literals, so the light theme follows.

Don't:
- Don't use purple or generic blue, and don't write white text on emerald (use `--on-action`).
- Don't bring back the squared-paper ground, the pointer trail or canvas göls; the shader is the only live background.
- Don't stack glass inside glass: nested `.p-section` drops its card.
