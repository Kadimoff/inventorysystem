# Frontend API Bridge Tasks (Matrix Community)

Bu sənəd backend-first sprintdən sonra frontend inteqrasiyasını sistemli etmək üçün tapşırıq siyahısıdır.

## Sprint Status

- Backend hazır: Matrix room moderation API (`members`, `kick`, `ban`, `unban`) + workspace role API (`memberships/upsert`)
- Frontend növbəti iş: bu endpoint-ləri `messages` UI ilə birləşdirmək
- Frontend progress:
  - `Role Management UI`: tamamlandı (badge + owner/admin role save)
  - `Room Members Drawer`: tamamlandı (join/ban tab, search, refresh, mobile fullscreen)
  - `Moderation Actions UI`: əsas axın tamamlandı (`kick/ban/unban` + confirm + auto-refresh)
  - `Invite Flow UI`: tamamlandı (`dəvət et` + incoming invite accept/reject)
  - `Private Access Request UI`: tamamlandı (password modal + request + approve/reject)
  - `Realtime Auto Refresh`: tamamlandı (5s arxa plan poll, page refreshsiz)
  - `Private Request Realtime Notice`: tamamlandı (approve/reject toast + auto room refresh)
  - `Workspace Edit/Delete + Admin Archive`: tamamlandı (owner-only user controls + admin audit archive section)
  - Status: backend + frontend integration tamamlandı; real 2-user manual UAT smoke qalır

## API Contract (Yeni)

1. `GET /api/v1/matrix/rooms/{room_id}/members/?membership=join&limit=300`
- Məqsəd: otaq üzvlərini göstərmək
- Cavab: `items[]` -> `user_id`, `display_name`, `avatar_url`, `membership`, `is_self`

2. `POST /api/v1/matrix/rooms/{room_id}/moderation/kick/`
- Body: `{ "target_user_id": "@u2_x:localhost", "reason": "..." }`
- Alternativ body: `{ "username": "k4" }`

3. `POST /api/v1/matrix/rooms/{room_id}/moderation/ban/`
- Body: `{ "target_user_id": "@u2_x:localhost", "reason": "..." }`

4. `POST /api/v1/matrix/rooms/{room_id}/moderation/unban/`
- Body: `{ "target_user_id": "@u2_x:localhost", "reason": "..." }`

5. `GET /api/v1/matrix/workspaces/{workspace_id}/memberships/`
- Məqsəd: workspace role siyahısı
- Cavab: `my_role`, `items[]` -> `user_id`, `username`, `display_name`, `role`, `is_active`

6. `POST /api/v1/matrix/workspaces/{workspace_id}/memberships/upsert/`
- Body: `{ "username": "k4", "role": "moderator", "is_active": true }`
- Alternativ: `{ "user_id": 3, "role": "member" }`
- Qeyd: yalnız `owner` və `admin` role dəyişə bilər

## Frontend Tasks

1. Room Members Drawer
- Aktiv otaq üçün sağ paneldə `Üzvlər` drawer əlavə et.
- `GET members` endpoint-i ilə siyahını doldur.
- Axtarış inputu (`display_name` + `user_id`) əlavə et.

2. Moderation Actions UI
- Hər member kartında action menyu:
  - `Kick`
  - `Ban`
- `Ban edilmişlər` tabında `Unban` düyməsi.
- Action əvvəl modal confirmation göstər.

2.1. Role Management UI
- Workspace settings içində `Role idarəetməsi` paneli əlavə et.
- User üçün role selector (`member/moderator/owner`) və save düyməsi qoy.
- `my_role !== owner` olduqda role selector readonly olsun.

3. Permission-aware UX
- 403 cavablarında düymələri passiv göstər və info text ver:
  - `Bu otaqda moderasiya icazəniz yoxdur.`
- `is_self=true` user üçün kick/ban düymələrini göstərmə.

4. Error Handling Standard
- Mövcud `callApi` helper ilə `req id` (`X-Request-ID`) mesajda saxla.
- Toast formatı:
  - `Əməliyyat uğursuz oldu (req: <id>)`

5. Optimistic Refresh
- Kick/Ban/Unban uğurlu olduqda member siyahısını avtomatik refresh et.
- Aktiv chat mesaj axınına sistem mesajı əlavə et (UI-only marker).
- Role dəyişəndə workspace memberships və room list metadata (`my_role`) yenilə.

6. Accessibility + Mobile
- Drawer mobil görünüşdə full-screen panel olsun.
- Klaviatura ilə action seçimi (`Enter`, `Esc`).

## QA Checklist

1. Moderator olmayan user `kick/ban/unban` edəndə 403 alır.
2. Otaq yaradan user moderasiya edə bilir.
3. Admin bütün otaqlarda moderasiya edə bilir.
4. `username` ilə action göndərmə işləyir.
5. Xəta mesajlarında `req id` görünür.
6. Owner role update yalnız owner/admin üçün işləyir.

## Definition of Done

- Members drawer + moderation menu + role panel prod-ready UX ilə işləkdir.
- 403/400/502 halları user-friendly idarə olunur.
- Smoke test: 2 fərqli user ilə `kick -> rejoin -> ban -> unban -> role change` axını keçir.

## Son Yeniləmə (2026-02-25)

- Status mətnləri standartlaşdırıldı: `online` -> `aktiv`.
- Admin role göstərimi vahidləşdirildi (`Polymath on tech` / `Admin`).
- User tərəfdə role badge default `Tələbə` olaraq göstərilir.
- Workspace custom role siyasəti əlavə olundu:
  - backend model: `MatrixWorkspaceRolePolicy`
  - membership endpoint-də `role_policies`, `builtin_roles`, `my_permissions`
  - `memberships/upsert` ilə `permissions` yazmaq mümkün.
- Frontend role action hissəsinə `İcazələr` düyməsi əlavə edildi (admin role permission prompt axını).
- Presence sabitliyi üçün əlavə düzəliş:
  - users list boş olanda belə `matrix/presence` heartbeat çağırışı davam edir.
  - backend `matrix_session`, `matrix_rooms`, `matrix_sync` endpoint-ləri presence touch edir.
- Search / Filter / Export (Matrix chat UI):
  - Otaqlar filter genişləndirildi: `joined`, `channels`, `rooms`, `private`, `public`.
  - Otaqlar üçün `Export CSV` düyməsi əlavə olundu (hal-hazırda görünən siyahını export edir).
  - İstifadəçilər üçün əlavə filter (`active/offline/admin/student`) və `Export CSV` düyməsi əlavə olundu.

## Növbəti Addımlar (auto-updated)

1. Export üçün backend endpoint əlavə et (`/api/v1/matrix/export/...`) və audit log-a yaz.
2. CSV ilə yanaşı XLSX export variantı əlavə et.
3. Saved filter preset-lər əlavə et (məs: “Mənim otaqlarım”, “Yalnız şifrəli”).
4. Room/user list üçün server-side pagination + virtual scroll optimizasiyası.
5. Export düymələrinə tarix aralığı və scope seçimi (active room / all visible / all workspace) əlavə et.

## Son Yeniləmə (Layout / Panel Resize)

- Sol və sağ panel üçün manual resize əlavə olundu (`drag` ilə).
- Default rejim `auto` saxlanıldı (ekran eninə görə panel ölçüləri adaptiv hesablanır).
- `double-click` ilə panel ölçüləri yenidən `auto` rejimə qaytarılır.
- Mətin kəsilmələri azaldıldı:
  - room meta/preview və user meta sahələrində wrap aktiv edildi.
  - panel başlıqları wrapping dəstəkləyir.

## Növbəti Addımlar (layout)

1. Panel ölçüsünü rəqəmlə göstərən mini overlay əlavə et (məs: `L: 312px / R: 280px`).
2. `Auto/Manual` switch UI əlavə et (hazırda drag + dblclick ilə idarə olunur).
3. Minimum/maximum width limitlərini settings-dən idarə olunan hala gətir.
4. Mobil üçün sağ paneli slide-over drawer pattern-ə keçir.

## Son Yeniləmə (Channel UX + Invite Join Fix)

- Dəvət qəbulundan sonra auto-join sərtləşdirildi:
  - invite accept axınında workspace room id götürülür,
  - arxa planda əlavə join cəhdi edilir,
  - otaq aktiv seçilir və compose dərhal açılır.
- Sol paneldə manual `Room ID / Şifrə / Qoşul` blokunun görünüşü yığışdırıldı (legacy inputlar gizlədildi).
- Sol menyu axını yeniləndi:
  - `Kanallar`
  - `Üzv olduqlarım`
  - `Yarat`
- `Kanallar` içində scope seçimi əlavə olundu:
  - bütün kanallar və otaqlar,
  - yalnız kanallar,
  - kanallar daxilində otaqlar,
  - üzv olduqlarım.
- Members drawer-də Matrix texniki ID göstərimi azaldıldı:
  - `@username` formatına keçid,
  - `aktiv/offline` status badge göstərimi.

## Növbəti Addımlar (auto-updated)

1. Members drawer üçün “rol badge + admin verified” görünüşünü users panel ilə eyniləşdir.
2. “Üzv olduqlarım” bölməsini ayrıca collapsible list kimi ayır (kanallar/otaqlar split).
3. Invite accept sonrası composer activation üçün inteqrasiya testi əlavə et.
4. Legacy hidden join inputlarını tam silmək üçün guard refactor et (JS init null-safe).

## Son Yeniləmə (Invite Join Hotfix)

- Invite qəbulundan sonra private workspace üçün join axını sərtləşdirildi.
- Room seçiləndə əvvəlcə workspace join endpoint-i ilə auto-join cəhdi edilir, yalnız uğursuz olarsa şifrə modalı açılır.
- Compose submit zamanı da əlavə fallback auto-join var (joined flag stale qalsa belə mesajdan əvvəl join cəhdi).
- Şifrə modalında join endpoint seçimi workspace-id mövcuddursa workspace join üzərindən gedir.

## Növbəti Addımlar (invite/join)

1. Invite accept -> compose enabled axını üçün E2E test (2 user) əlavə et.
2. Join nəticəsi üçün kiçik status indikatoru əlavə et ("Qoşulur...", "Qoşuldu").
3. Stale `joined` state üçün client-side debounce refresh optimizasiyası et.

## Son Yeniləmə (Access Approve Auto-Join + Admin Rate Limit)

- Access request `approve` zamanı backend artıq Matrix tərəfində də istifadəçiyə private workspace üçün real invite göndərir.
- Workspace invite yaradılarkən də private room üçün Matrix invite trigger olunur.
- Frontend auto-join axınında approved/private workspace üçün `workspace join` endpoint prioritetləndirildi (room-id join fallback-dan daha stabil).
- Nəticə: sorğu qəbul ediləndən sonra istifadəçi avtomatik qoşulub mesaj yaza bilir (private kanallarda da).
- Admin API rate limit ayrıca konfiqurasiya edildi: `API_RATE_LIMIT_ADMIN_PER_MINUTE` (default `1000`).

## Növbəti Addımlar (auto-updated)

1. 2-user UAT: approve -> auto-join -> first message send axınını canlı yoxla.
2. Approval sonrası “qoşulma uğursuz oldu” halları üçün UI toast səbəbini daha aydın göstər.
3. Invite/approve axınları üçün əlavə inteqrasiya testlərini genişləndir (private/public kanal fərqləri).

## Son Yeniləmə (429 + Şifrəli Otaq Axını)

- Matrix realtime poll axınında rate-limit aware backoff əlavə olundu.
- Auto poll interval-lar optimallaşdırıldı (session/rooms/presence).
- Şifrəli otaqlara qoşulmada workspace join prioritetləşdirildi.
- Şifrə modalında “Sorğu göndər” axını `request_exists` və `already_has_access` halları üçün düzəldildi.

## Növbəti Addımlar (auto-updated)

1. Real 2-user UAT: private room üçün şifrə/sorğu/approve/auto-join ardıcıllığını canlı bağla.
2. 429 müşahidəsi üçün 15 dəqiqəlik log monitor və endpoint hit heatmap çıxar.
3. Private room policy üçün ayrıca audit endpoint əlavə et (kim nə vaxt icazə aldı).

## Son Yeniləmə (Private Lock UX + Backend Access Guard)

- Şifrəli otaqlarda icazəsiz istifadəçi üçün mesaj axını blur+lock overlay-ə keçirildi.
- Private otaq klikində icazə yoxdursa auto-join söndürüldü, birbaşa şifrə/sorğu modalı açılır.
- Backend endpoint-ləri private access guard ilə qorundu (`workspace_access_denied`).

## Növbəti Addımlar (auto-updated)

1. 2-user UAT: private otaqda şifrə/sorğu olmadan mesaj, fayl, voice, members hamısının bloklandığını təsdiqlə.
2. Lock overlay üçün “Sorğu göndər” shortcut düyməsi əlavə et (UI sürəti üçün).
3. Access denied audit log-larını ayrıca paneldə göstər.

## Son Yeniləmə (Public Join + Clickable Realtime Notifications)

- Public kanallara giriş axını sabitlənib: qoşulma state gecikməsində backend auto-join+retry fallback tətbiq edir.
- “Qoşulmadan görünmür” mesajı giriş hüququ olan otaqlar üçün “qoşulma gedir” vəziyyətinə çevrildi.
- Dəvət və sorğu təsdiqi bildirişlərinə `Keçid` action əlavə olundu.

## Növbəti Addımlar (auto-updated)

1. Bildiriş panelində “hamısını oxundu et” action əlavə et.
2. Approve event-lər üçün websocket/sse push (polling-dən müstəqil realtime) planlaşdır.
3. Join retry-lar üçün telemetry sayğacı (uğurlu/uğursuz) əlavə et.

## 3 Mərhələli Bağlama Planı (Social-ready)

### Mərhələ 1 — Stabil Qoşulma və Giriş İcazəsi (Hardening)
- Public kanallar: klikdən sonra auto-join + retry, səhifə yeniləməsiz sabit qoşulma.
- Private kanallar: yalnız şifrə / approve / dəvət ilə giriş; başqa hallarda lock+blur.
- Realtime approve/invite bildirişində `Keçid` action və birbaşa kanal açılışı.
- UAT çıxışı: “qoşulmadan görünmür” dead-end olmamalıdır.

### Mərhələ 2 — Realtime Layer və Sosial Axın
- Polling-i mərhələli websocket/SSE push ilə əvəzləmək (invite/approve/new-message/presence).
- Presence modeli: aktiv/offline üçün heartbeat + server-side last_seen doğrulaması.
- Notification center: unread grouping, click-to-open, mark-as-read.
- UAT çıxışı: ikinci user tərəfində hadisələr 1-2s içində görünməlidir.

### Mərhələ 3 — Moderasiya, Ölçü və Audit
- Kanal rolları/icazələr matrix role policy ilə yekunlaşdırma.
- Audit paneli: invite/request qərarları, silinən kanallar, rol dəyişiklikləri.
- Performans: endpoint hit-budget, rate-limit tuning per endpoint, cache strategiyası.
- UAT çıxışı: 2-user real ssenaridə 30+ dəqiqə stabil sessiya, 0 blocker.

## Manual UAT (2 User) — Yekun Check-list
1. User-A public kanal yaradır, User-B kliklə daxil olur, mesaj görür/yazır.
2. User-A private kanal yaradır, User-B lock overlay görür, şifrəsiz girə bilmir.
3. User-B sorğu göndərir, User-A approve edir, User-B-də realtime bildiriş + Keçid ilə daxil olur.
4. Dəvət axını: User-A dəvət edir, User-B accept edir, kanal siyahısı realtime yenilənir.
5. File/voice mesajları hər iki tərəfdə görünür, read/unread statusu yenilənir.

## Son Yeniləmə (Join Hardening + Notifications Bundle)

- `matrix/notifications` bundle endpoint frontend poll-a inteqrasiya edildi:
  - `invites`, `my_access_requests`, `review_access_requests` tək çağırışla gəlir.
  - Ayrı-ayrı dəvət/sorğu çağırışlarının sayı azaldıldı.
- Private auto-join məntiqi sərtləşdirildi:
  - `is_member=true` olan private otaqlar auto-join namizədlərinə daxil edildi.
  - Sorğu/dəvət qəbulundan sonra qoşulma daha stabil olur.
- Composer auto-join fallback-də workspace join çağırışı düzəldildi:
  - `callApi` əvəzinə `joinWorkspaceRoom(..., force=true)` istifadə olunur.
  - Lokal 429/backoff halında join cəhdinin bloklanması azaldıldı.
- Poll axınında təkrarlanan sorğu yükü azaldıldı:
  - `loadMyAccessRequestSignals()` hər cycle-da çağırılmır (bundle ilə əvəzlənib).

## Son Yeniləmə (Workspace Join 502 -> controlled flow)

- Backend workspace join endpoint Matrix statuslarını xəritələdi:
  - `403` -> private fallback invite+retry,
  - retry sonrası hələ forbidden olarsa `409 matrix_join_pending`,
  - `429 matrix_rate_limited`,
  - `404 matrix_room_not_found`.
- `rooms/join` endpoint də `403/404/429` statuslarını birbaşa qaytarır.
- Məqsəd:
  - auto-join zamanı server logunda 502 flood-u azaltmaq,
  - frontend retry qərarlarını dəqiq error code-larla idarə etmək.

## Son Yeniləmə (Session freeze bərpası)

- Chat UI script-də auto-join filter syntax xətası düzəldildi (session init axınını bloklayan parse error aradan qaldırıldı).
- Session/probe çağırışları `force` rejimə keçirildi:
  - lokal rate-limit backoff artıq session endpoint-ləri saxlamır.
- Join cooldown mexanizmi əlavə olundu:
  - eyni otağa davamlı join spamı əvəzinə kontrollu backoff (8-20s),
  - nəticə: `/workspaces/*/join` endpoint flood-u azalır və UI daha stabil qalır.

## Son Yeniləmə (Backend Join Guard)

- Backend endpoint-lərdə server-side join guard aktivləşdirildi:
  - `matrix/workspaces/<id>/join`
  - `matrix/rooms/join`
- Eyni user + eyni target üçün qısa müddətdə təkrar join cəhdi `429 matrix_join_throttled` qaytarır.
- Konfiqurasiya:
  - `MATRIX_JOIN_GUARD_SECONDS` (default 5)
- Məqsəd:
  - frontend və ya çoxlu paralel client spamında Matrix endpoint-lərinin çökməsinin qarşısını almaq.

## Növbəti Addımlar (auto-updated)

1. 2-user canlı UAT: approve/invite sonrası auto-join + ilk mesaj göndərməni addım-addım bağla.
2. Private lock overlay daxilinə birbaşa `Sorğu göndər` qısa yolu əlavə et.
3. Realtime mərhələ-2 üçün SSE/WebSocket planını endpoint səviyyəsində texniki dizayna çevir.
