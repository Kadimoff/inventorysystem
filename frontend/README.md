# Innovation Hub tələbə portalı

Next.js 16 və TypeScript ilə hazırlanmış istifadəçi frontendidir. Operator/admin ekranları bu tətbiqdə yoxdur; onlar Django backend-də yalnız root/staff hesabları üçün saxlanılır.

## Lokal işə salma

```bash
cp .env.example .env.local
npm install
npm run dev
```

Default ünvanlar:

- Portal: `http://localhost:3000`
- API: `http://localhost:7777/api/v2`

Production yoxlamaları:

```bash
npm run typecheck
npm run lint
npm run build
npm start
```

`npm start` standalone build üçün tələb olunan `.next/static` və `public`
asset-lərini avtomatik doğru yerə kopyalayır.

Access JWT yalnız yaddaşda saxlanır. Rotasiya olunan refresh JWT `HttpOnly` cookie-dədir; refresh/logout çağırışları double-submit CSRF tokeni tələb edir.
