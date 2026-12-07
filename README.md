<div align="center">

<img src="docs/assets/hero-banner-ai.jpg" alt="ForgeUI — Autonomous Multi-Agent React Prototype & UI Engineering Platform" width="100%" />

<br /><br />

<img src="docs/assets/logo.svg" alt="ForgeUI Logo" width="72" height="72" />

# ForgeUI

**Autonomous Multi-Agent React Prototype & UI Engineering Platform**  
*Plan, generate bespoke visual assets, type-check with a Compiler-in-the-Loop Repair Agent, choreograph GSAP scroll motion, and visually audit interactive React + Tailwind apps inside live Chromium.*

<p>
  <img src="https://img.shields.io/badge/LangGraph-Multi--Agent-6366F1?style=for-the-badge&logo=langchain&logoColor=white" alt="LangGraph" />
  <img src="https://img.shields.io/badge/Next.js_16-App_Router-090B10?style=for-the-badge&logo=nextdotjs&logoColor=white" alt="Next.js" />
  <img src="https://img.shields.io/badge/FastAPI-Python_3.11+-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Vite_%2B_tsc-Compiler_Gate-646CFF?style=for-the-badge&logo=vite&logoColor=white" alt="Vite" />
  <img src="https://img.shields.io/badge/Playwright-Visual_%26_Motion_QA-10B981?style=for-the-badge&logo=playwright&logoColor=white" alt="Playwright" />
  <img src="https://img.shields.io/badge/Supabase-Auth_%26_CDN-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white" alt="Supabase" />
</p>

<p>
  <a href="#-why-forgeui">Features</a> •
  <a href="#-self-healing-visual-pipeline">Self-Healing Pipeline</a> •
  <a href="#-evaluation--benchmarks">Benchmarks</a> •
  <a href="#-architecture">Architecture</a> •
  <a href="#-quick-start">Quick Start</a> •
  <a href="#-deployment">Deployment</a>
</p>

</div>

---

## ⚡ Why ForgeUI?

Most AI UI generators stop after emitting raw JSX — leaving TypeScript prop mismatches, blank `unsplash.com` images, generic 2-letter boxes, flat static pages when scroll choreography was requested, or wiped-out dashboards on follow-up edits. **ForgeUI treats UI generation as a closed-loop engineering pipeline**: every build plans bespoke brand & visual assets, compiles through a real `tsc --noEmit` + Vite gate with a multi-file Repair Agent, renders in live headless Chromium, and passes deterministic scroll, contrast, and visual QA before reaching your screen.

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>🛠️ Compiler-in-the-Loop Gate &amp; 4-Turn Repair Agent</h3>
      <p>
        Every codegen &amp; refinement patch passes through a pragmatic <code>tsc --noEmit</code> (~385ms) + dev-mode <strong>Vite</strong> compiler gate backed by a bounded <strong>4-Turn Multi-File VFS Repair Agent</strong> (<code>read_file</code>, <code>edit_file</code>, <code>write_file</code>) and a rich React <code>PreviewErrorBoundary</code> — eliminating silent runtime crashes and prop mismatches before browser boot.
      </p>
    </td>
    <td width="50%" valign="top">
      <h3>🖼️ Parallel AI Visual Asset Engine &amp; Bespoke SVG Logos</h3>
      <p>
        Concurrently crafts a unique multi-path geometric SVG brand emblem and generates domain-matched editorial photography + a <strong>4-portrait studio headshot sheet</strong> via OpenRouter Image (with NVIDIA FLUX fallback), hosted permanently on Supabase Storage with a deterministic broken-URL shield (<code>0</code> broken images).
      </p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>🎬 3-Layer Scroll Choreography &amp; URL Motion Inspector</h3>
      <p>
        Paste any public webpage URL to extract live DOM tokens, a 12-stop scroll scan, a 6-frame filmstrip, and a typed <code>MotionIR</code> (with a Pro-tier bounded ReAct Browser Inspector). Codegen composes 10 null-safe <code>GSAP ScrollTrigger</code> + <code>Lenis</code> primitives verified via deterministic <code>0% → 50% → 100%</code> scroll sweeps.
      </p>
    </td>
    <td width="50%" valign="top">
      <h3>👁️ Multi-Page Visual Critic, WCAG Audit &amp; Non-Destructive History</h3>
      <p>
        Audits desktop (<code>1280×800</code>), scrolled stages, and mobile (<code>375×812</code>) viewports with <code>axe-core</code>, pixel-sampled WCAG 2.1 AA contrast checks, surgical follow-up routing (<code>ContentInventory</code> preservation), and instant <code>$0</code> version restore.
      </p>
    </td>
  </tr>
</table>

<br />

<div align="center">
  <img src="docs/assets/hero-banner.png" alt="ForgeUI Studio Workspace & Live Agent Timeline" width="100%" />
  <sub><i>ForgeUI Tactile Midnight Studio — split-pane agent timeline, live Vite preview, and Playwright Visual Critic verification.</i></sub>
</div>

---

## 🔄 Self-Healing Visual Pipeline

<div align="center">
  <img src="docs/assets/self-healing-pipeline.png" alt="ForgeUI 4-Stage Self-Healing Generation & Visual Verification Loop" width="100%" />
</div>

<details>
<summary><strong>View Full LangGraph State Machine Diagram</strong></summary>

```mermaid
flowchart LR
    Start([Prompt / URL / Image / Voice]) --> UrlRef[url_reference · DOM Tokens, 12-Stop Scroll Scan & MotionIR]
    UrlRef --> Guardrail[guardrail]
    Guardrail --> Clarify[clarify / clarify_input]
    Clarify --> Router[router · Semantic Intent & Version History]
    Router -->|Greenfield| Planner[planner -> workers -> synthesize]
    Router -->|Surgical / Redesign / Restore| Patch[patch]
    Router -->|Feature Extension| Evolve[evolve]
    Planner --> Assets[generate_logo · Bespoke SVG Mark + Parallel AI Image Engine]
    Patch --> Codegen[generate_code · Phased MVP / Streaming + Compiler Gate & 4-Turn Repair Agent]
    Evolve --> Codegen
    Assets --> Codegen
    Codegen --> Render[render_ui · Vite Bundle + Playwright Motion Sweep & WCAG Audit]
    Render --> Critic[visual_critic · Contact Sheet + Motion Filmstrip + Axe/Contrast Gate]
    Critic -->|Approved| Summary([summary -> Persist vN])
    Critic -->|Compile / Runtime Error| SyntaxFixer[syntax_fixer · 4-Turn Multi-File Repair Agent]
    Critic -->|Visual / Motion / Contrast Issue| Refiner[visual_refiner · Transactional Compiler-Gated Polish]
    SyntaxFixer --> Render
    Refiner --> Render
```

</details>

---

## 📊 Evaluation & Benchmarks

ForgeUI ships with a 4-tier automated evaluation harness (`apps/api/evals/`). Full methodology, datasets, and before/after regression comparisons are documented in **[docs/EVALUATION.md](docs/EVALUATION.md)**.

| Benchmark Tier | Suite | Headline Result |
|---|---|---|
| **Tier 1A — Guardrail** | 24 adversarial & domain prompts | **100.0%** accuracy · **100%** F1 · **0.0%** FPR · `818ms` p50 |
| **Tier 1B — Semantic Router** | 12 multi-turn follow-up & pivot prompts | **91.7%** accuracy (**+25.0 pts** lift after router scaffold-pivot fix) |
| **Tier 2 — Compiler Healer** | 10 real production failure regressions (`$0`) | **30.0% → 100.0%** compile pass (**+70.0 pts**) · `136ms` mean heal |
| **Tier 3 — 5-App E2E Golden** | 5 diverse greenfield apps in live Chromium | **100%** Pass@1 Vite compile · **0** runtime errors · **0** mobile overflow · **0** critical axe violations · Vision Critic **7.47 → 8.20/10** at **`$0.0249/app`** |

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
    │   ├── models.py               # Unified OpenRouter flagship stack & fallback cascades
    │   ├── graph.py                # LangGraph workflow & PostgresSaver checkpointer
    │   ├── schemas.py              # ForgeState, MotionIR & structured-output schemas
    │   ├── nodes/                  # guardrail, clarify, router, planner, logo, codegen, render, critic, refiner, syntax_fixer
    │   ├── renderer/               # Playwright BrowserAgent, Motion Verifier, QA Agent & Vite sandbox
    │   ├── services/               # compiler_gate, repair_agent, image_service, logo_service, motion_inspector, url_reference, ast_validator, vite_builder
    │   ├── utils/                  # phased_codegen (3-stage parallel MVP), file_block_parser, theme_sweep, svg_craft
    │   ├── evals/                  # 4-tier automated evaluation harness & saved benchmark runs
    │   ├── vite_template/          # Warm Vite + React + Tailwind + GSAP + Lenis + motion-primitives.tsx runtime
    │   ├── Dockerfile              # Production container (Python + Node 22 + Playwright Chromium)
    │   └── railway.toml            # Railway deployment config
    └── web/                        # Next.js 16 App Router Frontend (:3000)
        ├── app/                    # Marketing landing page, auth, studio workspace & preview routes
        ├── components/             # Marketing Outcrowd showcase, Chat workspace, LiveAgentViewer, PreviewToolbar
        ├── hooks/                  # Streaming, auth profile & beta quota, voice & project hooks
        ├── lib/                    # Typed API client, Supabase SSR/client & Sandpack/Vite preview helpers
        ├── store/                  # Zustand generation, model tier & project state
        └── vercel.json             # Vercel production build config
```

---

## 🚀 Quick Start

### 1. Prerequisites
- **Node.js** `v20+`
- **Python** `v3.11+` and **[uv](https://docs.astral.sh/uv/)** (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
- **Playwright Chromium** (for headless visual rendering, URL motion inspection & QA):
  ```bash
  cd apps/api && uv run playwright install chromium
  ```
- A **Supabase** project (Auth, Postgres for `projects`/`messages` + LangGraph checkpoints, and a Storage bucket named `forge-ui-documents`).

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
| `OPENROUTER_API_KEY` | Yes | OpenRouter key for unified flagship codegen, vision critic & parallel AI image generation |
| `NVIDIA_API_KEY` | Yes | NVIDIA NIM key for fast utility routing (`nemotron-3.5-lightning`) & FLUX image fallback |
| `GEMINI_API_KEY` | Yes | Google Gemini key for embeddings & auxiliary fallbacks |
| `GROQ_API_KEY` | Yes | Groq key for Whisper voice transcription |
| `OPENAI_API_KEY` | Yes | OpenAI key for Pro Whisper & optional direct model routing |
| `MISTRAL_API_KEY` | Yes | Mistral key for optional auxiliary routing |
| `SUPABASE_URL` | Yes | Supabase project URL (`https://<ref>.supabase.co`) |
| `SUPABASE_SECRET_KEY` | Yes | Supabase service role / secret key |
| `SUPABASE_BUCKET` | No | Storage bucket for generated visual assets, logos & screenshots (default: `forge-ui-documents`) |
| `SUPABASE_DB_URL` | Yes | Direct Postgres URI for LangGraph `PostgresSaver` checkpointer |
| `FRONTEND_URL` | No | Production or local frontend origin for CORS (default: `http://localhost:3000`) |
| `CORS_ORIGINS` | No | Optional comma-separated additional allowed origins |
| `FORGE_ENABLE_AI_IMAGES` | No | Enable/disable parallel AI visual asset generation (`true` by default) |
| `MAX_REPAIR_ATTEMPTS` | No | Max critic/refiner self-healing iterations per turn (default: `5`) |
| `CODER_MODEL` | No | Override primary codegen model (e.g. `openrouter/deepseek/deepseek-v4.1-flash`) |
| `PRO_CODER_MODEL` | No | Optional heavier Pro-tier model override |
| `CRITIC_MODEL` | No | Override multimodal vision critic model (default: `openrouter/z-ai/glm-5.3-flash`) |
| `FAST_MODEL_NAME` | No | Override lightweight utility router model |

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

## 🔀 Zero-Touch Model Swapping

ForgeUI runs a **Unified Flagship OpenRouter Stack** for codegen & repair (**`deepseek/deepseek-v4.1-flash`** → **`z-ai/glm-5.3-flash`** → **`openai/gpt-6-luna`**), native vision critique (**`z-ai/glm-5.3-flash`**), fast utility routing (**`nvidia/nemotron-3.5-lightning-30b-a3b`**), and parallel visual asset generation (**`google/gemini-3.1-flash-lite-image`** → **`google/gemini-2.5-flash-image`** → NVIDIA **`flux.1-schnell`**).

Override any role via a single line in `apps/api/.env` — no code edits required:

```env
CODER_MODEL=openrouter/deepseek/deepseek-v4.1-flash
CRITIC_MODEL=openrouter/z-ai/glm-5.3-flash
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
