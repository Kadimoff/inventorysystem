# History

## 2026-02-24

- Backend auth guide əlavə olundu: `GET /backend-guide/` public səhifəsi ilə qeydiyyat/giriş paneli (`quick-register` + `public login`).
- Yeni auto-user endpoint əlavə olundu: `POST /api/v1/public/quick-register/`.
- Matrix voice chat mexanizmi əlavə olundu:
  - `GET /api/v1/matrix/rooms/<room_id>/voice/`
  - `POST /api/v1/matrix/rooms/<room_id>/voice/`
  - `POST /api/v1/matrix/rooms/<room_id>/voice/join/`
  - `POST /api/v1/matrix/rooms/<room_id>/voice/stop/`
- `messages` səhifəsi genişləndirildi: kanal yarat, mentor call yarat, call link ilə qoşul, voice chat başlat/qoşul/dayandır.
- Env genişləndirildi: `MATRIX_VOICE_SESSION_TTL_SECONDS`.
- Runbook və testlər yeniləndi.
- Matrix kanal görünməmə problemi düzəldildi: `matrix_rooms` endpoint-i public workspace kanalları üçün auto-join edir; nəticədə digər hesabda kanallar otaq siyahısında görünür.
- Matrix 502/login flood problemi yumşaldıldı: `GET /api/v1/matrix/session/?ensure=0` artıq login cəhdi etmir (yalnız cache check), `429` halları üçün qısa cooldown tətbiq olundu (`matrix_synapse`).
- Matrix service-session rejimi aktivləşdirildi: `MATRIX_SERVICE_ACCESS_TOKEN` + `MATRIX_SERVICE_USER_ID` dəstəyi əlavə edildi və lokal mühitdə `@svc_matrix:localhost` service user/token quruldu; Matrix əməliyyatları user-başına login olmadan icra olunur.
- Community chat frontend istiqaməti üçün `ASOIU Comunity` inteqrasiyası edildi: repo `chat_frontends/fluffychat` altına klonlandı, compose-də ayrıca `fluffychat` servisi əlavə olundu (`ghcr.io/krille-chan/fluffychat:latest`) və `config.inventory.json` ilə Synapse (`127.0.0.1:8008`) preset verildi.
- Köhnə frontend müvəqqəti asqıya alındı: `.env.fullstack` və `.env.fullstack.example` daxilində `FULLSTACK_SKIP_FRONTEND=1`, `FULLSTACK_ENABLE_FLUFFYCHAT=1`.
- Chat ops sənədləri kateqoriyalı şəkildə toplandı: `docs/chat-ops/README.md`, `LOG_ANALYSIS.md`, `MD_CATALOG.md`, `CHAT_FRONTEND_SETUP.md`.
- ASOIU Comunity login `Too Many Requests (429)` problemi üçün Synapse `rc_login` limitləri development rejimində yumşaldıldı; scriptə kalıcılaşdırıldı (`scripts/start_fullstack.sh`).
- Django -> ASOIU Comunity auto-login bridge tamamlandı: `GET /fluffychat/bridge/` endpoint-i Django user üçün Matrix hesabını auto-ensure edib ASOIU Comunity-a hash-param ilə yönləndirir; ASOIU Comunity `index.inventory.html` auto-fill/login skripti ilə login formasını doldurur. Compose mount-ları yeniləndi (`index.inventory.html`, `config.inventory.json`) və env genişləndirildi (`FLUFFYCHAT_MATRIX_HOMESERVER`).
- Fluffy inteqrasiyası tam söküldü və Matrix-native frontend əsas sistemə çevrildi: backenddə bridge route/view/settings çıxarıldı, compose/env/start script-dən `fluffychat` servisi və `FLUFFYCHAT_*` dəyişənləri silindi, `backend-guide` birbaşa `/messages/` axınına keçdi, `chat_frontends/fluffychat` qovluğu silindi. Arxitektura çıxarışı əlavə olundu: `docs/chat-ops/MATRIX_CHAT_ARCHITECTURE.md`.
- Matrix chat üçün media Phase-1 aktiv edildi:
  - `POST /api/v1/matrix/rooms/<room_id>/files/` endpoint-i əlavə olundu (multipart upload).
  - `m.file / m.image / m.video / m.audio` üçün msgtype auto seçimi və `kind=voice` dəstəyi əlavə olundu.
  - Matrix media upload/download axını `matrix_synapse.py` daxilində tamamlandı (`/_matrix/media/v3/upload` + `mxc://` -> download URL).
  - Mesaj axınında media metadata (`msgtype`, `download_url`, `mimetype`, `size`) göstərilməsi aktiv edildi.
- `messages` UI compose bar yeniləndi: fayl göndər (📎) və səs yazısı göndər (🎙/⏹) əlavə olundu.
- Session/manual yoxlama asılılığı azaldıldı: auto session probe hər 5 saniyədə işləyir və UI statusunu avtomatik yeniləyir.
- Voice chat statusu otaq üzrə real-time izləmə ilə əlavə olundu: hər 5 saniyədə `/voice/` yoxlanır, `join/stop` düymələri aktiv vəziyyətə görə avtomatik idarə olunur.
- Floating bildiriş/mesaj ikonlarının klik bloklama problemi düzəldildi: `notify-rail` konteyneri artıq boş sahədə klikləri tutmur (`pointer-events` optimizasiyası).

## 2026-02-25

- Database rejimi sərtləşdirildi: backend artıq SQLite fallback etmir; yalnız PostgreSQL (`DATABASE_URL` və ya `DB_ENGINE=postgres`) ilə işə düşür.
- Local env nümunələri PostgreSQL üçün yeniləndi (`backend/.env.local`, `backend/.env.local.example`), migrate Postgres üzərində tətbiq olundu.
- Postgres-də admin auth problemi həll edildi: superadmin hesabı yenidən yaradılıb/yenilənib (`k4`).
- Matrix messages frontend stabilizasiya (Sprint-1 başlanğıcı):
  - 401 auth halları üçün üst xəbərdarlıq banneri əlavə olundu (`yenidən yoxla` + `daxil ol`).
  - Session auto-probe zamanı bir dəfəlik auto-bootstrap fallback əlavə olundu.
  - Auth kəsiləndə sync poll və chat state idarəsi sabitləşdirildi.
  - Uğursuz (`failed`) text mesajlar üçün `Yenidən` göndər düyməsi əlavə olundu.
- API observability genişləndirildi:
  - `ApiRequestMiddleware` artıq hər `/api/` sorğusu üçün `X-Request-ID` təmin edir (incoming header yoxdursa auto-generate).
  - Bütün API cavablarına `X-Request-ID` header-i əlavə edilir.
  - Matrix frontend xəta mesajları request-id ilə göstərilir (`req: ...`) ki log izlənməsi sürətlənsin.
- Matrix backend sprint davamı (backend-first):
  - Yeni room moderation API-lər əlavə olundu:
    - `GET /api/v1/matrix/rooms/<room_id>/members/`
    - `POST /api/v1/matrix/rooms/<room_id>/moderation/kick/`
    - `POST /api/v1/matrix/rooms/<room_id>/moderation/ban/`
    - `POST /api/v1/matrix/rooms/<room_id>/moderation/unban/`
  - Moderasiya icazə qaydası: admin və otaq/workspace creator.
  - `target_user_id` ilə yanaşı `username`/identifier resolve dəstəyi əlavə olundu.
- Frontend inteqrasiya üçün ayrıca task sənədi yaradıldı:
  - `docs/chat-ops/FRONTEND_API_BRIDGE_TASKS.md`
- Sprint-2 role sistemi (backend-first) əlavə olundu:
  - Yeni model: `MatrixWorkspaceMembership` (`owner/moderator/member`) + migration `0038`.
  - Workspace yaradılarkən creator üçün avtomatik `owner` membership yazılır.
  - Join axınında membership avtomatik `member` olaraq aktivləşdirilir.
  - Room list cavabına `my_role` və `can_moderate` sahələri əlavə edildi.
  - Yeni workspace role API-lər:
    - `GET /api/v1/matrix/workspaces/<workspace_id>/memberships/`
    - `POST /api/v1/matrix/workspaces/<workspace_id>/memberships/upsert/`
  - Moderasiya icazəsi creator-only modeldən role-based modelə keçirildi (`owner/moderator/admin`).
- Matrix chat üçün istifadəçi directory bölməsi əlavə olundu:
  - Yeni endpoint: `GET /api/v1/matrix/users/` (ad, username, profil şəkli, online status, team, matrix user id).
  - `messages` səhifəsinin sağ panelinə `İstifadəçilər` bloku əlavə edildi (`axtarış`, `yenilə`, `ad + profil şəkli + online/offline`).
  - Profil şəkli yoxdursa fallback avatar (inicial) göstərilir.
- Matrix `İstifadəçilər` bölməsi role-aware edildi:
  - Aktiv otağın `workspace` üzərindən membership-lər avtomatik yüklənir.
  - User kartlarında `owner/moderator/member` badge görünür.
  - `owner/admin` istifadəçilər üçün sağ paneldə rol dəyişmə (`select + yadda saxla`) əlavə olundu.
  - Rol yeniləmə endpoint-i ilə (`/memberships/upsert/`) birbaşa UI-dən idarəetmə aktiv edildi.
- Matrix frontend sprint davamı: `Room Members Drawer` əlavə olundu.
  - Chat header-dən açılan `Üzvlər` drawer (desktop slide panel, mobil full-screen) + `Esc` ilə bağlanma.
  - Aktiv üzvlər / ban edilmişlər tab-ları, axtarış və `Yenilə` axını əlavə edildi.
  - Room metadata-dan `can_moderate` frontend state-ə qoşuldu və permission-aware info göstərildi.
  - Moderasiya UI: member kartlarında `Kick/Ban/Unban` düymələri (self üçün gizlidir), confirm sonrası API çağırışı.
  - Uğurlu moderasiya aksiyalarından sonra üzv siyahıları auto-refresh olunur və chat axınına UI-only sistem marker əlavə edilir.
- Moderasiya UX təkmilləşdirildi: `kick/ban/unban` əməliyyatlarında success/error toast bildirişi əlavə edildi.
- Permission-aware UX polish: moderasiya düymələri artıq gizlədilmir, icazə yoxdursa passiv (`disabled`) göstərilir və səbəb (`tooltip` + info note) təqdim olunur.
- Smoke test üçün ayrıca runbook əlavə olundu: `docs/chat-ops/MATRIX_MODERATION_SMOKE_TEST.md` (2 istifadəçi ilə kick/rejoin/ban/unban/role-change axını).
- Matrix moderation/workspace role üçün backend smoke test coverage əlavə olundu (`warehouse/tests/test_api_v1.py`):
  - room members endpoint contract
  - kick endpoint (403 və superadmin success)
  - workspace membership upsert (owner success, member denied)
  - seçilmiş 5 test local olaraq uğurla keçdi.
- `matrix_mentor_call_create` endpointi düzəldildi: payload-dakı `access_code` artıq workspace create axınına ötürülür.
- `warehouse.tests.test_api_v1` tam paket yenidən işləndı: 34/34 test keçdi.
- Light/Dark mode typography kontrastı sabitləndirildi (`matrix_messages.html`):
  - light modeda `members drawer` fonu light səthə keçirildi (dark fon + dark text konflikti aradan qaldırıldı),
  - dim text tonları oxunaqlılıq üçün gücləndirildi,
  - chip/pill/input/button/meta elementləri üçün theme-uyğun rəng override-ları əlavə olundu.
- Matrix security/visibility sərtləşdirildi:
  - Session status etiketi role-aware oldu: yalnız admin üçün matrix user label göstərilir, user üçün generic `Session aktivdir`.
  - Room kartlarında həssas informasiya gizləndi: user yalnız ad + şifrəli/public status görür; admin üçün şifrə (`access_code_super_admin`) göstərilir.
  - Şifrəli otağa giriş axını mərkəzi modal ilə yeniləndi (şifrə daxil et, yanlış olduqda inline error).
- Şifrəli otaq üçün giriş sorğusu mexanizmi əlavə olundu:
  - Yeni model: `MatrixWorkspaceAccessRequest` (+ migration `0039`).
  - Yeni API-lər:
    - `GET/POST /api/v1/matrix/workspaces/<workspace_id>/access-requests/`
    - `POST /api/v1/matrix/workspaces/<workspace_id>/access-requests/<request_id>/decision/`
  - Creator/Admin/Owner sorğuları görə və approve/reject edə bilir; approve sonrası user `member` kimi əlavə olunur.
- Frontendə `Giriş sorğuları` paneli əlavə olundu (creator/admin üçün) və private room password modalı ilə inteqrasiya edildi.
- `matrix_mentor_call_create` endpointində `access_code` ötürülməsi qorundu, tam test paketi (`warehouse.tests.test_api_v1`) 36/36 OK.
- Matrix room visibility + giriş siyasəti yeniləndi:
  - non-admin üçün session etiketi anonimləşdirildi (`Session aktivdir`), həssas session data UI konsolda maskalanır.
  - room kartları role-aware oldu: non-admin yalnız ad + şifrəli/public status görür; admin əlavə room id və private otaq şifrəsini görə bilir.
  - private room join üçün mərkəzi password modal əlavə olundu (doğru şifrə ilə giriş, səhv şifrə üçün inline xəbərdarlıq).
  - private room üçün `Sorğu göndər` axını əlavə olundu və creator/admin/owner üçün sağ paneldə `Giriş sorğuları` qəbul/rədd idarəsi aktiv edildi.
- Yeni migration tətbiq olundu: `warehouse.0039_matrixworkspaceaccessrequest_and_more`.
- Matrix invite sistemi əlavə olundu:
  - Yeni model: `MatrixWorkspaceInvite` (+ migration `0040`).
  - Yeni API-lər:
    - `POST /api/v1/matrix/workspaces/<workspace_id>/invites/`
    - `GET /api/v1/matrix/invites/`
    - `POST /api/v1/matrix/invites/<invite_id>/decision/`
  - Dəvət qəbulunda istifadəçi avtomatik Matrix room-a qoşulur və workspace membership aktivləşir.
- `messages` UI üçün realtime auto-yenilənmə aktiv edildi:
  - 5 saniyəlik arxa plan poll ilə room siyahısı, istifadəçi siyahısı, incoming invite və private access request hissələri səhifə yenilənmədən yenilənir.
  - Poll auth/session kəsildikdə və səhifə bağlananda düzgün dayandırılır.
- İstifadəçilər paneli təkmilləşdirildi:
  - Online istifadəçilər həmişə üstdə göstərilir.
  - Eyni online status içində role prioriteti tətbiq edilir (`owner > moderator > member`).
  - Siyahı `Online` və `Offline` blokları ilə ayrılır.
- Sol panel UX mətnləri yeniləndi:
  - “Müzakirə otaqları” başlığı saxlanıldı,
  - Join action düyməsi “Kanala/Otağa qoşul” olaraq adlandırıldı,
  - Qoşulmayan room üçün göstəriş mətni yeni left-menu terminologiyasına uyğunlaşdırıldı.
- Verifikasiya:
  - `python manage.py migrate warehouse` -> `0040_matrixworkspaceinvite` tətbiq olundu.
  - `python manage.py check` -> OK.
  - `python manage.py test warehouse.tests.test_api_v1 --keepdb` -> 36/36 test OK.
- Private giriş sorğusu realtime axını tamamlandı:
  - Yeni endpoint: `GET /api/v1/matrix/access-requests/` (current user üçün bütün workspace sorğuları).
  - Sorğu statusu (`pending -> approved/rejected`) dəyişəndə frontend 5 saniyəlik poll ilə avtomatik toast göstərir.
  - Mesaj nümunəsi: `#kanal_adı üçün sorğunuz təsdiq olundu.`
- Şifrəli otaq giriş davranışı düzəldildi:
  - Sorğusu təsdiqlənmiş user private room kartına klik edəndə şifrəsiz auto-join olur.
  - Join sonrası otaqda text/fayl göndərişi normal aktiv qalır.
- UI sadələşdirmə:
  - Sol panel action tab-ları kompakt/segment stilə keçirildi (`Kanallar`, `Otaqlar`, `Yarat`).
  - Yuxarı session paneli daha kompakt “control bar” görünüşünə yeniləndi.
- Yenidən yoxlama:
  - `python -m py_compile warehouse/api_v1.py warehouse/urls.py` -> OK
  - `node --check` (`matrix_messages.html` script) -> OK
  - `python manage.py check` -> OK
  - `python manage.py test warehouse.tests.test_api_v1 --keepdb` -> 36/36 OK
- UI vibe refresh (Slack-style) tətbiq olundu:
  - `matrix_messages.html` üçün `slack-vibe` theme layer əlavə edildi.
  - Sol panel bənövşəyi gradient workspace görünüşünə, orta panel açıq chat feed görünüşünə keçirildi.
  - Üst bar search-centric control bar formatına çevrildi.
  - Sağ panel kartları daha açıq, məhsuldar management panel stilinə yeniləndi.
  - Funksional JS axınları dəyişmədən saxlanıldı.
- İstifadəçilər paneli role/verified update:
  - Admin hesabları üçün adın önünə mavi `verified` işarəsi əlavə olundu.
  - Platform role etiketi əlavə olundu:
    - super admin: `Polymath on tech`
    - staff admin: `Admin`
  - Workspace role selector `admin` rolunu dəstəkləyir.
  - Super admin üçün `Custom rol` düyməsi ilə yeni rol adı təyin etmək mümkün oldu (backend bunu qəbul edir).
- UI cleanup:
  - Aşağıdakı mətn blokları right paneldən yığışdırıldı:
    - `Backend guide: qeydiyyat / giriş paneli`
    - `Workspace (kanal/otaq) idarəetməsi sol paneldən edilir.`
    - `Mentor video call`
    - `Aktiv otaq üçün voice chat`
- Role backend genişləndirildi:
  - Workspace role normalization əlavə olundu (`owner/moderator/member/admin` + super admin üçün custom role dəyərləri).
  - Moderation/invite/review icazələrində `admin` workspace rolu nəzərə alınır.
- Theme rollback + presence stabilləşdirmə:
  - Chat səhifəsində `slack-vibe` class deaktiv edildi, rənglər əvvəlki green əsaslı theme-ə qaytarıldı.
  - Light/Dark mode-də əvvəlki palitra qorundu.
  - Yeni endpoint əlavə olundu: `GET /api/v1/matrix/presence/` (yalnız online status sync üçün).
  - Frontend-də ayrıca gizli presence poll əlavə olundu: 10 saniyədə bir yalnız aktivlik statusu yoxlanır və UI-də online/offline dərhal yenilənir.
- Şifrəli otaq giriş və chat bildirişləri:
  - `_matrix_workspace_access_granted` membership-i nəzərə alır; bir dəfə giriş icazəsi almış user üçün təkrar şifrə tələbi qaldırıldı.
  - `matrix_rooms` cavabında `can_join_without_password` artıq real access hüququna əsaslanır (membership/request approve/admin/creator).
  - Sorğu approve olduqda və ya giriş icazəsi hazır olduqda frontend private otaqlara auto-join etməyə çalışır.
  - Base floating bildiriş sistemində qırmızı badge (`.notify-dot.alert`) əlavə olundu.
  - `/messages/` səhifəsində `🔔` panelinə real chat bildirişləri qoşuldu:
    - incoming dəvətlər,
    - pending giriş sorğuları (review edən üçün),
    - istifadəçinin öz sorğu statusları.
  - Badge sayı dinamik yenilənir və paneldə bildiriş mətnləri göstərilir.
- Workspace idarəetmə + audit arxiv:
  - Rule tətbiq olundu: `admin` bütün workspace-ləri redaktə/silə bilir; adi user yalnız öz yaratdığı workspace-i redaktə/silə bilir.
  - Yeni endpoint: `POST /api/v1/matrix/workspaces/<workspace_id>/update/` (ad/mövzu/public-private/şifrə yeniləmə).
  - Mövzu yeniləmə endpointi (`/topic/`) də eyni permission qaydasına keçirildi.
  - `POST /api/v1/matrix/workspaces/<workspace_id>/close/` soft-delete zamanı audit entry yaradır.
  - Yeni model/migration: `MatrixWorkspaceArchiveEntry` (`warehouse.0041_matrixworkspacearchiveentry`).
  - Yeni endpoint: `GET /api/v1/matrix/workspaces/archived/` (yalnız admin).
  - Frontend right panelə `Kanal/Otaq idarəetməsi` bölməsi əlavə edildi (save/delete).
  - Frontend right panelə `Silinən kanal/otaqlar (Audit)` admin bölməsi əlavə edildi; silinən workspace metadata + kim nə vaxt silib + room id göstərilir.
  - Arxiv prinsipi: workspace soft-delete edilir, Matrix room ID və tarixçə audit üçün saxlanır.
- Rol/status standartlaşdırma + icazə profilləri:
  - UI-də `online` etiketi `aktiv` olaraq dəyişdirildi.
  - Admin statusu vahid göstərimə keçirildi:
    - super admin: `Polymath on tech`
    - admin: `Admin`
  - Normal istifadəçi üçün role badge default olaraq `Tələbə` göstərilir (`owner` raw mətninin user-də görünməsi dayandırıldı).
  - Yeni model əlavə olundu: `MatrixWorkspaceRolePolicy` (`warehouse.0042_matrixworkspacerolepolicy_and_more`).
  - Admin/staff artıq custom workspace rol yarada bilir və həmin rol üçün icazə profili təyin edə bilir:
    - `can_manage_workspace`
    - `can_manage_roles`
    - `can_review_requests`
    - `can_invite_members`
    - `can_moderate`
  - `matrix_workspace_memberships` cavabına `role_policies`, `builtin_roles`, `my_permissions` əlavə olundu.
  - `matrix_workspace_membership_upsert` endpoint-i `permissions` payload qəbul edir və rol siyasətini update edir.
  - Workspace icazə check-ləri rol siyasətinə bağlandı (`moderation`, `invite`, `review`, `manage roles`, `manage workspace`).
- Presence/online sabitləşdirmə (Matrix):
  - `matrix_session`, `matrix_rooms`, `matrix_sync` endpoint-lərində heartbeat (`_mark_user_online`) əlavə olundu.
  - Frontend presence poll düzəldildi: istifadəçi siyahısı boş olanda da `/api/v1/matrix/presence/` çağırılır (self heartbeat dayanmasın deyə).
  - Nəticə: istifadəçi “aktiv” statusu daha stabil yenilənir və boş users list hallarında status itmir.
  - Yeni testlər:
    - `test_matrix_presence_marks_self_online_without_user_ids`
    - `test_matrix_rooms_request_updates_online_heartbeat_even_on_error`
- Search / Filter / Export əlavələri (Chat UI):
  - Otaqlar filter seçimləri artırıldı: `Qoşulduğum`, `Kanallar`, `Otaqlar`, `Şifrəli`, `Public`.
  - Otaqlar üçün `Export CSV` düyməsi əlavə olundu (cari görünən/filterlənmiş siyahını export edir).
  - İstifadəçilər panelinə filter (`Hamısı/Aktiv/Offline/Admin/Tələbə`) əlavə edildi.
  - İstifadəçilər üçün `Export CSV` əlavə olundu (cari görünən/filterlənmiş siyahı).
- Panel resize + text wrap:
  - Sol/sağ panellər üçün manual resize (drag) aktiv edildi.
  - Default auto layout qorunub saxlanıldı; viewport-a uyğun panel enləri avtomatik hesablanır.
  - Double-click ilə auto layout-a geri qaytarma əlavə olundu.
  - Kəsilən mətnlər üçün wrap stilləri artırıldı (panel başlığı, room meta/preview, user meta).
- Channel UX + invite write fix:
  - Dəvət qəbulundan sonra əlavə auto-join axını əlavə edildi; compose blokunun açılması stabilləşdirildi.
  - Sol paneldə manual `Room ID/Şifrə/Qoşul` UI gizlədildi; kanal siyahısı və axtarış əsas axın olaraq saxlandı.
  - Sol menu `Kanallar / Üzv olduqlarım / Yarat` quruluşuna keçirildi.
  - Kanallar daxilində otaqları görmək üçün scope seçimi əlavə edildi.
  - Members drawer-də texniki Matrix ID əvəzinə istifadəçi yönümlü `@username` + `aktiv/offline` status göstərimi tətbiq olundu.
  - Non-admin üçün service matrix hesabı members siyahısından çıxarıldı.
- Invite qəbulundan sonra yazı göndərmə hotfix:
  - Room click axınında workspace-based auto-join prioritetləndirildi.
  - Compose submit zamanı auto-join fallback əlavə edildi (joined state stale halları üçün).
  - Şifrə modalında workspace join endpoint-i istifadəsi əlavə olundu.

## 2026-02-25 (Access approve auto-join + admin rate limit)

- Matrix workspace access request approve axını gücləndirildi:
  - approve zamanı backend istifadəçini local membership-ə əlavə etməklə yanaşı Matrix room-a invite də göndərir (private workspace üçün).
  - private workspace invite yaratma axınında da Matrix invite trigger əlavə olundu.
- Frontend private auto-join axını düzəldildi:
  - approved/private workspace-lərdə auto-join üçün `joinWorkspaceRoom(workspaceId)` prioritetləndirildi.
- Admin rate limit ayrıldı:
  - `API_RATE_LIMIT_ADMIN_PER_MINUTE` setting + env parametri əlavə edildi (default `1000`).
  - API middleware admin/staff user-lar üçün bu limiti tətbiq edir.
- Testlər:
  - `test_matrix_workspace_access_request_flow` genişləndirildi (approve zamanı matrix invite helper çağırışı assert olunur).
  - `test_admin_rate_limit_uses_admin_quota` əlavə edildi.

## 2026-02-25 (Matrix 429 flood + private request flow hardening)

- Log analizi əsasında düzəliş:
  - `GET /api/v1/matrix/rooms` və `session` endpoint-lərində sıx polling səbəbli 429 pikləri aşkarlanıb.
- Frontend anti-flood/backoff:
  - Matrix API 429 cavabında `Retry-After` əsasında lokal backoff tətbiq edildi.
  - Backoff müddətində avtomatik poll-lar dayandırılır (manual axın pozulmur).
  - Session auto-probe intervalı 5s -> 15s.
  - Rooms realtime poll intervalı 5s -> 10s.
  - Presence poll intervalı 10s -> 15s.
- Şifrəli otaq axını sərtləşdirildi:
  - Qoşulma cəhdlərində `workspace join` prioritetləndirildi (room-id bypass riskini azaltmaq üçün).
  - Şifrə modalında “Sorğu göndər” üçün xüsusi idarəetmə:
    - aktiv sorğu varsa (`request_exists`) istifadəçiyə düzgün status göstərilir,
    - artıq giriş hüququ varsa (`already_has_access`) auto-join edilir.
- Middleware rate-limit tuning:
  - Matrix endpoint-ləri üçün ayrıca limit əlavə edildi: `API_RATE_LIMIT_MATRIX_PER_MINUTE` (default 360).
  - Admin üçün əvvəlki 1000/dəq limiti saxlanılıb.

## 2026-02-25 (Private workspace lock hardening)

- Şifrəli kanal/otaq giriş qaydası sərtləşdirildi:
  - manual şifrə daxil edilmədən və ya təsdiqlənmiş sorğu/üzvlük olmadan private workspace kontenti bloklanır.
- Backend guard əlavə olundu (`workspace_access_denied`):
  - mesaj oxuma/yazma,
  - fayl göndərmə,
  - read receipt,
  - voice status/start/join/stop,
  - üzv siyahısı endpoint-lərində private access check tətbiq edildi.
- Frontend görünüş:
  - private və icazəsiz otaqda chat axını blur + kilid overlay ilə göstərilir.
  - otaq klikində private/no-access halında auto-join cəhdi edilmir, birbaşa şifrə/sorğu modalı açılır.
- Test əlavə olundu:
  - `test_private_workspace_messages_require_password_or_approval`.

## 2026-02-25 (Join UX + approval realtime jump)

- Public kanallar üçün qoşulma axını stabilləşdirildi:
  - backend message/file endpoint-ləri Matrix join state çatışmadıqda icazəli workspace üçün auto-join+retry edir.
- Frontend mesaj panelində qoşulmamış, amma giriş hüququ olan otaqlarda mətn yeniləndi:
  - “qoşulma prosesi gedir...” (manual yönləndirmə xətası azaldıldı).
- Realtime bildiriş paneli kliklənən edildi:
  - dəvət və approve bildirişlərində `Keçid` düyməsi əlavə olundu.
  - kliklə birbaşa uyğun kanal/otağa keçid və auto-join cəhdi edilir.

## 2026-02-25 (Join hardening + bundle polling optimization)

- Matrix bildirişləri üçün vahid bundle endpoint istifadəsi aktiv edildi:
  - frontend poll axınında `invites + access requests` tək çağırışla yenilənir.
  - təkrarlanan API çağırışları azaldıldı (429 riski aşağı salındı).
- Private auto-join düzəlişi:
  - `is_member=true` olan private workspace-lər auto-join namizədi kimi emal olunur.
  - approve/invite sonrası “otaq görünür amma qoşulmur” halı yumşaldıldı.
- Composer fallback join düzəlişi:
  - workspace join cəhdində birbaşa `joinWorkspaceRoom(..., force=true)` istifadə olunur.
  - lokal backoff vəziyyətində auto-join bloklanma ehtimalı azaldıldı.
- Yoxlama:
  - `python3 manage.py check` -> OK
  - `python3 manage.py test warehouse.tests.test_api_v1 --keepdb` -> OK (40 test)

## 2026-02-25 (Matrix workspace join 502 hotfix)

- `matrix_synapse.join_room` üçün HTTP status-aware exception əlavə olundu:
  - yeni `MatrixRequestError(status, errcode, detail)`.
- `/api/v1/matrix/workspaces/<id>/join/` endpoint düzəlişi:
  - `403` private join-lərdə backend bir dəfə auto-invite + retry edir.
  - retry sonrası hələ `403` olarsa `409 matrix_join_pending` qaytarılır (502 deyil).
  - `429` halları `matrix_rate_limited`, `404` halları `matrix_room_not_found` kimi qaytarılır.
- `/api/v1/matrix/rooms/join/` endpoint də eyni status-aware mapping aldı (`403/404/429`).
- Nəticə:
  - loglarda təkrarlanan `Bad Gateway: /api/v1/matrix/workspaces/*/join/` halları kəskin azalmalıdır.
  - klient tərəfdə 4xx ilə nəzarətli retry/fallback axını işləyir.

## 2026-02-25 (Session freeze + join flood frontend hotfix)

- `matrix_messages.html` daxilində auto-join filter blokunda syntax xətası düzəldildi:
  - `Boolean(room.is_member) || pendingApproved...`
  - Bu xəta səbəbindən JS axını qırılırdı və UI “Matrix session hələ açılmayıb” vəziyyətində qalırdı.
- Session probe axını sərtləşdirildi:
  - `/api/v1/matrix/session/?ensure=0` və `/api/v1/matrix/bootstrap/` çağırışları `force: true` ilə göndərilir.
  - Lokal 429 backoff session yoxlamasını artıq bloklamır.
- Join flood azaldıldı:
  - otaq üzrə join cooldown (`joinCooldownByRoomId`) əlavə olundu,
  - uğursuz join-dən sonra 8-20 saniyə arası backoff tətbiq olunur,
  - composer auto-join və private auto-join bu cooldown-a hörmət edir.

## 2026-02-25 (Join 429 reduction tuning)

- `autoJoinAccessiblePrivateRooms` daraldıldı:
  - artıq bütün private membership otaqlarına ardıcıl join cəhdi etmir.
  - yalnız aktiv otaq, təsdiqlənmiş sorğu və unread olan otaqlar üçün cəhd edir.
- Auto-join batch limiti azaldıldı: hər poll-da maksimum `4` -> `2` otaq.
- `autoJoinAccessiblePrivateRooms` daxilində uğursuz join-lər üçün də cooldown tətbiq olundu:
  - `rate_limited` -> 25s,
  - `join_pending` -> 12s,
  - digər join xətaları -> 10s.

## 2026-02-25 (Server-side join guard + tests)

- Matrix join endpoint-lərinə server tərəfli anti-flood guard əlavə olundu:
  - `POST /api/v1/matrix/workspaces/<id>/join/`
  - `POST /api/v1/matrix/rooms/join/`
- Eyni user + eyni target üçün qısa müddətdə təkrar join çağırışları bloklanır:
  - yeni kod: `matrix_join_throttled` (HTTP 429)
  - mesaj: “Qoşulma sorğusu emal olunur...”
- Parametr:
  - `MATRIX_JOIN_GUARD_SECONDS` (default `5s`)
- Testlər:
  - `test_matrix_workspace_join_throttled_for_repeated_request`
  - `test_matrix_room_join_throttled_for_repeated_request`
  - Tam paket: `python3 manage.py test warehouse.tests.test_api_v1 --keepdb` -> OK (43 test)

## 2026-02-25 (Private channel access strict + UX flow polish)

- Private kanal girişi sərtləşdirildi:
  - `approved access request` qeydi təkbaşına giriş vermir.
  - Giriş üçün real üzvlük (`MatrixWorkspaceMembership`) və ya düzgün şifrə tələb olunur.
- Yeni test əlavə olundu:
  - `test_private_workspace_join_requires_membership_or_password_even_if_request_approved`
- Şifrə modalı UX:
  - şifrə daxil ediləndə “Şifrə yoxlanılır, gözləyin...” statusu göstərilir.
  - sorğu göndərildikdə daha aydın status: “Təsdiqdən sonra istifadə edə bilərsiniz.”
  - sorğu təsdiqlənəndə toast mesajı: “artıq istifadə edə bilərsiniz.”
- Tam paket:
  - `python3 manage.py test warehouse.tests.test_api_v1 --keepdb` -> OK (44 test)

## 2026-02-25 (Private room prompt bypass fix)

- `matrix_rooms` endpoint düzəldildi: private workspace üçün Matrix-də `joined` görünməsi artıq local giriş icazəsi sayılmır.
  - Yeni davranış: `joined=true` yalnız public otaqda və ya local membership/icazə varsa qaytarılır.
- Private otaq preview-i icazəsiz istifadəçi üçün maskalandı (mesaj preview sızmasının qarşısı alındı).
- Session payload genişləndirildi:
  - `is_super_admin` flag əlavə edildi (`/api/v1/matrix/session/`, `/api/v1/matrix/bootstrap/`).
- Frontend düzəlişləri:
  - `joined` statusu artıq default true kimi götürülmür (`Boolean(item.joined)`),
  - `is_member` artıq `joined`-dən infer edilmir,
  - otaq kartında şifrə (`Şifrə: ...`) yalnız superadmin üçün render olunur.
- Test yeniləmələri:
  - private room list testində `joined=false` gözləntisi,
  - session testində `is_super_admin` yoxlanışı.
- Test nəticəsi:
  - `python manage.py test warehouse.tests.test_api_v1 --keepdb` -> OK (45 test)

## 2026-02-25 (Users panel role UI fix)

- Sağ paneldə istifadəçi kartlarının rol görünüşü yeniləndi:
  - status badge (`aktiv/offline`) ad sətrinə daşındı,
  - rol badge-ləri ayrıca `matrix-user-role-row` içində wrap olur,
  - `select/button` action sətri dar paneldə kəsilmədən görünür.
- Light mode kontrastı düzəldildi:
  - owner/admin/moderator/member badge rəngləri oxunaqlı edildi.
- Dar paneldə adların kəsilməsi üçün ellipsis tətbiq olundu.

## 2026-02-26 (Admin timer import)

- `~/Desktop/timer/index.html` layihəyə köçürüldü:
  - `backend/warehouse/templates/warehouse/admin_timer.html`
- Yeni admin-only səhifə əlavə olundu:
  - URL: `/admin-timer/`
  - view: `admin_timer_page` (yalnız `ROLE_ADMIN` və ya `superuser`)
- Router yeniləndi: `warehouse/urls.py`
- `python manage.py check` -> OK

## 2026-03-05 (Workspace structure cleanup + Calendar frontend canonicalization)

- Layihə qovluq strukturu səliqələndirildi və aktiv/legacy ayrımı tətbiq olundu:
  - `Calendar/` -> `frontend/` (aktiv frontend)
  - `Frontend/` -> `legacy/frontend-vite/`
  - `community-platform/` -> `legacy/community-platform/`
  - `chat_frontends/` -> `legacy/chat_frontends/`
- `frontend` daxilindəki dublikat snapshot (`frontend/Calendar`) və build artefaktları (`.next`, `node_modules`) `archives/cleanup_20260305/` altına daşındı.
- Fullstack infra yeni frontend yoluna uyğunlaşdırıldı:
  - `docker-compose.fullstack.yml` frontend service yolu `./frontend` oldu,
  - frontend runtime Next.js üçün `3000` porta keçirildi,
  - compose frontend env-lərinə `DATABASE_URL`, `AUTH_SECRET`, `APP_TIMEZONE`, optional Telegram vars əlavə olundu.
- Skriptlər yeniləndi:
  - `scripts/full_stack_smoke.sh` artıq `frontend/` üçün build check edir,
  - `scripts/start_fullstack.sh` frontend URL default-u `3000` oldu.
- Root env nümunələri yeniləndi:
  - `.env.fullstack`, `.env.fullstack.example` `FRONTEND_PORT=3000` və yeni frontend env açarları ilə sinxronlaşdırıldı.
- Yeni struktur sənədi əlavə olundu: `PROJECT_STRUCTURE.md`.
- Runbook və roadmap qeydləri yeni strukturla uyğunlaşdırıldı (`FULL_STACK_RUNBOOK.md`, `road.md`).

## 2026-03-05 (Calendar menu scaffold + backend Telegram relay)

- `frontend` üçün modul menyu skeleti əlavə olundu (`frontend/components/module-menu.tsx`):
  - `Calendar` (daxili), `Tədbir əlavə et` (daxili),
  - `Inventory`, `Community`, `CMS` (backend panellərinə link).
- Dashboard səhifəsinə modul menyu inteqrasiyası edildi (`frontend/app/dashboard/page.tsx`).
- Telegram bildiriş axını frontend-dən backend relay modelinə keçirildi:
  - Yeni backend endpoint: `POST /api/v1/integrations/telegram/calendar-event/`
  - Fayllar: `backend/warehouse/api_v1.py`, `backend/warehouse/urls.py`.
- Backend Telegram/env konfiqurasiyası əlavə olundu:
  - `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `TELEGRAM_API_BASE`, `TELEGRAM_TIMEOUT_SECONDS`, `CALENDAR_NOTIFY_TOKEN` (`backend/config/settings.py`).
- Frontend notifier backend endpoint-ə yönləndirildi (`frontend/lib/telegram.ts`):
  - event create/update/delete/move bildirişləri backend üzərindən göndərilir.
- Frontend config/env genişləndirildi:
  - `BACKEND_BASE_URL`, `BACKEND_APP_BASE_URL`, `CALENDAR_NOTIFY_TOKEN`, `CALENDAR_NOTIFY_ON_BOOT`.
- Fullstack compose/env faylları relay modelinə uyğunlaşdırıldı:
  - `docker-compose.fullstack.yml`, `.env.fullstack`, `.env.fullstack.example`.
- Sənədlər yeniləndi:
  - `frontend/docs/api-contract.md`
  - `frontend/docs/mvp-architecture.md`
  - `frontend/docs/smoke-test-checklist.md`
  - `FULL_STACK_RUNBOOK.md`.
- Build zamanı static render warning verən startup notifier çağırışı `app/page.tsx` və `app/login/page.tsx`-dən çıxarıldı.

Yoxlamalar:
- `python3 manage.py check` -> OK
- `npm run build` (`frontend`) -> OK
## 2026-03-18 (Telegram removal + frontend archive + Matrix core reset)

- Aktiv `frontend/` modul axından çıxarıldı və `legacy/team-calendar-frontend/` altına arxivləndi.
- Root runtime backend-only quruluşa keçirildi:
  - `docker-compose.fullstack.yml` içindən `frontend` və `telegram-poller` servisləri silindi,
  - `scripts/start_fullstack.sh` və `scripts/full_stack_smoke.sh` backend-only axına uyğunlaşdırıldı,
  - `.env.fullstack*`, `PROJECT_STRUCTURE.md`, `FULL_STACK_RUNBOOK.md` yeniləndi.
- Telegram runtime tam söküldü:
  - settings env-ləri, URL route-ları, admin/model qeydləri çıxarıldı,
  - `calendar_bot.py`, `run_telegram_poller.py`, Telegram testləri silindi,
  - migration əlavə olundu: `0044_remove_telegram_and_matrix_advanced.py`.
- Matrix core chat sadələşdirildi:
  - `MatrixWorkspaceRoom` plain access code saxlamır,
  - `MatrixWorkspaceRolePolicy`, `MatrixWorkspaceAccessRequest`, `MatrixWorkspaceInvite` model qatından çıxarıldı,
  - list endpoint-dəki auto-join və join fallback/retry branch-ları söküldü,
  - köhnə advanced Matrix template-i sadə core chat UI ilə əvəz olundu.
- Audit deliverable-ları əlavə olundu:
  - `docs/matrix-core-bug-source-map.md`
  - `docs/dead-code-audit.md`

- `./scripts/full_stack_smoke.sh --skip-backend-tests` -> OK

## 2026-03-05 (Telegram webhook bot + quick event flow + event poster)

- Backenddə Telegram bot üçün Python webhook axını əlavə olundu:
  - `POST /api/v1/integrations/telegram/webhook/`
  - secret header yoxlaması (`TELEGRAM_WEBHOOK_SECRET`).
- Telegram status endpoint əlavə olundu:
  - `GET /api/v1/integrations/telegram/status/`.
- Calendar event poster endpoint əlavə olundu:
  - `GET /api/v1/integrations/calendar/events/<event_id>/poster/?token=<CALENDAR_NOTIFY_TOKEN>`
  - PNG çıxışı backenddə Pillow ilə yaradılır.
- Telegram menyu və conversation flow backenddə aktiv edildi (`backend/warehouse/calendar_bot.py`):
  - `➕ Sürətli tədbir` -> tədbir adı + tarix/saat ilə event yaradılır,
  - `📅 Bu gün` -> bugünkü event-lər listi,
  - `🖼 Tədbiri şəkil kimi al` -> event ID ilə poster göndərilməsi.
- Event yaratma üçün backend calendar DB inteqrasiyası əlavə olundu:
  - `CALENDAR_DATABASE_URL`, `CALENDAR_DB_SCHEMA`, `CALENDAR_DEFAULT_TEAM_ID`, `CALENDAR_DEFAULT_USER_ID`.
- Frontend backend API ilə bağlandı:
  - notifier backend relay endpoint-ə yönləndirildi (`frontend/lib/telegram.ts`),
  - dashboard sağ panelinə Telegram status bloku əlavə edildi.
- Config/env genişləndirildi:
  - backend settings: Telegram + calendar integration env-ləri,
  - compose/fullstack/env nümunələri yeniləndi,
  - frontend `.env` və `.env.example` relay modelinə uyğunlaşdırıldı.
- Testlər əlavə olundu:
  - `backend/warehouse/tests/test_telegram_calendar_integration.py`.

Yoxlamalar:
- `python3 manage.py check` -> OK
- `python3 manage.py test warehouse.tests.test_telegram_calendar_integration --keepdb` -> OK (5 test)
- `npm run build` (`frontend`) -> OK
- `./scripts/full_stack_smoke.sh --skip-backend-tests` -> OK

## 2026-03-05 (Telegram account linking + frontend link-code bridge)

- Telegram hesabını calendar user/team ilə persist bağlama axını əlavə olundu:
  - Yeni modellər: `TelegramCalendarLink`, `TelegramLinkCode`
  - Migration: `backend/warehouse/migrations/0043_telegramlinkcode_telegramcalendarlink.py`
- Yeni backend endpoint-lər:
  - `POST /api/v1/integrations/telegram/link-code/` (frontend üçün birdəfəlik link kodu)
  - `GET /api/v1/integrations/telegram/link-status/` (link status sorğusu)
- Telegram bot `/link CODE` komandasını qəbul edir və linki DB-yə yazır:
  - `backend/warehouse/calendar_bot.py`
  - yeni menyu düyməsi: `🔗 Hesabı bağla`
- Sürətli event yaratma linked istifadəçi/team ilə işləyir:
  - fallback `CALENDAR_DEFAULT_*` saxlanıldı, amma linked user olduqda üstünlük verilir.
  - `📅 Bu gün` və poster axını linked team scope ilə işləyir.
- Frontend dashboard Telegram paneli genişləndirildi:
  - link status göstərilir,
  - `Link kodu yarat` düyməsi ilə frontend -> backend təhlükəsiz API bridge quruldu.
  - Yeni fayllar:
    - `frontend/components/telegram-link-card.tsx`
    - `frontend/app/api/integrations/telegram/link-code/route.ts`
- Env/compose yeniləməsi:
  - `TELEGRAM_LINK_CODE_TTL_SECONDS` əlavə edildi (`settings`, `.env*`, compose).
- Testlər genişləndirildi:
  - link-code endpoint token yoxlaması,
  - link status endpoint,
  - webhook `/link CODE` ilə link yaradılması.
# 2026-07-14 — Inventory-only cleanup

- Matrix/Synapse, bütün sosial icma qatları və YeniHub frontend/API tam söküldü.
- `warehouse.0049_remove_social_matrix_profile_layers` və `warehouse.0050_drop_legacy_yenihub_tables` miqrasiyaları məlumatları və schema-nı təmizlədi.
- Compose yalnız PostgreSQL, Redis və Django backend saxlayır.
- Community media və lokal Synapse volume-u geri dönüşsüz silindi.
- Tam test dəsti: 143 test, OK.
