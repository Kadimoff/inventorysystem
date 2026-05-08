# Backend-First Yol Xəritəsi (M1 / M2 / M3)

## Məqsəd
- Saytla bağlı bütün məzmun (xəbər, tədbir, media, spotlight, kateqoriya, kontakt məzmunu) yalnız backend CMS/API-dən idarə olunsun.
- Tələbələrə aid bütün frontend funksiyaları (qeydiyyat, forum post/reply, şifrəli otağa giriş, sorğular və s.) backend-ə yazılsın və frontend yalnız backend cavabını göstərsin.
- Frontend-də statik/dublikat məzmun saxlanmasın; hər kritik hissə API source-of-truth ilə işləsin.

## Prinsiplər
- Source of truth: `backend` DB və API.
- Frontend rolu: render + API çağırışı, lokal cache yalnız UX məqsədli və qısaömürlü.
- Hər yazma əməliyyatı üçün audit (kim, nə vaxt, nə dəyişdi).
- CMS və tələbə API-ləri üçün permission sərtləşdirməsi.

## M1 (Foundation: Content Backend-də mərkəzləşsin)
### Scope
- CMS content modeli tamamlansın:
  - `NewsItem` (`content_type: news/event`, `category`, SEO, media).
  - `NewsCategory`.
  - `HomeSpotlight`.
  - `MediaAsset`.
- Frontend home/səhifə bloklarında statik kontentlər backend endpoint-lərinə bağlansın.
- Şifrəli otaq axını sabitləşdirilsin:
  - kanal şifrəsi hash saxlanması;
  - düzgün şifrə ilə giriş;
  - admin bypass.

### Deliverables
- Public endpoint-lər:
  - `GET /api/v1/news/?content_type=news|event`
  - `GET /api/v1/media/`
  - `GET /api/v1/home/spotlight/`
- CMS endpoint-lər:
  - `GET/POST/PATCH/DELETE /api/v1/cms/news...`
  - `GET/PATCH /api/v1/cms/home/spotlight/`
  - `GET/POST/PATCH/DELETE /api/v1/cms/media...`
- Frontend:
  - Tədbirlər/Xəbərlər backenddən yüklənsin;
  - CMS formu ilə news/event kateqoriyalı yaradılıb redaktə olunsun.

### Acceptance
- Frontend restart olunsa belə məzmun yalnız backenddən gəlir.
- CMS-də yaradılan news/event/media 3-5 saniyə içində frontda görünür.
- Şifrəli otaq üçün yanlış şifrə `403`, doğru şifrə `200`, admin şifrəsiz `200`.

## M2 (Student Data Flow: Yazılan hər şey backendə düşsün)
### Scope
- Tələbə ilə bağlı bütün əməliyyatların write-path auditləşməsi:
  - qeydiyyat (`register + otp`) -> `User/Student/RegistrationRequest`;
  - forum post/reply/direct message -> DB + mention notification;
  - məhsul sorğuları/team request-lər -> DB + status history.
- Frontenddə optimistic UI minimuma endirilsin, server cavabı əsas götürülsün.
- Student dashboard blokları backend payload ilə qurulsun (rol/status/vəzifə daxil).

### Deliverables
- API contract sərtləşməsi:
  - yazma endpoint-lərində validation code-lar standartlaşdırılsın (`validation_error`, `permission_denied`, `not_found`).
  - history/audit endpoint-lərində tələbə əməliyyatları görünə bilsin.
- Frontend:
  - tələbə post/sorğu/kanal əməliyyatları sonrası full refetch pattern.
  - local fallback məzmunları minimuma endir.

### Acceptance
- Tələbə tərəfindən edilən hər əməliyyat üçün DB-də record + audit izi var.
- Frontend yalnız serverdən gələn yekun statusu göstərir.
- Registration axını sonunda backend records tam yaradılır.

## M3 (Scale & Platform: Böyük inkişaf mərhələsi)
### Scope
- Arxitektura genişlənməsi:
  - content domain-lər üçün service layer (CMS service, community service, student profile service).
  - API müqavilələrinin versiyalanması (`v1` sabit, `v2` plan).
- Performance:
  - content list endpoint-ləri üçün cache strategy (TTL + invalidate).
  - əsas query-lər üçün index tuning.
- Governance:
  - rol əsaslı permission matrix (CMS, community admin, audit read).
  - release gate-lər (check, test, smoke, security check) CI-da məcburi.

### Deliverables
- `content` üçün vahid contract sənədi (news/event/media/category).
- Endpoint observability:
  - response time, status code, error code metrikləri.
- Admin CMS UX:
  - toplu əməliyyatlar (publish/unpublish, category move, media relink).

### Acceptance
- Böyük kontent həcmində (`10k+` content record) list endpoint-lər stabil qalır.
- CI release gate keçmədən prod deploy edilmir.
- CMS + Student modulunda regressiya test coverage yüksəlir.

## İş Paketləri (Prioritet)
1. Content API contract freeze (M1).
2. Frontend statik kontentlərin aradan qaldırılması (M1).
3. Student write-path audit və status standardization (M2).
4. Service layer + performance tuning + release gate sərtləşməsi (M3).

## Risklər
- Statik frontend fallback-ların qalması səbəbilə uyğunsuz görüntü.
- CMS form/data kontraktı dəyişəndə frontend geriyə uyğunluq riski.
- Cache invalidation düzgün qurulmasa köhnə kontent göstərilməsi.

## Qısa İcra Sırası
1. M1: Content backend-first tamamla və frontda bütün content API-yə bağla.
2. M2: Student əməliyyatlarını tam auditli write/read axınına keçir.
3. M3: Platforma səviyyəsində performans, governance, release gate və service layer.
