# System Algorithm Map

Son yenilənmə: 2026-04-01

## Məqsəd
Bu sənəd aktiv backend sisteminin işlək xəritəsidir:
- hansı modul nəyə cavabdehdir,
- əsas axınlar hansı ardıcıllıqla işləyir,
- hansı biznes qaydaları sabit qəbul olunur,
- hansı hissələr legacy-dir və aktiv qərar mənbəyi deyil.

## Aktiv Sistem Sərhədi
- Aktiv nüvə: `backend/warehouse`
- Konfiqurasiya: `backend/config`
- UI: `backend/templates/` və `backend/warehouse/templates/warehouse/`
- Əməliyyat skriptləri: `backend/manage.py`, `backend/checker.py`, `backend/warehouse/management/commands/*`

Aktiv qərar mənbəyi olmayan hissələr:
- köhnə frontend rollout qeydləri

## Modul Xəritəsi

### 1. Auth və giriş nəzarəti
- Fayllar: `warehouse/permissions.py`, `warehouse/views.py`, `warehouse/api_v1.py`
- Əsas rol modeli:
  - `Admin`
  - `Operator`
  - `Tələbə`
  - `Viewer` (geri uyğun qat)
- Prinsip:
  - web girişləri section-level role qaydaları ilə qorunur,
  - API girişləri ayrıca permission matrix ilə idarə olunur,
  - admin tam səlahiyyətə ən yaxın roldur.

### 2. Məhsul və stok nüvəsi
- Modellər:
  - `Product`
  - `InventoryBalance`
  - `StockMovement`
- Servis qatı:
  - `upsert_product`
  - `apply_movement`
  - `set_balance`
  - `check_inventory_consistency`
- Prinsip:
  - balans həqiqi qalıqdır,
  - movement jurnalı audit izidir,
  - balans ilə movement cəmi uyğunsuzsa bu checker-level problemdir.

### 3. Təhvil və qayıdış
- Model: `DeviceAssignment`
- Axın:
  1. `handover/` üzərindən komanda və məhsul seçilir
  2. aktiv təhvil yaradılır
  3. stokdan `OUT` movement yazılır
  4. qayıdışda `IN` movement yazılır
  5. status `ACTIVE -> PARTIAL -> RETURNED` axını ilə yenilənir
- Prinsip:
  - silinən məhsula aid aktiv təhvil qeydləri avtomatik bağlanır,
  - orphan active assignment checker-də issue sayılır.

### 4. Import və export
- Fayllar: `warehouse/importers.py`, `warehouse/views.py`, `warehouse/templates/warehouse/operations.html`
- Import axını:
  1. fayl upload olunur
  2. header row aşkarlanır
  3. preview qurulur
  4. mapping seçilir və istəyə görə saxlanılır
  5. import `Product + InventoryBalance + StockMovement` qatına yazılır
- Aktiv qəbul olunan minimal Excel məntiqi:
  - `Sıra` -> `sku`
  - `Avadanlığın adı` -> `name`
  - `Avadanlığın təsviri` -> `description`
  - `Ölçü vahidi` -> `unit`
  - `Miqdarı` -> `quantity`
- Prinsip:
  - qiymət/kateqoriya/anbar sütunu yoxdursa import yenə işləməlidir,
  - description varsa məhsul təsvirinə yazılır.

### 5. Məhsul idarəetmə UI axını
- Fayllar: `warehouse/templates/warehouse/products_list.html`, `warehouse/views.py`
- Aktiv behavior:
  - cədvəl Excel terminologiyasına uyğunlaşdırılıb
  - `Məhsul nömrəsi` birbaşa `SKU`-dur
  - inline quick update ilə:
    - nömrə
    - ad
    - təsvir
    - miqdar
    - qiymət
    - şəkil
    yenilənir
- Bulk delete prinsipi:
  - sadə silmədə komanda tələb olunmur
  - yalnız `Startup komandasına verildi` səbəbi seçiləndə komanda məcburidir

### 6. Community + CMS
- Fayllar: `warehouse/api_v1.py`, `warehouse/views.py`, uyğun testlər
- Aktiv alt-modullar:
  - news/event CMS
  - media kitabxanası
  - home spotlight
  - community channels/forum/mentions/reports
  - student submissions + moderation queue
- Prinsip:
  - frontend local-only source deyil,
  - həqiqi data backend-dədir,
  - admin təsdiqi tələb edən axınlar queue üzərindən izlənir.

### 7. Matrix core chat
- Fayllar: `warehouse/api_v1.py`, `warehouse/matrix_synapse.py`, `warehouse/templates/warehouse/matrix_messages.html`
- Aktiv prinsip:
  - hidden auto-join yoxdur
  - join explicit endpoint ilə edilir
  - private workspace üçün shared code hash yoxlanır
  - read-only room list auto-membership yaratmır

### 8. Ops və dayanıqlılıq
- Komandalar:
  - `python3 manage.py check`
  - `python3 manage.py makemigrations --check`
  - `python3 checker.py`
  - `python3 manage.py ci_smoke`
  - `python3 manage.py release_readiness --target dev|prod`
- Prinsip:
  - `checker.py` domain səviyyəli yanlışlıqları tutur
  - `ci_smoke` check + migration drift + checker + test axınıdır
  - `release_readiness` prod/dev gate kimi davranır

## Əsas State Maşınları

### Product
- `create -> active use -> edit/update -> delete`
- delete zamanı bağlı aktiv assignment-lər varsa bağlanır

### InventoryBalance
- `0 -> positive -> adjust/out/defect -> 0`
- mənfi stok normal axında bloklanır

### DeviceAssignment
- `ACTIVE -> PARTIAL -> RETURNED`
- tarixi orphan closed assignment warning sayıla bilər, aktiv orphan isə issue-dir

### Submission / Moderation
- `pending -> approved`
- `pending -> rejected`

## Sabit Biznes Qaydaları
- Miqdar çox hallarda tam ədəd davranışı ilə işləyir; metr tipli vahidlər istisnadır.
- `set_balance` qalıq həqiqətini yazır, `apply_movement` hərəkət jurnalını yazır.
- Quick update və import ikisi də sonda eyni domen qaydalarına tabe olur.
- UI rahatlığı üçün əlavə field-lər ola bilər, amma həqiqi audit izi model + movement qatında qalmalıdır.

## Cari Doldurulmuş Boşluqlar
- `checker.py` artıq birbaşa `python3 checker.py` ilə də `.venv` fallback edərək işləyir.
- Import preview description mapping-i aktivdir.
- Bulk delete məntiqində komanda yalnız startup-team səbəbində tələb olunur.
- Məhsul siyahısı Excel terminologiyası ilə uyğunlaşdırılıb və sürətli şəkil yükləmə aktivdir.

## Növbəti İnkişaf üçün Tövsiyə Sırası
1. `warehouse/services.py` ətrafında service-layer contract-ları daha da sərtləşdirmək
2. Moderation queue + audit history vahid admin ekranında toplamaq
3. Product/inventory/handover üçün state transition testlərini ayrıca paketə çıxarmaq
4. `road.md` ilə bu sənədi periodik sinxron saxlamaq
