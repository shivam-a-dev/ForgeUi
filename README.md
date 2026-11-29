<div align="center">

<img src="docs/assets/hero-banner-ai.jpg" alt="ForgeUI — Autonomous Multi-Agent React Prototype & UI Engineering Platform" width="100%" />

<br /><br />

<img src="docs/assets/logo.svg" alt="ForgeUI Logo" width="72" height="72" />

# ForgeUI

**Autonomous Multi-Agent React Prototype & UI Engineering Platform**  
*Plan, generate, type-check, and visually audit interactive React + Tailwind apps inside a live headless browser.*

<p>
  <img src="https://img.shields.io/badge/LangGraph-Multi--Agent-6366F1?style=for-the-badge&logo=langchain&logoColor=white" alt="LangGraph" />
  <img src="https://img.shields.io/badge/Next.js-App_Router-090B10?style=for-the-badge&logo=nextdotjs&logoColor=white" alt="Next.js" />
  <img src="https://img.shields.io/badge/FastAPI-Python_3.11+-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Sandpack-Live_ESM-00C2FF?style=for-the-badge&logo=codesandbox&logoColor=white" alt="Sandpack" />
  <img src="https://img.shields.io/badge/Playwright-Visual_QA-10B981?style=for-the-badge&logo=playwright&logoColor=white" alt="Playwright" />
  <img src="https://img.shields.io/badge/Supabase-Auth_%26_Storage-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white" alt="Supabase" />
</p>

<p>
  <a href="#-why-forgeui">Features</a> •
  <a href="#-self-healing-visual-pipeline">Self-Healing Pipeline</a> •
  <a href="#-architecture">Architecture</a> •
  <a href="#-quick-start">Quick Start</a> •
  <a href="#-zero-touch-model-swapping">Model Swapping</a> •
  <a href="#-verification--commands">Commands</a>
</p>

</div>

---

## ⚡ Why ForgeUI?

Most AI UI generators stop after emitting raw JSX—leaving broken imports, missing exports, `$NaN` field mismatches, or wiped-out dashboards on follow-up edits. **ForgeUI treats UI generation as a closed-loop engineering pipeline**: every build is compiled in-memory, rendered in Sandpack, driven by a Playwright QA agent, and audited visually before it reaches your screen.

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>🧠 Adaptive Multi-Agent LangGraph Swarm</h3>
      <p>
        Dedicated nodes for <strong>Guardrail</strong>, <strong>Dynamic Clarification</strong> (<code>interrupt()</code>),
        <strong>Semantic Intent Routing</strong>, <strong>LLM-Decided Specialist Planning</strong>,
        <strong>Dedicated SVG Craft</strong> (<code>VisualMotif.tsx</code>), and <strong>Streaming <code>&lt;forge_file&gt;</code> Codegen</strong> with live file-by-file progress.
      </p>
    </td>
    <td width="50%" valign="top">
      <h3>🎨 Design-System-First &amp; URL Design References</h3>
      <p>
        Generates custom RGB CSS tokens in <code>src/index.css</code> (enabling token-only theme swaps), preserves domain data via <code>ContentInventory</code>,
        and lets you paste <strong>public webpage URLs</strong> to extract live DOM colors, fonts, radii &amp; screenshots via Playwright—with clear login/CAPTCHA warnings when a page can't be read.
      </p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>🔗 Universal ESM Linker &amp; TS Pre-Flight</h3>
      <p>
        Normalizes dual <code>export default</code> + named exports, verifies every <code>lucide-react</code> icon against
        installed exports, normalizes CSS tokens, and runs in-memory <code>ts.createProgram</code> semantic checks before browser boot.
      </p>
    </td>
    <td width="50%" valign="top">
      <h3>👁️ Live CDP Visual QA, Scroll &amp; WCAG Pixel Audit</h3>
      <p>
        Streams real-time Chrome DevTools Protocol frames while auditing desktop (<code>1280×800</code>), mid-scroll (<code>45%</code>), and mobile
        (<code>375×812</code>) viewports with a zero-cost <strong>pixel-sampling WCAG 2.1 contrast gate</strong> and <strong>Tier-4 Atomic Rollback</strong>.
      </p>
    </td>
  </tr>
</table>

<br />

<div align="center">
  <img src="docs/assets/hero-banner.png" alt="ForgeUI Studio Workspace & Live Agent Timeline" width="100%" />
  <sub><i>ForgeUI Tactile Midnight Studio — split-pane agent timeline, live Sandpack preview, and Playwright Visual Critic verification.</i></sub>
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
    Start([User Prompt / URL / Image / Voice]) --> UrlRef[url_reference · Playwright DOM Tokens & Screenshot]
    UrlRef --> Guardrail[guardrail]
    Guardrail --> Clarify[clarify / clarify_input]
    Clarify --> Router[router · Multimodal Intent & Version History]
    Router -->|Greenfield| Planner[planner -> optional workers -> synthesize]
    Router -->|Surgical / Redesign / Restore| Patch[patch]
    Router -->|Feature Extension| Evolve[evolve]
    Planner --> Logo[generate_logo]
    Patch --> Codegen[generate_code · SVG Craft + Streaming <forge_file>]
    Evolve --> Codegen
    Logo --> Codegen
    Codegen --> Render[render_ui · Sandpack + Playwright Scroll & WCAG Audit]
    Render --> Critic[visual_critic · BEFORE / REF / OUTPUT + WCAG Gate]
    Critic -->|Approved| Summary([summary -> Persist vN])
    Critic -->|Compile / Runtime Error| SyntaxFixer[syntax_fixer · VFS + TS Diagnostics]
    Critic -->|Visual / Contrast Issue| Refiner[visual_refiner · Multimodal Polish]
    SyntaxFixer --> Render
    Refiner --> Render
```

</details>

---

## 🏗 Architecture

```text
forge-ui/
├── Makefile                        # Unified dev, install, build, clean & reset orchestrator
├── package.json                    # Root workspace scripts (concurrently)
├── docs/assets/                    # Studio banners, logo & pipeline graphics
└── apps/
    ├── api/                        # Python 3.11+ FastAPI + LangGraph Backend (:8000)
    │   ├── main.py                 # FastAPI entrypoint & CORS/router setup
    │   ├── config.py               # Typed Pydantic Settings (.env loader)
    │   ├── models.py               # Multi-provider LLM factory & fallback cascades
    │   ├── graph.py                # LangGraph workflow & PostgresSaver checkpointer
    │   ├── schemas.py              # Structured-output schemas & ForgeState
    │   ├── nodes/                  # Modular nodes (clarify, router, codegen, critic, refiner, syntax_fixer)
    │   ├── renderer/               # Playwright BrowserAgent (CDP stream, scroll & WCAG pixel audit), QA Agent & Sandpack
    │   ├── services/               # RunManager SSE, URL reference capture, VFS AST/TS validator, content inventory & versioning
    │   ├── utils/                  # Streaming <forge_file> parser, SVG Craft pass, theme token utils & loop detector
    │   ├── .env.example            # Backend environment template
    │   └── pyproject.toml          # Python dependencies (uv)
    └── web/                        # Next.js App Router Frontend + Sandpack (:3000)
        ├── app/                    # Studio workspace, auth routes & headless /preview-render
        ├── components/             # Chat workspace, LiveAgentViewer, SandpackPreview & UI kit
        ├── hooks/                  # Streaming, voice recording, image paste & project hooks
        ├── lib/                    # Sandpack multi-file ESM transform & API client
        ├── store/                  # Zustand generation & project state
        ├── .env.example            # Frontend environment template
        └── package.json            # Frontend dependencies
```

---

## 🚀 Quick Start

### 1. Prerequisites
- **Node.js** `v20+`
- **Python** `v3.11+` and **[uv](https://docs.astral.sh/uv/)** (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
- **Playwright Chromium** (for headless visual rendering & QA):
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
| `GEMINI_API_KEY` | Yes | Google Gemini API key (default vision, codegen & embedding cascade) |
| `MISTRAL_API_KEY` | Yes | Mistral API key (fast guardrails & Codestral fallback) |
| `GROQ_API_KEY` | Yes | Groq API key (Whisper fallback & optional fast inference) |
| `OPENAI_API_KEY` | Yes | OpenAI API key (Whisper voice transcription & optional GPT/o-series models) |
| `OPENROUTER_API_KEY` | Yes | OpenRouter API key (cross-provider Claude / frontier model routing) |
| `NV_API_KEY` | Yes | NVIDIA NIM API key |
| `SUPABASE_URL` | Yes | Supabase project URL (`https://<ref>.supabase.co`) |
| `SUPABASE_SECRET_KEY` | Yes | Supabase service role / secret key |
| `SUPABASE_BUCKET` | No | Storage bucket for screenshots, logos & VFS files (default: `forge-ui-documents`) |
| `SUPABASE_DB_URL` | Yes | Direct Postgres URI for LangGraph `PostgresSaver` checkpointer |
| `FRONTEND_URL` | No | Next.js origin for headless Sandpack renderer (default: `http://localhost:3000`) |
| `MAX_REPAIR_ATTEMPTS` | No | Max critic/refiner self-healing iterations per turn (default: `5`) |
| `SANDBOX_PROVIDER` | No | Render sandbox: `sandpack` (default), `fallback_html`, or `docker` |
| `CODER_MODEL` | No | Override primary codegen/refiner model |
| `CRITIC_MODEL` | No | Override multimodal visual critic & router model |
| `FAST_MODEL_NAME` | No | Override lightweight summary/router model |
| `ANTHROPIC_API_KEY` | No | Direct Anthropic key when using `claude-*` models without OpenRouter |

#### Frontend (`apps/web/.env`)
| Variable | Required | Description |
|---|---|---|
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

ForgeUI separates **utility routing** (free-first `gemini-flash-lite-latest` with instant OpenRouter failover for `guardrail`, `clarify`, `router`, `planner`, `workers`, `syntax_fixer`, `qa_agent`, and `summary`) from **UI/code quality nodes** (defaulting to a fast, ultra-low-cost native-vision OpenRouter stack: **`z-ai/glm-5.3-flash`** → **`deepseek/deepseek-v4.1-flash`** → **`openai/gpt-6-luna`** with capped reasoning budgets for `synthesize`, `SVG Craft`, `generate_code`, `visual_critic`, and `visual_refiner`).

You can override any role via a single line in `apps/api/.env`—no code edits required:

```env
CODER_MODEL=openrouter/z-ai/glm-5.3-flash
CRITIC_MODEL=openrouter/z-ai/glm-5.3-flash
FAST_MODEL_NAME=gemini-flash-lite-latest
```

| Provider | Example `CODER_MODEL` / `CRITIC_MODEL` Values | Routing |
|---|---|---|
| **OpenRouter (Default UI Stack)** | `openrouter/z-ai/glm-5.3-flash`, `openrouter/deepseek/deepseek-v4.1-flash`, `openrouter/openai/gpt-6-luna` | Via `OPENROUTER_API_KEY` (with automatic reasoning token caps) |
| **Anthropic** | `claude-3-7-sonnet`, `claude-3-5-sonnet` | Direct via `ANTHROPIC_API_KEY` or auto-fallback to OpenRouter |
| **OpenAI** | `gpt-4o`, `gpt-4o-mini`, `o3-mini` | Direct via `OPENAI_API_KEY` |
| **Google Gemini** | `gemini-2.5-pro`, `gemini-2.5-flash`, `gemini-flash-lite-latest` | Direct via `GEMINI_API_KEY` |
| **Mistral / Groq** | `codestral-latest`, `groq/llama-3.3-70b-versatile` | Via `MISTRAL_API_KEY` / `GROQ_API_KEY` |

---

## 🧪 Verification & Commands

| Command | Purpose |
|---|---|
| `node --test apps/web/lib/sandpackTransform.test.mjs` | Run Sandpack multi-file ESM transform & dual-export unit tests |
| `make build-web` | Run production Next.js build check |
| `make clean` | Clean local `.next`, `__pycache__`, and temporary render `output/` |
| `make reset-data` | Reset Supabase tables, storage artifacts, and LangGraph checkpoints |
