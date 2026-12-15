---
version: 1
slug: "src-app-page-tsx"
primary_target: "src/app/page.tsx"
related_targets: ["src/app/login/page.tsx","src/app/register/page.tsx","src/app/portal/layout.tsx"]
---

# Surface brief — student-facing portal (public, auth, portal)

Scope: every student-facing route in `frontend/src/app` — public home, news, events, announcements, programs; login, register, forgot/reset password, pending; portal dashboard, teams, ideas, resources, programs/applications, electronic applications (müraciətlər), surveys, notifications, profile/account.
Modes: home = Persuade; news/events/announcements/program detail = Read; auth and portal = Operate. One world across all three; Operate routes use it with restraint.
Audience and job: ASOIU students (phone-first) find what the Startup & TTO office offers now, register, send requests, and follow each answer. Constraints: Azerbaijani copy, real API content only, no invented stats/photos/testimonials.
Owner was asleep; direction taken unattended from the roll (assigned card), no decision page answered.

## Direction contract

THESIS: The portal is a carpet designer's squared-paper cartoon (xalça eskizi): every program, request and team is a motif laid knot by knot on one grid, and every request advances knot by knot to its answer. It refuses the category default: gradient hero, rocket icon, centred headline over a row of equal cards.

OWN-WORLD: Ivory squared-paper ground with a faint knot grid; two inks print everything — deep indigo (text, rules, structure) and madder red (actions, live state); saffron appears only for "your turn" signals. Edges are knot-quantised: square corners, stepped notches, stepped border bands (haşiyə) framing regions, no pills or soft blobs. Display face Unbounded, text face Onest, tabular numerals for references, dates and counts.

STORY: A student sees what is open right now (programs with deadlines, latest announcements), understands that each request becomes a numbered record that staff answer, registers or logs in, and inside reads their records as knot tracks.

FIRST VIEWPORT: Desktop: left 7/12 holds the headline in Unbounded at clamp(2.6rem, 6vw, 5.2rem), one sentence, primary "Müraciət et" and secondary "Proqramlar"; right 5/12 is a knot-grid medallion drawn as SVG from live data, one stepped motif per open program, nearest deadline labelled beside it. The fold edge starts a stepped border band and the "Açıq proqramlar" ledger with deadlines in tabular numerals. Mobile: headline, actions, then the medallion at full width.

FORM: Assigned direction, candidate 6 of 7 in the grounded list (xalça eskizi / Azerbaijani carpet cartoon). seed:acb4a59319d08692. Signature interaction: the knot track, a request's status drawn as a row of square knots that fill in order (qaralama → göndərildi → baxılır → qərar); the medallion's knots fill once on load, static under prefers-reduced-motion.
Raises (from declined challengers): RAISE from ikeda-datamatics: records, references, dates and counts sit in tight tabular columns, no decorative numbers. RAISE from signals-instruments-darkroom-safelight-bay: request flows show their stations in order and mark the irreversible point; a preview step shows exactly what will be sent before "Göndər". RAISE from digital-design-canon-mondo-tech-utopian-spread: two-ink discipline; rules, icons, borders and type print only in indigo or madder on ivory, no stray greys or extra hues. RAISE from luxury-fashion-flagship: negative-space courage, the medallion and headline get a generous ivory field.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
