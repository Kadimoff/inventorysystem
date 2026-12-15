# Inventory System M1 (Minimal, Backward Compatible)

## As-Is Xəritə
- Stok hərəkəti `warehouse/services.py` daxilində `apply_movement` və `set_balance` ilə idarə olunur.
- Cari həqiqət mənbəyi `InventoryBalance.quantity`-dir; `StockMovement` tarixçədir.
- Təhvil axını `DeviceAssignment` + `StockMovement(OUT/IN)` üzərindən `warehouse/views.py` daxilində işləyir.
- Defekt axını hazırda `StockMovement.note` içində açar sözlərlə (`defekt`, `qüsur` və s.) hesablanır.
- Dashboard göstəriciləri `InventoryBalance`, `DeviceAssignment` və `StockMovement` agregasiyaları ilə formalaşır.

## Əsas Risklər
- Hərəkət işarəsinin (`IN/OUT`) səhv verilməsi.
- Race condition səbəbindən eyni vaxtda yazılarda balansın pozulması.
- Mənfi stok yaranması.
- Operatorun set-balance və import apply kimi yüksək riskli əməliyyatlara çıxışı.
- Balance ilə movement cəminin zamanla ayrılması.
- Audit `changes` strukturu qeyri-standart olması.

## M1 Nələr Edildi
- `apply_movement`:
  - `IN` həmişə müsbət, `OUT` həmişə mənfi, `ADJUST` sərbəst.
  - `quantity=0` bloklanır.
  - Mənfi stok (icazə yoxdursa) bloklanır (`ValidationError: Insufficient stock`).
  - `select_for_update()` ilə row-level lock tətbiq olunur.
- `set_balance`:
  - Lock-lu işləyir, mənfi hədəf stok bloklanır (icazə yoxdursa).
- İcazə cədvəli:
  - Operator: import apply edə bilmir (yalnız preview).
  - Operator: `set_balance` axınlarından bloklanır (quick update, bulk set, quick action SET, create/edit quantity set).
  - Admin override üçün ayrıca permission əlavə edildi: `warehouse.force_negative_stock`.
- Audit:
  - `log_action` standart JSON envelope ilə yazır: `before`, `after`, `changes`, `meta`.
  - `meta` daxilində IP/User-Agent (request verilərsə) saxlanır.
- Consistency check:
  - `check_inventory_consistency()` utiliti əlavə edildi.
  - Admin `Settings` səhifəsindən yoxlayır, mismatch report görür.
  - Nəticə audit-ə yazılır.

## M1/M2/M3 Roadmap
- M1: data intizamı, permission sərtləşdirmə, audit standartı, consistency check.
- M2: assignment statusları, defekti movement type ilə strukturlaşdırma, məhsul-detail “kimdədir” hesablamasını assignment statusuna bağlama.
- M3: service layer DTO standartı, DRF `api/v1` endpoint-lər, idempotency (`request_id`) və versioning. (Qeyd: `api/v1`, DRF və GraphQL 2026-12-16-da silinib; yeganə API `/api/v2/`-dir.)

## Minimal Migration Planı
- `InventoryBalance` modelinə custom permission əlavə olunur:
  - `force_negative_stock`
- Data migration tələb olunmur; schema-only update-dir.

## 15 Kritik Test Ssenarisi
1. `IN` mənfi daxil edilsə belə movement pozitiv saxlanır.
2. `OUT` pozitiv daxil edilsə belə movement negativ saxlanır.
3. `ADJUST` həm +, həm - qəbul edir.
4. `quantity=0` movement bloklanır.
5. `OUT` stokdan çox olduqda `Insufficient stock`.
6. `set_balance` mənfi hədəf üçün bloklayır.
7. `force_negative_stock` permission-u olmayan admin mənfiyə düşə bilmir.
8. `force_negative_stock` permission-u olan istifadəçi override edə bilir.
9. Paralel 2 OUT əməliyyatı stokdan artıq çıxış yaratmır (lock).
10. Operator import apply etdikdə backend bloklayır.
11. Operator quick set stock etdikdə backend bloklayır.
12. Operator məhsul detail-də `SET` etdikdə backend bloklayır.
13. Consistency check mismatch olduqda report qaytarır.
14. Movement var, balance row yoxdur halı mismatch kimi görünür.
15. Audit log `changes` həmişə envelope formatındadır.
