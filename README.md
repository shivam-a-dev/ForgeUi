# ForgeUI

**Autonomous Multi-Agent React Prototype & UI Engineering Platform** powered by **LangGraph**, **Next.js + Sandpack**, **In-Memory TypeScript Compiler Verification**, and **Headless Playwright Visual Auditing**.

ForgeUI turns natural-language prompts, voice input, and reference design screenshots into complete, multi-file, interactive React + Tailwind applications—verifying them visually in a live headless browser before delivering them to the workspace.

---

## Key Capabilities

- **Multi-Agent LangGraph Pipeline**: Specialized nodes for Guardrail, Dynamic Clarification (`interrupt()`), Semantic Scope & Intent Routing, Specialist Swarm Planning, Bespoke Brand Emblem Generation, Multi-File Codegen, Playwright Rendering, Multimodal Visual Critique, Surgical Syntax Fixing, and Aesthetic Refinement.
- **Content-Preserving Multimodal Redesigns**: Separates a reference screenshot's *visual language* (palette, surface lighting, corner radii, typography, layout grammar) from the existing product's *domain content* via LLM-extracted Content Inventories (`ContentInventory`) and `[BEFORE]` / `[REFERENCE]` / `[OUTPUT]` comparative visual critique.
- **Live Browser QA & CDP Screencast**: Streams real-time 30 FPS Chrome DevTools Protocol (CDP) frames to the frontend while an autonomous Browser QA Agent tests desktop (`1280x800`) and mobile (`375x812`) viewports, drawers, navigation routes, and interactive controls.
- **Universal ESM VFS Linker & TypeScript Semantic Pre-Flight**:
  - Automatically normalizes dual `export default` + named `export { ... }` across all generated `.tsx`/`.jsx` modules.
  - Reconciles cross-file relative imports and verifies every `lucide-react` icon against the installed icon export table.
  - Runs sub-second in-memory TypeScript AST & semantic checks (`ts.createProgram`) to catch property mismatches (e.g. `TS2339`) and invalid JSX elements before browser boot.
- **Version-Aware History & Atomic Rollback**: Tracks `v1..vN` generation snapshots in Supabase, supports restoring lost components from earlier versions, and enforces atomic rollback if a follow-up turn ends with an unresolved compile or runtime render error.
- **Zero-Touch Model Swapping**: Switch primary coder, visual critic, or fast router models between **Claude**, **OpenAI GPT/o-series**, **Google Gemini**, **Mistral/Codestral**, **Groq**, or **OpenRouter** via a single `.env` line (`CODER_MODEL`, `CRITIC_MODEL`, `FAST_MODEL_NAME`).

---

## Monorepo Architecture

```text
forge-ui/
├── Makefile                        # Unified dev, install, build, clean & reset commands
├── package.json                    # Root workspace scripts (concurrently orchestrator)
└── apps/
    ├── api/                        # Python 3.11+ FastAPI + LangGraph Backend (:8000)
    │   ├── main.py                 # FastAPI app & CORS / router registration
    │   ├── config.py               # Typed Pydantic Settings (.env loader)
    │   ├── models.py               # Universal multi-provider LLM factory & fallback cascades
    │   ├── graph.py                # LangGraph state machine & Postgres checkpointer
    │   ├── schemas.py              # Pydantic structured-output contracts & ForgeState
    │   ├── prompts.py              # System prompts for planning, codegen, routing & critique
    │   ├── nodes/                  # Modular graph nodes (clarify, router, codegen, critic, etc.)
    │   ├── renderer/               # Playwright BrowserAgent, LLM QA Agent & Sandpack/HTML sandboxes
    │   ├── services/               # RunManager SSE streamer, AST/TS validator, content inventory & history
    │   ├── .env.example            # Backend environment template
    │   └── pyproject.toml          # Python dependencies managed by uv
    └── web/                        # Next.js App Router Frontend + Sandpack (:3000)
        ├── app/                    # Workspace dashboard, auth routes & headless /preview-render
        ├── components/             # Chat workspace, LiveAgentViewer, SandpackPreview & UI kit
        ├── hooks/                  # Streaming, voice recording, image paste & project hooks
        ├── lib/                    # Sandpack multi-file ESM bundler transform & API client
        ├── services/               # SSE client stream service
        ├── store/                  # Zustand generation & project stores
        ├── .env.example            # Frontend environment template
        └── package.json            # Frontend dependencies
```

### LangGraph Execution Flow

```mermaid
flowchart LR
    Start([User Prompt / Image]) --> Guardrail[guardrail]
    Guardrail --> Clarify[clarify / clarify_input]
    Clarify --> Router[router]
    Router -->|Greenfield| Planner[planner -> workers -> synthesize]
    Router -->|Surgical / Redesign| Patch[patch]
    Router -->|Feature Extension| Evolve[evolve]
    Planner --> Logo[generate_logo]
    Patch --> Codegen[generate_code]
    Evolve --> Codegen
    Logo --> Codegen
    Codegen --> Render[render_ui\nSandpack + Playwright]
    Render --> Critic[visual_critic]
    Critic -->|Approved| Summary([summary -> Persist vN])
    Critic -->|Compile / Runtime Error| SyntaxFixer[syntax_fixer]
    Critic -->|Visual / Layout Issue| Refiner[visual_refiner]
    SyntaxFixer --> Render
    Refiner --> Render
```

---

## Quick Start

### 1. Prerequisites
- **Node.js**: v20+
- **Python**: v3.11+
- **uv** (Python package manager):
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```
- **Playwright Chromium** (for headless visual rendering & QA):
  ```bash
  cd apps/api && uv run playwright install chromium
  ```
- A **Supabase** project (Auth, Postgres database for `projects`/`messages` + LangGraph checkpoints, and a Storage bucket named `forge-ui-documents`).

### 2. Install Dependencies
From the repository root:
```bash
make install
```

### 3. Configure Environment Variables
Copy the example templates in both `apps/api` and `apps/web` and fill in your credentials:

```bash
cp apps/api/.env.example apps/api/.env
cp apps/web/.env.example apps/web/.env
```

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
| `SUPABASE_DB_URL` | Yes | Direct Postgres connection URI for LangGraph `PostgresSaver` checkpointer |
| `FRONTEND_URL` | No | Next.js origin used by headless Sandpack renderer (default: `http://localhost:3000`) |
| `MAX_REPAIR_ATTEMPTS` | No | Maximum self-healing critic/refiner iterations per turn (default: `5`) |
| `SANDBOX_PROVIDER` | No | Visual render sandbox: `sandpack` (default), `fallback_html`, or `docker` |
| `CODER_MODEL` | No | Override primary codegen/refiner model (e.g. `claude-3-7-sonnet`, `gpt-4o`, `gemini-2.5-pro`) |
| `CRITIC_MODEL` | No | Override multimodal visual critic & router model (e.g. `claude-3-5-sonnet`, `gpt-4o`) |
| `FAST_MODEL_NAME` | No | Override lightweight summary/router model (e.g. `gemini-flash-lite-latest`, `gpt-4o-mini`) |
| `ANTHROPIC_API_KEY` | No | Direct Anthropic key when using `claude-*` models without OpenRouter |

#### Frontend (`apps/web/.env`)
| Variable | Required | Description |
|---|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | Yes | Supabase project URL (`https://<ref>.supabase.co`) |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Yes | Supabase anon / publishable client key |

### 4. Start Development Servers
Launch both the FastAPI backend (`http://localhost:8000`) and Next.js frontend (`http://localhost:3000`) concurrently:
```bash
make dev
```

Or run each service independently:
```bash
make dev-api   # FastAPI backend on :8000
make dev-web   # Next.js frontend on :3000
```

---

## Useful Commands & Verification

```bash
# Run Sandpack multi-file ESM transform unit tests
node --test apps/web/lib/sandpackTransform.test.mjs

# Production Next.js build check
make build-web

# Clean local build caches & temporary render outputs
make clean

# Reset Supabase tables, storage artifacts, and LangGraph checkpoints
make reset-data
```
