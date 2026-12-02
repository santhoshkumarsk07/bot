# Deploying AlgoDesk

The app is two parts with different hosting needs:

- **Frontend** (`frontend/`) — a static Vite/React SPA + installable PWA. Perfect for **Vercel**.
- **Backend** (`backend/`) — a stateful FastAPI service (SQLite file, APScheduler jobs,
  encrypted credential vault, long-lived process). **This does not fit Vercel's
  serverless model** — host it on a persistent runtime (Render, Railway, Fly.io,
  a VM, etc.). Vercel's Python functions are stateless and reset between calls, so
  the scheduler and SQLite would not survive.

> I can't run the deploy from here (it needs your Vercel login and network access
> this sandbox blocks). Everything below is ready for you to run.

## 1. Frontend → Vercel

The repo is already configured: `frontend/vercel.json` (SPA rewrites + PWA headers)
and a configurable API base.

**Via the Vercel dashboard**
1. New Project → import this repo.
2. Set **Root Directory** = `frontend` (Framework auto-detects as Vite).
3. Add an Environment Variable: `VITE_API_BASE` = your deployed backend URL
   (e.g. `https://algodesk-api.onrender.com`). Leave empty only if the backend is
   reverse-proxied under the same domain at `/api`.
4. Deploy.

**Via the CLI**
```bash
npm i -g vercel
cd frontend
vercel            # first run links/creates the project
# set the backend URL, then deploy to production:
vercel env add VITE_API_BASE production   # paste your backend URL
vercel --prod
```

## 2. Backend → a persistent host (example: Render)

1. New Web Service from `backend/`.
2. Build: `pip install -r requirements.txt`  (generate with
   `pip freeze > requirements.txt` if not present).
3. Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. Environment variables (see `backend/.env.example`):
   - `SECRET_KEY` — long random string.
   - `DATABASE_URL` — a **Postgres** URL for persistence
     (`postgresql+psycopg://…`); SQLite on ephemeral disks is wiped on redeploy.
   - `CORS_ORIGINS` — your Vercel URL, e.g. `https://algodesk.vercel.app`.
   - Optional: `ANTHROPIC_API_KEY`, `TELEGRAM_*`, `USE_REAL_DATA`, and (only when
     you are ready to go live) `ALLOW_LIVE_TRADING=true` + Dhan credentials.
5. Run migrations once against Postgres: `alembic upgrade head`, then
   `python -m app.seed` for the demo account (optional).

Point the frontend's `VITE_API_BASE` at this service and redeploy the frontend.

## 3. Installable app (PWA)

The frontend ships a web manifest (`public/manifest.webmanifest`), icons
(`public/icon.svg`, `icon-maskable.svg`) and a service worker (`public/sw.js`,
registered in production only). Once served over HTTPS (Vercel is HTTPS by
default), browsers offer **Install / Add to Home Screen** — it then launches
standalone like a native app, with an offline app shell.

Note: a few browsers prefer PNG install icons. If the install button doesn't
appear, add `icon-192.png` and `icon-512.png` to `public/` and list them in the
manifest; the SVG icons work for most current Chrome/Edge/Android installs.
