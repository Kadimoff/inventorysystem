# Product

<!-- impeccable:product-schema 1 -->

> Inferred from the repository and the owner's brief of 2026-12-16 (owner asleep, asked for no questions). Every fact below is marked **[repo]** (read from code/docs) or **[brief]** (stated by the owner). Nothing was confirmed in an interview.

## Platform

web

## Users

- **ASOIU students** [repo]: register with a student card number and email OTP, wait for root approval, then use the portal to form teams, develop ideas, apply to incubation programs, request lab devices, answer surveys, and follow notifications. Mostly on phones between classes and on laptops in labs and dorms.
- **Prospective applicants / the public** [repo]: read news, events and open programs without an account; decide whether to register.
- **Startup & TTO office staff** [repo]: work in the separate Django operator panel, not in this frontend. They approve registrations and review every application students send.

## Product Purpose

The public and student-facing side of the ASOIU (Azerbaijan State Oil and Industry University) Startup & Technology Transfer Office [repo]. It turns paper and email requests into electronic applications that are stored, tracked and answered in one place [brief], and gives students a single place to move an idea from team to program to support. Success: a student can find an open program, register, apply and follow the decision without visiting the office.

## Positioning

The university's own startup and technology-transfer desk, not a generic accelerator: applications go to named staff who answer inside the portal, lab equipment comes from the office's real inventory, and programs are run by the university [repo].

## Operating Context

- Students apply to incubation programs with motivation, executive summary, business plan, pitch deck and video link; drafts can be saved, submitted, withdrawn [repo].
- Electronic applications (müraciətlər) for startup support, IP/patent, technology transfer, prototype/lab help, mentorship, funding and documents are being added [brief].
- Lab devices are requested from the TTO inventory for a short period or a semester [repo].
- Every decision arrives as a portal notification; email is used for OTP and password reset [repo].
- Announcements (elanlar), news and events are published by staff [repo + brief].

## Capabilities and Constraints

- Next.js 16 / React 19 frontend, plain CSS (no Tailwind), lucide-react icons, React Query, react-hook-form + zod [repo].
- Backend is Django + PostgreSQL; the only API is `/api/v2/` with JWT access token and HttpOnly rotating refresh cookie [repo].
- UI language is Azerbaijani; text must handle ə, ğ, ı, ö, ş, ç, ü and long compound words [repo].
- Portal accounts are blocked from the operator panel; pending accounts see only a pending screen [repo].
- No real photography, testimonials or metrics are on hand [repo].

## Brand Commitments

- Institution: ASOIU Startup & TTO; the operator panel shows the "ASOIU STARTUP & TTO" logo [repo]. The portal currently calls itself "Innovation Hub" [repo]; keep the name unless the owner changes it.
- The owner asked for a complete redesign of the public side, including login and the entry page [brief].

## Evidence on Hand

- Real content comes from the API: spotlight, news, events, programs, surveys [repo]. The local database holds QA demo data only.
- No photos, partner logos, statistics or testimonials exist; do not invent them. Counts may be shown only when they come from the API.

## Product Principles

1. Every request a student sends is a record with a status, a reference number and an answer.
2. The public page earns the registration; the portal earns the return visit.
3. Azerbaijani first: copy, dates and numbers read naturally in az-AZ.
4. Mobile is the main device for students; nothing essential needs a wide screen.

## Accessibility & Inclusion

WCAG 2.2 AA as the working target [inferred]: labelled form fields, visible focus, sufficient contrast, reduced-motion support.
