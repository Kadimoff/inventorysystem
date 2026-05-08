# ROADMAP (Frontend + Backend Xəritəsi)

> Qeyd (2026-03-05): Bu sənədin frontend bölmələri əsasən köhnə React/Vite tətbiqinə aiddir. Cari aktiv frontend `frontend/` (Calendar əsaslı Next.js) qovluğudur, köhnə tətbiq `legacy/frontend-vite/` altına arxivlənib.

## 1) Məqsəd (ciddi fokus)
Bu sənədin əsas məqsədi:
- Mövcud sistemin **tam xəritəsini** çıxarmaq
- Növbəti böyük development mərhələsində
  - tələbələrin frontend üzərindən daxil etdiyi məlumatların backend-ə yazılması,
  - admin tərəfindən izlənməsi/moderasiyası,
  - sosial mühitin daha rahat və təhlükəsiz olması
  üçün **icra planını** sabitləşdirmək.

---

## 2) Frontend Ümumi Xəritə

## 2.1 Struktur
- `Frontend/src/main.jsx`: app bootstrap
- `Frontend/src/App.jsx`: əsas tətbiq loqikası (single-page orchestrator)
- `Frontend/src/App.css`: bütün UI stilləri
- `Frontend/src/index.css`: qlobal baza stilləri

## 2.2 Navigasiya və əsas bölmələr (`App.jsx`)
- `home` (ana səhifə)
  - `overview`
  - `events`
  - `projects`
- `social` (icma, kanal, forum, mention, presence)
- `products` (avadanlıq kataloqu, səbət, sorğu)
- `cms` (media, xəbər, tədbir, kateqoriya, spotlight)
- `contact`

## 2.3 Frontend API inteqrasiyaları (hazırkı)
Auth:
- `POST /api/v1/public/login/`
- `POST /api/v1/public/register/otp/request/`
- `POST /api/v1/public/register/otp/verify/`
- `POST /api/v1/logout/`

Home/CMS məlumatları:
- `GET /api/v1/news/`
- `GET /api/v1/home/spotlight/`
- `GET /api/v1/cms/news-categories/`
- `GET/POST /api/v1/cms/news/`
- `GET/POST /api/v1/cms/media/`
- `GET/PATCH/DELETE /api/v1/cms/media/<id>/`
- `GET/PATCH /api/v1/cms/home/spotlight/`

Community:
- `GET /api/v1/community/students/`
- `GET/POST /api/v1/community/channels/`
- `PATCH/DELETE /api/v1/community/channels/<id>/`
- `GET /api/v1/community/topics/`
- `GET/POST /api/v1/community/forum-posts/`
- `DELETE /api/v1/community/forum-posts/<id>/`
- `POST /api/v1/community/presence/heartbeat/`
- `POST /api/v1/community/presence/visibility/`
- `GET /api/v1/community/mentions/`
- `POST /api/v1/community/mentions/read-all/`

Inventory:
- `GET /api/v1/products/`
- `GET /api/v1/product-categories/`
- `GET/POST /api/v1/product-requests/`

## 2.4 Frontend risk nöqtələri (hazırkı)
- `App.jsx` monolitdir: modul ayrımı zəifdir, dəyişiklik riski yüksəkdir.
- State idarəsi çox sıxdır; feature artdıqca regression riski artır.
- API çağırışları müxtəlif hissələrə dağınıqdır (service layer tam ayrılmayıb).

---

## 3) Backend Ümumi Xəritə

## 3.1 Struktur
- `backend/manage.py`
- `backend/warehouse/models.py`: domen modelləri
- `backend/warehouse/api_v1.py`: əsas REST API v1
- `backend/warehouse/urls.py`: web + API route xəritəsi
- `backend/warehouse/views.py`: klassik Django template axınları
- `backend/warehouse/tests/`: geniş test dəsti (API, community, cms, security, ops)
- `backend/docker-compose.prod.yml`, `backend/DEPLOYMENT.md`: prod deploy axını

## 3.2 Əsas backend modulları
- Auth və token/session
- Inventory (product, request, movement)
- Community (channel, locked room, forum, mentions, presence)
- CMS (news category, news/event item, media, home spotlight)
- Audit/observability

## 3.3 Data modelləri (kritik)
- `NewsCategory`, `NewsItem`, `MediaAsset`, `HomeSpotlight`
- `CommunityChannel`, `CommunityPost`, `CommunityMentionNotification`
- `Product`, `ProductRequest`, əlaqəli inventory modelləri
- Student/Team modelləri

## 3.4 Hazırkı backend güclü tərəf
- API contract-lar artıq böyük hissədə mövcuddur.
- CMS + Community + Product request axınları real işləkdir.
- Test infrastrukturu güclüdür (regression üçün baza var).

## 3.5 Hazırkı backend boşluqlar
- Student-generated content üçün universal moderation workflow ayrıca vahid modul kimi tamamlanmayıb.
- Admin monitorinq paneli parçalıdır; vahid “queue + action history” təcrübəsi lazımdır.
- Frontdan gələn yeni sosial məzmunlarda rule/anti-abuse qatını daha sərt etmək lazımdır.

---

## 4) Sistem Prinsipi (qəti qayda)
**Frontend yalnız göstərir və göndərir.**

**Həqiqi data mənbəyi backend-dir.**
- Frontenddə manual daxil edilən bütün məlumatlar API ilə backendə yazılır.
- Ekranda görünən bütün list/detail məlumatları backenddən oxunur.
- Local-only məlumat saxlanması yalnız müvəqqəti UI state üçündür.

---

## 5) Böyük İnkişaf Planı (Next Major Build)

## M0 (Stabilizasiya, 1 sprint)
Hədəf:
- Mövcud App monolitini risk azaltmaq üçün modul sərhədləri ilə ayırmağa hazırlıq.

İşlər:
- `api client` qatını `Frontend/src/services/*` altında çıxarmaq
- Request/response error contract standartlaşdırmaq
- Frontenddə endpoint usage inventory çıxarmaq və freeze etmək

Qəbul meyarı:
- Eyni funksionallıq, daha aşağı regression riski

## M1 (Student Submission Core, 1-2 sprint)
Hədəf:
- Tələbə frontenddən məzmun əlavə edir, 100% backendə yazılır.

İşlər:
- Yeni “Student Submissions” backend modeli (status: `pending/approved/rejected`)
- Upload + mətn + kateqoriya daxilolmaları
- Admin üçün moderation queue endpoint-ləri
- Frontenddə tələbə submit formu + status izləmə

Qəbul meyarı:
- Tələbə göndərdiyi məzmunu statusu ilə birlikdə görə bilir
- Admin pending queue üzərindən approve/reject edə bilir

## M2 (Admin Control + Audit, 1 sprint)
Hədəf:
- Admin nəzarəti və izlənmə gücləndirilsin.

İşlər:
- Moderation action audit log
- Admin dashboard: pending counts, SLA, son əməliyyatlar
- Filter/sort/search ilə moderation panel

Qəbul meyarı:
- Hər action trace olunur
- Queue-də idarəetmə sürətli olur

## M3 (Social Comfort + Safety, 1-2 sprint)
Hədəf:
- Sosial mühit daha rahat və təhlükəsiz olsun.

İşlər:
- Mention/reply UX optimallaşdırma
- Kanal qaydaları, soft-report mexanizmi
- Presence/notification ergonomikası
- Rate-limit + anti-spam sərtləşməsi

Qəbul meyarı:
- İstifadəçi sürtünməsi azalır
- Abuse halları idarə olunan olur

## M4 (Scale + Governance)
Hədəf:
- Sistemin böyüməyə hazır hala gəlməsi.

İşlər:
- Service-layer separation
- Performance budget (p95 API target)
- Release gates və data governance checks

Qəbul meyarı:
- Buraxılış zamanı ölçülə bilən keyfiyyət qapıları

---

## 6) İcra Prioriteti (sıradakı kodlama üçün)
1. Student submission model + API contract
2. Admin moderation queue
3. Frontend submit/status səhifəsi
4. Audit trail + moderation analytics
5. Social comfort/safety əlavələri

---

## 7) Handoff Qeyd
Bu `road.md` bu tarixdən etibarən əsas texniki xəritədir.
Növbəti böyük kodlama mərhələsi bu sənəddəki M0->M4 ardıcıllığı ilə aparılmalıdır.

---

## 8) 3 Mərhələli İcra Paketi (tam kodlama üçün)

### Faza 1: Student Submission Core
- Backend:
  - `StudentSubmission` modeli əlavə olundu (`pending/approved/rejected`)
  - `GET/POST /api/v1/submissions/` endpointi əlavə olundu
  - Tələbə göndərişi moderasiya növbəsinə avtomatik düşür
- Frontend:
  - Yeni `Müraciətlər` paneli əlavə olundu
  - Tələbə formu: növ, başlıq, kateqoriya, qısa mətn, məzmun, şəkil
  - Göndərilən müraciətlərin status listi backenddən oxunur

### Faza 2: Admin Moderation Queue
- Backend:
  - `ModerationQueueItem` və `ModerationActionLog` modelləri əlavə olundu
  - `GET /api/v1/moderation/queue/`
  - `POST /api/v1/moderation/queue/<id>/action/` (`approve/reject/assign`)
  - Approve/Reject zamanı target obyekt statusu sinxron yenilənir
- Frontend:
  - Admin üçün moderasiya növbəsi paneli
  - Pending item-lər üçün `Təsdiqlə` / `Rədd et` aksiyaları
  - Aksiya sonrası list yenilənməsi backend üzərindən edilir

### Faza 3: Safety + Reporting baza qatı
- Backend:
  - `CommunityReport` modeli əlavə olundu
  - `GET/POST /api/v1/community/reports/` endpointi əlavə olundu
  - Report yaradıldıqda moderasiya queue item-i yaranır
  - Submission/report yaradılmasına anti-spam məqsədli sadə rate-limit tətbiq olundu
- Frontend:
  - Forum postlarında `Report et` axını əlavə olundu
  - Report statusları və moderasiya növbəsi admin panelində görünür

### Qəti prinsip (tətbiqdə qorundu)
- Frontend lokalda “həqiqi data” saxlamır.
- UI bütün əsas siyahıları backend endpoint-lərindən yenidən oxuyur.
- Yaradılan yeni məlumatlar (submission/report) birbaşa backendə yazılır.
