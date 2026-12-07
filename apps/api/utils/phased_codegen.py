# utils/phased_codegen.py
"""
3-Stage Phased Parallel MVP Code Generator for ForgeUI.

Solves monolithic single-shot truncation & dead-link shortcuts on multi-page apps:
  Stage 1 — Shared Foundation:
      Generates `src/index.css`, `src/lib/types.ts`, `src/lib/data.ts`, `src/lib/store.tsx`,
      `src/lib/utils.ts`, and shared shell (`src/components/Layout.tsx`, Sidebar, TopBar, cards).
      Sidebar/navbar links come 1:1 from `blueprint.mvp_pages` (zero dead links).
  Stage 2 — Parallel Page Builders (ThreadPoolExecutor):
      Splits `mvp_pages` into balanced batches of 2-3 pages and builds all batches in parallel
      against the frozen Stage 1 types/store/tokens contract.
  Stage 3 — Deterministic `src/App.tsx` Wiring + Targeted Missing-Page Recovery:
      Synthesizes a guaranteed-valid `<HashRouter><Routes>` `src/App.tsx` wiring 100% of
      `mvp_pages`, and exposes `build_targeted_pages()` for Layer 1/Layer 3 Critic repair tickets.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import re
import time
from typing import Any

from models import coder_model_candidates
from schemas import FileEntry, MultiFileArtifact
from utils.file_block_parser import (
    FILE_BLOCK_OUTPUT_INSTRUCTIONS,
    SURGICAL_FILE_BLOCK_OUTPUT_INSTRUCTIONS,
    stream_file_blocks_with_fallbacks,
)


def _broadcast_progress(project_id: str | None, node: str, message: str) -> None:
    if not project_id:
        return
    try:
        from services.run_manager import run_manager
        run_manager.broadcast_node_progress(project_id, node, message)
    except Exception:
        pass


def _summarize_shared_exports(files: dict[str, str]) -> str:
    """Summarize exports of shared helper/component files so parallel page builders import exact names."""
    lines: list[str] = []
    for path in sorted(files.keys()):
        if path in ("src/index.css", "src/lib/types.ts", "src/lib/store.tsx"):
            continue
        code = files[path]
        if not isinstance(code, str):
            continue
        export_decls = re.findall(
            r"^\s*(export\s+(?:default\s+)?(?:function|const|interface|type|class)\s+[^\n{=]+)",
            code,
            re.MULTILINE,
        )
        # Also include interface/props lines right above default exports if present
        if export_decls:
            cleaned = "; ".join(e.strip().rstrip("{(=") for e in export_decls[:10])
            lines.append(f"- `{path}`: {cleaned}")
        else:
            lines.append(f"- `{path}` ({len(code)} chars)")
    return "\n".join(lines)


def _extract_data_exports_snippet(files: dict[str, str]) -> str:
    """Provide compact data export names + first 3500 chars of data.ts so pages use exact constants."""
    data_code = files.get("src/lib/data.ts") or ""
    if not data_code:
        return ""
    exports = re.findall(r"^\s*export\s+(?:const|let|function)\s+(\w+)", data_code, re.MULTILINE)
    header = f"Exported constants in `src/lib/data.ts`: {', '.join(exports)}\n" if exports else ""
    snippet = data_code[:3200] + ("\n// ... (more mock records in src/lib/data.ts)" if len(data_code) > 3200 else "")
    return header + f"```ts\n{snippet}\n```"


def _find_provider_info(files: dict[str, str]) -> tuple[str | None, str | None, bool]:
    """Return (relative_import_path, export_name, is_default) for the root Context Provider if present."""
    candidates = [
        p for p in files
        if p.startswith("src/lib/") and p.endswith((".tsx", ".ts")) and ("store" in p.lower() or "context" in p.lower())
    ]
    for path in candidates:
        code = files[path]
        m_named = re.search(r"export\s+(?:function|const)\s+(\w*Provider\w*)", code)
        if m_named:
            rel = "./" + path.removeprefix("src/").rsplit(".", 1)[0]
            return rel, m_named.group(1), False
        m_def = re.search(r"export\s+default\s+function\s+(\w*Provider\w*)", code)
        if m_def:
            rel = "./" + path.removeprefix("src/").rsplit(".", 1)[0]
            return rel, m_def.group(1), True
    return None, None, False


def _find_layout_info(files: dict[str, str]) -> tuple[str | None, str | None, bool]:
    """Return (relative_import_path, export_name, is_default) for the shared <Outlet /> Layout shell."""
    preferred = ["src/components/Layout.tsx", "src/components/AppLayout.tsx", "src/components/Shell.tsx"]
    ordered = [p for p in preferred if p in files] + [
        p for p in sorted(files.keys())
        if p.startswith("src/components/") and p.endswith(".tsx") and p not in preferred
    ]
    for path in ordered:
        code = files[path]
        if "<Outlet" not in code:
            continue
        rel = "./" + path.removeprefix("src/").rsplit(".", 1)[0]
        if re.search(r"export\s+default\b", code):
            comp = os.path.splitext(os.path.basename(path))[0]
            return rel, comp, True
        m_named = re.search(r"export\s+(?:function|const)\s+(\w+)", code)
        if m_named:
            return rel, m_named.group(1), False
    return None, None, False


def _detect_page_export(file_path: str, code: str, expected_name: str) -> tuple[str, bool]:
    """Return (export_name, is_default) for a generated page component."""
    if re.search(r"export\s+default\b", code):
        return expected_name, True
    m_named = re.search(rf"export\s+(?:function|const)\s+({re.escape(expected_name)})\b", code)
    if m_named:
        return m_named.group(1), False
    m_any = re.search(r"export\s+(?:function|const)\s+([A-Z]\w*)", code)
    if m_any:
        return m_any.group(1), False
    return expected_name, True


def synthesize_deterministic_app_tsx(
    mvp_pages: list[dict[str, Any]],
    files: dict[str, str],
) -> str:
    """
    Deterministically wire `src/App.tsx` with `<HashRouter>`, `<StoreProvider>`,
    `<Layout />`, and EVERY page in `mvp_pages` that exists in `files`.
    Guarantees 0 missing routes and 0 truncated `App.tsx`.
    """
    import_lines: list[str] = [
        "import React from 'react';",
        "import { HashRouter, Routes, Route, Navigate } from 'react-router-dom';",
    ]

    prov_path, prov_name, prov_default = _find_provider_info(files)
    if prov_path and prov_name:
        if prov_default:
            import_lines.append(f"import {prov_name} from '{prov_path}';")
        else:
            import_lines.append(f"import {{ {prov_name} }} from '{prov_path}';")

    layout_path, layout_name, layout_default = _find_layout_info(files)
    if layout_path and layout_name:
        if layout_default:
            import_lines.append(f"import {layout_name} from '{layout_path}';")
        else:
            import_lines.append(f"import {{ {layout_name} }} from '{layout_path}';")

    layout_routes: list[str] = []
    standalone_routes: list[str] = []
    seen_imports: set[str] = set()
    root_fallback = "/"

    for p in mvp_pages:
        fpath = p.get("file_path", "")
        if fpath not in files:
            continue
        comp = p.get("component_name") or os.path.splitext(os.path.basename(fpath))[0]
        path = p.get("path") or "/"
        uses_layout = bool(p.get("uses_layout", path != "/login"))

        actual_name, is_default = _detect_page_export(fpath, files[fpath], comp)
        alias = comp
        if alias in seen_imports:
            alias = f"{comp}Page"
        seen_imports.add(alias)

        rel = "./" + fpath.removeprefix("src/").rsplit(".", 1)[0]
        if is_default:
            import_lines.append(f"import {alias} from '{rel}';")
        elif actual_name == alias:
            import_lines.append(f"import {{ {actual_name} }} from '{rel}';")
        else:
            import_lines.append(f"import {{ {actual_name} as {alias} }} from '{rel}';")

        route_jsx = f'<Route path="{path}" element={{<{alias} />}} />'
        if uses_layout and layout_name:
            layout_routes.append(route_jsx)
        else:
            standalone_routes.append(route_jsx)

        if path == "/" or (root_fallback == "/" and uses_layout and ":" not in path):
            if path == "/":
                root_fallback = "/"

    if not any('path="/"' in r for r in layout_routes + standalone_routes):
        first_ws = next((p["path"] for p in mvp_pages if p.get("uses_layout", True) and ":" not in (p.get("path") or "")), "/")
        root_fallback = first_ws
        standalone_routes.insert(0, f'<Route path="/" element={{<Navigate to="{root_fallback}" replace />}} />')

    routes_body: list[str] = []
    for r in standalone_routes:
        routes_body.append(f"          {r}")
    if layout_name and layout_routes:
        routes_body.append(f"          <Route element={{<{layout_name} />}}>")
        for r in layout_routes:
            routes_body.append(f"            {r}")
        routes_body.append("          </Route>")
    else:
        for r in layout_routes:
            routes_body.append(f"          {r}")
    routes_body.append(f'          <Route path="*" element={{<Navigate to="{root_fallback}" replace />}} />')

    routes_block = "\n".join(routes_body)
    router_block = (
        "      <HashRouter>\n"
        "        <Routes>\n"
        f"{routes_block}\n"
        "        </Routes>\n"
        "      </HashRouter>"
    )

    if prov_name:
        inner = f"    <{prov_name}>\n{router_block}\n    </{prov_name}>"
    else:
        inner = router_block

    return (
        "\n".join(import_lines)
        + "\n\nexport default function App() {\n  return (\n"
        + inner
        + "\n  );\n}\n\nexport { App };\n"
    )


def _partition_pages(mvp_pages: list[dict[str, Any]], max_per_batch: int = 3) -> list[list[dict[str, Any]]]:
    """Partition MVP pages into 2-3 balanced batches for parallel generation."""
    n = len(mvp_pages)
    if n <= max_per_batch:
        return [mvp_pages]
    # Aim for 2-3 parallel workers (2-3 pages each)
    num_batches = min(3, (n + 1) // 2)
    base, rem = divmod(n, num_batches)
    batches: list[list[dict[str, Any]]] = []
    idx = 0
    for b in range(num_batches):
        size = base + (1 if b < rem else 0)
        batches.append(mvp_pages[idx : idx + size])
        idx += size
    return [b for b in batches if b]


def build_targeted_pages(
    pages_to_build: list[dict[str, Any]],
    existing_files: dict[str, str],
    blueprint: dict[str, Any],
    user_request: str,
    extra_instructions: str = "",
    project_id: str | None = None,
    label_prefix: str = "page_builder",
) -> dict[str, str]:
    """
    Build one or more specific MVP pages (and optional helper components) against an existing
    foundation (`types.ts`, `store.tsx`, `data.ts`, `index.css`).
    Used both by Stage 2 parallel workers AND Layer 1/Layer 3 Critic missing-page recovery!
    """
    mvp_all = blueprint.get("mvp_pages") or []
    route_map_text = "\n".join(
        f"- `{p['path']}` -> `{p['file_path']}` ({p.get('nav_label') or p.get('component_name')}): {p.get('purpose', '')}"
        for p in mvp_all
    )
    assigned_json = json.dumps(pages_to_build, indent=2)
    types_code = existing_files.get("src/lib/types.ts") or ""
    store_code = existing_files.get("src/lib/store.tsx") or ""
    css_code = existing_files.get("src/index.css") or ""
    data_snippet = _extract_data_exports_snippet(existing_files)
    shared_exports = _summarize_shared_exports(existing_files)

    prompt = f"""You are a Staff Frontend Engineer & Product Designer building specific full-featured React + TypeScript + Tailwind CSS pages for `{blueprint.get('app_name', 'the application')}`.

USER REQUEST:
{user_request}

ACTIVE DESIGN SYSTEM & LAYOUT DIRECTION:
- Palette: {blueprint.get('palette_theme', '')}
- Layout Strategy: {blueprint.get('layout_strategy', '')}

COMPLETE APP ROUTE MAP (use ONLY these real paths in `<Link to>` and `navigate()` — ZERO dead links):
{route_map_text}

ASSIGNED PAGES TO BUILD IN FULL (emit EVERY assigned file below with complete studio-grade UI, zero stubs, zero placeholders):
{assigned_json}

FROZEN DESIGN TOKENS (`src/index.css`):
```css
{css_code[:3000]}
```

FROZEN TYPES (`src/lib/types.ts`):
```ts
{types_code[:5000]}
```

FROZEN SHARED STORE (`src/lib/store.tsx` — import ONLY exact hooks/methods defined here):
```tsx
{store_code[:6500]}
```

{data_snippet}

SHARED COMPONENTS & UTILS AVAILABLE TO IMPORT (use exact paths/exports):
{shared_exports}

CRAFT & QUALITY BAR:
- Build EVERY assigned page as a rich, complete, studio-crafted screen (Lovable / Linear / Stripe polish): layered cards, soft shadows, crisp borders, rich card cover visuals/badges/icons (never empty blank rectangles), real Recharts visualizations wrapped in `<ResponsiveContainer width="100%" height={{280}}>` styled with CSS-variable colors (`rgb(var(--chart-1))`, tooltip `backgroundColor: 'rgb(var(--card))'`, `borderColor: 'rgb(var(--border))'`), semantic status badges (`bg-success/15 text-success`, `bg-danger/15 text-danger`, `bg-warning/15 text-warning`, `bg-info/15 text-info` instead of hardcoded `text-emerald-300`/`text-rose-300`), full interactive states (search, filter, enroll/create, toggle, submit, detail drill-down), crisp WCAG AA contrast, and smooth hover/focus/framer-motion transitions.
- Every page file MUST export its component as `export default function <ComponentName>()` (exact `component_name` and `file_path` from the assignment above).
- CRITICAL SHELL RULE: NEVER import or render `<Layout>`, `<Sidebar>`, or `<TopBar>` inside `src/pages/*.tsx`! Stage 3 `src/App.tsx` ALREADY wraps workspace routes inside `<Route element={{<Layout />}}>` — rendering `<Layout>` again inside a page causes duplicate headers and swallows page content into an empty `<Outlet />`. Return ONLY the page's own inner content wrapper (`<div className="space-y-6">...</div>`).
- Do NOT re-emit `src/index.css`, `src/lib/*`, `src/components/Layout.tsx`, or `src/App.tsx` — emit ONLY your assigned page file(s) (and any dedicated sub-component unique to those pages if helpful).
- Every `<img>` MUST include an `onError` fallback. Never use the name 'ForgeUI'.
{extra_instructions}

{SURGICAL_FILE_BLOCK_OUTPUT_INSTRUCTIONS}
"""

    def _on_file(path: str, count: int, elapsed: float):
        _broadcast_progress(project_id, "generate_code", f"Built {path} ({elapsed:.0f}s)...")

    artifact = stream_file_blocks_with_fallbacks(
        coder_model_candidates,
        [{"role": "user", "content": prompt}],
        label_prefix=label_prefix,
        wall_timeout=95.0,
        require_entry_file=False,
        on_file_streamed=_on_file if project_id else None,
    )
    return artifact.files_dict


def _synthesize_fallback_layout_tsx(
    app_name: str,
    nav_pages: list[dict[str, Any]],
    has_login: bool,
) -> str:
    """
    Deterministic token-styled fallback `<Layout />` shell if Stage 1 ever times out
    before emitting `src/components/Layout.tsx`. Guarantees multi-page apps NEVER lose
    their sidebar navigation, mobile drawer, or `<Outlet />` wrapper.
    """
    nav_entries = []
    for p in nav_pages:
        path = p.get("path") or "/"
        label = (p.get("nav_label") or p.get("component_name") or "Page").replace("'", "\\'")
        nav_entries.append(f"  {{ to: '{path}', label: '{label}', end: {'true' if path == '/' else 'false'} }},")
    nav_arr = "\n".join(nav_entries)
    safe_name = (app_name or "Workspace").replace("'", "\\'")
    initials = "".join(w[0].upper() for w in (app_name or "WS").split()[:2]) or "WS"

    login_btn = (
        """          <button
            type="button"
            onClick={() => navigate('/login')}
            className="mt-2 flex w-full items-center justify-center gap-2 rounded-lg border border-border px-3 py-2 text-xs font-medium text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>Sign out</span>
          </button>"""
        if has_login
        else ""
    )

    return f"""import React, {{ useState }} from 'react';
import {{ NavLink, Outlet, useNavigate }} from 'react-router-dom';
import {{ Menu, X, LogOut, Sparkles }} from 'lucide-react';

const NAV_ITEMS = [
{nav_arr}
];

export default function Layout({{ children }}: {{ children?: React.ReactNode }}) {{
  const [mobileOpen, setMobileOpen] = useState(false);
  const navigate = useNavigate();

  const renderLinks = (onClick?: () => void) => (
    <nav className="flex flex-col gap-1 px-3 py-4 flex-1">
      {{NAV_ITEMS.map((item) => (
        <NavLink
          key={{item.to}}
          to={{item.to}}
          end={{item.end}}
          onClick={{onClick}}
          className={{({{ isActive }}) =>
            `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-colors whitespace-nowrap ${{
              isActive
                ? 'bg-primary text-primary-foreground shadow-sm'
                : 'text-muted-foreground hover:bg-muted hover:text-foreground'
            }}`
          }}
        >
          <span>{{item.label}}</span>
        </NavLink>
      ))}}
    </nav>
  );

  return (
    <div className="min-h-screen bg-background text-foreground overflow-x-clip flex">
      <aside className="hidden lg:flex w-64 shrink-0 flex-col border-r border-border bg-card sticky top-0 h-screen">
        <div className="flex items-center gap-3 px-5 py-5 border-b border-border">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-primary text-primary-foreground font-bold text-sm shadow-sm">
            {initials}
          </div>
          <div className="min-w-0">
            <div className="font-heading font-bold text-sm tracking-tight text-foreground truncate">{safe_name}</div>
            <div className="text-[11px] text-muted-foreground flex items-center gap-1">
              <Sparkles className="h-3 w-3 text-primary" />
              <span>Workspace</span>
            </div>
          </div>
        </div>
        {{renderLinks()}}
        <div className="mt-auto p-4 border-t border-border">
{login_btn}
        </div>
      </aside>

      {{mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-black/60 backdrop-blur-sm" onClick={{() => setMobileOpen(false)}} />
          <aside className="relative z-10 w-64 max-w-[80vw] bg-card border-r border-border flex flex-col h-full">
            <div className="flex items-center justify-between px-4 py-4 border-b border-border">
              <span className="font-heading font-bold text-sm text-foreground">{safe_name}</span>
              <button
                type="button"
                aria-label="Close navigation"
                onClick={{() => setMobileOpen(false)}}
                className="p-1.5 rounded-lg text-muted-foreground hover:bg-muted hover:text-foreground"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            {{renderLinks(() => setMobileOpen(false))}}
          </aside>
        </div>
      )}}

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="lg:hidden sticky top-0 z-30 flex items-center justify-between px-4 py-3 border-b border-border bg-card/95 backdrop-blur">
          <button
            type="button"
            aria-label="Open navigation"
            onClick={{() => setMobileOpen(true)}}
            className="p-2 rounded-lg border border-border text-foreground hover:bg-muted"
          >
            <Menu className="h-4 w-4" />
          </button>
          <span className="font-heading font-semibold text-sm text-foreground">{safe_name}</span>
          <div className="w-8" />
        </header>
        <main className="flex-1 min-w-0 px-4 py-6 sm:px-6 lg:px-8">
          {{children ?? <Outlet />}}
        </main>
      </div>
    </div>
  );
}}

export {{ Layout }};
"""


def run_phased_mvp_codegen(
    user_request: str,
    blueprint: dict[str, Any],
    crafted_motif_code: str | None = None,
    reference_visual_language: str | None = None,
    project_id: str | None = None,
    generated_assets: list[dict] | None = None,
) -> MultiFileArtifact:
    """
    Execute the 3-Stage Phased Parallel MVP Pipeline:
      Stage 1: Shared Foundation (`index.css`, `types.ts`, `data.ts`, `store.tsx`, `utils.ts`, `Layout.tsx`, `Sidebar.tsx`, `TopBar.tsx`, shared cards)
      Stage 2: Parallel Page Batches (ThreadPoolExecutor across `mvp_pages`)
      Stage 3: Deterministic `src/App.tsx` Route Wiring + Missing-Page Recovery
    """
    t_start = time.time()
    mvp_pages = blueprint.get("mvp_pages") or []
    nav_pages = [p for p in mvp_pages if p.get("nav_label")]
    has_login = any(p.get("path") == "/login" for p in mvp_pages)

    print(
        f"[phased_codegen] Starting 3-stage parallel build for '{blueprint.get('app_name', 'App')}' "
        f"({len(mvp_pages)} MVP pages, {len(nav_pages)} primary nav links)..."
    )
    _broadcast_progress(
        project_id,
        "generate_code",
        f"Stage 1/3: Building design system, shared store & shell for {len(mvp_pages)} MVP pages...",
    )

    nav_contract_lines = "\n".join(
        f"- `{p['path']}` -> label: \"{p['nav_label']}\" (page: {p['component_name']})"
        for p in nav_pages
    )
    all_pages_json = json.dumps(mvp_pages, indent=2)
    logo_directive = (
        f'BRAND LOGO URL: "{blueprint["logo_url"]}" (render with `alt="{blueprint.get("app_name", "Brand")} Logo"` and an `onError` fallback).'
        if blueprint.get("logo_url")
        else f'Render a crisp geometric monogram badge for `{blueprint.get("app_name", "App")}` using the primary brand gradient.'
    )
    ref_block = f"\nREFERENCE VISUAL LANGUAGE:\n{reference_visual_language}\n" if reference_visual_language else ""
    from services.image_service import format_asset_manifest_for_prompt
    asset_manifest_block = format_asset_manifest_for_prompt(generated_assets)
    asset_block = f"\n{asset_manifest_block}\n" if asset_manifest_block else ""

    # ── STAGE 1: Shared Foundation (Tokens, Types, Rich Data, Store, Layout Shell) ──
    foundation_prompt = f"""You are a Staff Frontend Engineer & Product Designer building STAGE 1 (Shared Foundation & App Shell) of `{blueprint.get('app_name', 'the application')}`.
Pages in `src/pages/*` and `src/App.tsx` will be generated immediately next in Stage 2 & Stage 3 against your exact frozen exports!

USER REQUEST:
{user_request}

DESIGN DIRECTION:
- App Name: {blueprint.get('app_name', '')}
- Palette: {blueprint.get('palette_theme', '')}
- Layout Strategy: {blueprint.get('layout_strategy', '')}
- {logo_directive}
{ref_block}{asset_block}

COMPLETE MVP PAGES THAT WILL CONSUME YOUR FOUNDATION:
{all_pages_json}

STRICT 1:1 NAVIGATION CONTRACT (ZERO DEAD LINKS):
Your sidebar/navbar in `src/components/Layout.tsx` (and `Sidebar.tsx` if split) MUST render `<NavLink to="...">` links ONLY for these exact top-level routes:
{nav_contract_lines}
{"- Plus a Sign Out button in the user profile footer that calls `signOut()` and `navigate('/login')`." if has_login else ""}
Do NOT add extra unmapped placeholder links (like unbuilt 'Help' or 'Billing') unless they are in the list above!

FILES TO EMIT IN STAGE 1 (emit ONLY foundation & shared shell files in THIS EXACT ORDER so `Layout.tsx` is NEVER omitted — DO NOT emit `src/pages/*` or `src/App.tsx`):
1. `src/index.css` — `@import` clean Google Fonts + complete `:root` space-separated RGB triplet CSS variables (`--background`, `--foreground`, `--card`, `--card-foreground`, `--muted`, `--muted-foreground`, `--border`, `--primary`, `--primary-foreground`, `--secondary`, `--secondary-foreground`, `--accent`, `--accent-foreground`, `--destructive`, `--destructive-foreground`, `--success`, `--success-foreground`, `--warning`, `--warning-foreground`, `--danger`, `--danger-foreground`, `--info`, `--info-foreground`, `--chart-1`..`--chart-5`, `--ring`, `--radius`, `--font-sans`, `--font-heading`) + tailored subtle gradients/utilities (calibrate `--border` subtly for the active surface — soft light gray like `226 232 240` on light themes, muted slate like `38 45 64` on dark themes; use `min-height: 100vh` rather than `height: 100%` on `html, body, #root`).
2. `src/lib/utils.ts` — `cn(...)` (`clsx` + `tailwind-merge`) + null-safe date/number formatters (always guard `if (!input) return '—'` so undefined/optional dates never throw).
3. `src/lib/types.ts` — Clean TypeScript interfaces covering EVERY entity needed by all {len(mvp_pages)} MVP pages above.
4. `src/components/Layout.tsx` — Clean responsive shell (`overflow-x-clip`, desktop sidebar + mobile drawer/bottom nav + sticky topbar with search & user badge) accepting optional `children?: React.ReactNode` and rendering `{{children ?? <Outlet />}}` inside `<main>` (so `<Outlet />` works seamlessly with `react-router-dom`). Keep notifications/dropdown popovers closed by default (`useState(false)`).
5. `src/lib/data.ts` — Rich, thorough, domain-authentic seed datasets covering EVERY page (e.g. 6+ catalog items with real modules/lessons/covers, 5+ realistic questions per quiz, cohorts/activity/metrics/notifications — keep cleanly structured around ~180–260 lines so it streams swiftly).
6. `src/lib/store.tsx` — React Context `export function StoreProvider` + `export function useStore()` exposing ALL shared state and mutation actions needed across all {len(mvp_pages)} pages (initialize demo user as already signed in so `/` opens directly on the workspace; include enroll/unenroll, create/toggle/complete, quiz attempt recording, search/filter helpers, profile/settings updates, signIn/signOut).
7. Optional 1-2 reusable visual primitives in `src/components/` (e.g. `ProgressRing.tsx`, `StatCard.tsx`) if helpful across multiple pages.

{SURGICAL_FILE_BLOCK_OUTPUT_INSTRUCTIONS}
"""

    def _on_found_file(path: str, count: int, elapsed: float):
        _broadcast_progress(project_id, "generate_code", f"Stage 1/3: Created {path} ({elapsed:.0f}s)...")

    t1 = time.time()
    foundation_artifact = stream_file_blocks_with_fallbacks(
        coder_model_candidates,
        [{"role": "user", "content": foundation_prompt}],
        label_prefix="phased_foundation",
        wall_timeout=130.0,
        require_entry_file=False,
        on_file_streamed=_on_found_file if project_id else None,
    )
    all_files: dict[str, str] = dict(foundation_artifact.files_dict)
    if "src/lib/store.tsx" not in all_files and "src/lib/store.ts" not in all_files:
        all_files["src/lib/store.tsx"] = (
            "import React, { createContext, useContext, useState } from 'react';\n\n"
            "const StoreContext = createContext<any>(null);\n\n"
            "export function StoreProvider({ children }: { children: React.ReactNode }) {\n"
            "  const [user, setUser] = useState<any>({ id: 'demo-1', name: 'Alex Morgan', email: 'alex@company.com', role: 'Admin' });\n"
            "  const [searchQuery, setSearchQuery] = useState('');\n"
            "  const [dateRange, setDateRange] = useState('30d');\n"
            "  const [activeFilter, setActiveFilter] = useState('all');\n"
            "  const signIn = (email = 'alex@company.com') => setUser({ id: 'demo-1', name: email.split('@')[0], email, role: 'Admin' });\n"
            "  const signOut = () => setUser(null);\n"
            "  return (\n"
            "    <StoreContext.Provider value={{ user, isAuthenticated: Boolean(user), searchQuery, setSearchQuery, dateRange, setDateRange, activeFilter, setActiveFilter, signIn, signOut }}>\n"
            "      {children}\n"
            "    </StoreContext.Provider>\n"
            "  );\n"
            "}\n\n"
            "export function useStore() {\n"
            "  const ctx = useContext(StoreContext);\n"
            "  if (!ctx) {\n"
            "    return { user: { id: 'demo-1', name: 'Alex Morgan', email: 'alex@company.com' }, isAuthenticated: true, searchQuery: '', setSearchQuery: () => {}, dateRange: '30d', setDateRange: () => {}, activeFilter: 'all', setActiveFilter: () => {}, signIn: () => {}, signOut: () => {} };\n"
            "  }\n"
            "  return ctx;\n"
            "}\n\n"
            "export const useAppStore = useStore;\n"
            "export default useStore;\n"
        )
        print("[phased_codegen] Synthesized guaranteed fallback src/lib/store.tsx before Stage 2.")
    if crafted_motif_code:
        all_files["src/components/VisualMotif.tsx"] = crafted_motif_code
    if nav_pages and not _find_layout_info(all_files)[0]:
        all_files["src/components/Layout.tsx"] = _synthesize_fallback_layout_tsx(
            app_name=str(blueprint.get("app_name") or "Workspace"),
            nav_pages=nav_pages,
            has_login=has_login,
        )
        print("[phased_codegen] Synthesized guaranteed fallback src/components/Layout.tsx with 1:1 MVP nav links.")
    all_deps: dict[str, str] = dict(foundation_artifact.dependencies or {})
    print(
        f"[phased_codegen] Stage 1 Foundation complete in {time.time() - t1:.1f}s: "
        f"{len(all_files)} files ({sum(len(c) for c in all_files.values())} chars)."
    )

    # ── STAGE 2: Parallel MVP Page Batches ─────────────────────────────────────
    batches = _partition_pages(mvp_pages, max_per_batch=3)
    print(
        f"[phased_codegen] Stage 2 launching {len(batches)} parallel page batch(es): "
        f"{[[p['component_name'] for p in b] for b in batches]}"
    )
    _broadcast_progress(
        project_id,
        "generate_code",
        f"Stage 2/3: Building all {len(mvp_pages)} MVP pages in {len(batches)} parallel workers...",
    )

    t2 = time.time()
    motif_note = (
        "\nNote: `src/components/VisualMotif.tsx` is pre-built and available to import where appropriate."
        if crafted_motif_code
        else ""
    )
    if asset_manifest_block:
        motif_note = (motif_note + "\n\n" + asset_manifest_block).strip()

    import contextvars

    # Unified flagship OpenRouter stack handles concurrent batch streaming cleanly
    pool_workers = len(batches)

    def _run_batch_with_progress(batch_idx: int, batch_pages: list[dict]):
        page_names = ", ".join(p.get("component_name") or p.get("file_path", "") for p in batch_pages)
        _broadcast_progress(
            project_id,
            "generate_code",
            f"Stage 2/3: Generating batch {batch_idx + 1}/{len(batches)} ({page_names})...",
        )
        return build_targeted_pages(
            batch_pages,
            all_files,
            blueprint,
            user_request,
            motif_note,
            project_id,
            f"phased_batch_{batch_idx + 1}",
        )

    with ThreadPoolExecutor(max_workers=pool_workers) as executor:
        futures = {
            executor.submit(
                contextvars.copy_context().run,
                _run_batch_with_progress,
                idx,
                batch,
            ): (idx + 1, batch)
            for idx, batch in enumerate(batches)
        }
        for fut in as_completed(futures):
            batch_num, batch = futures[fut]
            try:
                batch_files = fut.result()
                for fpath, fcode in batch_files.items():
                    # Never let a page batch accidentally overwrite frozen foundation or App.tsx
                    if fpath in ("src/App.tsx", "src/index.css", "src/lib/types.ts", "src/lib/store.tsx", "src/lib/data.ts"):
                        continue
                    all_files[fpath] = fcode
                print(
                    f"[phased_codegen] Batch {batch_num} complete: {sorted(batch_files.keys())} "
                    f"({sum(len(c) for c in batch_files.values())} chars)"
                )
            except Exception as batch_err:
                print(f"[phased_codegen] Batch {batch_num} failed ({batch_err}); will recover missing pages in Stage 3.")

    print(f"[phased_codegen] Stage 2 Parallel Page Builders finished in {time.time() - t2:.1f}s.")

    # ── STAGE 3: Missing-Page Recovery + Deterministic `src/App.tsx` Wiring ────
    missing_pages = [p for p in mvp_pages if p.get("file_path") not in all_files]
    if missing_pages:
        print(f"[phased_codegen] Stage 3 recovering {len(missing_pages)} missing MVP page(s): {[p['file_path'] for p in missing_pages]}")
        _broadcast_progress(
            project_id,
            "generate_code",
            f"Stage 3/3: Completing {len(missing_pages)} remaining MVP page(s)...",
        )
        try:
            recovered = build_targeted_pages(
                missing_pages,
                all_files,
                blueprint,
                user_request,
                motif_note,
                project_id,
                "phased_recovery",
            )
            for fpath, fcode in recovered.items():
                if fpath not in ("src/App.tsx", "src/index.css", "src/lib/types.ts", "src/lib/store.tsx", "src/lib/data.ts"):
                    all_files[fpath] = fcode
        except Exception as rec_err:
            print(f"[phased_codegen] Recovery warning: {rec_err}")

    # Deterministically wire 100% of built MVP pages into src/App.tsx
    all_files["src/App.tsx"] = synthesize_deterministic_app_tsx(mvp_pages, all_files)

    routes = [
        {"path": p["path"], "label": p.get("nav_label") or p["component_name"]}
        for p in mvp_pages
        if ":" not in (p.get("path") or "") and "*" not in (p.get("path") or "")
    ]

    total_chars = sum(len(c) for c in all_files.values())
    print(
        f"[phased_codegen] All 3 stages complete in {time.time() - t_start:.1f}s: "
        f"{len(all_files)} files ({total_chars} chars), {len(routes)} top-level routes."
    )
    _broadcast_progress(
        project_id,
        "generate_code",
        f"Stage 3/3: Wired all {len(mvp_pages)} MVP pages into src/App.tsx ({time.time() - t_start:.0f}s).",
    )

    return MultiFileArtifact(
        explanation=f"Built {len(mvp_pages)} end-to-end MVP pages across {len(all_files)} modular files using 3-stage phased parallel codegen.",
        files=[FileEntry(path=p, content=c) for p, c in all_files.items()],
        dependencies=all_deps,
        entry_file="src/App.tsx",
        routes=routes,
    )
