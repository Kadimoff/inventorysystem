# Sessiyanı davam etdirmək üçün qeyd

Yazılıb: 2026-12-16. Branch: `feat/student-portal-v2`. Remote: `inventory` (`https://github.com/Kadimoff/inventorysystem.git`).

Yeni sessiyada Claude-a belə yazmaq kifayətdir: **"SESSION_RESUME.md-ni oxu və qaldığımız yerdən davam et"**.

## 1. Harada qaldıq

Sahib davamlı inkişaf üçün cron istəmişdi. Backlog `docs/plans/continuous-backlog.md`-dədir.

| # | İş | Status |
|---|---|---|
| 1 | Portal API-də N+1 | ✅ `8981b47` |
| 2 | Inbox: gözləmə müddəti və "çox gözləyənlər" növbəsi | ✅ `0be28f6` |
| 3 | Müraciətin PDF qəbzi (portal + operator) | ✅ `07eaff8` |
| 4 | Müraciətlərin ixracı | ✅ (CSV artıq var idi, süzgəclərə tabedir) |
| 5 | "Mənə təyin olunanlar" | ✅ `0be28f6` |
| 6 | 28 səhifədə axe (a11y) testi | ✅ `51aa1f0` |
| 7 | Firefox və mobil E2E | ✅ `baf97e6` |
| 8 | v2 auth təhlükəsizlik auditi | ✅ `0208c14` |
| 9 | **Frontend xəta halları, 404/500 səhifələri** | 🔄 **yarımçıq** |
| 10 | Operator dashboard-da sorğu sayı (N+1) | ⏳ |

Bütün commit-lər, o cümlədən 9-cu işin 1-ci hissəsi, sahibin istəyi ilə push olunub (2026-12-16).

## 2. 9-cu işin 1-ci hissəsi (commit və push olunub)

`tsc` və `eslint` təmizdir. Production build və vizual yoxlama **hələ edilməyib**:

- `frontend/src/lib/api.ts`
  - Server əlçatmaz olanda (`fetch` atanda) brauzerin "Failed to fetch" mətni əvəzinə Azərbaycanca mesaj çıxır, kod `network_error`. Sabit `NETWORK_ERROR` ixrac olunur.
  - API öz mesajını qaytarmayanda status koduna görə mətn: 5xx, 404, 403.
  - `downloadFile` də şəbəkə xətasını tutur və serverin JSON xəta mesajını göstərir (məsələn, qaralama üçün qəbz).
- `frontend/src/components/status.tsx`
  - `PageError`-a `onRetry` əlavə olunub ("Yenidən cəhd et" düyməsi).
  - Şəbəkə xətasında başlıq "Bağlantı yoxdur" olur və `WifiOff` ikonu çıxır.
  - `.page-error` class-ı əlavə olunub, amma onun CSS qaydası hələ yazılmayıb.
- 16 səhifə və komponent: `<PageError error={x.error} />` əvəzinə `<PageError error={x.error} onRetry={() => void x.refetch()} />`. Fayllar `frontend/src/app/page.tsx`, `frontend/src/components/public-list.tsx` və `frontend/src/app/portal/` altındakı 14 səhifədir. Tam siyahını `git status` göstərir.
- `docs/plans/continuous-backlog.md`: 9-cu sətir 🔄.

Sahib bir dəfə bu dəyişikliyi edən tool çağırışını rədd etmişdi. Sonra isə "son versiyanı GitHub-a push la" dedi və dəyişikliklər push olundu.

### 9-cu işdən qalanlar

1. `frontend/src/app/not-found.tsx`: Azərbaycanca 404, dizayn sistemində (`PublicHeader`, `<main id="main">`, `PageHead`, `Band`, `PublicFooter`). Hazırda Next.js-in ingiliscə 404-ü çıxır və `<main>` olmadığı üçün axe pozuntu verir.
2. `frontend/src/app/error.tsx` və `global-error.tsx`: render xətası üçün səhifə, `reset()` ilə yenidən cəhd.
3. Lazım olsa `frontend/src/app/portal/error.tsx`, portal qabığının içində.
4. `.page-error` üçün CSS: düymə ilə mətn arasında boşluq.
5. `frontend/e2e/accessibility.spec.ts`-ə 404 route-u əlavə et.
6. `npx tsc --noEmit`, `npm run lint`, `rebuild_prod.sh`, sonra vizual yoxlama: backend söndürülü vaxt portal və public səhifə, bir də 404.
7. Commit, push, backlog-da ✅ və Jurnal.

Dizayn qaydaları `frontend/DESIGN.md`-dədir:
- iki mürəkkəb: indigo və madder; saffron yalnız "sizin növbəniz" üçün;
- künclər 2px;
- eyebrow/kicker yazıları yoxdur;
- hər yerdə Azərbaycanca mətn.

## 3. Serverlərin vəziyyəti

| Xidmət | Port | Vəziyyət |
|---|---|---|
| PostgreSQL (docker `inventory-pg`) | 55441 | işləyir |
| Frontend, Next.js production standalone | 3000 | işləyir, `keep_frontend_prod.sh` nəzarətindədir |
| Backend, Django runserver | 8000 | **söndürülüb**: sistemdə yaddaş kritik dərəcədə azaldığı üçün Claude Code onu dayandırıb |

Backend-i işə salmaq:

```bash
cd backend && set -a && . ./.env.local; set +a
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

Frontend-i yenidən build etmək üçün olan skript scratchpad-dadır (`/tmp/claude-1000/s/983476328907/scratchpad/rebuild_prod.sh`). Scratchpad silinə bilər, ona görə məzmunu belədir:

```bash
#!/usr/bin/env bash
# rebuild_prod.sh: supervisor-u və serveri dayandırır, build edir, yenidən başladır
S=/tmp/claude-1000/s/983476328907/scratchpad
for pid in $(pgrep -f keep_frontend_prod.sh); do kill "$pid"; done
for pid in $(pgrep -f "standalone/server.js|start-standalone.mjs"); do kill "$pid"; done
sleep 2
cd /home/k4/Desktop/ASOIU/inventory_system_V2/inventory_system_V1.9/frontend || exit 1
export NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v2 API_INTERNAL_URL=http://localhost:8000/api/v2
if timeout 580 npx next build > "$S/build.log" 2>&1; then echo "build ok"; else echo "build FAILED"; tail -30 "$S/build.log"; fi
setsid nohup bash "$S/keep_frontend_prod.sh" > /dev/null 2>&1 < /dev/null &
sleep 6
curl -s -o /dev/null -w "frontend %{http_code}\n" --max-time 30 http://localhost:3000/
```

```bash
#!/usr/bin/env bash
# keep_frontend_prod.sh: production Next.js-i 127.0.0.1:3000-də ayaqda saxlayır
cd /home/k4/Desktop/ASOIU/inventory_system_V2/inventory_system_V1.9/frontend || exit 1
export NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v2
export API_INTERNAL_URL=http://localhost:8000/api/v2
export HOSTNAME=127.0.0.1 PORT=3000 NODE_ENV=production
while true; do
  if ! ss -ltn 2>/dev/null | grep -q '127.0.0.1:3000 '; then
    node scripts/start-standalone.mjs >> /tmp/claude-1000/s/983476328907/scratchpad/frontend.log 2>&1
  fi
  sleep 5
done
```

## 4. Cron

Cron `20d14d3a` (`13,33,53 * * * *`) yalnız bu sessiyada yaşayır və sessiya bağlananda yox olur. Bu sessiyanın sonunda sahib işi dayandırmışdı, ona görə cron mesajlarına əsasən iş görülmürdü. Yeni sessiyada cron yalnız sahib yenidən istəsə qurulmalıdır.

## 5. Əmrlər

- Backend testləri (eyni anda iki run işlətmə):
  `cd backend && set -a && . ./.env.local; set +a; .venv/bin/python manage.py test warehouse --parallel 2 --noinput`
  Son nəticə: 283/283 OK.
- `manage.py check`, `makemigrations --check`.
- E2E (backend və frontend ayaqda olmalıdır; run gedərkən backend kodunu redaktə etmə):
  `cd frontend && QA_PORTAL_URL=http://localhost:3000 QA_BACKEND_URL=http://localhost:8000 npx playwright test --project=chromium-desktop --reporter=line --workers=1`
  - Digər layihələr: `firefox-desktop` (`@cross-browser`) və `chromium-mobile` (`@mobile`).
  - Run-dan sonra: `manage.py purge_e2e_data --apply`.
- QA tələbəsi: `qa.approved@example.com` / `QA-Student-2026!Secure`. Operator girişi `/admin/login/` ünvanındadır.

## 6. Daimi qaydalar

- PostgreSQL tələb olunur; SQLite dəstəklənmir. Stok mutasiyaları yalnız service layer-də, transaction və row lock ilə edilir.
- Commit etmə: `backend/.env.local`, `.env.fullstack`, `.env.local.bak-*`, `private_media/`, `frontend/next-env.d.ts`.
- Sahib istəmədən `media/`, `logs/`, `tmp_imports/`, `backups/`-a toxunma.
- Push yalnız `inventory feat/student-portal-v2`-yə. `main`-ə və `origin`-ə toxunma.
- Dev bazada `seed_qa_audit` işlətmə: QA şifrələrini sıfırlayır.
- Dev məlumatı silməzdən əvvəl baza backup-ı götür.
- Hər commit `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` ilə bitir.
- Eyni anda yalnız bir headless brauzer işlət.
- Öz əmr sətrində olan pattern-lə `pkill -f` / `pgrep -f` işlətmə.
- Qeydlər:
  - Obsidian: `ASOIU Inventory/10 Status/Inventar — Sessiya jurnalı.md`;
  - handoff: `backend/CODEX_HANDOFF.md` §13 (6–8-ci işlər üçün yazılıb).
