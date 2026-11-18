# Imboni frontend

Next.js 16 · React 19 · TypeScript · Tailwind CSS 4. See `docs/architecture/decisions/0010-frontend-and-offline.md`.

```powershell
npm install
npm run dev          # http://localhost:3000 (proxies /api and /admin to Django on :8000)
npm run build        # production build (type-checks)
npx eslint src       # lint
```

Set `IMBONI_BACKEND_URL` if Django is not on `http://127.0.0.1:8000`.

## Structure

- `src/app/(staff)/…`: staff screens (dashboard adapts to the user's level)
- `src/app/portal/…`: resident self-service portal (offline-capable submissions)
- `src/lib/api.ts`: API client (CSRF, purpose header, errors)
- `src/lib/session.tsx`: signed-in user, capabilities, declared purpose
- `src/lib/outbox.ts`: IndexedDB offline outbox
- `public/sw.js`: service worker (app shell only, never API data)
