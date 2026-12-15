# Inventory System Development Notes

Bu repozitoriya Django 4.2 və PostgreSQL əsasında inventory idarəetmə sistemidir.

Əsas domenlər:

- məhsul, kateqoriya, lokasiya, balans və stok hərəkəti;
- cihaz təhvili və geri qaytarma;
- komanda və tələbə uçotu;
- təchizatçı və satınalma;
- CMS xəbər/media/spotlight;
- proqram, sorğu, audit və əməliyyat monitorinqi;
- session auth (operator web), JWT + OTP ilə `/api/v2/` (tələbə portalı).

İşə başlamazdan əvvəl `backend/AGENTS.md`, `backend/CODEX_HANDOFF.md` və
`backend/PROJECT_CONTEXT.md` qaydalarını oxu. PostgreSQL tələb olunur; SQLite
dəstəklənmir. Stok mutasiyalarını yalnız service layer və transaction/row lock
qaydaları ilə et.
