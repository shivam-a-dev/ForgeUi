# ForgeUI Public Beta Deployment Guide (Railway + Vercel + Supabase)

This runbook deploys:
- **Backend (`apps/api`)** → **Railway** (Docker image with Python 3.14, Node 22, Playwright Chromium, and pre-installed Vite template)
- **Frontend (`apps/web`)** → **Vercel** (Next.js 16 App Router)
- **Database, Auth & Storage** → **Supabase** (already provisioned with migrations `001`–`004`)

---

## 1. Push Your Branch to GitHub

Review your local changes first (`git status`), then commit and push to your GitHub repo (`origin`):

```bash
git status
git add .
git commit -m "Prepare ForgeUI Public Beta for Railway + Vercel deployment"
git push origin main
```

---

## 2. Deploy Backend (`apps/api`) on Railway

1. Go to [railway.app](https://railway.app) → **New Project** → **Deploy from GitHub Repo** → select `ForgeUi`.
2. Open the new service → **Settings**:
   - **Root Directory**: `apps/api`
   - Railway automatically detects [apps/api/railway.toml](../apps/api/railway.toml) and [apps/api/Dockerfile](../apps/api/Dockerfile).
   - **Networking** → click **Generate Domain** to get your HTTPS URL (e.g. `https://forgeui-api-production.up.railway.app`).
   - **Memory**: Ensure the service has at least **2 GB RAM** (Chromium + Vite + FastAPI bursts to ~1.2–1.8 GB during visual audits).
3. Open **Variables** and add all required backend environment variables (from your local `apps/api/.env`):

| Variable | Value |
|---|---|
| `ENVIRONMENT` | `production` |
| `FRONTEND_URL` | `https://<your-vercel-app>.vercel.app` *(update after Step 3)* |
| `CORS_ORIGINS` | Optional comma-separated custom domains (e.g. `https://forgeui.dev`) |
| `ADMIN_EMAILS` | `shivamarise68@gmail.com` |
| `SANDBOX_PROVIDER` | `vite` |
| `MAX_REPAIR_ATTEMPTS` | `5` |
| `OPENROUTER_API_KEY` | Your OpenRouter key |
| `NVIDIA_API_KEY` | Your NVIDIA NIM key |
| `GEMINI_API_KEY` | Your Gemini key (used for embeddings) |
| `MISTRAL_API_KEY` | Your Mistral key |
| `GROQ_API_KEY` | Your Groq key (used for Whisper transcription) |
| `OPENAI_API_KEY` | Your OpenAI key (Pro Whisper transcription) |
| `SUPABASE_URL` | Your Supabase project URL |
| `SUPABASE_SECRET_KEY` | Your Supabase secret / service role key |
| `SUPABASE_BUCKET` | `forge-ui-documents` |
| `SUPABASE_DB_URL` | **Supabase Session Pooler** Postgres URL (port `5432`, IPv4-compatible) |

> **Important (`SUPABASE_DB_URL`)**: Direct `db.<ref>.supabase.co` hosts are IPv6-only on newer Supabase projects. Make sure Railway uses the **Session Pooler** connection string (`aws-0-<region>.pooler.supabase.com:5432`) so `psycopg` connects over IPv4 reliably.

4. Wait for the Docker build to finish (~3–5 min on first build), then verify health:
   ```bash
   curl https://<your-railway-domain>/health
   ```
   Expected response:
   ```json
   {"status":"ok","service":"forgeui-api","environment":"production","vite_ready":true}
   ```

---

## 3. Deploy Frontend (`apps/web`) on Vercel

1. Go to [vercel.com/new](https://vercel.com/new) → import `ForgeUi`.
2. Configure Project:
   - **Framework Preset**: `Next.js`
   - **Root Directory**: `apps/web`
   - Vercel automatically reads [apps/web/vercel.json](../apps/web/vercel.json) (`npm install --no-audit --no-fund`).
3. Add **Environment Variables**:

| Variable | Value |
|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | Your Supabase project URL |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Your Supabase anon/publishable key |
| `NEXT_PUBLIC_API_ORIGIN` | `https://<your-railway-domain>` *(no trailing slash, no `/api/v1`)* |

4. Click **Deploy**.
5. Once Vercel gives you `https://<your-vercel-app>.vercel.app`, go back to **Railway → Variables** and set `FRONTEND_URL=https://<your-vercel-app>.vercel.app` (Railway will redeploy automatically).

---

## 4. Update Supabase Auth Redirect URLs

In **Supabase Dashboard → Authentication → URL Configuration**:
1. Set **Site URL** to:
   `https://<your-vercel-app>.vercel.app`
2. Add to **Redirect URLs**:
   - `https://<your-vercel-app>.vercel.app/auth/callback`
   - `https://*.vercel.app/auth/callback` *(optional, for preview deploys)*
   - `http://localhost:3000/auth/callback` *(keep for local dev)*

*(If you use Google / GitHub OAuth, their redirect URIs point to `https://<your-project-ref>.supabase.co/auth/v1/callback`, so those already work across both localhost and Vercel without changing Google/GitHub Console settings!)*

---

## 5. Post-Deploy Smoke Test Checklist

1. **API Health**: `GET https://<railway>/health` returns `"status": "ok"` and `"vite_ready": true`.
2. **Product Page**: `https://<vercel>/` loads with smooth scroll animations and zero console errors.
3. **Authentication**: Sign in at `/login` via Google, GitHub, or Magic Link → redirects cleanly to `/studio`.
4. **Live Build & Preview**: Create a new project → run a prompt → confirm SSE streaming progresses smoothly, Playwright screenshot completes, and live Vite preview iframe renders inside the canvas.
5. **Beta Quota & Pro Access**: Confirm standard accounts see `Beta · 3/3 left` → `2/3 left` after a successful build, and Admin (`shivamarise68@gmail.com`) sees `Pro · Unlimited` + the **Pro Access** manager in the bottom-left account menu.
