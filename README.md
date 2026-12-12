<div align="center">

<img src="docs/assets/hero-banner-ai.jpg" alt="ForgeUI — Autonomous Multi-Agent React Prototype & UI Engineering Platform" width="100%" />

<br /><br />

<img src="docs/assets/logo.svg" alt="ForgeUI Logo" width="72" height="72" />

# ForgeUI

**Autonomous Multi-Agent React Prototype & UI Engineering Platform**  
*Plan rich multi-page architectures, generate brand-tailored SVG marks & AI visuals, write and surgically refine TypeScript + Tailwind apps with an autonomous ReAct Builder Agent, verify every route in live Chromium, and export runnable ZIPs or standalone HTML.*

<p>
  <img src="https://img.shields.io/badge/LangGraph-Hybrid_ReAct_%2B_DAG-6366F1?style=for-the-badge&logo=langchain&logoColor=white" alt="LangGraph" />
  <img src="https://img.shields.io/badge/Gemini_4_%2B_3.8_Flash-Google_AI_Studio-4285F4?style=for-the-badge&logo=google&logoColor=white" alt="Gemini" />
  <img src="https://img.shields.io/badge/Next.js_16-App_Router-090B10?style=for-the-badge&logo=nextdotjs&logoColor=white" alt="Next.js" />
  <img src="https://img.shields.io/badge/FastAPI-Python_3.11+-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Vite_%2B_tsc-Compiler_Gate-646CFF?style=for-the-badge&logo=vite&logoColor=white" alt="Vite" />
  <img src="https://img.shields.io/badge/Playwright-Visual_%26_Motion_QA-10B981?style=for-the-badge&logo=playwright&logoColor=white" alt="Playwright" />
  <img src="https://img.shields.io/badge/Supabase-Auth%2C_Realtime_%26_CDN-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white" alt="Supabase" />
</p>

<p>
  <a href="#-why-forgeui">Features</a> •
  <a href="#-hybrid-self-healing-pipeline">Pipeline</a> •
  <a href="#-token--concurrency-engineering">Token &amp; Concurrency</a> •
  <a href="#-evaluation--benchmarks">Benchmarks</a> •
  <a href="#-architecture">Architecture</a> •
  <a href="#-quick-start">Quick Start</a> •
  <a href="#-deployment">Deployment</a>
</p>

</div>

---

## ⚡ Why ForgeUI?

Most AI UI generators stop after emitting raw JSX — leaving TypeScript prop mismatches, broken images, repetitive template logos, wiped-out dashboards on follow-ups, or lost progress if a build fails mid-run. **ForgeUI treats UI generation as a closed-loop engineering system**: specialist LangGraph planners design the full multi-page blueprint, an autonomous **ReAct Builder Agent** writes and surgically patches code behind a real `tsc --noEmit` + Vite compiler gate, and an adversarial **Playwright + Vision Critic** inspects live desktop & mobile routes before handing the prototype to you.

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>🤖 Autonomous ReAct Builder Agent &amp; Durable Stage-Cursor Resume</h3>
      <p>
        Instead of blind whole-file rewrites, <code>builder_agent</code> operates with real IDE tools (<code>write_files</code>, whitespace-tolerant surgical <code>edit_file</code>, <code>read_file</code>, <code>grep_search</code>, <code>build_preview</code>, <code>inspect_preview</code>, <code>inspect_reference_url</code>, <code>generate_images</code>). Every run persists a durable stage cursor (<code>last_completed_stage</code> + <code>failed_node</code>), so retries or stops resume from the exact failed stage without wiping completed blueprints or brand assets.
      </p>
    </td>
    <td width="50%" valign="top">
      <h3>🖼️ Brand-Driven SVG Logos &amp; Parallel AI Visual Engine</h3>
      <p>
        Generates bespoke vector SVG brand marks via <strong>Gemini 3.8 Flash</strong> driven directly by Brand Name, App Summary, Theme Palette, and optional user instructions (zero cliché templates, strict XML/bounds sanitization, deterministic inversion-class healing) concurrently with <strong>Nano Banana 2</strong> (<code>gemini-3.1-flash-image</code>) editorial imagery and 4 studio portrait avatars hosted on Supabase Storage.
      </p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>🎬 Interactive Browser Controller &amp; GSAP Scroll Choreography</h3>
      <p>
        Paste any public webpage URL and the agent drives live Chromium via batched interactive actions (<code>scroll</code>, <code>click</code>, <code>hover</code>, <code>fill</code>, <code>press</code>, <code>eval_js</code>, <code>screenshot</code>) to extract live DOM tokens and typed <code>MotionIR</code>, then composes <code>GSAP ScrollTrigger</code> + <code>Lenis</code> primitives verified across <code>0% → 50% → 100%</code> scroll sweeps.
      </p>
    </td>
    <td width="50%" valign="top">
      <h3>👁️ Adversarial Multi-Route Visual Critic &amp; Realtime Collaboration</h3>
      <p>
        Headless Chromium audits desktop (<code>1280×800</code>) and mobile (<code>375×812</code>) viewports with <code>axe-core</code>, pixel-sampled WCAG 2.1 AA contrast checks, and scoped follow-up route targeting (<code>affected_files</code>) looping surgically back into <code>builder_agent</code>. Includes instant <code>$0</code> version restore, public shareable preview links, <strong>Supabase Realtime collaborator presence</strong>, 1-click <strong>Runnable ZIP + Standalone HTML Export</strong>, and full <strong>GitHub Sync</strong> (OAuth, repo creation, SHA-1 diff &amp; atomic push).
      </p>
    </td>
  </tr>
</table>

<br />

<div align="center">
  <img src="docs/assets/hero-banner.png" alt="ForgeUI Studio Workspace & Live Agent Timeline" width="100%" />
  <sub><i>ForgeUI Tactile Midnight Studio — split-pane agent timeline with GitHub-flavored Markdown chat, live Vite preview, Realtime collaborator presence, and Playwright Visual Critic verification.</i></sub>
</div>

---

## 🔄 Hybrid Self-Healing Pipeline

<div align="center">
  <img src="docs/assets/self-healing-pipeline.png" alt="ForgeUI Self-Healing Generation & Visual Verification Loop" width="100%" />
</div>

<details>
<summary><strong>View Full LangGraph Hybrid State Machine Diagram</strong></summary>

```mermaid
flowchart LR
    Start([Prompt / URL / Screenshot / Voice]) --> Guardrail[guardrail · Safety & Fast Follow-Up Allow]
    Guardrail --> Clarify[clarify / clarify_input · Durable Stage-Cursor Router]
    Clarify -->|Fresh Build| Planner[planner -> parallel workers $0 Nemotron -> synthesize]
    Clarify -->|Resume assets_ready / Follow-Up Patch| Builder[builder_agent · ReAct Tools + tsc/Vite Gate + Live Browser]
    Clarify -->|Resume built / failed render_ui| Render[render_ui · Isolated Multi-Route Playwright + axe-core + WCAG]
    Planner --> Logo[generate_logo · Brand-Driven SVG + Parallel Nano Banana 2 Assets]
    Logo --> Builder
    Builder --> Render
    Render --> Critic[visual_critic · Contact Sheet + Scoped Route Audit + Vision Review]
    Critic -->|Approved / Cap| Summary([summary -> Persist vN + Usage Telemetry + Stage Cursor])
    Critic -->|Compile / Visual / Contrast Defect| Builder
```

</details>

---

## ⚙️ Token & Concurrency Engineering

ForgeUI is engineered to keep multi-turn generation fast, affordable, and safe under concurrent users:

| Capability | Implementation | Impact |
|---|---|---|
| **Repo Map + Selective Reads** | Compact export/line-count Repo Map on follow-ups + duplicate `read_file` deduplication | Avoids dumping whole repos into every turn |
| **Surgical Diffs + Fuzzy Fallback** | Whitespace-tolerant `edit_file` returning closest 10-line snippet inline on miss | Eliminates whole-file rewrites and extra `read_file` retries |
| **Smart Compiler Error Dedup** | Groups cascading TypeScript errors by code before feeding back to `builder_agent` | Cuts build-error context bloat by 30–50% |
| **Strict Static Prompt Prefix** | Byte-identical system prompt + tool schemas with per-turn `usage_stats` telemetry persisted to Supabase | Achieves 65–90%+ cached input token reuse on multi-turn runs |
| **Free Worker Tier** | Parallel architecture workers & utility routing run on `$0` `nvidia/nemotron-3.5-lightning-30b-a3b` | Reserves Paid Gemini strictly for design, codegen, logos & vision QA |
| **Multi-User Isolation** | Per-project `output/<safe_pid>` cleanup, `PLAYWRIGHT_MAX_CONCURRENCY` slot guard, cooperative `cancel_event`, and atomic rollback on fatal follow-up errors | Prevents cross-user file races, Chromium OOMs, and broken working apps |

---

## 📊 Evaluation & Benchmarks

ForgeUI ships with a 4-tier automated evaluation harness (`apps/api/evals/`). Full methodology, datasets, and before/after regression comparisons are documented in **[docs/EVALUATION.md](docs/EVALUATION.md)**.

| Benchmark Tier | Suite | Headline Result |
|---|---|---|
| **Tier 1A — Guardrail** | 24 adversarial & domain prompts | **100.0%** accuracy · **100%** F1 · **0.0%** FPR · `818ms` p50 |
| **Tier 1B — Semantic Router** | 12 multi-turn follow-up & pivot prompts | **91.7%** accuracy (**+25.0 pts** lift after router scaffold-pivot fix) |
| **Tier 2 — Compiler Healer** | 10 real production failure regressions (`$0`) | **30.0% → 100.0%** compile pass (**+70.0 pts**) · `136ms` mean heal |
| **Tier 3 — 5-App E2E Golden** | 5 diverse greenfield apps in live Chromium | **100%** Pass@1 Vite compile · **0** runtime errors · **0** mobile overflow · **0** critical axe violations · Vision Critic **7.47 → 8.20/10** |

```bash
# Run offline deterministic compiler/healer regression benchmark ($0)
cd apps/api && uv run python -m evals.run_evals --tier healer

# Run guardrail & router benchmarks
cd apps/api && uv run python -m evals.run_evals --tier guardrail --tier router

# Compare two saved eval runs for regressions
cd apps/api && uv run python -m evals.compare_runs evals/results/<baseline>.json evals/results/<candidate>.json
```

---

## 🏗 Architecture

```text
ForgeUi/
├── Makefile                        # Unified dev, install, build, clean & reset orchestrator
├── package.json                    # Root workspace scripts (concurrently)
├── docs/
│   ├── DEPLOYMENT.md               # Railway (API) + Vercel (Web) production deployment guide
│   ├── EVALUATION.md               # 4-tier evaluation framework & live benchmark report
│   └── assets/                     # Studio banners, logo & pipeline graphics
└── apps/
    ├── api/                        # Python 3.11+ FastAPI + LangGraph Backend (:8000)
    │   ├── main.py                 # FastAPI entrypoint, /health & CORS setup
    │   ├── config.py               # Typed Pydantic Settings (.env loader)
    │   ├── models.py               # Direct Google AI Studio (Gemini 4 / 3.8 Flash) + NVIDIA NIM stack
    │   ├── graph.py                # Hybrid LangGraph workflow & AsyncPostgresSaver checkpointer
    │   ├── schemas.py              # ForgeState (with durable stage cursor), MotionIR & output schemas
    │   ├── api/routes/             # auth, generate, github (OAuth & repo sync), project, share (invites, links & export), vite_preview
    │   ├── nodes/                  # guardrail, clarify, planner, worker, synthesize, logo, builder_agent, render, critic, summary
    │   ├── renderer/               # Playwright BrowserAgent, Scoped QA Agent, browser_guard semaphore & Vite sandbox
    │   ├── services/               # run_manager, github_service, export_service, compiler_gate, image_service, logo_service, url_reference, ast_validator, vite_builder
    │   ├── evals/                  # 4-tier automated evaluation harness & saved benchmark runs
    │   ├── vite_template/          # Warm Vite + React + Tailwind + GSAP + Lenis + motion-primitives.tsx
    │   ├── Dockerfile              # Production container (Python + Node 22 + Playwright Chromium)
    │   └── railway.toml            # Railway deployment config
    └── web/                        # Next.js 16 App Router Frontend (:3000)
        ├── app/                    # Product landing page, auth, studio workspace, preview & /share/[token] routes
        ├── components/             # Marketing showcase, Chat (react-markdown + GFM), CollaboratorAvatars, ShareExportModal, GitHubSyncPanel, PreviewToolbar
        ├── hooks/                  # Streaming SSE, Realtime collaboration presence, auth profile & voice hooks
        ├── lib/                    # Typed API client, Supabase SSR/client & preview helpers
        ├── store/                  # Zustand generation, model tier & project state
        └── vercel.json             # Vercel production build config
```

---

## 🚀 Quick Start

### 1. Prerequisites
- **Node.js** `v20+`
- **Python** `v3.11+` and **[uv](https://docs.astral.sh/uv/)** (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
- **Playwright Chromium** (for headless visual rendering, interactive URL inspection & QA):
  ```bash
  cd apps/api && uv run playwright install chromium
  ```
- A **Supabase** project (Auth, Postgres for `projects`/`messages`/`project_collaborators`/`github_connections`/`project_github_syncs` + LangGraph checkpoints, Realtime enabled, and a Storage bucket named `forge-ui-documents`).

### 2. Install & Configure
```bash
# 1. Install Python & Node dependencies across the monorepo
make install

# 2. Copy environment templates and add your API keys
cp apps/api/.env.example apps/api/.env
cp apps/web/.env.example apps/web/.env
```

<details>
<summary><strong>Environment Variables Reference (<code>apps/api/.env</code> &amp; <code>apps/web/.env</code>)</strong></summary>

#### Backend (`apps/api/.env`)
| Variable | Required | Description |
|---|---|---|
| `GEMINI_API_KEY` / `GOOGLE_API_KEY` | Yes | Google AI Studio key for direct `gemini-4-hydrogen` (Builder Agent), `gemini-3.8-flash` (Design/Critic/SVG Logos), and `gemini-3.1-flash-image` (Nano Banana 2 visuals) |
| `NVIDIA_API_KEY` | Yes | NVIDIA NIM key for `$0` worker/utility routing (`nemotron-3.5-lightning-30b-a3b`) & `flux.1-schnell` image fallback |
| `GROQ_API_KEY` | Optional | Groq key for Whisper voice transcription |
| `OPENROUTER_API_KEY` | Optional | Optional OpenRouter key if routing alternative third-party models via overrides |
| `GITHUB_CLIENT_ID` | Optional | GitHub OAuth App Client ID for repo creation, SHA-1 diff & atomic push sync |
| `GITHUB_CLIENT_SECRET` | Optional | GitHub OAuth App Client Secret (callback: `<API_ORIGIN>/api/v1/github/oauth/callback`) |
| `GITHUB_TOKEN_ENCRYPTION_KEY` | Optional | Optional dedicated Fernet key for GitHub token encryption at rest (derives from `SUPABASE_SECRET_KEY` if unset) |
| `SUPABASE_URL` | Yes | Supabase project URL (`https://<ref>.supabase.co`) |
| `SUPABASE_SECRET_KEY` | Yes | Supabase service role / secret key |
| `SUPABASE_BUCKET` | No | Storage bucket for generated visual assets, logos & screenshots (default: `forge-ui-documents`) |
| `SUPABASE_DB_URL` | Yes | Direct Postgres URI for LangGraph `AsyncPostgresSaver` checkpointer |
| `FRONTEND_URL` | No | Production or local frontend origin for CORS (default: `http://localhost:3000`) |
| `CORS_ORIGINS` | No | Optional comma-separated additional allowed origins |
| `FORGE_AGENT_MODE` | No | Enable hybrid ReAct `builder_agent` mode (`true` by default) |
| `FORGE_ENABLE_AI_IMAGES` | No | Enable/disable parallel AI visual asset generation (`true` by default) |
| `PLAYWRIGHT_MAX_CONCURRENCY` | No | Max concurrent headless Chromium instances (default: `2`) |
| `CODER_MODEL` | No | Override primary builder/codegen model (default: `gemini-4-hydrogen`) |
| `CRITIC_MODEL` | No | Override multimodal vision critic model (default: `gemini-3.8-flash`) |
| `FAST_MODEL_NAME` | No | Override lightweight utility/worker model (default: `nvidia/nemotron-3.5-lightning-30b-a3b`) |

#### Frontend (`apps/web/.env`)
| Variable | Required | Description |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | Yes | Backend FastAPI URL (`http://localhost:8000` locally, Railway URL in prod) |
| `NEXT_PUBLIC_SUPABASE_URL` | Yes | Supabase project URL (`https://<ref>.supabase.co`) |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Yes | Supabase anon / publishable client key |

</details>

### 3. Launch Development Servers
Start both **FastAPI (`:8000`)** and **Next.js (`:3000`)** concurrently:
```bash
make dev
```
Or start each service individually with `make dev-api` and `make dev-web`.

---

## 🔀 Zero-Touch Model Stack & Swapping

ForgeUI runs a **Direct Google AI Studio + Free NVIDIA NIM Stack**:
- **Autonomous Builder Agent:** `gemini-4-hydrogen` (`ThinkingLevel.LOW`, `max_output_tokens=40960`) → `gemini-3.8-flash` → `gemini-4-neon` → `gemini-3.1-pro-preview-customtools`
- **Design Synthesis, Adversarial Vision Critic & Brand SVG Logos:** `gemini-3.8-flash` → `gemini-4-hydrogen`
- **Parallel Visual Assets:** `gemini-3.1-flash-image` (*Nano Banana 2*) → `gemini-2.5-flash-image` → NVIDIA `flux.1-schnell`
- **Parallel Architecture Workers & Utility Routing (`$0`):** `nvidia/nemotron-3.5-lightning-30b-a3b` → `gemini-3.1-flash-lite`

Override any role via `apps/api/.env` with zero code edits:

```env
CODER_MODEL=gemini-4-hydrogen
CRITIC_MODEL=gemini-3.8-flash
FAST_MODEL_NAME=nvidia/nemotron-3.5-lightning-30b-a3b
```

---

## ☁️ Deployment

ForgeUI deploys cleanly with **Railway** (Dockerized FastAPI + Node 22 + Playwright Chromium backend) and **Vercel** (Next.js 16 frontend). See **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)** for step-by-step configuration, environment variables, and health-check verification.

---

## 🧪 Verification & Commands

| Command | Purpose |
|---|---|
| `cd apps/api && uv run python -m evals.run_evals --tier healer` | Run offline compiler/healer regression benchmark (`$0`) |
| `node --test apps/web/lib/sandpackTransform.test.mjs` | Run multi-file ESM transform & dual-export unit tests |
| `make build-web` | Run production Next.js build check |
| `make clean` | Clean local `.next`, `__pycache__`, and temporary render `output/` |
| `make reset-data` | Reset Supabase tables, storage artifacts, and LangGraph checkpoints |
