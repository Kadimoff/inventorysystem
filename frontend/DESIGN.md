---
name: Innovation Hub
description: "xalça eskizi: the carpet designer's squared-paper cartoon. Two inks on ivory paper; every program, team and request laid knot by knot."
colors:
  paper: "#f5f2ea"
  paper-raised: "#fbf9f4"
  paper-sunk: "#ebe5d7"
  grid-line: "rgba(35, 48, 107, 0.075)"
  grid-line-strong: "rgba(35, 48, 107, 0.16)"
  indigo-950: "#0f1533"
  indigo-900: "#161e45"
  indigo-800: "#1d2858"
  indigo-700: "#23306b"
  indigo-500: "#3e4f9a"
  indigo-300: "#8c97c9"
  indigo-150: "#d6dbef"
  indigo-75: "#e9ecf6"
  madder-800: "#7f1426"
  madder-700: "#9e1b32"
  madder-600: "#b4233b"
  madder-300: "#e08c98"
  madder-100: "#f6dade"
  saffron-600: "#b97a06"
  saffron-500: "#d99a1e"
  saffron-150: "#f7e6bd"
  text-soft: "#464d72"
  text-faint: "#5f6688"
  rule: "rgba(29, 40, 88, 0.2)"
  rule-strong: "rgba(29, 40, 88, 0.42)"
typography:
  display:
    fontFamily: "Unbounded, system-ui, sans-serif"
    fontSize: "clamp(2.25rem, 5.4vw, 4.6rem)"
    fontWeight: 600
    lineHeight: 1.04
    letterSpacing: "-0.03em"
  display-page:
    fontFamily: "Unbounded, system-ui, sans-serif"
    fontSize: "clamp(2.5rem, 6.4vw, 5rem)"
    fontWeight: 600
    lineHeight: 1.04
    letterSpacing: "-0.03em"
  headline:
    fontFamily: "Unbounded, system-ui, sans-serif"
    fontSize: "clamp(1.45rem, 2.6vw, 2.15rem)"
    fontWeight: 600
    lineHeight: 1.15
    letterSpacing: "-0.02em"
  headline-page:
    fontFamily: "Unbounded, system-ui, sans-serif"
    fontSize: "clamp(1.8rem, 3.2vw, 2.6rem)"
    fontWeight: 600
    lineHeight: 1.04
    letterSpacing: "-0.03em"
  title-lead:
    fontFamily: "Unbounded, system-ui, sans-serif"
    fontSize: "clamp(1.75rem, 3.6vw, 3rem)"
    fontWeight: 600
    lineHeight: 1.08
    letterSpacing: "-0.025em"
  title-section:
    fontFamily: "Unbounded, system-ui, sans-serif"
    fontSize: "1.08rem"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Onest, system-ui, sans-serif"
    fontSize: "1.2rem"
    fontWeight: 650
    lineHeight: 1.3
    letterSpacing: "-0.005em"
  lead:
    fontFamily: "Onest, system-ui, sans-serif"
    fontSize: "clamp(1.05rem, 1.4vw, 1.22rem)"
    fontWeight: 400
    lineHeight: 1.55
  body:
    fontFamily: "Onest, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.6
  prose:
    fontFamily: "Onest, system-ui, sans-serif"
    fontSize: "1.06rem"
    fontWeight: 400
    lineHeight: 1.72
  label:
    fontFamily: "Onest, system-ui, sans-serif"
    fontSize: "0.9rem"
    fontWeight: 600
  button:
    fontFamily: "Onest, system-ui, sans-serif"
    fontSize: "0.95rem"
    fontWeight: 600
    lineHeight: 1
  tag:
    fontFamily: "Onest, system-ui, sans-serif"
    fontSize: "0.8rem"
    fontWeight: 600
    lineHeight: 1.4
  caption:
    fontFamily: "Onest, system-ui, sans-serif"
    fontSize: "0.78rem"
    fontWeight: 400
    lineHeight: 1.25
  ref:
    fontFamily: "Onest, system-ui, sans-serif"
    fontWeight: 600
    letterSpacing: "0.01em"
    fontFeature: '"tnum", "lnum"'
rounded:
  knot: "0px"
  radius: "2px"
spacing:
  s-1: "4px"
  knot: "8px"
  cell: "16px"
  s-2: "8px"
  s-3: "12px"
  s-4: "16px"
  s-5: "24px"
  s-6: "32px"
  s-7: "48px"
  s-8: "64px"
  s-9: "96px"
  s-10: "128px"
  wrap: "1200px"
  tabbar-h: "62px"
components:
  button-primary:
    backgroundColor: "{colors.madder-700}"
    textColor: "#fff9f6"
    typography: "{typography.button}"
    rounded: "{rounded.radius}"
    padding: "0 24px"
    height: "44px"
  button-primary-hover:
    backgroundColor: "{colors.madder-800}"
  button-ink:
    backgroundColor: "{colors.indigo-800}"
    textColor: "{colors.paper-raised}"
    typography: "{typography.button}"
    rounded: "{rounded.radius}"
    padding: "0 24px"
    height: "44px"
  button-ink-hover:
    backgroundColor: "{colors.indigo-950}"
  button-outline:
    backgroundColor: "transparent"
    textColor: "{colors.indigo-800}"
    typography: "{typography.button}"
    rounded: "{rounded.radius}"
    padding: "0 24px"
    height: "44px"
  button-outline-hover:
    backgroundColor: "{colors.indigo-75}"
  button-quiet:
    backgroundColor: "transparent"
    textColor: "{colors.indigo-800}"
    padding: "0 12px"
    height: "44px"
  button-danger:
    backgroundColor: "transparent"
    textColor: "{colors.madder-700}"
    rounded: "{rounded.radius}"
    padding: "0 24px"
    height: "44px"
  button-danger-hover:
    backgroundColor: "{colors.madder-100}"
  button-lg:
    padding: "0 32px"
    height: "52px"
  button-sm:
    padding: "0 12px"
    height: "36px"
  input:
    backgroundColor: "{colors.paper-raised}"
    textColor: "{colors.indigo-950}"
    typography: "{typography.body}"
    rounded: "{rounded.radius}"
    padding: "10px 14px"
    height: "46px"
  input-disabled:
    backgroundColor: "{colors.paper-sunk}"
    textColor: "{colors.text-faint}"
  tag-live:
    backgroundColor: "{colors.indigo-75}"
    textColor: "{colors.indigo-700}"
    typography: "{typography.tag}"
    rounded: "{rounded.radius}"
    padding: "3px 9px 3px 7px"
  tag-done:
    backgroundColor: "{colors.indigo-150}"
    textColor: "{colors.indigo-800}"
  tag-turn:
    backgroundColor: "{colors.saffron-150}"
    textColor: "#6e4704"
  tag-stop:
    backgroundColor: "{colors.madder-100}"
    textColor: "{colors.madder-700}"
  tag-draft:
    backgroundColor: "transparent"
    textColor: "{colors.text-soft}"
  knot-done:
    backgroundColor: "{colors.indigo-800}"
    rounded: "{rounded.knot}"
    size: "12px"
  knot-turn:
    backgroundColor: "{colors.saffron-500}"
    rounded: "{rounded.knot}"
    size: "12px"
  knot-stop:
    backgroundColor: "{colors.madder-700}"
    rounded: "{rounded.knot}"
    size: "12px"
  sheet:
    backgroundColor: "{colors.paper-raised}"
    rounded: "{rounded.radius}"
    padding: "24px"
  notice-turn:
    backgroundColor: "{colors.saffron-150}"
    textColor: "{colors.indigo-900}"
    rounded: "{rounded.radius}"
    padding: "16px"
  notice-stop:
    backgroundColor: "{colors.madder-100}"
    textColor: "{colors.madder-800}"
    rounded: "{rounded.radius}"
    padding: "16px"
  rail-link:
    backgroundColor: "transparent"
    textColor: "{colors.text-soft}"
    rounded: "{rounded.radius}"
    padding: "0 12px"
    height: "42px"
  rail-link-active:
    backgroundColor: "{colors.indigo-800}"
    textColor: "{colors.paper-raised}"
  mobile-tabbar:
    backgroundColor: "{colors.paper-raised}"
    textColor: "{colors.text-soft}"
    height: "{spacing.tabbar-h}"
  number-square:
    backgroundColor: "{colors.indigo-800}"
    textColor: "{colors.paper-raised}"
    rounded: "{rounded.knot}"
    size: "28px"
  night-panel:
    backgroundColor: "{colors.indigo-900}"
    textColor: "{colors.indigo-150}"
  toast:
    backgroundColor: "{colors.indigo-900}"
    textColor: "{colors.paper-raised}"
    rounded: "{rounded.radius}"
    padding: "16px 24px"
---

<!-- Direction provenance: assigned from roll seed:acb4a59319d08692 (grounded candidate "xalça eskizi", not a catalog world, so no `world:` key and no sidecar `seededFrom`). Documented from the built code after the finish review (disposition: ship), 2026-12-16. -->

# Design System: Innovation Hub

## Overview

**Creative North Star: "Xalça Eskizi, the Carpet Designer's Cartoon"**

Before a carpet is woven, its designer draws it on squared paper, one cell per knot. Innovation Hub is that sheet. The ground is warm ivory paper; two inks print everything on it, deep indigo for text, rules and structure, madder red for actions and live state. Saffron is held back for one signal: it is your turn. Every program, team and request has its own göl (a carpet medallion) generated knot by knot from its slug, and every request moves knot by knot along a warp thread towards its answer. Records sit in ruled ledgers with tabular keys, not in grids of equal cards.

One world serves three modes. The home page persuades: a large Unbounded headline sits on open ivory, and the cartoon field, squared paper with one göl per open program, runs out to the right edge of the viewport. News, events, announcements and program detail are for reading, set as an editorial lead followed by ledgers. Auth and the student portal are for operating, and there the world is restrained. It shows in rules, square knots, tabular columns and the stepped haşiyə band, and the paper quietens (page rules at half strength) so work reads first. The whole page is ruled squared paper, one cell per knot, from the document origin. Every göl and every knot of the pointer's trail lands in a cell of that one grid, so the cartoon is not a picture on the page: it is the page. Indigo night panels (footer, the home process band, the auth art panel) invert the sheet without adding a hue.

The direction contract rejects the category default: no gradient hero, no rocket icon, no centred headline over a row of equal cards. It also rejects pills, soft blobs, stray greys and any hue beyond the two inks and saffron.

**Motion.** The system has one ease, `cubic-bezier(0.16, 1, 0.3, 1)`, and one state duration, 220ms. Presses move 1px down over 120ms. Knots appear by being tied: medallion knots fade in over 520ms with a delay of `index × 160ms + ring × 60ms`, from the centre outwards and one göl after another. The large knot track weaves its fill in from the left over 520ms, staggered `i × 150ms + 120ms`. Toasts rise 8px over 360ms. The loom adds the visitor's hand to the cartoon:
- **Trail.** The pointer lights the cells it crosses, knot by knot along a Bresenham line, and each lit knot fades over 380ms. On the page this is drawn by `PageTrail` under the content; on night panels the panel's own loom draws it.
- **Spin.** Sweeping the pointer around a göl spins it like a wheel. Velocity comes from the swept angle, with friction of 1/650 per ms. Below 0.0015 rad/ms a damped spring settles it on the nearest quarter turn. The göl is four-fold symmetric, so at rest every knot is back in its own cell. While travelling, knots stay axis-aligned squares, the way a pixel would.
- **Idle.** On auth panels an idle göl takes a quarter turn by itself every 6.5s.
- **Weave.** Göls weave in from the centre in 260ms knots, delayed `göl × 90ms + ring × 24ms`.

Under `prefers-reduced-motion: reduce`, every animation and transition collapses to 1ms, the knots draw static, and there is no trail and no spin.

**Key Characteristics:**
- Two inks (indigo, madder) on ivory paper; saffron only for "your turn".
- Edges quantised to the knot: 2px corners on controls, 0 on knots and marks, no pills, no circles.
- A göl per record, generated deterministically from its seed and registered one knot per grid cell.
- Status drawn as a knot track (square knots on a warp thread), never as a bar.
- Haşiyə bands (stepped borders) mark where one region ends and the next begins.
- Ledgers, not card grids: ruled rows, tabular keys, a heavy indigo top rule.
- Unbounded for display, Onest for everything else; Azerbaijani copy throughout.

## Colors

The palette is two inks and a ground: indigo and madder printed on warm ivory, with saffron reserved for the student's move.

`globals.css` also declares role aliases over these primitives: `--text` (indigo-900), `--action` (madder-700), `--action-hover` (madder-800) and `--focus` (saffron-500). New CSS should use the role name wherever it exists.

### Primary
- **Weaver's Indigo** (#1d2858, `indigo-800`): structure ink. Used for the heavy 1.5px rules that open ledgers and close portal page heads, filled knots, the active rail link, the ink button, numbered squares and the stepped band. The scale runs from **Night Indigo** (#0f1533, `indigo-950`, ink-button hover and field text) through **Text Indigo** (#161e45, `indigo-900`, all headings and body text, night panels) and **Rule Indigo** (#23306b, `indigo-700`, references, corner ticks, input focus border), to **Thread Indigo** (#3e4f9a, `indigo-500`, input hover), **Faded Indigo** (#8c97c9, `indigo-300`, unfilled knot outlines, secondary text on night panels, scrollbar thumb), **Mist Indigo** (#d6dbef, `indigo-150`, done tags, warp thread, text on night panels) and **Wash Indigo** (#e9ecf6, `indigo-75`, hover rows and live tags).

### Secondary
- **Madder Red** (#9e1b32, `madder-700`): action ink. Used for primary buttons, active-tab and current-nav underbars (3px), links that act (`link-arrow`), unread knots, stop states, field errors, text selection and the caret. Hover deepens it to **Deep Madder** (#7f1426, `madder-800`). **Bright Madder** (#b4233b, `madder-600`) is the madder of night panels: the active-rail square, the footer band and night-tone göl knots. **Rose Madder** (#e08c98, `madder-300`) underlines links at rest and marks the selected start option's knot. **Madder Wash** (#f6dade, `madder-100`) is the background of stop tags, stop notices and danger hover.

### Tertiary
- **Saffron** (#d99a1e, `saffron-500`): the your-turn knot, the dot of the turn tag, and the focus ring. **Burnt Saffron** (#b97a06, `saffron-600`) outlines your-turn knots. **Saffron Wash** (#f7e6bd, `saffron-150`) is the background of turn tags and turn notices, and the 3px focus halo on fields. Turn-tag text uses a dark saffron literal (#6e4704) for contrast.

### Neutral
- **Ivory Paper** (#f5f2ea, `paper`): the page ground and theme colour.
- **Raised Paper** (#fbf9f4, `paper-raised`): sheets, inputs, the portal rail, the mobile tab bar, the cartoon field and text on dark ink.
- **Sunk Paper** (#ebe5d7, `paper-sunk`): göl mark wells, disabled fields, skeletons, the scrollbar track.
- **Soft Ink** (#464d72, `text-soft`) and **Faint Ink** (#5f6688, `text-faint`): secondary and tertiary text. Both are indigo-derived greys, not neutral greys.
- **Rule** (rgba(29, 40, 88, 0.2)) and **Strong Rule** (rgba(29, 40, 88, 0.42)): 1px dividers, and the 1.5px borders of controls.
- **Page Rule** (rgba(35, 48, 107, 0.05), `page-rule`) and **Major Page Rule** (rgba(35, 48, 107, 0.1), `page-rule-major`): the ruling of the whole page. The `html` background draws a line every `--cell` (16px) and a major line every 10 cells, from the document origin. In the portal both rules drop to 0.035 and 0.07.
- **Grid Line** (rgba(35, 48, 107, 0.075)) and **Strong Grid Line** (rgba(35, 48, 107, 0.16)): older squared-paper fills inside components (8px knots, strong line every 8 knots).

### Named Rules
**The Two Inks Rule.** Rules, icons, borders and type print only in indigo or madder on ivory. Tints come from `color-mix()` of existing tokens or from the indigo and madder scales; nothing introduces a new hue and nothing uses a neutral grey.

**The Your Turn Rule.** Saffron appears only where the student must act: `needs_info`, `waitlisted`, urgent deadlines, the "Sizdən gözlənilir" list, and the keyboard focus ring (the same signal: act here). It is never decoration and never a brand accent.

**The Night Tone Rule.** On indigo-900 panels, knots print in Mist Indigo and Bright Madder, and text is Mist Indigo with Raised Paper headings. The night field's paper fill is transparent; only its grid strokes show (Mist Indigo at 8% and 20%). Night tone never uses pink.

## Typography

**Display Font:** Unbounded (with system-ui, sans-serif), loaded through next/font at 500/600/700. The system uses 600.
**Body Font:** Onest (with system-ui, sans-serif), loaded through next/font at 400/500/600/700.
**Label/Mono Font:** none. Numbers use Onest with `tnum`/`lnum`.

**Character:** Unbounded is wide and geometric, square-shouldered like a knot, and it carries headlines, section heads, date numerals and avatar initials. Onest is a plain, open text face that handles ə, ğ, ı, ö, ş, ç and ü cleanly at small sizes.

### Hierarchy
- **Display** (Unbounded 600, clamp(2.25rem, 5.4vw, 4.6rem), line-height 1.04, -0.03em): every `h1`. On home it sets the hero headline.
- **Display Page** (Unbounded 600, clamp(2.5rem, 6.4vw, 5rem), 1.04): the page heads of public lists (Proqramlar, Xəbərlər, Elanlar, Tədbirlər).
- **Headline** (Unbounded 600, clamp(1.45rem, 2.6vw, 2.15rem), 1.15, -0.02em): every `h2` and `.title-2`, used for section heads.
- **Headline Page** (Unbounded 600, clamp(1.8rem, 3.2vw, 2.6rem)): portal page titles (`PortalTop`). Auth form titles use clamp(1.9rem, 3.4vw, 2.6rem).
- **Title Lead** (Unbounded 600, clamp(1.75rem, 3.6vw, 3rem), 1.08, -0.025em): the editorial lead item's title. With `.pub-fit` it shrinks to fit its longest word (`--longest × 0.74em` against the container width, floor 1.2rem), so long Azerbaijani compounds wrap between words.
- **Title Section** (Unbounded 600, 1.08rem, 1.3): portal section heads (`.p-section-head h2`).
- **Title** (Onest 650, 1.2rem, 1.3): `h3`, ledger row titles (1.05rem in ledgers) and sheet heads (1.1rem).
- **Lead** (Onest 400, clamp(1.05rem, 1.4vw, 1.22rem), 1.55, Soft Ink, max 56ch): the one sentence under a headline.
- **Body** (Onest 400, 1rem, 1.6): default text. Paragraphs cap at 68ch.
- **Prose** (Onest 400, 1.06rem, 1.72, 68ch, 1em paragraph rhythm): article bodies on read pages.
- **Label** (Onest 600, 0.9rem, Text Indigo): field labels. Hints are 0.84rem Faint Ink; errors are 0.85rem/500 Madder.
- **Button** (Onest 600, 0.95rem, line-height 1).
- **Tag** (Onest 600, 0.8rem, 1.4).
- **Caption** (Onest 400, 0.78rem, 1.25): knot-track station labels and ledger column heads (600). Stations that are reached turn 600 Text Indigo.
- **Ref** (Onest 600, tabular and lining numerals, +0.01em, Rule Indigo): reference numbers and ledger keys.

Onest is loaded as static 400/500/600/700 instances. The declared weights 550 (nav and rail links) and 650 (titles, legends) therefore render at the next loaded weight, 600 and 700.

### Named Rules
**The Column Numerals Rule.** Tabular numerals (`.num`, `.ledger-key`, `.ref`, `font-variant-numeric: tabular-nums`) belong in columns: ledger keys, reference numbers, row dates, counts in tabs and rails, deadlines in a ledger. A date or number inside a sentence or a fact line is set in proportional figures.

**The Spelled Month Rule.** Browsers ship incomplete az-AZ month data, so dates never go through `Intl`. Use `src/lib/format.ts`: `16 dekabr 2026` in heads and prose (`formatDate`), `16.12.2026` in columns (`formatShortDate`), `16.12.2026, 14:05` for timestamps (`formatDateTime`), and `N gün qalıb` / `Sabah son gündür` / `Qəbul bitib` for deadlines (`deadlineLabel`).

**The No Eyebrow Rule.** No kicker or eyebrow label sits above a heading, and no uppercase tracked labels appear anywhere. A section head is a display `h2` plus at most one supporting line.

## Layout

The page column is `.wrap`: `min(100% - 48px, 1200px)`, centred. Sections are padded 96px top and bottom (64px at ≤620px), and tight sections 48px. Section heads put the title and its one line on the left and a `link-arrow` on the right, 32px above the content. Spacing steps on the 8px knot: 4, 8, 12, 16, 24, 32, 48, 64, 96, 128px.

- **Home hero:** a four-track, full-bleed grid: `minmax(24px, 1fr) | 7/12 of wrap | 5/12 of wrap | minmax(24px, 1fr)`. The copy sits in the 7/12 track (padding 64px 48px 48px 0). The cartoon field keeps to the 5/12 track, with no box and no edge, so the göls' arms and the legend end on the content's right edge. Its göls sit straight on the page's ruled paper, registered to the document grid. A haşiyə band closes the hero. At ≤1024px the hero stacks to copy, then the field at full width (square, max 560px, rule on top).
- **Read pages:** a page head (display title, lead, optional 22rem aside), a band, then an editorial lead (7fr copy / 5fr image) and ledgers. Detail pages use a main column with a fact aside.
- **Auth:** split 5fr indigo art panel and 6fr form panel. The form is at most 440px (540px for the wide register form). At ≤1024px the art panel collapses to a brand strip above the form.
- **Portal:** a 264px sticky rail plus the main column (`padding: 32px clamp(16px, 4vw, 48px) 96px`, page max 1120px). Pages use `p-split` 7fr/4fr, which stacks at ≤1100px. At ≤860px the rail becomes the fixed bottom tab bar (`--tabbar-h` 62px plus the safe-area inset) with five items, and a mobile top row holds the brand and avatar.
- **Breakpoints:** 480, 620, 760, 860, 960, 1024, 1100px. At 860px the public nav becomes a menu and the portal rail becomes the tab bar. At 620px ledger rows, fact lists and the footer grid go to one column.

**The Tab Bar Rule.** Anything fixed or sticky at the bottom on ≤860px sits above `calc(var(--tabbar-h) + env(safe-area-inset-bottom))`. Never hard-code the bar's height.

## Elevation & Depth

The system is flat. Depth comes from three paper tones (sunk, ground, raised) and from rules: a 1px Rule for dividers, a 1.5px Strong Rule for controls, and a 1.5px Weaver's Indigo rule that opens a ledger, timeline or mobile tab bar and closes a portal page head. The sticky public header is 94% paper over an 8px backdrop blur with a bottom rule. Night panels (indigo-900) are a tone inversion, not elevation.

### Shadow Vocabulary
- **Toast lift** (`box-shadow: 0 12px 32px rgba(15, 21, 51, 0.24)`): the only true shadow, on the transient indigo toast.
- **Focus halo** (`box-shadow: 0 0 0 3px var(--saffron-150)`): on focused fields, paired with an indigo-700 border.
- **Paper skirt** (`box-shadow: 0 16px 0 var(--paper)`): not depth. It extends the sticky action bar's paper downwards so content never shows through the seam.

### Named Rules
**The Flat Sheet Rule.** Surfaces never float. A region is separated by a rule, a paper tone or a haşiyə band, never by a drop shadow. Hover is a tone change (Wash Indigo), never a lift.

## Shapes

Every edge is quantised to the knot. Controls, sheets, tags, notices and inputs have 2px corners (`--radius`). Knots, göl cells, marks, numbered squares, date blocks, avatars, square radios and count badges have no radius at all. Nothing is round: the status marker inside a tag is an 8px square, the avatar is a square of Mist Indigo, and the select chevron is drawn from two 45° gradients. Borders are 1px (rules), 1.5px (controls, knots, heavy rules) or 2px (large date block). **Corner ticks** (10px × 2px Rule Indigo L-marks at all four corners) are the cartoon's registration marks. They frame the application preview sheet, the exact record that will be sent.

**The Knot Rule.** Corners are 2px or 0, never more. No pill, no circle, no soft blob, no `border-radius: 999px`.

**The Registration Rule.** Knots are square and register one per cell on the paper grid. The page itself is ruled with `--cell` (16px) from the document origin. `Loom` with `seeds` lays its göls out with `arrangeGoels` in whole cells of that grid. It measures its host's document offset, re-measures when the body resizes, and keeps the canvas transparent so the page's own ruling shows through. A göl may leave its cells only while it spins, and it always comes to rest on a quarter turn. `CartoonField` draws its paper (a 56 × 56 cell viewBox, a minor line every cell, a major line every 10) and its göls in one SVG coordinate system, places each göl at whole-knot offsets, and crops with `xMidYMid slice` rather than stretching. A knot is a 0.84-cell square (inset 0.08) in the field, and a 0.88-cell square (inset 0.06) in a standalone `Goel`. Squared paper drawn in CSS uses `--knot` 8px cells with a strong line every 8 knots.

## Components

### Buttons
Square-shouldered and inked, never glossy.
- **Shape:** gently squared corners (2px), 1.5px border, minimum height 44px, padding 0 24px, Onest 600 0.95rem, 8px gap to a 18 to 20px lucide icon.
- **Primary:** Madder Red fill with warm white text (#fff9f6). Hover deepens to Deep Madder. Used for the main action of a region, for example "Müraciətə başla" and "Qeydiyyat".
- **Outline (default):** transparent with Strong Rule border and Weaver's Indigo text. Hover gives a Rule Indigo border on Wash Indigo.
- **Ink:** Weaver's Indigo fill with Raised Paper text. Hover is Night Indigo.
- **Quiet:** no border, padding 0 12px, Wash Indigo on hover. Used in the header and for menu toggles.
- **Danger:** Madder text on a Rose Madder border. Hover fills with Madder Wash.
- **Sizes:** large 52px / 0 32px / 1rem, small 36px / 0 12px / 0.875rem, and `.btn-block` for full width.
- **States:** transitions at 220ms on the system ease; active presses `translateY(1px)`. Disabled is Sunk Paper with Faint Ink and a Mist Indigo border. Focus is a 3px Saffron outline offset 2px.
- **Link arrow:** Madder 600 text with a trailing arrow, underlined on hover. It leads to the next page or the full list.

### Tags (status)
- **Style:** inline square-cornered chip, 3px 9px 3px 7px, a 1px border of the tone ink at 35%, a leading 8px square marker, Onest 600 0.8rem.
- **Tones** (from `src/components/status.tsx`, the single status → label/tone map): **done** is Mist Indigo with an indigo-800 ink and a filled square. **live** is Wash Indigo with an indigo-700 ink and a half-filled square. **turn** is Saffron Wash with dark saffron text and a saffron square. **stop** is Madder Wash with a Madder square. **draft** is transparent with Soft Ink and a hollow square.
- **Rule:** a status is always shown in Azerbaijani words through `<Status>` / `statusInfo()`, never as a raw enum. A server-provided label wins when it is present.

### Ledgers (cards / containers)
The system's container is a ruled list, not a card.
- **Ledger:** opens with a 1.5px Weaver's Indigo top rule. Rows are a grid (`--cols`) with 16px gaps and 16px 8px padding, separated by 1px Rules. A row that is a link takes Wash Indigo on hover. Keys (`.ledger-key`) are tabular 600 Rule Indigo. Column heads are 0.78rem/600 Faint Ink and hide at ≤760px. At ≤620px rows collapse to one column.
- **Program ledger:** columns are a 72px göl mark well (Sunk Paper), the title in Unbounded 1.2rem, and the deadline right-aligned with a tag.
- **Sheet:** a bordered region on Raised Paper, 1px Rule, 2px corners, 24px padding (16px at ≤620px), and a head with a bottom rule.
- **Facts:** a `dt`/`dd` grid (labels in Faint Ink 0.9rem, values 500) that stacks at ≤620px.
- **Notice:** an icon plus a body on Raised Paper. Tones are **turn** (Saffron Wash), **stop** (Madder Wash, Deep Madder text, `role="alert"`) and **done** (Wash Indigo).
- **Empty:** a 1.5px dashed Strong Rule box, left-aligned, with a title, one line and an optional action. Calm states in the portal use `.p-calm`: a ruled line with a hollow 10px knot.

### Inputs / Fields
- **Style:** Raised Paper fill, 1.5px Strong Rule border, 2px corners, minimum 46px, padding 10px 14px, Night Indigo text. Textareas are at least 132px and resize vertically. Selects carry a drawn two-gradient chevron.
- **Hover / Focus:** hover sets the border to Thread Indigo. Focus sets a Rule Indigo border plus a 3px Saffron Wash halo, with no outline.
- **Error / Disabled:** `aria-invalid` gives a Madder border with a Madder error line below. Disabled is Sunk Paper with Faint Ink.
- **Choice controls:** square radios (`.knot-radio`, 18px, no radius) and checkboxes with a Madder accent. The home category picker uses bordered options with a 10px hollow square knot that inverts to Weaver's Indigo with a Rose Madder knot when checked.
- **OTP:** 1.7rem tabular digits tracked 0.45em, centred.

### Navigation
- **Public header:** sticky, 72px, translucent paper with a bottom rule. Brand on the left (a göl `BrandMark`, 32px, with "Innovation Hub" in Unbounded and a sub-line). Nav links are Onest 550 Soft Ink and turn Text Indigo on hover. The current page gets a 3px Madder underbar. A quiet "Daxil ol" and a primary "Qeydiyyat" sit on the right. At ≤860px the nav becomes a drop-down list with a 3px Madder left bar on the current item.
- **Portal rail:** 264px on Raised Paper with a right rule. Group labels are 0.76rem/600 Faint Ink in sentence case. Links are 42px, Soft Ink, with 19px lucide icons at stroke 1.8, Wash Indigo on hover. The **active** link is a solid Weaver's Indigo row with Raised Paper text and an 8px Bright Madder square at the right. The unread count is a square Madder badge with tabular numerals.
- **Mobile tab bar:** fixed at the bottom, `--tabbar-h` 62px plus the safe-area inset, Raised Paper with a 1.5px Weaver's Indigo top rule. Five items, each a 21px icon over a 0.68rem/600 label. The current item turns Madder.
- **Tabs:** a row with a 1.5px bottom Rule. Tabs are 600 Soft Ink; the selected tab is Text Indigo with a 3px Madder underbar and a Madder tabular count.
- **Footer:** an indigo-900 night panel opened by a haşiyə band (Bright Madder steps, indigo accents), with a 1.4fr + 3 column grid and links in Mist Indigo.

### Knot Track (signature)
A request's progress is a row of square knots on a warp thread (`src/components/ui/knot-track.tsx`, and `Stations` in the portal). It is never drawn as a bar.
- **Stations:** Qaralama → Göndərildi → Baxılır → Qərar. Each status maps onto them: `needs_info` makes the third knot **turn** ("Məlumat lazımdır"), `waitlisted` makes the fourth turn, `approved` and `completed` fill all four, `rejected` ends on a **stop** knot, and `withdrawn` cuts the track at two knots.
- **Knots:** 12px squares (10px compact, 16px large) with a 1.5px border. **todo** is a hollow Faded Indigo outline. **done** is solid Weaver's Indigo. **current** is half-tied (half indigo, half open). **turn** is Saffron with a Burnt Saffron border. **stop** is Madder. Labels are 0.78rem Faint Ink and turn 600 Text Indigo once reached.
- **Thread:** 1.5px Mist Indigo between knots, Weaver's Indigo once the step is done.
- **Motion:** knot colour transitions over 420ms with a 90ms stagger. The large track (`.track-lg`) weaves each reached knot in from the left once on arrival. This is the portal's one authored motion.
- **Variants:** compact (knots only on a 6px thread, labels kept for screen readers), and the inverted version in the home process band (Raised Paper knots on indigo). Public "stations" lists mark the irreversible step with a half-Madder knot and a Madder note.

### Haşiyə Band (signature)
`<Band id>` draws the stepped carpet border: a 24px-tall SVG strip tiling a 32 × 24 pattern (a 2px top rule, a stepped pyramid and three accent knots), with crisp edges.
- **Ink:** Weaver's Indigo steps with Madder accents by default. The footer inverts this to Bright Madder steps with indigo accents.
- **Use:** it closes one region and opens the next: under the home hero, at the head of public lists and program detail, before related items, between the dashboard's your-turn list and its body, and at the top of the footer. It marks region boundaries only; it does not appear inside a ledger, a sheet or a form.

### Göl, Cartoon Field and Brand Mark (signature)
- **Göl** (`Goel`, `src/lib/motif.ts`): a four-fold symmetric diamond medallion of radius `k` knots, generated deterministically from a seed (FNV hash plus mulberry PRNG). It has an indigo outer ring and a madder centre, with random inner rings, an optional cross, hooks and corner knots. Only the two inks are used. A hollow göl (outline knots only) stands for "nothing open yet". Göls are identity marks for programs and teams: a 72px or 56px mark in a Sunk Paper well, or the medallion on a team page.
- **Loom** (`Loom`, `src/components/ui/loom.tsx`): the cartoon made live on a canvas. It has three geometries:
  - `seeds`: göls registered to the page's ruled paper, used on the home hero.
  - `cell` + `anchor`: one göl centred on an element, drawing its own night paper, used on the auth art panel.
  - `span`: the 56-cell slice that matches `CartoonField`.

  It handles the trail, spin and idle turn described under Motion. It stops its animation loop whenever nothing moves, and pauses off-screen.
- **Page Trail** (`PageTrail`, mounted once in the root layout): a fixed canvas under the content. It lights the page cells the mouse or pen crosses, kept in document coordinates so the trail stays on the paper while the page scrolls. It does nothing for coarse pointers or under reduced motion.
- **Knot Track Demo** (`KnotTrackDemo`): a request looping Qaralama → Göndərildi → Baxılır → Təsdiqləndi every 1.5s on the night panel. It sits next to the göl so a first-time visitor reads what "a knot" means. It is decorative (`aria-hidden`), and the copy beside it says the same in words.
- **Cartoon Field** (`CartoonField`): squared paper and up to four göls on one 56-cell grid (one göl at k=10, two to four at k=5–6, none means a single hollow göl at k=8). It has **paper** tone on the home hero and **night** tone (transparent paper, faint Mist grid, Mist Indigo and Bright Madder knots) on the auth art panel. Knots fill once on load. The field is decorative when untitled and an `img` with the program names when titled.
- **Brand Mark:** a fixed 7 × 7 göl (indigo ring and cross, madder centre). It is currentColor indigo on paper and Raised Paper on night panels.

### Date Block
A calendar block (`.pub-date`): a 1.5px Weaver's Indigo square frame on Raised Paper, 4.75rem wide. The day is set in Unbounded 600 (1.65rem, or 2.9rem in the large variant with a 2px frame), the month in Madder 650, and the year in Faint Ink. Past dates fade to a Strong Rule frame. A missing date gives a dashed frame. The home events board uses a 56px variant (`.event-date`) with the day in Unbounded 1.3rem.

### Timeline
A request's history is a warp thread: a 1.5px Strong Rule vertical line with a 12px knot per event, newest first. Knot tones follow the status tones (saffron for turn, madder for stop, hollow for draft, half-tied for live). Times are tabular Faint Ink.

## Do's and Don'ts

### Do:
- **Do** print every rule, border, icon and glyph in indigo or madder on ivory. Take tints from the existing scales or `color-mix()` of tokens.
- **Do** reserve Saffron (#d99a1e) and Saffron Wash (#f7e6bd) for your-turn states (`needs_info`, `waitlisted`, urgent deadlines, the "Sizdən gözlənilir" list) and for focus.
- **Do** use 2px corners on controls and 0 on knots, marks, avatars and badges.
- **Do** draw progress as a knot track: square knots on a warp thread, four stations, with the current knot half-tied.
- **Do** close and open regions with a haşiyə band (24px, `<Band>`).
- **Do** keep knots square and registered one per cell. Put paper and knots in one SVG coordinate system and crop with `slice` rather than stretching.
- **Do** set records as ledgers: a 1.5px indigo top rule, 1px rules between rows, tabular keys in the first or last column.
- **Do** use tabular numerals only in columns (ledger keys, references, row dates, counts).
- **Do** format dates with `src/lib/format.ts` (spelled Azerbaijani months).
- **Do** show a real uploaded photo when one exists, and set an item without a photo as type.
- **Do** lift anything fixed or sticky at the bottom on mobile by `var(--tabbar-h)` plus the safe-area inset.
- **Do** use night tone on indigo panels with Mist Indigo (indigo-150) and Bright Madder (madder-600).

### Don't:
- **Don't** use a gradient hero, a rocket icon, or a centred headline over a row of equal cards.
- **Don't** use pills, circles, soft blobs or any radius above 2px.
- **Don't** draw status as a progress bar or a percentage.
- **Don't** box a göl as a static picture in a framed square of grid. A motif must either explain itself (a knot track beside it, a legend) or answer the hand (the loom). Owners read an unexplained still medallion as noise.
- **Don't** let a canvas paint its own paper over the page's ruling. A second grid that is out of step with the page breaks the registration.
- **Don't** use saffron for decoration, branding, availability or general highlights.
- **Don't** introduce a third ink, a neutral grey or a new hue. Night tone never uses pink.
- **Don't** put eyebrow or kicker labels above headings, or uppercase tracked labels anywhere.
- **Don't** put tabular numerals in prose facts or running sentences.
- **Don't** fill a missing photo in a content lead with a placeholder motif box. A göl is a program's or team's identity mark, not a stand-in image.
- **Don't** invent photos, statistics, partner logos or testimonials. Counts come from the API or are not shown.
- **Don't** separate regions with drop shadows. The toast is the only lifted surface.
