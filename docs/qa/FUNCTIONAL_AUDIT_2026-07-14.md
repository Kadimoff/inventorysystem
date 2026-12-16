# Tam funksional audit — 2026-07-14

## Yekun

Sistem təmiz, izolyasiya olunmuş PostgreSQL `inventory_qa` bazasında backend,
operator paneli, tələbə portalı, API və brauzer səviyyəsində yoxlanılıb.

| Qat | Nəticə |
| --- | --- |
| Django sistem yoxlaması | PASS — 0 problem |
| Migration drift | PASS — dəyişiklik yoxdur |
| Backend testləri | PASS — 163/163 |
| Frontend production build | PASS — 21 route yığıldı |
| Frontend lint | PASS |
| TypeScript typecheck | PASS |
| Playwright E2E | 15 PASS / 6 FAIL / 21 ümumi |
| Chromium + Firefox public smoke | PASS |
| Chromium mobil responsive smoke | PASS |
| Real Gmail SMTP | BLOCKED — Gmail 535 BadCredentials |

Altı E2E xətası test infrastrukturu xətası deyil. Hər biri təmiz bazada ikinci
qaçışda təkrarlandı və screenshot, video, trace ilə qeydə alındı.

## İşləməyən funksiyaların xəritəsi

### QA-001 — GraphQL token sorğusu CSRF tərəfindən bloklanır

- Prioritet: P1
- Səth: `POST /api/v1/graphql/`
- Gözlənilən: `Authorization: Token ...` ilə cookie və CSRF olmadan `200`.
- Faktiki: `403 Forbidden — CSRF cookie not set`.
- Kök səbəb: Django `CsrfViewMiddleware` GraphQL view-a `dispatch()` daxil
  olmamışdan əvvəl müdaxilə edir. `ensure_api_user()` tokeni yalnız view daxilində
  oxuyur, buna görə token autentifikasiyası CSRF qərarına çata bilmir.
- Təsir: server-to-server və ayrıca frontend GraphQL inteqrasiyası işləmir.
- Düzəliş: GraphQL girişini autentifikasiya növünə görə ayırmaq; token sorğularını
  CSRF-dən azad etmək, session sorğularında isə CSRF yoxlamasını saxlamaq. Sonra
  real `Client(enforce_csrf_checks=True)` və Playwright request testi əlavə etmək.
- Fayllar: `backend/config/urls.py`, `backend/warehouse/graphql/views.py`,
  `backend/warehouse/api_auth.py`.

### QA-002 — Portalda məhsul sorğusu yaradıla bilmir

- Prioritet: P1
- Səth: `/portal/resources` → “Root təsdiqinə göndər”.
- Gözlənilən: sorğu yaranır və “Sorğu #...” kartı görünür.
- Faktiki: backend `Sorğu müddəti yanlışdır.` qaytarır, DB-də sorğu yaranmır.
- Kök səbəb: frontend `SHORT` / `SEMESTER`, backend isə canonical `short` /
  `semester` qəbul edir.
- Təsir: tələbə inventar tələbini heç bir müddət seçimi ilə göndərə bilmir.
- Düzəliş: option value-larını lowercase contract-a keçirmək və TypeScript tipini
  `"short" | "semester"` ilə məhdudlaşdırmaq. API contract testi hər iki dəyəri
  real UI payload-ı ilə yoxlamalıdır.
- Fayllar: `frontend/src/app/portal/resources/page.tsx`,
  `frontend/src/lib/types.ts`, `backend/warehouse/models.py`,
  `backend/warehouse/api_v2.py`.

### QA-003 — Proqram müraciəti yarandıqdan sonra qaralama kilidlənir

- Prioritet: P1
- Səth: `/portal/programs/applications/{id}`.
- Gözlənilən: yeni qaralamada sahələr aktiv, save/submit/withdraw düymələri
  görünən olmalıdır.
- Faktiki: API qaralamanı yaradır, ancaq bütün form sahələri disabled olur və
  əməliyyat düymələri gizlənir.
- Kök səbəb: backend statusu `draft` qaytarır, frontend bütün şərtlərdə `DRAFT`
  gözləyir.
- Təsir: motivasiya, xülasə və fayllar yüklənə bilmir; təqdimetmə və geri çəkmə
  axınları UI-dan bloklanır.
- Düzəliş: frontend status contract-ını lowercase enum-a çevirmək; bütün
  `DRAFT`/`PENDING` müqayisələrini canonical dəyərlərlə əvəz etmək; qaralama →
  update → iki fayl upload → submit → withdraw ssenarisini E2E-də saxlamaq.
- Fayllar: `frontend/src/app/portal/programs/applications/[id]/page.tsx`,
  `frontend/src/lib/types.ts`, `backend/warehouse/api_v2.py`.

### QA-004 — Cihaz tipli məhsul “ədəd” kimi göstərilir

- Prioritet: P2
- Səth: `/portal/resources` məhsul kartı.
- Gözlənilən: `tracking_mode=device` məhsulu “Cihaz” kimi görünür.
- Faktiki: “QA Cihazları · ədəd”.
- Kök səbəb: backend `device`, frontend `DEVICE` ilə müqayisə edir.
- Təsir: cihaz və sərf materialı semantikası istifadəçiyə səhv çatdırılır.
- Düzəliş: `tracking_mode` üçün `"device" | "quantity"` tipli canonical enum və
  lowercase müqayisə.
- Fayllar: `frontend/src/app/portal/resources/page.tsx`,
  `frontend/src/lib/types.ts`, `backend/warehouse/api_v2.py`.

### QA-005 — Operator məhsul axtarışı editable dəyərləri tapmır

- Prioritet: P2
- Səth: `/products/` canlı axtarış.
- Gözlənilən: “QA Test Laptop” axtaranda həmin məhsul sətri qalır.
- Faktiki: uyğun sətir gizlənir.
- Kök səbəb: filtr yalnız `row.textContent` oxuyur; məhsul adı və SKU `input.value`
  daxilindədir və `textContent`-ə daxil deyil.
- Təsir: operator mövcud məhsulu adı/SKU-su ilə tapa bilmir.
- Düzəliş: server-render zamanı normallaşdırılmış `data-search` yazmaq və ya
  `input.value`-ları filtrləmə mətninə əlavə etmək; 120 ms debounce-dan sonrakı
  görünürlüğü test etmək.
- Fayl: `backend/warehouse/templates/warehouse/products_list.html`.

### QA-006 — Qeydiyyatın ilk addımında proqrammatik label yoxdur

- Prioritet: P2, accessibility impact: critical
- Səth: `/register`.
- Faktiki: `first_name`, `last_name`, `father_name`, `student_card_number`, `email`
  input-ları üçün `<label>` var, amma `htmlFor`/`id` əlaqəsi yoxdur.
- Təsir: screen reader label-i input-la əlaqələndirə bilmir; `getByLabel` kimi
  accessibility əsaslı avtomatlaşdırma da işləmir.
- Düzəliş: bütün form sahələrində stabil `id` + uyğun `htmlFor`; portal
  modallarında da eyni pattern-in ayrıca audit edilməsi.
- Fayl: `frontend/src/app/register/page.tsx`.

### QA-007 — Real email çatdırılması bloklanır

- Prioritet: P1 konfiqurasiya blokeri
- Səth: qeydiyyat OTP və forgot-password email göndərişi.
- Avtomatlaşdırılmış endpoint və one-time reset-token testləri PASS-dır.
- Real Gmail smoke nəticəsi: SMTP `535 5.7.8 Username and Password not accepted`
  (`BadCredentials`). Inbox çatdırılması buna görə təsdiqlənməyib.
- Düzəliş: ayrıca Gmail App Password və ya təşkilat SMTP relay credential-ı
  yaratmaq, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`
  dəyərlərini yeniləmək, sonra `QA_RUN_GMAIL=1` acceptance testini təkrar etmək.

## Funksiya xəritəsi

| Sahə | Yoxlanan davranış | Status | Sübut səviyyəsi |
| --- | --- | --- | --- |
| Public ana səhifə | CMS spotlight və shell | PASS | Chromium + Firefox |
| Xəbərlər | siyahı və slug detail | PASS | UI + public API |
| Tədbirlər | siyahı və slug detail | PASS | UI + public API |
| Proqram kataloqu | siyahı və slug detail | PASS | UI + public API |
| CSS/runtime | əsas public route-larda CSS və JS runtime | PASS | iki browser |
| Responsive | ana səhifə, login, register, portal mobile nav | PASS | Pixel 7 viewport |
| Qeydiyyat OTP | request → verify → complete → pending | PASS | real UI + DB |
| Qeydiyyat accessibility | ilk addım label-ları | FAIL | Axe critical |
| Login | səhv şifrə, approved login, pending restriction | PASS | real UI |
| Logout | refresh cookie revoke və login-ə dönüş | PASS | UI/API |
| JWT refresh | double-submit CSRF və token rotasiyası | PASS | API + backend test |
| Forgot/reset password | one-time link, köhnə şifrənin ləğvi | PASS | backend test |
| Real OTP/reset email | Gmail çatdırılması | BLOCKED | SMTP 535 |
| Portal dashboard | data, layout, serious/critical Axe | PASS | UI + Axe |
| Komandalar | siyahı, detail, üzv/cihaz məlumatı, request | PASS | UI + DB |
| İdeyalar | draft create və submit/VALIDATION | PASS | UI + DB |
| Məhsullar | kataloq, i-00001 axtarışı, mövcudluq | PASS | UI + API |
| Məhsul tracking label | device-in “Cihaz” göstərilməsi | FAIL | UI |
| Məhsul sorğusu | cart → team/duration → submit | FAIL | UI/API contract |
| Proqramlar | kataloq və draft create | PASS | UI/API |
| Proqram müraciəti | draft edit/upload/submit/withdraw | FAIL | UI status contract |
| Sorğular | textarea/rating/radio/number submit | PASS | UI + DB |
| Bildirişlər | siyahı və hamısını oxunmuş et | PASS | UI + DB |
| Profil | məlumat yeniləmə | PASS | UI + DB |
| Bacarıqlar | yeni skill və level save | PASS | UI + DB |
| Tələbə PDF | şəxsi profil export | PASS | download + backend test |
| Hesab təhlükəsizliyi | səhifə və API auth qorunması | PASS | route + API |
| Operator dashboard | root-only giriş və əsas görünüş | PASS | real session UI |
| Əməliyyatlar/import | səhifə, mapping və import servis testləri | PASS | UI route + backend |
| Operator məhsullar | render/edit API/image/bulk category | PASS | backend tests |
| Operator məhsul axtarışı | input-dakı ad/SKU üzrə filter | FAIL | real UI |
| i-00001/QR | monoton nömrə, canonical QR detail URL | PASS | backend tests |
| Cihaz təhvili | siyahı, komanda detail paneli, return/create rules | PASS | UI + backend |
| Operator komandalar | CRUD, detail, primary membership, request review | PASS | UI + backend |
| Operator tələbələr | siyahı/detail, privacy, bütün PDF export | PASS | UI + backend |
| Operator ideyalar | CRUD/stage history/request review | PASS | UI + backend |
| Təchizatçılar və alışlar | route və CRUD/domain testləri | PASS | UI route + backend |
| Proqram idarəetməsi | CRUD, enroll/apply/review qaydaları | PASS | UI route + backend |
| Sorğu idarəetməsi | CRUD/detail/fill qaydaları | PASS | UI route + backend |
| Kontent admin | news/event/media/spotlight icazələri və CRUD | PASS | UI + backend |
| Audit/settings/users | root route-ları, permission və audit filterləri | PASS | UI + backend |
| API v2 public | health/bootstrap/news/events/programs | PASS | real HTTP |
| API v2 authz | protected route 401, ownership, validation, 404 | PASS | real HTTP |
| Legacy REST | token health və endpoint unit matrix | PASS | real HTTP + tests |
| Legacy DRF | token health, CRUD/idempotency/audit | PASS | real HTTP + tests |
| Legacy GraphQL | schema resolver unit matrix | PASS | backend tests |
| GraphQL real token POST | middleware-dən keçid | FAIL | real HTTP 403 |
| CORS/rate limit/audit | origin, 429, headers və request logs | PASS | backend tests |
| Matrix/icma profili/yeni hub | route-ların silinməsi və 404 | PASS | backend regression |

`PASS` olan operator CRUD sətirlərinin bir hissəsi real browser mutation deyil;
route render Playwright ilə, business rule və DB mutation isə 163 testlik backend
suite ilə təsdiqlənib. Proqram müraciətinin upload/submit downstream hissəsi
QA-003 səbəbindən browser səviyyəsində bloklanıb və fix-dən sonra yenidən
acceptance test tələb edir.

## Düzəliş ardıcıllığı

1. QA-002 və QA-003: portalı tam bloklayan lowercase API contract uyğunsuzluqları.
2. QA-001: GraphQL token/CSRF sərhədi; session CSRF təhlükəsizliyi qorunmalıdır.
3. QA-007: real email credential və çatdırılma acceptance testi.
4. QA-004 və QA-005: cihaz semantikası və operator axtarışı.
5. QA-006: bütün frontend formalarında label auditinin genişləndirilməsi.
6. Fix-lərdən sonra `./scripts/run_qa_audit.sh`; qəbul meyarı 21/21 E2E və
   163/163 backend PASS-dır.

## Audit infrastrukturu

- `backend/warehouse/management/commands/seed_qa_audit.py`: idempotent,
  deterministik root/student/team/product/program/survey/content fixture-ları.
- `frontend/e2e/`: public/auth, portal, operator və API ssenariləri.
- `frontend/playwright.config.ts`: Chromium, Firefox, mobile, screenshot/video/trace.
- `scripts/run_qa_audit.sh`: adı mütləq `qa` olan disposable PostgreSQL bazasını
  yenidən yaradır, migrate/seed/build/server/E2E ardıcıllığını icra edir.
- `frontend/qa-artifacts/`: lokal JSON/HTML report, screenshot, video və trace;
  Git-ə daxil edilmir.

İcra:

```bash
./scripts/run_qa_audit.sh
QA_RUN_GMAIL=1 QA_GMAIL_RECIPIENT="recipient@example.com" ./scripts/run_qa_audit.sh
```

## Data təhlükəsizliyi qeydi

Audit infrastrukturu hazırlanarkən ilk seed cəhdində layihənin `DATABASE_URL`
istifadə etdiyi yanlış fərziyyəsi səbəbindən seed normal lokal DB-yə yönəldi.
Bu dərhal dayandırıldı; yalnız dəqiq `qa-*`/QA fixture identifikatorları ilə
yaranan sətirlər transaction daxilində silindi və bütün fixture saylarının sıfır
olduğu yoxlanıldı. Mövcud biznes sətirləri dəyişdirilmədi. Monoton inventar
nömrələmə prinsipini pozmamaq üçün sequence geriyə çəkilmədi; buna görə normal
lokal DB-də istifadə olunmayan bir inventar nömrəsi boşluğu qala bilər. Hazırkı
runner əvvəlcə ayrıca `inventory_qa` DB yaradır və normal DB-də seed etmir.

## Qalan risklər

- Lokal `.env` zəif development secret istifadə edirsə SimpleJWT warning verə
  bilər. Production profile güclü, minimum 50 simvolluq secret tələb edir; deploy
  zamanı bunu real random secret ilə təmin etmək məcburidir.
- Pixel-level visual regression və geniş assistive-technology manual testi bu
  auditə daxil deyil.
- Real Gmail inbox təsdiqi credential düzələnə qədər tamamlanmayıb.

## Status (2026-12-16)

Bu audit tarixi sənəddir; aşağıdakı cədvəl tapıntıların bugünkü vəziyyətini göstərir.

| Tapıntı | Vəziyyət |
|---|---|
| QA-001 GraphQL CSRF | Aktual deyil: GraphQL silinib, köhnə yollar 404 qaytarır (E2E: "removed v1/DRF/GraphQL surfaces return 404") |
| QA-002 Məhsul sorğusu | Düzəlib: enum-lar kiçik hərflə (`"short" \| "semester"`). E2E: "inventory product request can be submitted" |
| QA-003 Proqram qaralaması | Düzəlib. E2E: "program draft can be created and withdrawn" |
| QA-004 Cihaz tipi | Düzəlib: `TrackingMode = "device" \| "stock"` (auditdəki `device \| quantity` yazılışı səhv idi). E2E: "inventory device tracking mode is represented as a device" |
| QA-005 Operator axtarışı | Düzəlib (`2828ca0`). E2E: "operator editable product live search includes input values" |
| QA-006 Qeydiyyat label-ları | Düzəlib: hər sahədə `<label htmlFor>`. E2E: "registration fields have programmatic accessible labels" |
| QA-007 Real email | Açıq: `.env.local`-dakı Gmail app password rədd edilir; yeni password lazımdır. Bildiriş məktubları artıq sorğunu saxlamır (`mail_outbox`) |

Son yoxlama: backend 216 test OK, E2E chromium-desktop 22/22 (production build).

