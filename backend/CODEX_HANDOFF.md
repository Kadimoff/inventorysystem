# CODEX Handoff Prompt (Inventory System)

Bu sənəd növbəti dəfə Codex bu proyekti açanda sürətli və düzgün kontekst alması üçündür.
Məqsəd: layihənin strukturunu pozmadan, minimal risklə inkişaf etdirmək.

## 1) Layihə məqsədi
- ADNSU Startup & TTO üçün inventar idarəetmə sistemi.
- Məhsul stokunun izlənməsi, komandaya təhvil, qayıdış, defekt qeydiyyatı, çıxarış/export.
- Operator paneli server-rendered Django template-dir.
- Tələbə portalı ayrıca Next.js tətbiqidir (`frontend/`) və backend-ə yalnız `/api/v2/` ilə qoşulur (JWT + `innovation_refresh` cookie).

## 2) Texniki stack
- Python 3.12
- Django 4.2
- PostgreSQL — yeganə dəstəklənən DB (SQLite dəstəklənmir). Bağlantı: `.env.local`-dakı `DATABASE_URL` və ya `DB_*`; `config/settings.py` `.env` və `.env.local`-u özü oxuyur
- Tək əsas app: `warehouse`
- Frontend: Next.js 16 + React 19, plain CSS, `output: "standalone"`; dizayn müqaviləsi `frontend/DESIGN.md`
- Uploadlar: `media/`
- Statik fayllar: `static/`

## 3) Kritiki qovluqlar/fayllar
- `config/settings.py`: konfiqurasiya, DB, logging
- `warehouse/models.py`: əsas data modeli
- `warehouse/views.py`: business flow-lar
- `warehouse/forms.py`: form validasiyaları
- `warehouse/templates/warehouse/*.html`: səhifələr
- `templates/base.html`: global layout/side menu
- `PROJECT_CONTEXT.md`: qısa arxitektura qeydləri
- `AGENTS.md`: dəyişiklik intizamı və təhlükəsizlik qaydaları
- `warehouse/api_v2.py`, `warehouse/api_v2_urls.py`: portal API-si (`/api/v2/`); xəta forması `warehouse/api_errors.py`
- Servis qatı: `warehouse/services.py` (stok), `registrations.py` (qeydiyyat təsdiqi), `student_applications.py` (e-müraciətlər), `mail_outbox.py` (bildiriş məktubları)
- `frontend/src/`: portal səhifələri; `frontend/e2e/`: Playwright testləri

## 4) Domain modeli (əsas)
- `Product`, `InventoryBalance`, `StockMovement`
- `DeviceAssignment` (komandaya təhvil / qayıdış)
- `Team`, `Student`, `Idea`, `Supplier`, `Purchase`

## 5) Əsas axınlar
- **Məhsul əlavə/redaktə/silmə**
  - `products/`, `products/<id>/edit/`, `products/<id>/delete/`
- **Təhvil**
  - `handover/`: komandaya məhsul verilir, `OUT` movement yazılır.
- **Qayıdış**
  - `handover/<id>/return/`: `IN` movement yazılır, status `PARTIAL/RETURNED`.
- **Çıxarış**
  - `extract/`: ümumi qaimə
  - `extract/export/?format=pdf|xlsx`: format seçimi ilə export

## 6) Hal-hazırda vacib biznes qaydaları
- Bir çox cihaz üçün miqdar tam ədəd davranışına yaxınlaşdırılıb (xüsusən handover return).
- Mənfi stok girişləri UI+backend səviyyəsində bloklanıb (`minimum 0` qaydası olan yerlər).
- Handover-da məhsul seçiləndə stok limiti göstərilir; limit aşılarsa auto maksimum qoyulur.
- Məhsul silinəndə həmin məhsula aid aktiv təhvil qeydləri avtomatik bağlanır (`returned`).
- `extract` PDF artıq image-PDF deyil, mətnli (search/select edilə bilən) PDF-dir.

## 7) Son UI qərarları (pozma)
- Dashboard üst menyu mərkəzlənmiş layout-da saxlanır.
- `Məhsullar` cədvəlində:
  - QR/Barkod sətir düymələri çıxarılıb.
  - Komanda hüceyrəsi: `Komanda (N)` + hover tooltip + modal.
  - Cədvəl sətiri edit zamanı hündürlük sabit saxlanır.
- `Defekt et` funksiyası əsasən redaktə səhifəsində də var.

## 8) Logikaya toxunanda diqqət
- Minimal, nöqtə dəyişiklik et; refactor etmə.
- Data fayllarını səbəbsiz dəyişmə:
  - `media/`, `private_media/`, `logs/`, `tmp_imports/`, `backups/`
  - `.env.local` (sirlər; heç vaxt commit olunmur)
- Mövcud davranışı qıracaq dəyişiklikdə əvvəlcə təsdiq al.

## 9) Lokal işə salma
PostgreSQL işləməlidir (bu maşında: `inventory-pg` konteyneri, port 55441) və `.env.local` ona baxmalıdır.
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 127.0.0.1:8000

cd ../frontend
npm ci
npm run dev                      # inkişaf (çox RAM yeyir)
npm run build && npm run start   # production standalone (yüngül)
```
Brauzerdə `http://localhost:3000` açın: auth cookie-ləri hosta bağlıdır, `127.0.0.1` ilə qarışdırmayın.

## 10) Yoxlama komandaları
```bash
cd backend
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test warehouse --parallel 2

cd ../frontend
npm run lint && npm run typecheck
QA_PORTAL_URL=http://localhost:3000 QA_BACKEND_URL=http://localhost:8000 npx playwright test --project=chromium-desktop
```
`seed_qa_audit` QA parollarını sıfırlayır: yalnız ayrıca QA bazasında işlədin.

## 11) Codex üçün işlək "başlanğıc prompt" (copy-paste)
```text
Bu repo Django 4.2 inventory sistemidir. Minimal və təhlükəsiz dəyişiklik et.
Əvvəlcə AGENTS.md və PROJECT_CONTEXT.md oxu, sonra yalnız tələb olunan faylları dəyiş.
Refactor etmə, format-only dəyişiklik etmə, data fayllarına toxunma.
Mövcud davranışı qorumalıyıq. Dəyişiklikdən sonra `python manage.py check` işlə və nəticəni ver.
```

## 12) Hazırkı vəziyyət qeydi
- Layihə MVP+ mərhələsindədir: ilkin istifadəyə hazırdır.
- Prioritet: yeni feature-dən çox stabillik və data düzgünlüyü.

## 13) Session Notes
- 2026-02 … 2026-07 qeydləri (109 sessiya) `docs/archive/CODEX_HANDOFF_HISTORY_2026-02_to_07.md`-ə köçürülüb. Onların çoxu artıq silinmiş səthləri (SQLite, v1/DRF, GraphQL, sosial modul) təsvir edir.
- 2026-12-16: REST v1, DRF və GraphQL səthləri silindi (istifadə olunmurdu); yeganə API `/api/v2/`-dir. Silinənlər: `api_v1.py`, `api_auth.py`, `api_bootstrap.py`, `api_services.py`, `api_request_logs.py`, `drf_*.py`, `graphql/`, `export_graphql_schema` və `enforce_token_lifecycle` command-ları, uyğun 10 test faylı, istifadəsiz `import.html`, `apidoc.md`, `docs/m3_api_ready.md`. `rest_framework.authtoken` INSTALLED_APPS-dan və `TokenAuthentication` DRF default-larından çıxarıldı; `API_TOKEN_*`, `API_NEWS_*`, `CALENDAR_*` settings/env/compose-dan silindi; `strawberry-graphql` requirements-dan çıxarıldı. Rol matrisi yalnız `web.*` açarlarıdır (`api.*` açarları və `can_api_*` silindi; köhnə DB sətirləri növbəti "İcazələri yadda saxla"-da təmizlənir). `health_slo_gate` indi `/api/v2/health/`-i, `performance_smoke` isə təsdiqlənmiş probe tələbənin JWT-si ilə `/api/v2/products/?limit=10`-u yoxlayır; `release_readiness`/`go_live_gate.sh`-dan token governance mərhələsi çıxarıldı. CORS/rate-limit/observability/rol testləri v2 və web route-lara köçürüldü, v1 relink testi v2 qeydiyyat axınına köçürüldü, `test_removed_routes.py` köhnə yolların 404 verdiyini yoxlayır. Schema migration edilmədi: `ApiIdempotencyKey`, `LoginOtpChallenge` modelləri və `authtoken_token` cədvəli DB-də qalır (ayrıca təsdiqlə təmizlənməlidir). Yoxlama: check OK, makemigrations --check OK, backend 88/88 OK (163-dən 77-si silinmiş səthlərin testi idi), frontend lint/typecheck OK. Backup: `../backup_2026-12-16_before_api_removal.tar.gz`. `backend/.venv` python3.12 ilə yenidən quruldu (köhnəsi başqa maşının python3.14-ünə bağlı idi).
- 2026-12-16: Elektron müraciətlər, operator "Müraciətlər" inbox-u, elanlar və qeydiyyat profil sahələri əlavə edildi (migration `0053_student_applications_announcements`). Yeni modellər: `StudentApplication` (`MRC-<il>-<5 rəqəm>` referansı `StudentApplicationSequence` + `select_for_update` ilə race-safe), `StudentApplicationEvent` (timeline, `visible_to_student`). Bütün status keçidləri, bildiriş (`Notification`, `notification_type='student_application'`, `action_url=/portal/applications/<id>`) və audit `warehouse/student_applications.py` service layer-dən keçir; operator keçid xəritəsi `STAFF_TRANSITIONS`-dadır. API v2: `application-categories/` (AllowAny), `me/applications/` (GET/POST, `submit: true`), `me/applications/<id>/` (GET/PATCH yalnız `draft|needs_info`), `.../submit/`, `.../withdraw/`, `.../attachment/` (yalnız sahib); `public/announcements/` + `<slug>/`, bootstrap-da `announcements` (5 ədəd); `auth/register/otp/request/` könüllü `phone/faculty/specialty/group_number` qəbul edir (challenge → Student + RegistrationRequest), `me/` PATCH bu sahələri redaktə edir. Operator: yeni bölmələr `applications` və `announcements_admin` (Operator default True, Tələbə False), `/applications/` (5 tab: elektron/proqram/qeydiyyat/məhsul/komanda; status sayları, filtr, axtarış, səhifələmə), `/applications/<id>/` (baxış formu: status + tələbəyə cavab, prioritet, məsul şəxs, daxili qeyd), `/applications/export/csv/`, `/announcements-admin/` CRUD (news form helper-ləri), `/students/export/csv/` (UTF-8 BOM, formula-injection qorunması). Nav-da "Müraciətlər" (gözləyən badge) və "Elanlar"; Kontent mərkəzinə "Elanlar" tabı. Django admin: `StudentApplication` (timeline inline; admin-də status dəyişikliyi timeline/bildiriş yazır). `seed_qa_audit` bir elan və QA tələbə üçün bir göndərilmiş müraciət yaradır. Yeni testlər: `test_student_applications.py`, `test_announcements_registration_exports.py`.
- 2026-12-16: Stok bütövlüyü düzəlişləri (T-28 daxil). (1) `handover_return` race: assignment artıq `transaction.atomic()` daxilində `select_for_update()` ilə yenidən oxunur; status/miqdar yoxlaması və bütün hesablama kilidli sətirdən aparılır. İki eyni vaxtlı tam qaytarma artıq stoku iki dəfə artırmır: ikinci sorğu `status=returned` no-op olur, artıq qismən qaytarılmış qalığı aşan miqdar `return_invalid` alır. Sətir paralel silinibsə `status=deleted`, məhsul paralel ayrılıbsa `status=missing_product` (loga yazılır). Mövcud redirect/audit/bildiriş davranışı saxlanıldı. (2) `handover_delete`: bir transaction-da sətir kilidlənir; `active/partial` və `quantity>0` olan təhvilin qaytarılmamış qalığı, yaradılmadakı `OUT`-un güzgüsü kimi, `apply_movement(IN, note='Təhvil silindi: qaytarıldı')` ilə öz lokasiyasına (yoxdursa `Əsas Anbar`) qaytarılır, sonra silinir. `returned/damaged` hərəkətsiz silinir. Məhsul yoxdursa hərəkətsiz silinir, `stock_return_skipped=missing_product` qeyd olunur. `handover.delete` audit `changes`-ə `status`, `stock_returned`, `stock_location` əlavə olundu. `ValidationError` olarsa silmə geri alınır (`status=error`, `handover.delete.failed_validation`). Təsdiq səhifəsi (`handover_delete.html`) qalığın anbara qayıdacağını göstərir. (3) `seed_qa_audit` qoruması: yalnız `DEBUG=True` və ya açıq `--allow-non-debug` ilə işləyir, əks halda AZ+EN `CommandError` verir. Hədəf bazanı (`NAME/HOST/PORT`, parol yox) çap edir. `scripts/run_qa_audit.sh` default `DEBUG=True` ilə işlədiyi üçün dəyişmədi. Sənəd: `docs/qa/README.md`, `backend/README.md`. Yeni testlər: `warehouse/tests/test_handover_integrity.py` (19 test, o cümlədən iki thread + barrier ilə real PostgreSQL row-lock race testi; köhnə kodda 2 IN hərəkəti yaradırdı). Yoxlama: check OK, makemigrations --check OK (migration yoxdur), backend 159/159 OK.
- 2026-12-16: Qeydiyyat təsdiqi bərpa olundu (owner: "admin-də qeydiyyatı təsdiqləyə bilmədim"). Səbəb: operator inbox-da (`/applications/?tab=registration`), tələbə profilində və redaktə formasında təsdiq düyməsi yox idi; `/ideas/` POST action-u var idi, amma `ideas_list.html`-də formu yox idi. Yeni service `warehouse/registrations.py`: `review_registration(rr, *, status, actor, note='', request=None)` (RR status/reviewed_by/reviewed_at/review_note, `pending` təmizləyir; bağlı `Student.account_status` sinxron, RR-də student yoxdursa `created_user.student_profile`; status-a görə bildiriş: approved → "Hesabınız təsdiqləndi" `/portal/dashboard`, rejected → səbəblə `/portal/pending`; email `transaction.on_commit`, xəta yalnız `warehouse.registrations` WARNING; audit `registration.request.review`; təkrar eyni qərar no-op) və `set_student_account_status(student, ...)` (tələbənin PENDING RR-ləri service ilə, bir bildirişlə; RR yoxdursa student + bildiriş + audit `student.account_status`). Hamısı `transaction.atomic()` + `select_for_update()`, kilid sırası Student → RR. İstifadə yerləri: `/ideas/` tək və toplu status (toplu indi sətir-sətir service, hər birinə audit/bildiriş/email), Django admin (`RegistrationRequestAdmin` və `StudentAdmin`: "Seçilənləri təsdiqlə"/"Seçilənləri rədd et" action-ları, change form-da status/qeyd dəyişikliyi `save_model`-də service ilə; RR admin-də `reviewed_by/reviewed_at` readonly), `StudentForm`-a yalnız redaktədə `account_status` (`show_hidden_initial` — köhnə açıq forma başqa ekranda edilmiş təsdiqi geri qaytarmır). Yeni URL-lər: `POST /applications/registration/<id>/review/` (`decision=approve|reject`, `review_note`, `return_query` yalnız məlum filtrləri saxlayır; `?reviewed=approved|rejected|nochange|invalid` flash) və `POST /students/<id>/account-status/` (`?account=...` flash). Hər ikisi mövcud prefikslər altındadır (`/applications/`, `/students/`), middleware dəyişmədi; icazə `/ideas/` ilə eyni: Admin qrupu və ya superuser (operator inbox-u görür, düymə görmür, POST 403). Profil səhifəsində "Portal hesabı: …" status nişanı və pending olanda "Təsdiqlə"/"Rədd et" bloku. Qeyd: köhnə toplu kod `Student`-i əslində sinxronlaşdırırdı (bug kimi bildirilmişdi, təkrarlanmadı), amma kilid/per-item audit/email yox idi. Dev email xətası: `.env.local` SMTP backend-i `smtp.gmail.com:587`-ə məcbur edir; Gmail AUTH mərhələsində bağlantını kəsir → `smtplib.SMTPServerDisconnected: Connection unexpectedly closed` (12 dəfə log-da; təsdiq yenə keçir). Testlər: `warehouse/tests/test_registration_review.py` (18). Yoxlama: check OK, makemigrations --check OK (migration yoxdur), backend 181/181 OK (əvvəl 163).
- 2026-12-16 (gecə sessiyası, yekun): Frontend "xalça eskizi" dizaynına tam keçdi və `DESIGN.md` + `.impeccable/design.json` müqavilədir. Bütün səhifə `html` fonunda 16px (`--cell`) dama-dama kağızdır. `PageTrail` (root layout) siçanın keçdiyi xanaları yandırır. `Loom` (`components/ui/loom.tsx`) gölləri canvas-da çəkir: `seeds` rejimində səhifə toruna registrasiya olunur, siçanla fırlanır və dörddə bir dönüşdə yerinə oturur. Toxunma ekranında göl öz-özünə dönür, tap ilə fırlanır. `goelKnots` ölçüdən asılı olmayan naxış verir (bir qeyd = bir göl). Portalın bütün daxili səhifələri yenidən quruldu. Backend əlavələri: `warehouse/registrations.py` qeydiyyat təsdiqi servisi (inbox, tələbə profili, redaktə forması, Django admin, `/ideas/`). `warehouse/client_ip.py`: `TRUSTED_PROXY_COUNT` (nginx arxasında 1, default 0 — `X-Forwarded-For` saxtalaşdırılaraq rate limit-dən qaçmaq bağlandı). Dev-də `DB_CONN_MAX_AGE=0` (runserver bağlantı sızması). E-müraciət review axını: `staff_review` `select_for_update` ilə kilidləyir və `review_version` ilə köhnə səhifəni rədd edir. Tələbə PATCH yalnız öz sütunlarını yazır. Geri çəkilmiş qaralamalar ofisə görünmür (`staff_visible`). TTO dashboard KPI kartları inbox tab-larına keçiddir. Yoxlama: backend 197 test OK, E2E 22/22 (production build), tsc/lint təmiz. Açıq qalanlar: (1) `.env.local`-dakı Gmail SMTP app password girişdə rədd edilir, email göndərilmir (dev üçün console backend və ya yeni app password). (2) Toplu qeydiyyat təsdiqində email sinxron göndərilir, mail server yavaş olsa sorğu vaxtı keçə bilər; növbə (queue) lazımdır. (3) Dev bazada E2E/QA test məlumatları qalıb ("E2E …", "QA …", `qa.reg.*@example.com`).
- 2026-12-16 (gecə, sonra): Toplu təsdiqdə sinxron email problemi bağlandı. Yeni `warehouse/mail_outbox.py`: `after_commit(job)` bildiriş məktubunu commit-dən sonra hər prosesdə bir arxa fon thread-inə verir, sorğu SMTP-ni gözləmir. locmem, console, dummy və file backend-ləri, eləcə də `NOTIFICATION_MAIL_ASYNC=False` inline göndərir: testlər `mail.outbox`-u dərhal oxuyur. `registrations._email_user` və `student_applications._email_student` bundan istifadə edir, öz `send()` closure-ları və warning log-ları dəyişməyib. OTP və şifrə məktubları qəsdən sinxron qalır, çünki istifadəçi kodu gözləyir. Qəsdən qəbul edilən trade-off: növbə yaddaşdadır, proses restart olanda göndərilməmiş məktub itir. Hər qərar eyni transaction-da in-app bildiriş kimi də yazılır. 5 yeni test (`test_mail_outbox.py`, gated backend ilə deterministik); mutasiya yoxlaması: inline-a qaytaranda test düşür. Suite 202 OK.
- 2026-12-16 (gecə, sonra 2): (1) `?limit=abc`/`?offset=x` bütün v2 siyahılarında 500 HTML qaytarırdı. `_pagination` indi `ApiV2Error` atır, `warehouse/api_errors.py` (`REST_FRAMEWORK['EXCEPTION_HANDLER']`) onu `{error}` formalı 400-ə çevirir, digər xətalar DRF default-a gedir. T-27: `test_api_v2_public.py` (14 test). (2) T-09: giriş sənədləri yeniləndi: PostgreSQL-only, Next.js portal, v2-only API; QA auditinə status cədvəli. (3) T-16: məhsul sorğusu statusu `warehouse/product_requests.py`-dən keçir (`set_status`, row lock). Əvvəl `/teams/` nüsxəsi tələbəyə bildiriş göndərmirdi, `/ideas/` toplu əməliyyatı `queryset.update()` ilə heç kimə xəbər vermirdi və hər sətir üçün audit yazmırdı, `id=abc` isə 500 verirdi. Təkrar saxlama bildirişi təkrarlamır. Təsdiq stoku hərəkət etdirmir. 6 test; köhnə kodda 4-ü düşür. Suite 222 OK.
- 2026-12-16 (gündüz planı, `docs/plans/2026-12-16-day-plan.md`; sahib: "özün plan yaz, təsdiqlə, yarat"): (1) `purge_e2e_data` komandası: E2E-nin dev bazada qoyduğu qeydləri seçir (yalnız QA seed və `qa.reg.<rəqəm>` hesablarına aid, yalnız E2E başlıqları ilə), default rejimi dry-run-dır, `--apply` ilə silir, DEBUG olmadan işləmir. Dev bazada backup-dan sonra işlədildi; backup `../backup_2026-12-16_dev_db_before_e2e_purge.sql.gz`. Hər E2E işindən sonra `manage.py purge_e2e_data --apply`. (2) Təhvil yaratmanın 5 testi var; stok yazılışı onsuz da `apply_movement`-dədir, kod köçürülmədi. (3) Bölmə yoxlaması fail-closed oldu: `/programs/` və `/surveys/` matrisə bağlıdır, naməlum yol yalnız superuser-ə açıqdır, `test_section_guard` yeni route-u təsnif etməyə məcbur edir. Tələbə hesabları köhnə veb proqram səhifələrinə girə bilmir, portal API-dən istifadə edir. (4) pandas və numpy çıxarıldı: import openpyxl və csv ilə, export `warehouse/spreadsheets.py` ilə. Düzəlişlər: CSV-də başlıq aşağıda olanda çökmə; mətn kimi gələn rəqəmlərin rədd edilməsi (regex `r'\\d'` iki dəfə escape olunmuşdu); Excel sətir nömrəsinin bir vahid sürüşməsi. `.xls` aydın mesajla rədd edilir. (5) `requirements.lock`; Dockerfile ondan quraşdırır. Yenilə: `uv pip freeze` → `uv pip compile requirements.txt -c freeze -o requirements.lock`. (6) §13-ün köhnə qeydləri `docs/archive/`-ə köçdü. Açıq qalanlar: Gmail app password (sahibdən gözlənilir), `main` branch qərarı, production-da `enforce_governance_retention`-ı gündəlik cron-a qoymaq. Suite 247 OK.
- 2026-12-16 (davamlı cron, `docs/plans/continuous-backlog.md`): (1) `8981b47`: v2-nin 14 list endpoint-i sabit sayda sorğu ilə işləyir (`test_api_v2_query_counts` 2 və 6 sətirlə ölçür). 5 N+1 düzəldi: portal proqramları, komanda üzv sayı (annotate), məhsul stoku (`Coalesce(Sum)` annotate), sorğular, bootstrap kateqoriyası. (2) `0be28f6`: inbox-da gözləmə günü göstərilir; `?waiting=3|7` və `?assignee=me|none` filtrləri, "Növbə" çipləri əlavə olundu; CSV ixracı da bu filtrlərə tabedir; TTO SLA sayğacları inbox-a keçid verir. Gözləmənin tərifi bir yerdədir: `student_applications.waiting_longer_than`. (3) `07eaff8`: müraciətin PDF qəbzi: `api/v2/me/applications/<id>/receipt/` (yalnız sahib, qaralama 409) və ofis üçün `/applications/<id>/receipt/`. Məzmun `application_receipts.content()`-dadır (daxili qeyd, prioritet, məsul şəxs yoxdur). PDF şrifti: bütün PDF-lər `pdf_fonts.register()` ilə `warehouse/fonts/` qovluğundakı Noto Sans-dan istifadə edir. Əvvəllər Helvetica "ə" yazmırdı; DejaVu nə Docker-də, nə Arch-da var idi.
- 2026-12-16 (cron, davamı): (4) `51aa1f0`: `e2e/accessibility.spec.ts` bütün 28 public və portal route-unu axe-nin bütün qaydaları ilə yoxlayır (kontrast daxil), mobil üçün ayrıca keçid var. Hazırda pozuntu 0. (5) `baf97e6`: Playwright Firefox quraşdırıldı; `firefox-desktop` və `chromium-mobile` yaşıldır, bütün desktop dəsti Firefox-da 23/23. Mobil testdəki köhnə `.mobile-nav` selektoru rol əsaslı edildi. Qeyd: E2E gedərkən `api_v2.py`-ni redaktə etmə, runserver yenidən yüklənir və testlər yalandan düşür. (6) `0208c14`: auth sərtləşdirmə (`test_auth_hardening`). OTP cəhdi şərtli `UPDATE` ilə xərclənir. Bərpa linki kilid altında bir dəfə işləyir. `forgot` istifadəçi başına 60 saniyədə bir email göndərir (`API_V2_PASSWORD_RESET_COOLDOWN_SECONDS`), göndərmə `mail_outbox` ilə commit-dən sonradır. Login naməlum hesab üçün də hash hesablayır.
- 2026-12-18 (İnnovasiya Platforması, Faza 1, branch `feat/innovation-platform`, commit edilməyib): SRS `ADNSU_Innovasiya_Platformasi_Texniki_Tapsiriq.docx`, plan `~/Desktop/ASOIU/Innovasiya-Platformasi-Plan.md`. (1) Modellər (migration `0054`–`0056`): `Center` (Location-a OneToOne; `0055` iki məkanı seed edir: `aim` = AİM lokasiyası, `prototip-lab` = SABAH.city), `WorkArea`, `ReservationDetails` (müraciətə OneToOne), `ReservationMember`, `ReservationItem` (məhsul və ya zona, check constraint), `RequestedSlot`, `ApplicationEmailChallenge`, `ApplicationTrackingToken` (yalnız sha256 saxlanır). `StudentApplication`: kateqoriya `reservation`, statuslar `in_progress/cancelled/no_show`, `student` nullable (hesabsız müraciət). `Product`: `training_required`, `usage_instructions`, `reservable` (infrastruktur kataloqda görünmür). (2) Service `warehouse/reservations.py`: kataloq məkanın lokasiya qalığından, e-poçt OTP (hash, cəhd limiti, cooldown, imzalı bir dəfəlik verification token), `clean_form` (fərdi/komanda, resurs məkana aiddir və qalığı aşmır, vaxt gələcəkdə, eyni gün, ≤12 saat, Bakı vaxtı), `create_reservation`, izləmə linki (30 gün), `applicant_update` (yalnız `needs_info`). Rezervasiya statusları ayrıca `RESERVATION_STAFF_TRANSITIONS`; təsdiq üçün `staff_review(approved_interval=...)` məcburidir, təsdiqlənmiş vaxtı dəyişmək hadisə + bildiriş yazır; hesabsız müraciətçiyə bildiriş e-poçtla (yeni izləmə linki ilə). Ümumi forma `reservation` kateqoriyasını yarada/dəyişə bilmir. (3) API v2 (`api_reservations.py`): `centers/`, `centers/<slug>/resources/`, `reservations/email-code/`(+`verify/`), `reservations/` (təsdiqlənmiş tələbə JWT ilə OTP-siz), `track/<token>/` GET/PATCH, `.../submit/`, `.../withdraw/`, `track/resend/` (həmişə 202). DEBUG-da `debug_otp` qaytarılır. (4) Ofis: inbox-da "Rezervasiyalar" tabı (məkan filtri, CSV), detalda müraciətçi/komanda/resurslar/vaxt və təsdiq formasında tarix + saat; `/centers/` (məkan və iş zonaları CRUD, bölmə `applications`); host əsaslı naviqasiya: `OFFICE_HOSTS`/`INVENTORY_HOSTS` (+`OFFICE_PUBLIC_URL`/`INVENTORY_PUBLIC_URL`) env, office-də `/` → `/tto/`, başqa hostda hər iki menyu. Məhsul formasına yeni sahələr. (5) Frontend: SSC dizaynı (subagent; `DESIGN.md` yeniləndi), `/rezervasiya`, `/rezervasiya/<slug>` (5 addımlı forma, hesabsız OTP), `/track/<token>` (noindex, no-referrer), portal müraciət detalında "Rezervasiya" bloku, header-də "Rezervasiya". Tarixlər `lib/reservations.ts`-də Azərbaycan dilində əl ilə yazılır (brauzerin az-AZ datası natamamdır). (6) Data (yalnız lokal): 102 avadanlıq importu; təsdiqlənmiş təsnifat `~/Desktop/Kitty/Avadanlıqlar - növ təklifi.xlsx` (23 cihaz, 14 təlim tələb edir, 8 kataloqdan kənar) skriptlə tətbiq edildi, audit `product.classify`. Dev bazada nümunə rezervasiya `MRC-2026-00022` saxlanılıb. Yoxlama: check OK, makemigrations --check OK, backend 306 test (`test_reservations.py` 22), frontend lint/typecheck OK, axe public 0 pozuntu (rezervasiya route-ları əlavə edildi), Playwright skripti ilə hesabsız və portal axını uçdan-uca. Açıq: Stalwart-da `aziinnovation.com` domeni + `no-reply@` və DNS (MX/SPF/DKIM/DMARC), Django SMTP; deploy (T-29 branch qərarı, apex/office/inventory DNS → 169.58.163.254, production import + təsnifat); AVD-050 adı çoxsətirlidir.

**2026-12-18 (axşam) — canlıya çıxış.** `main` = `feat/innovation-platform`; Coolify app `aziinnovation`
(`docker-compose.coolify.yml`, `deploy/nginx/aziinnovation.conf`), `main`-ə push avtodeploy edir. Domenlər:
aziinnovation.com (portal + `/api/`, `/media/`), office.* və inventory.* (Django), www → apex. Sirlər yalnız serverdə
(`/root/.aziinnovation-credentials`). Anasayfa spotlight-ı Kontent mərkəzi → Spotlight-dan idarə olunur
(`views_content.py`; aktiv olan yeganədir, link yalnız `/yol` və ya `https://`); spotlight yoxdursa API `null` qaytarır.
Portalda açıq şüşə tema var (`lib/theme.ts`, `theme-toggle.tsx`, `styles/theme-light.css`; default tünd), axe testi
hər iki temada işləyir. Zolaq (Band) ayırıcıları səhifələrdən çıxarılıb.
