# Matrix 2-User UAT Smoke Test

Bu sənəd real 2 istifadəçi ilə Matrix chat UAT üçün yekun smoke axınıdır.
Əhatə dairəsi:
- moderasiya (`kick/ban/unban`)
- role dəyişimi
- private otaq şifrə modalı
- private otaq giriş sorğusu (`request -> approve/reject`)
- admin/user visibility qaydaları

## Hazırlıq

1. Browser-A: admin/owner hesabı ilə `/messages/` aç.
2. Browser-B (private/incognito): ikinci user ilə `/messages/` aç.
3. Eyni room seç:
- public room, məsələn `test-moderation-room`

## Axın A: Public room (moderation + role)

1. `Kick`
- Browser-A: `Üzvlər` drawer -> `Aktiv üzvlər` -> Browser-B user üçün `Kick`.
- Gözlənən:
  - Browser-A: success toast + sistem marker.
  - Browser-B: room-dan çıxır, mesaj göndərə bilmir.

2. `Rejoin`
- Browser-B: sol panel `Otağa qoşul` ilə eyni room-a yenidən daxil ol.
- Gözlənən:
  - Browser-B yenidən daxil ola bilir (public room).
  - Browser-A drawer refresh sonrası user yenə görünür.

3. `Ban`
- Browser-A: eyni user üçün `Ban`.
- Gözlənən:
  - Browser-A: success toast.
  - Browser-B: room-a yenidən qoşula bilmir.

4. `Unban`
- Browser-A: `Ban edilmişlər` tab -> həmin user üçün `Unban`.
- Gözlənən:
  - Browser-A: success toast.
  - Browser-B: yenidən room-a qoşula bilir.

5. `Role change`
- Browser-A: sağ panel `İstifadəçilər` -> Browser-B üçün role `moderator` seç -> `Yadda saxla`.
- Gözlənən:
  - role badge yenilənir.
  - Browser-B moderasiya düymələrini aktiv görür.

## Axın B: Private room (password + request)

1. Private room yarat
- Browser-A (admin/owner): `Otaq yarat` və ya `Kanal yarat` -> `Private` seç -> şifrə daxil et -> yarat.

2. User ilə private room açmağa cəhd et
- Browser-B: həmin private room-u seç.
- Gözlənən:
  - Ekranın ortasında şifrə modalı açılır.
  - `Daxil ol`, `Sorğu göndər`, `Ləğv et` düymələri görünür.

3. Yanlış şifrə yoxlaması
- Browser-B: səhv şifrə daxil et -> `Daxil ol`.
- Gözlənən:
  - Modal bağlanmır.
  - Inline error: `Şifrə yanlışdır.`

4. Sorğu göndərmə
- Browser-B: modalda `Sorğu göndər`.
- Gözlənən:
  - Success toast görünür.
  - Sorğu pending kimi backend-ə düşür.

5. Sorğunu owner/admin qəbul etsin
- Browser-A: sağ panel `Giriş sorğuları` blokunda pending request görünsün.
- Browser-A: `Qəbul et`.
- Gözlənən:
  - Request statusu bağlanır (listdən çıxır).
  - Browser-B həmin private room-a daxil ola bilir (membership verilir).

6. Sorğunu rədd etmə ssenarisi (opsional)
- Browser-B yenidən sorğu göndərsin (başqa private room üçün).
- Browser-A: `Rədd et`.
- Gözlənən:
  - Browser-B private room-a avtomatik daxil ola bilmir.

## Visibility check (admin vs user)

1. Session status
- Admin: `Session aktivdir: <matrix_user>`
- User: yalnız `Session aktivdir`

2. Room kartı məlumatları
- User: yalnız ad + şifrəli/public status.
- Admin: əlavə private room şifrəsi görünə bilir.

3. Debug console maskalama
- User üçün həssas sahələr (`access_token`, `device_id`, `matrix_user_id`, `access_code_super_admin`) `[hidden]` olmalıdır.

## Permission UX check

1. Browser-B role `member` olduqda:
- `Kick/Ban/Unban` düymələri passiv olmalıdır.
- Drawer note: `Bu otaqda moderasiya icazəniz yoxdur...`

2. Browser-B role `moderator` olduqda:
- düymələr aktiv olmalıdır.

## Gözlənən texniki nəticə

- Xəta halında UI mesajlarında `req: <id>` görünməlidir.
- `python manage.py check` nəticəsi təmiz olmalıdır.

## Pass meyarı (UAT DONE)

1. Axın A bütün addımlar PASS.
2. Axın B bütün məcburi addımlar PASS.
3. Visibility check PASS.
4. Permission UX check PASS.
