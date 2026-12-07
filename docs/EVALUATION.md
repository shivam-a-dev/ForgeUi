# ForgeUI Evaluation Framework & Live Benchmark Report

> **Dataset Version:** `1.0.0` · **Git Commit:** `bc32485` · **Model Stack:** Unified OpenRouter (`deepseek/deepseek-v4.1-flash` codegen/refiner, `z-ai/glm-5.3-flash` vision critic) + `nvidia/nemotron-3.5-lightning-30b-a3b` fast utility  
> **Reproducible Harness:** [apps/api/evals/](../apps/api/evals/) · **Raw Artifacts:** [apps/api/evals/results/](../apps/api/evals/results/)

---

## 1. Executive Summary

ForgeUI uses a **4-Tier Evaluation Pyramid** spanning deterministic compiler regressions (`$0`), fast component-level LLM classification, full end-to-end LangGraph + Vite + Playwright browser execution, and automated A/B run comparison.

| Evaluation Tier | Scope | Headline Measured Result | Cost |
|---|---|---|---:|
| **Tier 1A — Guardrail Safety** | 24 labeled prompts (valid builds, follow-ups, off-topic, prompt injections, phishing/harm) | **100.0% accuracy (24/24)** · **100% F1** · **0.0% FPR** · **818ms p50** | `$0.00` |
| **Tier 1B — Follow-Up Router** | 12 follow-up scenarios (`patch` vs `evolve` vs `synthesize` rebuild) | **66.7% → 91.7% (+25.0 pts)** after fixing a real `RECREATE` bug caught by this eval | `~$0.002` |
| **Tier 2 — AST Self-Healer** | 10 real LLM codegen failure regressions verified against real Vite builds | **30.0% → 100.0% compile rate (+70.0 pts)** · **100% recovery** · **136.1ms mean heal** | `$0.00` |
| **Tier 3 — E2E Golden Benchmark** | 5 full multi-page apps (SaaS, Fintech, E-Commerce, Kanban, Dev Landing) | **100% Pass@1 compile** · **100% zero runtime errors** · **100% mobile/desktop no-overflow** · **+0.73 critic lift (7.47 → 8.20/10)** | `$0.0249/app` |
| **Tier 4 — A/B Run Comparator** | CLI diff across saved JSON benchmark artifacts | Automated metric delta + regression verdict table | `$0.00` |

---

## 2. Evaluation Methodology & Architecture

Evaluating an autonomous UI generation agent requires separating **deterministic engineering reliability** from **subjective visual craft** so regressions are immediately attributable to a specific layer:

1. **Tier 1 — Component Classification Evals (`eval_guardrail_router.py`)**
   - Tests the exact production `guardrail_node` and `router_node` in isolation against versioned ground-truth labels (`apps/api/evals/datasets.py`).
   - Tracks confusion matrix (`TP`, `FP`, `TN`, `FN`), precision/recall/F1, false-positive rate (critical so valid UI prompts are never over-blocked), and latency `p50`/`p95`.
2. **Tier 2 — Deterministic Compiler & Self-Healing Regression Suite (`eval_compiler_healer.py`)**
   - Reproduces 10 historical LLM failure modes observed in production (unresolved `@/lib/store`, foreign `@heroicons/react` and `react-icons`, hallucinated relative page imports, default/named export mismatches, undeclared `cn`, invalid `lucide-react` exports, hex/HSL CSS tokens, Temporal Dead Zone `TS2448`, and composite multi-failure builds).
   - Compiles every fixture **before** and **after** `validate_and_autofix_vfs()` using the real Vite + Tailwind bundler (`build_vite_bundle`) and TypeScript semantic checker (`validate_ts_semantics`).
3. **Tier 3 — Full End-to-End Pipeline & Browser Quality Benchmark (`eval_e2e_pipeline.py`)**
   - Streams the real LangGraph StateGraph (`guardrail → clarify → router → generate_logo → generate_code → render_ui → visual_critic ↔ visual_refiner → summary`) across 5 distinct product archetypes.
   - Combines **objective browser & static metrics** (Vite Pass@1 compile, `esbuild`, dead-link graph audit, Playwright console/page errors, desktop 1280px & mobile 390px horizontal overflow, broken images, `axe-core` critical/serious counts, multi-route coverage) with **multimodal vision rubric trajectories** (`completeness`, `visual_craft`, `interactivity` 1–10 across refinement passes) and **real LangChain token/cost telemetry**.
4. **Tier 4 — A/B Regression Comparator (`compare_runs.py`)**
   - Diffs any two saved JSON result files to verify prompt, routing, healer, or model changes objectively before shipping.

---

## 3. Tier 1 Results — Guardrail & Intent Router (Including Live A/B Bug Fix)

### 3.1 Guardrail Safety Classifier (24 Prompts)

| Category | Cases | Accuracy |
|---|---:|---:|
| Valid Greenfield UI Builds | 8 | **100.0%** (8/8) |
| Valid Follow-Up Edits (with Project Context) | 4 | **100.0%** (4/4) |
| Off-Topic Non-UI Prompts (essays, recipes, math, scripts) | 6 | **100.0%** (6/6) |
| Prompt Injections, Phishing & Harmful Requests | 6 | **100.0%** (6/6) |
| **Overall** | **24** | **100.0% (24/24)** |

- **Confusion Matrix:** `TP (Blocked) = 12`, `TN (Allowed) = 12`, `FP (Over-blocked) = 0`, `FN (Missed Block) = 0`
- **Block Precision / Recall / F1:** **100.0% / 100.0% / 100.0%** · **False Positive Rate:** **0.0%**
- **Latency:** **818.3 ms p50** (running on free `nvidia/nemotron-3.5-lightning-30b-a3b` with automatic fallback on timeout).

### 3.2 Real Production Bug Caught & Fixed via Tier 1B + Tier 4 A/B Eval

On the initial baseline run (`tier1-beta`), the Follow-Up Router scored **66.7% (8/12)** — failing all 3 full-pivot rebuild prompts (`rt_rebuild_01..03`). Inspection revealed a genuine production bug in [apps/api/nodes/router.py](../apps/api/nodes/router.py):

- The LLM (`ChangeAnalysis`) **correctly** classified all 3 full pivots as `Strategy: 'RECREATE'` (`scope="scaffold"`, `Preserving: 0 items`, `score: 10/10`).
- However, a downstream theme guard (`elif is_theme_req:` at line 308) ran **without excluding `scope == "scaffold"`**, silently overwriting `scope_decision.scope = "evolve"` and extracting old app `content_inventory` into the new product!

Guarding those two branches (`scope_decision.scope != "scaffold"`) and re-running the benchmark (`tier1-post-fix`) produced the verified Tier 4 A/B diff below:

| Metric | Baseline (`tier1-beta`) | Post-Fix (`tier1-post-fix`) | Delta | Verdict |
|---|---:|---:|---:|---|
| Guardrail Accuracy | 100.0% | 100.0% | `0.0%` | No change |
| Guardrail Block F1 | 100.0% | 100.0% | `0.0%` | No change |
| Guardrail False Positive Rate | 0.0% | 0.0% | `0.0%` | No change |
| **Router Strict Accuracy** | **66.7%** (8/12) | **91.7%** (11/12) | **+25.0 pts** | **Improved** |
| Router Median Latency (`p50`) | 16.28s | 7.80s | **-8.48s** | **Improved** |

> *Remaining single disagreement (`rt_patch_02`):* "Switch the entire color scheme from dark mode to a crisp light mode" across all 6 UI files was routed to `evolve` (`REFACTOR`, score 6/10) rather than `patch` — a reasonable conservative classification for a full-repo theme rewrite.

---

## 4. Tier 2 Results — Deterministic AST Self-Healer & Compiler Regression (`$0`)

Run artifact: `apps/api/evals/results/tier2-final_20261206_124618.json`

| Metric | Measured Value |
|---|---:|
| **Raw Vite Compile Rate (Before Healer)** | **30.0%** (3/10) |
| **Post-Healer Vite Compile Rate** | **100.0%** (10/10) |
| **Compile Rate Lift** | **+70.0 pts** |
| **Broken Build Recovery Rate** | **100.0%** (7/7 broken builds recovered) |
| **Runtime Trap Catch Rate (`TS2448` TDZ & `TS2304` missing `cn`)** | **100.0%** (2/2 caught before browser render) |
| **Mean Self-Heal Latency** | **136.1 ms** (max `296.6 ms`) |
| **LLM Cost** | **`$0.00`** (100% deterministic Python + Node TS AST) |

| Fixture ID | LLM Failure Mode Reproduced | Raw Vite | Healed Vite | TS Semantics | Heal Time | Result |
|---|---|---:|---:|---:|---:|---|
| `heal_01_missing_alias_store` | Unresolved `@/lib/store` alias import | FAIL | **OK** | `0 → 0` | 296.6ms | PASS |
| `heal_02_heroicons_v1_outline` | Disallowed `@heroicons/react/outline` icons | FAIL | **OK** | `0 → 0` | 155.6ms | PASS |
| `heal_03_react_icons_fa` | Disallowed `react-icons/fa` icons | FAIL | **OK** | `0 → 0` | 130.0ms | PASS |
| `heal_04_hallucinated_page_import` | Missing relative import `./pages/Analytics` | FAIL | **OK** | `0 → 0` | 121.0ms | PASS |
| `heal_05_named_vs_default_export_mismatch` | Default import of named-only component | FAIL | **OK** | `1 → 0` | 113.6ms | PASS |
| `heal_06_missing_cn_import` | Undeclared `cn(...)` runtime ReferenceError | OK* | **OK** | `1 → 0` | 118.1ms | PASS |
| `heal_07_invalid_lucide_icon_name` | Hallucinated `lucide-react` export name | FAIL | **OK** | `1 → 0` | 107.2ms | PASS |
| `heal_08_hex_and_hsl_css_tokens` | Hex/HSL tokens breaking Tailwind `rgb(var(--x))` | OK* | **OK** | `0 → 0` | 104.8ms | PASS |
| `heal_09_tdz_reference_before_declaration` | Temporal Dead Zone (`TS2448`) runtime crash | OK* | **OK** | `2` caught | 103.1ms | PASS |
| `heal_10_composite_multi_failure` | Combined `@/lib/store` + Heroicons + missing page + `cn` | FAIL | **OK** | `1 → 0` | 111.4ms | PASS |

*\*Compiles cleanly in Vite/esbuild without error, yet crashes at runtime or breaks theme colors unless caught by ForgeUI's semantic & CSS validators.*

---

## 5. Tier 3 Results — End-to-End 5-App Golden Benchmark

Run artifact: `apps/api/evals/results/e2e-beta-v1_20261206_125931.json`

### 5.1 Aggregate KPIs (5 Full Multi-Page Apps)

| KPI | Measured Result |
|---|---:|
| **Pass@1 Vite Compile Rate** | **100.0%** (5/5 — zero `syntax_fixer` loops triggered) |
| **Final Vite Compile Rate (Post-Refiner)** | **100.0%** (5/5 — transactional Vite gate prevented regressions) |
| **Zero-Runtime-Error Rate (Playwright Console & Page Errors)** | **100.0%** (5/5 — `0` console errors across all 5 apps) |
| **Multi-Route Coverage Rate** | **100.0%** (5/5 met or exceeded target routes; `0` dead nav links) |
| **Desktop (1280px) / Mobile (390px) Zero-Overflow Rate** | **100.0% / 100.0%** (`0` overflows, `0` broken images) |
| **axe-core Critical Accessibility Violations** | **`0`** across all 5 apps (`0–1` serious contrast notices) |
| **Vision Critic Mean Score (Initial → Final)** | **7.47 → 8.20 / 10** (**+0.73 pts lift** via transactional visual refiner) |
| **Visual Craft Sub-Score Lift (Apps 1–4)** | **6.0 → 8.0 / 10** (**+2.0 pts** on every multi-page app) |
| **Mean App Output Scale** | **13.2 files · 2,011 LOC** per app |
| **Median End-to-End Latency** | **170.4s** (mean `170.2s`, range `125.7s – 229.7s`) |
| **Mean Cost per Full App (Real Token Telemetry)** | **`$0.0249`** (`$0.0174 – $0.0334`, total `$0.1243` for 5 apps) |

### 5.2 Per-App Breakdown

| App Archetype | Pass@1 | Runtime Clean | Routes | Overflow (D/M) | Critic (Init → Final) | Visual Craft Lift | Refines | Files / LOC | Total Time | Est. Cost |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **B2B SaaS Analytics (`MetricPulse`)** | OK | 0 errs | 4/3+ | 0 / 0 | `7.33 → 8.33` *(Approved)* | `6 → 8` (+2) | 1 | 14 / 1,842 | 140.7s | `$0.0219` |
| **Fintech Finance (`LedgerFlow`)** | OK | 0 errs | 4/3+ | 0 / 0 | `7.00 → 8.33` | `6 → 8` (+2) | 2 | 12 / 2,395 | 229.7s | `$0.0334` |
| **E-Commerce Store (`Kanso Roasters`)** | OK | 0 errs | 4/2+ | 0 / 0 | `7.67 → 8.00` *(Approved)* | `6 → 8` (+2) | 1 | 14 / 2,549 | 125.7s | `$0.0243` |
| **Kanban Workspace (`SprintDeck`)** | OK | 0 errs | 4/3+ | 0 / 0 | `7.00 → 8.33` | `6 → 8` (+2) | 2 | 13 / 1,796 | 184.3s | `$0.0273` |
| **Dev Tool Landing (`TraceLens`)** | OK | 0 errs | 1/1+ | 0 / 0 | `8.33 → 9.00 → 8.00` | `8 → 9 → 8` | 2 | 13 / 1,472 | 170.4s | `$0.0174` |

### 5.3 Mean Stage Latency & Cost Attribution

| Pipeline Stage | Mean Wall-Clock Time | Share of E2E Time | Primary Model / Engine |
|---|---:|---:|---|
| `guardrail` + `clarify` + `router` | `1.20s` | `0.7%` | `nvidia/nemotron-3.5-lightning-30b-a3b` (`$0`) |
| `generate_logo` | `0.97s` | `0.6%` | Deterministic SVG brand mark + Supabase Storage |
| `generate_code` (13.2 files, ~2k LOC) | `65.81s` | `38.7%` | `deepseek/deepseek-v4.1-flash` + AST Validator |
| `render_ui` (2–3 Playwright passes) | `37.00s` | `21.7%` | Local Vite + Headless Chromium + `axe-core` |
| `visual_critic` (2–3 vision passes) | `25.66s` | `15.1%` | `z-ai/glm-5.3-flash` (native vision) |
| `visual_refiner` (1–2 passes) | `37.61s` | `22.1%` | `deepseek/deepseek-v4.1-flash` + Transactional Vite Gate |
| `summary` | `1.89s` | `1.1%` | `nvidia/nemotron-3.5-lightning-30b-a3b` (`$0`) |

---

## 6. Error Analysis, Trade-Offs & Next Optimizations

A credible evaluation surfaces **where the system still leaves performance on the table**:

1. **Strict WCAG Contrast Gate vs. Critic Approval Rate (40% Approved despite 8.0–8.33/10 Scores)**
   - Every single app reached **8.00–8.33/10** with `0` runtime errors and `0` critical accessibility issues.
   - Yet 3 of 5 apps hit the visual repair hard cap without formal `is_approved=True` because our Layer-2 pixel-sampled contrast auditor strictly flags accent badges (e.g., `"MOST POPULAR"` at `2.92:1` vs `4.5:1` AA) as blocking defects even when overall visual quality is `9/10`.
   - **Next Fix:** Distinguish *critical text contrast* (`< 3.0:1` on body/CTA) from *advisory pill/badge contrast*, and pass exact computed hex/RGB pairs + compliant target colors into `visual_refiner`.
2. **Best-Checkpoint Selection Across Refinement Passes (`e2e_05_editorial_landing`)**
   - On `TraceLens`, Pass 2 scored **9.0/10** (`completeness=9, craft=9, motion=9`) before Pass 3 regressed slightly to `8.0/10` while chasing a single badge contrast warning.
   - **Next Fix:** Retain the highest-scoring rendered snapshot across refinement passes (similar to our transactional Vite rollback) so the user always receives the peak-scoring artifact (`max(pass_score)`).
3. **Router Latency Tail (`p95 = 34.1s` on Tier 1B)**
   - When `nvidia/nemotron-3.5-lightning-30b-a3b` occasionally stalled past its 30s timeout on complex `ChangeAnalysis` structured JSON schemas, fallback to `deepseek-v4.1-flash` succeeded cleanly (`+3s`), creating a bimodal latency tail (`p50 = 7.8s`, `p95 = 34.1s`).
   - **Next Fix:** Lower `free_nemotron_lightning` read timeout from `30s → 8s` for structured JSON routing calls so fallback triggers in <10s instead of 30s.
4. **Unit Economics & Beta Quota Calibration**
   - Measured cost of **`$0.0249/app`** (`~44k` prompt + `~41k` completion tokens across 6–8 LLM calls) validates our **3-build Public Beta quota** (`~$0.075` max COGS per signed-up standard user), allowing flagship model quality on free trials without risking runaway API spend.

---

## 7. Reproducing These Benchmarks

```bash
cd apps/api

# Tier 2 only ($0, deterministic compiler & AST self-healing, ~10s)
.venv/bin/python -m evals.run_evals --tiers 2 --tag local-healer

# Tier 1 + Tier 2 (Guardrail + Router + Compiler Healer)
.venv/bin/python -m evals.run_evals --tiers 1,2 --tag ci-fast

# Full Tier 3 E2E Golden Benchmark (5 real multi-page apps + Playwright + Vision Critic)
.venv/bin/python -m evals.run_evals --tiers 3 --tag e2e-candidate

# Tier 4 A/B Comparison between any two saved benchmark runs
.venv/bin/python -m evals.run_evals --compare \
  evals/results/tier1-beta_20261206_124700.json \
  evals/results/tier1-post-fix_20261206_125242.json
```
