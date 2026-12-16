# Davamlı inkişaf backlog-u

Sahibin tapşırığı: "crone job qur, dayanmadan işlə, geliştir". Cron hər dövrdə bu faylı oxuyur, **ən yuxarıdakı ⏳ işi** götürür, onu bitirib yoxlayır, commit və push edir, sonra statusu yeniləyir. Siyahı boşalanda **Tapıntı dövrü** işlədilir və yeni işlər siyahının sonuna əlavə olunur. Cron silinmir.

## Qaydalar (hər iş üçün)
- Əvvəlcə test yazılır (mümkünsə köhnə kodda düşən), sonra kod. Backend: `manage.py test warehouse --parallel 2 --noinput`, `check`, `makemigrations --check`. Frontend: `npm run lint`, `npm run typecheck`, `rebuild_prod.sh` (production build), vizual yoxlama.
- E2E işindən sonra `manage.py purge_e2e_data --apply`.
- Commit trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Push yalnız `inventory feat/student-portal-v2`-yə.
- Qadağalar: `.env.local`, `main`/`origin`, prod məlumatı. Dev bazanı silməzdən əvvəl backup alınır. Stok yalnız servis qatı ilə dəyişir. Bir anda bir headless brauzer işləyir. `pkill -f`-ə öz əmr mətnindəki pattern verilmir.
- Eyni anda iki backend test run işləmir, çünki test DB adları toqquşur.

## Backlog

| # | İş | Qəbul meyarı | Status |
|---|---|---|---|
| 1 | **N+1: portal proqram siyahısı.** `_serialize_program` hər proqram üçün öz müraciətini ayrıca sorğu ilə oxuyur. v2 list endpoint-lərinə `assertNumQueries` yuxarı həddi qoyulur | Sorğu sayı sətir sayından asılı deyil; testlər bunu tutur | ✅ 5 N+1 düzəldi: portal proqramları, komandalar (üzv sayı), məhsullar (stok), sorğular (6 sətirdə 28 sorğudan 10-a), bootstrap kateqoriyaları. Bütün 14 list endpoint sabit sorğu sayı ilə yoxlanır |
| 2 | **TTO: cavabsız müraciətlərin yaşı.** Inbox-da "N gündür gözləyir" göstərilir, 5 iş günündən köhnə müraciət qeyd olunur. Dashboard-da "gecikən" KPI kartı süzülmüş inbox-a keçid verir | Test: gecikən müraciət süzgəcdə görünür, KPI sayı düzdür | ✅ Yoxlananda məlum oldu ki, TTO-da SLA sayğacları (>3 və >7 gün) artıq var idi, amma klikləmək olmurdu. Əlavə olundu: inbox-da "N gün" nişanı, `waiting=3/7` filtri, sayları ilə "Növbə" çipləri; dashboard sayğacları süzülmüş inbox-a aparır. Gözləmənin tərifi bir yerdədir (`student_applications.waiting_longer_than`). 7 test |
| 3 | **Müraciətin PDF qəbzi.** Tələbə portalda MRC nömrəli müraciətinin rəsmi PDF-ini yükləyir. Operator də eyni PDF-i ala bilir | API endpoint, sahiblik yoxlaması (başqasının PDF-i 404), portal düyməsi, test | ✅ Qəbz həm portalda, həm ofisdə eynidir. Yalnız tələbənin görə biləcəyi məlumat daxildir: daxili qeyd, prioritet, məsul şəxs və gizli tarixçə yoxdur. Eyni işdə köhnə baq düzəldi: bütün PDF-lərdə "ə" hərfi çıxmırdı, Noto Sans layihəyə əlavə olundu. 8 test |
| 4 | **Müraciətlərin Excel ixracı.** Inbox-un cari süzgəcləri ilə `.xlsx` hesabat çıxarılır (TTO hesabatları üçün) | `spreadsheets.write_xlsx`, süzgəc testi, icazə testi | ✅ CSV ixracı artıq var idi. İndi o da növbə filtrlərinə (`waiting`, `assignee`) tabedir və test olunur. Ayrıca Excel lazım deyil |
| 5 | **Təyinat: "Mənə təyin olunanlar".** Inbox-da müraciət işçiyə təyin olunur, süzgəc ilə tapılır, audit yazılır | Test: təyinat, süzgəc, audit | ✅ Müraciəti işçiyə təyin etmək artıq var idi. Əlavə olundu: "Mənə təyin olunub" və "Təyin olunmayıb" filtrləri (#2 ilə birlikdə) |
| 6 | **a11y: bütün portal və public route-ları axe ilə yoxlanır.** E2E-də indi yalnız dashboard yoxlanır | Ciddi pozuntu qalmır, E2E testi bütün route-ları gəzir | ✅ axe bütün qaydalarla, kontrast daxil, 28 route-da yoxlandı: pozuntu 0. Yoxlamanın işlədiyi qəsdən yerləşdirilmiş səhvlərlə sınandı. `e2e/accessibility.spec.ts`: desktop-da 2, mobildə 1 test. Tapıntı: 404 səhifəsi Next.js-in öz səhifəsidir (ingiliscə, `<main>` yoxdur), #9-a aid edildi. Ana səhifədə 22 kontrast elementi "incomplete" çıxır: piksel fon üzərindədir, avtomatik yoxlamaq olmur |
| 7 | **E2E Firefox və mobil layihələri.** İndiyə qədər yalnız `chromium-desktop` işlədilib | Hər iki layihə yaşıldır və ya düşən testin səbəbi düzəldilib | ✅ Firefox (Playwright) quraşdırıldı. `firefox-desktop` və `chromium-mobile` layihələri yaşıldır. Bundan əlavə, bütün desktop dəsti bir dəfə Firefox-da işlədildi: 23/23 keçdi; ilk run-dakı 6 düşmənin səbəbi run vaxtı backend-in yenidən yüklənməsi idi. Tapıntı: mobil testdə köhnə `.mobile-nav` selektoru qalmışdı (redizaynda `.mobile-bar` oldu), indi ARIA rolu ilə tapılır |
| 8 | **v2 auth təhlükəsizlik auditi.** OTP brute force, şifrə bərpası token-inin təkrar istifadəsi, refresh cookie rotasiyası. Tapıntılar testlə düzəldilir | Hər tapıntıya test + düzəliş, və ya "problem yoxdur" sübutu | ✅ 4 tapıntı düzəldi, hər birinin köhnə kodda düşən testi var. (1) OTP limiti 3 olanda paralel sorğularla 6 təxmin yoxlanırdı; indi bir şərtli `UPDATE` cəhdi xərcləyir. (2) Bir bərpa linki 8 paralel sorğuda 8 dəfə şifrə dəyişirdi; indi link kilid altında bir dəfə istifadə olunur. (3) `forgot` istifadəçi başına limitsiz email göndərirdi, cavab müddəti də hesabın varlığını bildirirdi; indi 60 saniyədə bir email, göndərmə commit-dən sonra. (4) Login-də naməlum hesab üçün şifrə hash-i hesablanmırdı (timing ilə hesab tapmaq olurdu); indi hesablanır. Qəsdən saxlananlar: qeydiyyatda 409 `duplicate_email` (UX seçimidir); eyni refresh cookie ilə paralel refresh iki sessiya yarada bilir, amma bunun üçün cookie artıq əldə olmalıdır |
| 9 | **Frontend xəta halları.** API çökəndə və ya şəbəkə olmayanda səhifələr dostcasına xəta göstərir; 404 və 500 səhifələri dizayn sistemindədir (indi Next.js-in ingiliscə default 404-ü çıxır, `<main>` landmark-ı yoxdur) | Vizual yoxlama və mesajlar | ⏳ |
| 10 | **Operator dashboard sorğu sayı.** Dashboard view ölçülür, N+1 düzəldilir | `assertNumQueries` həddi | ⏳ |

## Tapıntı dövrü (backlog boşalanda)
Növbə ilə biri işlədilir, tapılanlar yuxarıdakı cədvələ yeni ⏳ sətir kimi əlavə olunur:
1. Kod review: son 10 commit-in diff-i (`/code-review` üslubunda, Agent ilə).
2. Dizayn tənqidi: portalın production build-i, 1440 və 390 enində, impeccable critique.
3. Ölü kod və təkrar: `views.py`-də təkrarlanan axınlar.
4. Sənədlər: `docs/STUDENT_PORTAL_API_V2.md` kodla uyğundurmu.

## Jurnal
- 2026-12-16: #1 bitdi — `test_api_v2_query_counts` (17 test), 5 N+1 düzəldi; suite 264 OK.
- 2026-12-16: #2, #4, #5 bitdi — inbox-da gözləmə və təyinat növbəsi, TTO SLA keçidləri; `test_inbox_waiting` (7 test).
- 2026-12-16: #3 bitdi — müraciətin PDF qəbzi; PDF şrift baqı (ə) düzəldi.
- 2026-12-16: #6 bitdi — bütün route-larda axe 0 pozuntu, daimi E2E testi.
- 2026-12-16: #7 bitdi — Firefox və mobil yaşıl; köhnəlmiş mobil selektor düzəldi.
- 2026-12-16: #8 bitdi — auth: OTP yarışı, bərpa linkinin təkrar istifadəsi, email bombası və login timing düzəldi.
