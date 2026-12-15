# Aktiv Sistem Xəritəsi

Son yenilənmə: 2026-07-14

## Inventory

`Product`, `Location`, `InventoryBalance` və `StockMovement` əsas
modellərdir. Balans dəyişiklikləri transaction və row lock istifadə edən service
layer vasitəsilə edilir. Hərəkət və balans birlikdə atomik saxlanılır.

## Handover

`DeviceAssignment` məhsulun komandaya təhvilini, qismən və tam qaytarılmasını
izləyir. Qaytarma stok hərəkəti yaradır.

## Uçot və əməliyyatlar

Komanda/tələbə uçotu, təchizatçı/satınalma, proqram/sorğu, import/export,
bildiriş, audit və request log modulları Django monolitində işləyir.

## CMS

`NewsItem`, `NewsCategory`, `MediaAsset` və `HomeSpotlight` admin paneli
və API ilə idarə olunur. Public spotlight cavabı yalnız CMS item qaytarır.

## Auth və API

Operator/admin web interfeysi Django session login ilə işləyir. Tələbə portalı
`/api/v2/` üzərindən JWT (access + rotasiya olunan HttpOnly refresh cookie) və email
OTP qeydiyyatı ilə işləyir. REST v1, DRF və GraphQL səthləri 2026-12-16-da silinib.
