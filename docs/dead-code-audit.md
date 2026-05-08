# Dead Code Audit

Tarix: 2026-03-18

## `safe_remove_now`
- `backend/warehouse/calendar_bot.py`
  Niyə: Telegram runtime tam söküldü, route və model qalmadı.
  Cleanup mərhələsi: bu sessiyada silindi.
  Risk: low
- `backend/warehouse/management/commands/run_telegram_poller.py`
  Niyə: Telegram poller servisi və compose asılılığı qaldırıldı.
  Cleanup mərhələsi: bu sessiyada silindi.
  Risk: low
- `backend/warehouse/tests/test_telegram_calendar_integration.py`
  Niyə: artıq mövcud olmayan Telegram contract-ı test edirdi.
  Cleanup mərhələsi: bu sessiyada silindi.
  Risk: low

## `remove_with_telegram_cleanup`
- `backend/warehouse/api_v1.py`
  Simvol: `calendar_telegram_notify`, `telegram_integration_status`, `telegram_link_code`, `telegram_link_status`, `telegram_webhook`, `calendar_event_poster`
  Niyə: route-dan çıxarılan Telegram API branch-ları idi.
  Cleanup mərhələsi: bu sessiyada silindi.
  Risk: low
- `backend/warehouse/models.py`
  Simvol: `TelegramCalendarLink`, `TelegramLinkCode`
  Niyə: Telegram link/runtime modeli artıq istifadə olunmur.
  Cleanup mərhələsi: bu sessiyada migration ilə silindi.
  Risk: medium

## `remove_with_matrix_core_cleanup`
- `backend/warehouse/api_v1.py`
  Simvol: `matrix_workspace_access_requests`, `matrix_workspace_access_request_decision`, `matrix_my_access_requests`, `matrix_notifications`, `matrix_workspace_invite_create`, `matrix_my_invites`, `matrix_invite_decision`
  Niyə: route-u olmayan advanced Matrix handler-lərdir.
  Cleanup mərhələsi: növbəti backend cleanup pass.
  Risk: low
- `backend/warehouse/api_v1.py`
  Simvol: `matrix_presence`, `matrix_room_create`, `matrix_room_join`, `matrix_room_read`, `matrix_room_files`, `matrix_room_voice`, `matrix_room_voice_join`, `matrix_room_voice_stop`, `matrix_mentor_calls`, `matrix_mentor_call_create`
  Niyə: current route contract-dan çıxarılıb, yalnız dead branch kimi qalıb.
  Cleanup mərhələsi: növbəti Matrix core pruning pass.
  Risk: medium
- `backend/warehouse/api_v1.py`
  Simvol: `_invite_user_to_workspace_matrix`, `_serialize_workspace_access_request`, `_serialize_workspace_invite`
  Niyə: yalnız çıxarılmış advanced flow-lar üçün istifadə olunur.
  Cleanup mərhələsi: növbəti Matrix core pruning pass.
  Risk: low

## `keep_as_legacy`
- `legacy/team-calendar-frontend/`
  Niyə: aktiv runtime-dan çıxarılıb, amma gələcək istinad və ya re-build üçün saxlanılır.
  Cleanup mərhələsi: arxiv.
  Risk: low
- `history.md`
  Niyə: köhnə frontend və Telegram rollout tarixçəsi audit məqsədi ilə saxlanılır.
  Cleanup mərhələsi: saxlanılır.
  Risk: low
