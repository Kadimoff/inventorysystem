# Student Portal API v2

## Arxitektura

- Django operator backend: root/staff üçün server-rendered idarəetmə səthi.
- Next.js portal: public məzmun və təsdiqlənmiş tələbələr üçün şəxsi kabinet.
- PostgreSQL: hər iki səthin vahid həqiqət mənbəyi.
- `/api/v2`: yeganə API səthi. Köhnə `/api/v1`, DRF və GraphQL 2026-12-16-da silinib və `404` qaytarır.

Portal hesabı email OTP ilə yaradılır və `pending` olur. Root mövcud qeydiyyat idarəetmə ekranından təsdiq etdikdən sonra qorunan portal modulları açılır. Portal hesabları Django operator səhifələrinə buraxılmır.

## Auth və təhlükəsizlik

- Access JWT: 15 dəqiqə, frontend yaddaşında.
- Refresh JWT: 7 gün, `Secure`/`HttpOnly` cookie, hər refresh-də rotasiya və blacklist.
- Refresh/logout: oxuna bilən ayrıca cookie + `X-CSRFToken` double-submit yoxlaması.
- Şifrə yeniləmə: emailə göndərilən 30 dəqiqəlik, hash şəklində saxlanan, birdəfəlik token.
- Proqram sənədləri public media-dan ayrıdır; yalnız sahib tələbə JWT ilə endirə bilir.
- Avatar və müraciət fayllarında ölçü, MIME və fayl imzası yoxlanır.
- CORS yalnız `API_CORS_ALLOWED_ORIGINS` siyahısına icazə verir.

Production-da API və portal sibling subdomain-lərdədirsə:

```env
FRONTEND_PUBLIC_URL=https://portal.example.com
API_CORS_ALLOWED_ORIGINS=https://portal.example.com
API_V2_COOKIE_SECURE=1
API_V2_COOKIE_SAMESITE=None
API_V2_CSRF_COOKIE_DOMAIN=.example.com
```

## Əsas endpoint qrupları

- Public: `/public/bootstrap/`, `/public/news/`, `/public/events/`, `/public/programs/`
- Auth: `/auth/register/otp/*`, `/auth/login/`, `/auth/refresh/`, `/auth/logout/`
- Password: `/auth/password/forgot/`, `/auth/password/reset/`, `/auth/password/change/`

Auth qaydaları (concurrency testləri `warehouse/tests/test_auth_hardening.py`-dədir):

- Qeydiyyat OTP-si: hər yoxlama bir cəhd xərcləyir, cəhd kod müqayisə olunmazdan əvvəl bir şərtli `UPDATE` ilə yazılır. Paralel sorğular `API_REGISTER_OTP_MAX_ATTEMPTS` limitini keçə bilmir.
- `forgot`: istifadəçi başına `API_V2_PASSWORD_RESET_COOLDOWN_SECONDS` (60 s) ərzində ən çox bir link göndərilir. Cavab hesab olsa da, olmasa da eynidir. Email commit-dən sonra göndərilir (`mail_outbox`). `debug_reset_url` yalnız `DEBUG` rejimində qaytarılır.
- `reset`: link sətir kilidi altında "istifadə olundu" kimi işarələnir. Paralel sorğulardan yalnız biri şifrəni dəyişir.
- `login`: naməlum hesab üçün də şifrə hash-i hesablanır, ona görə cavab müddəti hesabın varlığını bildirmir.
- Profil: `/me/`, `/me/skills/`, `/dashboard/`
- Komandalar: `/teams/`, `/teams/{id}/`, `/me/team-requests/`
- İdeyalar: `/ideas/`, `/ideas/{id}/`, `/ideas/{id}/submit/`
- Inventory: `/product-categories/`, `/products/`, `/products/{i-code}/`, `/me/product-requests/`
- Proqramlar: `/programs/`, `/me/program-applications/*`
- Sorğular: `/surveys/`, `/surveys/{id}/`
- Bildirişlər: `/notifications/`, `/notifications/{id}/read/`, `/notifications/read-all/`
- E-müraciətlər: `/application-categories/`, `/me/applications/*` (aşağıda)
- Elanlar: `/public/announcements/`, `/public/announcements/{slug}/` (xəbər formatı; `public/bootstrap/` da `announcements` qaytarır)

## E-müraciətlər (`/me/applications/`)

Tələbənin Startap və TTO ofisinə göndərdiyi elektron müraciət. Hər müraciət `MRC-<il>-<5 rəqəm>` nömrəsi alır. Bütün endpoint-lər təsdiqlənmiş tələbə JWT-si tələb edir. `application-categories/` isə açıqdır (AllowAny).

| Metod | Yol | Qeyd |
|---|---|---|
| GET | `/application-categories/` | `[{value, label, description}]`: `startup_support`, `incubation`, `ip_patent`, `tech_transfer`, `prototype_lab`, `mentorship`, `funding`, `event_participation`, `document_request`, `other` |
| GET | `/me/applications/?status=a,b` | Tələbənin öz müraciətləri, pagination ilə; `status` vergüllə ayrılmış filtrdir |
| POST | `/me/applications/` | JSON və ya multipart. Sahələr: `category`, `title`, `description`, `expected_outcome`, `contact_email`, `contact_phone`, `team_id`, `attachment`. `submit: true` olarsa müraciət dərhal göndərilir. Cavab: `201` |
| GET / PATCH | `/me/applications/{id}/` | PATCH yalnız `draft` və `needs_info` statusunda işləyir, əks halda `409 not_editable`. Faylı silmək üçün `remove_attachment: true` |
| POST | `/me/applications/{id}/submit/` | `draft`/`needs_info` → `submitted`. Başlıq və ya təsvir boşdursa `application_incomplete` |
| POST | `/me/applications/{id}/withdraw/` | İxtiyari `note` (≤2000 simvol). Bağlı statusda `409 invalid_transition` |
| GET | `/me/applications/{id}/attachment/` | Faylı yalnız sahibi endirə bilir (`private_media/`-dan, public URL yoxdur) |
| GET | `/me/applications/{id}/receipt/` | Göndərilmiş müraciətin PDF qəbzi (yalnız sahib; qaralama → `409 not_submitted`). Ofis eyni PDF-i `/applications/{id}/receipt/` ünvanından yükləyir |

Statuslar: `draft`, `submitted`, `in_review`, `needs_info`, `approved`, `rejected`, `completed`, `withdrawn`. Cavab obyektinin açarları:

- əsas: `id`, `reference`, `category`, `category_label`, `title`, `description`, `expected_outcome`, `team`;
- əlaqə və fayl: `contact_email`, `contact_phone`, `attachment_name`;
- status: `status`, `status_label`, `response_note`;
- tarixlər: `submitted_at`, `reviewed_at`, `closed_at`, `created_at`, `updated_at`;
- `timeline`: yalnız tələbəyə görünən hadisələr;
- icazə bayraqları: `can_edit`, `can_submit`, `can_withdraw`.

Operator tərəfi Django-dadır:
- `/applications/`: inbox, CSV ixracı və `/applications/{id}/` baxış forması;
- `/announcements-admin/`;
- `/tto/` (Startap və TTO paneli).

Tələbəyə görünən hər status dəyişikliyi in-app bildiriş yaradır. Başlığı status və nömrədən ibarətdir, məsələn `Baxılır · MRC-2026-00003`. Eyni mətn commit-dən sonra emailə də göndərilir; bunu `STUDENT_APPLICATION_EMAILS=0` söndürür.

Uğurlu cavab `{"data": ...}`; siyahılar əlavə `meta` pagination bloku qaytarır. Xəta cavabı `{"error":{"code":"...","message":"...","fields":{}}}` formasındadır.

## Lokal full-stack

```bash
cp .env.fullstack.example .env.fullstack
FULLSTACK_FORCE_BUILD=1 ./scripts/start_fullstack.sh
```

Bu komanda PostgreSQL, Redis, Django API və Next.js portalını birlikdə başladır.
