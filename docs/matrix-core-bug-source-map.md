# Matrix Core Bug Source Map

Tarix: 2026-03-18

## 1. `matrix_rooms` auto-join side effect
- Səbəb: list endpoint bütün public workspace-lər üçün `join_room(...)` çağırırdı.
- Trigger: sadə room list refresh və ya frontend poll.
- Nəticə: görünməyən join, membership state qarışıqlığı, join flood.
- Fix qərarı: list endpoint read-only edildi; explicit join yalnız `/workspaces/<id>/join/`.
- Silinən branch: `matrix_rooms` içindəki public workspace auto-join dövrəsi.

## 2. Private join fallback retry
- Səbəb: `matrix_workspace_join` 403 aldıqda invite+retry branch-ına düşürdü.
- Trigger: private join zamanı yanlış state və ya gecikmiş Synapse tərəfi.
- Nəticə: loop hissi, nondeterministic join cavabı, 409/429 qarışıqlığı.
- Fix qərarı: fallback invite/retry tam söküldü; düzgün code yoxdursa birbaşa 403.
- Silinən branch: `Workspace join fallback` invite/retry bloku.

## 3. Message axınında implicit re-join
- Səbəb: `matrix_room_messages` GET/POST Matrix xətasında `_try_join_workspace_room_if_allowed(...)` ilə təkrar join edirdi.
- Trigger: message fetch/send zamanı server-side error və ya room mismatch.
- Nəticə: gizli yan təsir, debug çətinliyi, təkrar join cəhdləri.
- Fix qərarı: message endpoint retry/auto-join etmədən xətanı qaytarır.
- Silinən branch: GET və POST hissəsində `_try_join_workspace_room_if_allowed`.

## 4. Joined state ilə membership mismatch
- Səbəb: Matrix joined state local membership-dən güclü sayılırdı.
- Trigger: Matrix-də joined görünən, amma app-level membership olmayan istifadəçi.
- Nəticə: private/public workspace state uyğunsuzluğu.
- Fix qərarı: UI və access qərarları lokal membership/creator/admin qaydası ilə verilir.
- Silinən branch: public joined state-dən membership auto-yazılması.

## 5. Plain text access code saxlanması
- Səbəb: `MatrixWorkspaceRoom.access_code_plain` həm DB-də saxlanılır, həm response-larda göstərilirdi.
- Trigger: workspace create/update/list response.
- Nəticə: təhlükəsizlik riski və yanlış UI asılılığı.
- Fix qərarı: yalnız `access_code_hash` saxlanılır; plain code heç yerdə qaytarılmır.
- Silinən branch: `access_code_plain` model sahəsi və onun response istifadələri.

## 6. Advanced feature coupling
- Səbəb: invites, access requests, voice, mentor calls, files, presence eyni template və API axınına sıx bağlı idi.
- Trigger: `messages/` UI yüklənməsi.
- Nəticə: bir feature qırıldıqda bütün chat panelinin qeyri-sabit olması.
- Fix qərarı: template core chat UI ilə əvəz olundu; advanced endpoint-lər route-dan çıxarıldı.
- Silinən branch: köhnə `matrix_messages.html` daxilində advanced endpoint çağırışları.
