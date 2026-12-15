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
- Profil: `/me/`, `/me/skills/`, `/dashboard/`
- Komandalar: `/teams/`, `/teams/{id}/`, `/me/team-requests/`
- İdeyalar: `/ideas/`, `/ideas/{id}/`, `/ideas/{id}/submit/`
- Inventory: `/product-categories/`, `/products/`, `/products/{i-code}/`, `/me/product-requests/`
- Proqramlar: `/programs/`, `/me/program-applications/*`
- Sorğular: `/surveys/`, `/surveys/{id}/`
- Bildirişlər: `/notifications/`, `/notifications/{id}/read/`, `/notifications/read-all/`

Uğurlu cavab `{"data": ...}`; siyahılar əlavə `meta` pagination bloku qaytarır. Xəta cavabı `{"error":{"code":"...","message":"...","fields":{}}}` formasındadır.

## Lokal full-stack

```bash
cp .env.fullstack.example .env.fullstack
FULLSTACK_FORCE_BUILD=1 ./scripts/start_fullstack.sh
```

Bu komanda PostgreSQL, Redis, Django API və Next.js portalını birlikdə başladır.
