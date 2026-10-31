# ScamCheck Belagavi — web console

React 18 + TypeScript + Vite 6 + Tailwind v4. Every screen calls the FastAPI backend (`/api/v1`); nothing is mocked.

```bash
npm install
npm run dev      # http://localhost:5173/app/  (backend must run on :8000)
npm run build    # type-checks, then writes ../backend/app/web_dist/
```

FastAPI serves `backend/app/web_dist` at `/app/`. Commit the build output after `npm run build` so the app runs without Node.

Layout: `src/lib` (API client, auth, router, hooks) · `src/components` (shell, UI kit, result card) ·
`src/pages/public` (citizen pages) · `src/pages/staff` (investigation console).
