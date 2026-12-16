# Gecə inkişaf planı — 2026-12-16

Sahib: istifadəçi (yatır, icazə tələb olunmur). İcraçı: Claude + subagentlər + `agy`.
Branch: `feat/student-portal-v2` → push: `git push inventory feat/student-portal-v2` (heç vaxt `main`/`origin` deyil).
Cron: sessiya daxili, hər 20 dəqiqədən bir (`7,27,47 1-8 * * *`), 08:40-dan sonra və ya hər şey bitəndə silinir.

## Məqsədlər (istifadəçinin sözləri ilə)
1. Tələbələrə açıq frontend tamamilə redesign edilsin (giriş səhifəsi və login daxil), dizayn skilləri ilə.
2. Müraciətlər elektronlaşdırılsın.
3. Django operator panelindəki boşluqlar düzəlsin: tələbə müraciətləri, elanlar, xəbərlər orada qeyd olunsun.
4. Startap və TTO şöbəsi üçün düzgün dashboard-lar.
5. Tələbələrin email və digər məlumatları DB-də saxlanılsın.
6. İşləyəndə GitHub-a push.

## Qaydalar
- PostgreSQL only. Stok mutasiyaları yalnız `services.py` + transaction/row lock.
- Enum dəyərləri yeni kodda **kiçik hərflə** (`draft`, `submitted`…).
- Hər mərhələdən sonra: `manage.py check`, `makemigrations --check`, tam backend testləri, frontend `lint` + `typecheck`. Keçməsə commit yoxdur.
- Fayl sahibliyi (paralel iş zamanı toxunulmaz sərhədlər):
  - **Backend agent:** `backend/**` (models, migrations, api_v2, views, templates, admin, tests). `frontend/**`-a toxunmur.
  - **Frontend foundation (Claude, əsas thread):** `frontend/src/app/globals.css`, `frontend/src/app/layout.tsx`, `frontend/src/components/ui/**`, `public-header.tsx`, `portal-shell.tsx`.
  - **FE-public agent:** `frontend/src/app/{page.tsx,news,events,programs,announcements,login,register,forgot-password,reset-password}/**`, `src/components/public-*.tsx`.
  - **FE-portal agent:** `frontend/src/app/portal/**`, `src/components/status.tsx`; `src/lib/types.ts` və `src/lib/api.ts`-ə yalnız əlavə.
  - **agy:** yalnız ona verilən konkret fayllar.

## API müqaviləsi (backend agent qurur, frontend istifadə edir)

### Elektron müraciətlər (`StudentApplication`)
- `GET /api/v2/application-categories/` → `{data: [{value, label, description}]}`
  - dəyərlər: `startup_support`, `incubation`, `ip_patent`, `tech_transfer`, `prototype_lab`, `mentorship`, `funding`, `event_participation`, `document_request`, `other`
- `GET /api/v2/me/applications/?status=&limit=&offset=` → `{data: [Application], meta}`
- `POST /api/v2/me/applications/` (JSON və ya multipart) → 201 `{data: Application}`; `submit: true` göndərilərsə dərhal `submitted`
- `GET|PATCH /api/v2/me/applications/<id>/` (PATCH yalnız `draft` və `needs_info` statusunda)
- `POST /api/v2/me/applications/<id>/submit/` · `POST /api/v2/me/applications/<id>/withdraw/`
- `GET /api/v2/me/applications/<id>/attachment/` → fayl
- `Application`:
  ```json
  {"id": 1, "reference": "MRC-2026-00001", "category": "ip_patent", "category_label": "Əqli mülkiyyət / patent",
   "title": "...", "description": "...", "expected_outcome": "...", "team": {"id": 1, "name": "..."} | null,
   "contact_email": "...", "contact_phone": "...", "attachment_name": "plan.pdf" | "",
   "status": "draft|submitted|in_review|needs_info|approved|rejected|completed|withdrawn", "status_label": "...",
   "response_note": "...", "submitted_at": null, "reviewed_at": null, "closed_at": null, "created_at": "...", "updated_at": "...",
   "timeline": [{"status": "submitted", "status_label": "...", "note": "...", "created_at": "..."}],
   "can_edit": true, "can_submit": true, "can_withdraw": false}
  ```
- Status dəyişəndə tələbəyə `Notification` gedir.

### Elanlar
- `NewsItem.content_type` yeni dəyər: `announcement` ("Elan").
- `GET /api/v2/public/announcements/`, `GET /api/v2/public/announcements/<slug>/` (xəbərlərlə eyni forma).
- `GET /api/v2/public/bootstrap/` cavabına `announcements` siyahısı əlavə olunur.

### Qeydiyyat məlumatları
- `POST /api/v2/auth/register/otp/request/` əlavə (könüllü) sahələr: `phone`, `faculty`, `specialty`, `group_number`. Tələbə profili yaradılanda saxlanılır.

## Mərhələlər və status

| # | Tapşırıq | İcraçı | Status |
|---|---|---|---|
| 0 | Plan, cron, PRODUCT.md, dizayn istiqaməti | Claude | ✅ |
| 1 | Backend: StudentApplication modeli + v2 API + operator "Müraciətlər" inbox (bütün müraciət növləri) + baxış səhifəsi + Django admin + testlər | Backend agent | ✅ |
| 2 | Backend: elanlar (announcement) + public API + operator idarəsi | Backend agent | ✅ |
| 3 | Backend: qeydiyyatda telefon/fakültə/ixtisas/qrup; tələbə kontaktlarının CSV ixracı | Backend agent | ✅ |
| 4 | Frontend foundation: dizayn sistemi (tokenlər, şriftlər, UI komponentləri, header/footer, portal shell) + ana səhifə + login | Claude | ✅ |
| 5 | Frontend public + auth səhifələri redesign | FE-public agent | ✅ |
| 6 | Frontend portal səhifələri redesign + müraciət səhifələri + enum düzəlişləri (QA-002/003/004) | FE-portal agent | ✅ |
| 7 | TTO dashboard (operator paneli) `/tto/` — agy yazdı, Claude qoşdu + test | agy → Claude review | ✅ |
| 8 | Vizual yoxlama (desktop/mobile), detector, finish review, DESIGN.md | Claude + reviewer | ✅ ship; DESIGN.md `8a40300` |
| 8b | Django admin boşluqları: 15 qeydiyyatsız model (proqramlar, proqram müraciətləri, sorğular, üzvlüklər, inline-lar) | agy → Claude review | ✅ |
| 10 | Stok bütövlüyü: handover_return race, handover_delete stoku qaytarmır, seed_qa_audit qoruması (T-28) | Backend agent 2 | ✅ 159 test OK |
| 11 | E-müraciət statusu dəyişəndə tələbəyə email bildirişi (in-app artıq var) | Claude | ✅ on_commit, `STUDENT_APPLICATION_EMAILS` |
| 12 | Frontend E2E (`frontend/e2e`): redizayndan sonra 12/18 test sınıb → selektorlar + e-müraciət spec-i | QA agent | ✅ `2828ca0`; son UI-yə qarşı 22/22 keçdi (03:50) |
| 13 | Kiçik backend düzəlişləri: bildiriş başlıqları (status · nömrə), seed balansı service layer-dən, QA skriptində DATABASE_URL qoruması, API sənədi (e-müraciət + elanlar) | Claude | ✅ |
| 14 | İstifadəçi rəyi (02:41): giriş səhifəsindəki xallar anlaşılmır → interaktiv "dəzgah" (Loom): kursor xana-xana iz, göl fırlanır və yerinə oturur, düyün-yol nümunəsi | Claude | ✅ `12d7eb3` |
| 15 | Bütün daxili portal səhifələri tam dizayn + sakit animasiyalar (reduced-motion) | Inner-pages agent | ✅ `2f17a97` 13 route × 1440/390, overflow 0, console error 0 |
| 16 | Public detal səhifələri (xəbər/tədbir/elan/proqram detalı) yoxlama və cilalama | Claude | ✅ `cfaa078` statik çərçivəli göl → canlı Loom (səhifə toruna registrasiya, sticky aside scroll) |
| 17 | İstifadəçi rəyi (03:00): piksel bütün səhifə boyu, gecikmə olmasın → html-də 16px tor + PageTrail + göllər səhifə toruna registrasiya | Claude | ✅ `cfaa078` |
| 18 | Admin-də qeydiyyat təsdiqi işləmir → service + inbox/tələbə səhifəsi düymələri + Django admin action-ları + bulk baqı | Backend agent 3 | ✅ `a5b4cbf` 181 test OK; RR #3 təsdiqləndi (root, 03:05). Gmail SMTP login-də kəsilir → .env.local app password yoxlanmalı (səhər hesabatı) |
| 19 | Yaddaş: earlyoom `next dev`-i öldürür → Turbopack yaddaş limiti (env), agentlərin brauzer işləri ardıcıl; səhər üçün production server (`next build` + `next start`) | Claude | ✅ standalone build, 124MB RSS (dev ~1.2GB), supervisor `keep_frontend_prod.sh` |
| 20 | QA tapıntıları: X-Forwarded-For saxtalaşdırılaraq rate limit-dən qaçmaq (TRUSTED_PROXY_COUNT) + runserver-də PostgreSQL bağlantı sızması (CONN_MAX_AGE=0 debug-da) | Claude | ✅ `b649ce6` 187 test OK + settings commit |
| 21 | TTO dashboard KPI kartları müvafiq inbox tabına keçid | Claude | ✅ `8df05a7` |
| 22 | Təzə gözlə dizayn tənqidi (home/login/register/portal/proqram, 1440+390) → tapıntıları düzəlt | Critique agent → Claude | ✅ `4c37dde` + hero hizası və tədbir tag-ı; mobil login-də göl qəsdən yoxdur (forma birinci). E2E 22/22 production build-ə qarşı |
| 23 | Gecənin backend kodunun correctness review-u (qeydiyyat servisi, e-müraciət email, handover, XFF) → düzəlt | Review agent → Claude | ✅ `7f10f26` 4 real baq + 2 qeydiyyat düzəlişi, 197 test OK (açıq: toplu təsdiqdə sinxron email → növbə lazımdır) |
| 9 | Yekun: testlər, commit, push, CODEX_HANDOFF, Obsidian, səhər hesabatı | Claude | ✅ 04:10 — 197 backend test, E2E 22/22, tsc/lint təmiz |

## Dizayn istiqaməti (qərar)
Xalça eskizi — kvadrat dəftər üzərində xalçaçının eskizi. İki mürəkkəb: indiqo və qırmızı (madder), zəfəran yalnız "növbə səndədir" vəziyyəti üçün. Şriftlər: Unbounded (başlıq) + Onest (mətn). Müraciət statusu = "düyün izi" (knot track). Kontrakt: `frontend/.impeccable/surfaces/src-app-page-tsx.md`.

## Jurnal
- ~00:50 — plan, PRODUCT.md, concept-seed (seed:acb4a59319d08692), direction contract.
- ~01:00 — backend agent, FE-public agent, FE-portal agent işə salındı; agy TTO dashboard view+şablonunu yazdı (check keçdi).
- 01:19 — foundation (globals.css, motif, status, knot-track, header/footer, portal shell), ana səhifə və login hazır; desktop/mobil skrinşot yoxlandı.
- 01:35 — backend mərhələsi (1, 2, 3, 7) yoxlandı: check təmiz, testlər 140/140 OK; commit `6b357f5` push edildi. Operator `/tto/`, `/applications/`, `/announcements-admin/` brauzerdə 200.
- 01:50 — public + auth redesign yoxlandı (tsc/lint təmiz, skrinşotlar baxıldı); commit `ab86069` push edildi. Qeyd: maşında RAM azdır (7.5G, swap dolu) — earlyoom `next dev`-i iki dəfə öldürdü; `scratchpad/keep_frontend.sh` supervisor qoşuldu. Login cookie-ləri `localhost` domenindədir: brauzerdə `localhost:3000` istifadə et, `127.0.0.1` deyil.
- 01:55 — portal redesign + e-müraciət UI yoxlandı (tsc/lint təmiz; operator needs_info → tələbə kabinetində görünür, E2E keçdi); commit `eca77f5` push edildi.
- 02:00 — review skrinşotları `.impeccable/review/`-a çəkildi; detector: 1 advisory (grid fon, dünyanın materialı kimi əsaslandırılıb). Finish reviewer (təzə agent) işə salındı. agy: Django admin boşluqları.
- 02:10 — Django admin boşluqları bağlandı (agy; OTP hash gizlədilib, sayğaclar read-only); testlər 140/140, 13 admin səhifəsi 200.
- 02:25 — finish review: 1-ci raund `fix` (8 maddə) → batch `770c9fe` → 2-ci raund `fix` (login mobil + regressiya) → `54cb3cc` → son verdikt `ship`. Documenter DESIGN.md yazır. Backend agent 2: stok bütövlüyü baqları.
- 02:45 — DESIGN.md `8a40300`; stok bütövlüyü `a2dec6f` (159 test); email `e260198`; başlıqlar `6a0b630`; seed `4894dde`; QA skripti `152558b`; API sənədi. QA agenti E2E-ni redizayna uyğunlaşdırır (12/18 sınıq idi).
- 02:55 — İstifadəçi oyandı: login motivini başa düşmədi, animasiya və bütün daxili səhifələrin dizaynını istədi. Loom `12d7eb3`. Daxili səhifələr agentə verildi; QA agenti E2E üzərində davam edir.
- 03:08 — Piksel tor bütün səhifəyə yayıldı (html background + PageTrail). earlyoom next dev-i dəfələrlə öldürür: Turbopack limiti 700MB (supervisor env), QA agenti dayandırıldı (inner-pages bitəndən sonra davam edəcək). Qeydiyyat təsdiqi backend agentində.
- 03:20 — Qeydiyyat təsdiqi commit+push (`a5b4cbf`, 181 test OK). E2E (`2828ca0`). Public detal göl-ləri canlı Loom-a keçir (commit gözləyir).
- 03:30 — XFF spoofing düzəldi (`b649ce6`), dev-də DB bağlantı sızması düzəldi. Inner-pages agentinə 03:45-ə qədər bitirmə xahişi göndərildi.
- 03:40 — Inner pages (`2f17a97`) + səhifə boyu tor/Loom (`cfaa078`) push. QA agenti son UI-yə qarşı E2E selektorlarını yoxlayır.
- 03:55 — E2E 22/22 son UI-yə qarşı. Frontend production rejiminə keçdi (standalone, 124MB). Növbəti: TTO dashboard-da qeydiyyat axını yoxlaması.
- 03:55 — Kod review (`7f10f26`) və dizayn tənqidi (`4c37dde`) düzəlişləri push. Production rebuild. E2E son yoxlaması gedir.
- 04:05 — E2E 22/22 (production build). Hero göl content sütununa, tədbir tag-ı tarixin yanına. Rebuild + push.
- 04:10 — Yekun yoxlama keçdi. CODEX_HANDOFF §13 və Obsidian jurnalı yazıldı. Cron silindi, səhər hesabatı.
