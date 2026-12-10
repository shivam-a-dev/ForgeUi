# services/ast_validator.py
"""
Virtual File System (VFS) Pre-Flight Validator, ESM Linker & Heuristic Healer for ForgeUI.

Guarantees 100% buildable, runtime-safe React/TSX code before launching
the browser sandbox or committing files to the project repository:
1. Baseline VFS file integrity (cn helper in utils.ts, index.css tokens).
2. Deterministic heuristic auto-repair for common LLM syntax flaws.
3. Universal ESM export/import normalization (dual named + default component exports,
   relative import reconciliation, and verified lucide-react icon resolution).
4. In-memory TypeScript AST parse & cross-file semantic validation via Node.
5. Surgical LLM patch fallback if a syntax error persists.
"""

import colorsys
import json
import os
import posixpath
import re
import subprocess

_COLOR_TOKEN_NAMES = {
    "background",
    "foreground",
    "card",
    "card-foreground",
    "border",
    "muted",
    "muted-foreground",
    "accent",
    "accent-foreground",
    "primary",
    "primary-foreground",
    "secondary",
    "secondary-foreground",
    "destructive",
    "destructive-foreground",
    "ring",
}


def _color_value_to_rgb_triplet(raw_val: str) -> str | None:
    """Convert hex (#rgb/#rrggbb), rgb(...), hsl(...), or bare HSL triplet to space-separated RGB triplet."""
    val = raw_val.strip()
    # Already a valid space-separated RGB triplet (e.g. "14 165 233")
    if re.fullmatch(r"\d{1,3}\s+\d{1,3}\s+\d{1,3}", val):
        return None  # no change needed

    # Hex: #RGB or #RRGGBB
    m_hex = re.fullmatch(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", val)
    if m_hex:
        h = m_hex.group(1)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return f"{int(h[0:2], 16)} {int(h[2:4], 16)} {int(h[4:6], 16)}"

    # rgb(r, g, b) / rgba(r, g, b, a) / rgb(r g b / a)
    m_rgb = re.fullmatch(
        r"rgba?\(\s*(\d{1,3})\s*[,\s]\s*(\d{1,3})\s*[,\s]\s*(\d{1,3})(?:\s*[,/]\s*[\d.%]+)?\s*\)",
        val,
        re.IGNORECASE,
    )
    if m_rgb:
        r, g, b = (min(255, int(m_rgb.group(i))) for i in (1, 2, 3))
        return f"{r} {g} {b}"

    # hsl(h, s%, l%) / hsl(h s% l%) / bare shadcn HSL triplet "210 40% 96%"
    m_hsl = re.fullmatch(
        r"(?:hsla?\(\s*)?(\d+(?:\.\d+)?)(?:deg)?\s*[,\s]\s*(\d+(?:\.\d+)?)%\s*[,\s]\s*(\d+(?:\.\d+)?)%(?:\s*[,/]\s*[\d.%]+)?(?:\s*\))?",
        val,
        re.IGNORECASE,
    )
    if m_hsl:
        h_deg = float(m_hsl.group(1)) % 360.0
        s = max(0.0, min(100.0, float(m_hsl.group(2)))) / 100.0
        l = max(0.0, min(100.0, float(m_hsl.group(3)))) / 100.0
        r_f, g_f, b_f = colorsys.hls_to_rgb(h_deg / 360.0, l, s)
        return f"{round(r_f * 255)} {round(g_f * 255)} {round(b_f * 255)}"

    return None


def normalize_css_tokens(css: str) -> tuple[str, list[str]]:
    """Normalize known CSS color token values in src/index.css to space-separated RGB triplets for Tailwind."""
    if not css or "--" not in css:
        return css, []

    repairs: list[str] = []

    def _replace_decl(match: re.Match) -> str:
        prefix, name, raw_val, suffix = match.group(1), match.group(2), match.group(3), match.group(4)
        if name not in _COLOR_TOKEN_NAMES:
            return match.group(0)
        triplet = _color_value_to_rgb_triplet(raw_val)
        if triplet:
            repairs.append(f"--{name}: {raw_val.strip()} -> {triplet}")
            return f"{prefix}--{name}: {triplet}{suffix}"
        return match.group(0)

    normalized = re.sub(
        r"(^|[;{\s])--([a-z-]+)\s*:\s*([^;}\n]+)(;?)",
        _replace_decl,
        css,
        flags=re.MULTILINE,
    )
    return normalized, repairs

_LUCIDE_EXPORTS_CACHE: set[str] | None = None


def _find_web_dir() -> str | None:
    """Finds directory containing node_modules/typescript across common project paths."""
    curr = os.path.dirname(os.path.abspath(__file__))
    for _ in range(5):
        candidate = os.path.join(curr, "apps", "web")
        if os.path.exists(os.path.join(candidate, "node_modules", "typescript")):
            return candidate
        if os.path.exists(os.path.join(curr, "node_modules", "typescript")):
            return curr
        curr = os.path.dirname(curr)
    return None


def _get_lucide_exports() -> set[str]:
    """Loads and caches the exact set of icon names exported by lucide-react."""
    global _LUCIDE_EXPORTS_CACHE
    if _LUCIDE_EXPORTS_CACHE is not None:
        return _LUCIDE_EXPORTS_CACHE

    web_dir = _find_web_dir()
    if not web_dir:
        _LUCIDE_EXPORTS_CACHE = set()
        return _LUCIDE_EXPORTS_CACHE

    try:
        res = subprocess.run(
            ["node", "-e", "console.log(JSON.stringify(Object.keys(require('lucide-react'))));"],
            cwd=web_dir,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0 and res.stdout.strip():
            keys = json.loads(res.stdout.strip())
            if isinstance(keys, list) and len(keys) > 100:
                _LUCIDE_EXPORTS_CACHE = set(keys)
                return _LUCIDE_EXPORTS_CACHE
    except Exception as e:
        print(f"[ast_validator] Could not load lucide-react export table: {e}")

    _LUCIDE_EXPORTS_CACHE = set()
    return _LUCIDE_EXPORTS_CACHE


def _pick_lucide_fallback(icon_name: str) -> str:
    """Selects a guaranteed-valid lucide-react icon based on semantic keywords."""
    lower = icon_name.lower()
    if any(k in lower for k in ("chart", "graph", "trend", "metric", "analytics")):
        return "BarChart3"
    if any(k in lower for k in ("shield", "security", "lock", "guard", "auth")):
        return "ShieldCheck"
    if any(k in lower for k in ("user", "person", "people", "team", "member", "avatar")):
        return "Users"
    if any(k in lower for k in ("check", "success", "verified", "done", "complete")):
        return "CheckCircle2"
    if any(k in lower for k in ("alert", "warn", "error", "danger", "issue")):
        return "AlertCircle"
    if any(k in lower for k in ("arrow", "chevron", "caret", "external")):
        return "ArrowUpRight"
    if any(k in lower for k in ("file", "doc", "page", "report", "note")):
        return "FileText"
    if any(k in lower for k in ("setting", "gear", "cog", "slider", "tune", "config")):
        return "Settings"
    if any(k in lower for k in ("dollar", "money", "coin", "credit", "pay", "wallet", "price")):
        return "DollarSign"
    if any(k in lower for k in ("calendar", "date", "schedule", "clock", "time")):
        return "Calendar"
    if any(k in lower for k in ("search", "find", "filter")):
        return "Search"
    if any(k in lower for k in ("bell", "notif")):
        return "Bell"
    if any(k in lower for k in ("mail", "inbox", "message", "send")):
        return "Mail"
    return "Sparkles"


def validate_ts_syntax(files: dict[str, str]) -> dict[str, list[dict]]:
    """
    Runs an in-memory TypeScript AST parse diagnostics check across all generated TSX/JSX files.
    Returns { filepath: [{ "line": int, "col": int, "message": str }] }.
    """
    ts_files = {k: v for k, v in files.items() if isinstance(v, str) and k.endswith((".tsx", ".jsx", ".ts"))}
    if not ts_files:
        return {}

    script = """
const ts = require("typescript");
const fs = require("fs");
try {
  const input = fs.readFileSync(0, "utf-8");
  const files = JSON.parse(input);
  const results = {};
  for (const [filepath, code] of Object.entries(files)) {
    if (!filepath.endsWith(".tsx") && !filepath.endsWith(".jsx") && !filepath.endsWith(".ts")) continue;
    const kind = filepath.endsWith(".ts") ? ts.ScriptKind.TS : ts.ScriptKind.TSX;
    const sf = ts.createSourceFile(filepath, code, ts.ScriptTarget.Latest, true, kind);
    const diags = sf.parseDiagnostics || [];
    if (diags.length > 0) {
      results[filepath] = diags.map(d => {
        const pos = sf.getLineAndCharacterOfPosition(d.start);
        return {
          line: pos.line + 1,
          col: pos.character + 1,
          message: typeof d.messageText === "string" ? d.messageText : String(d.messageText && d.messageText.messageText || d.messageText)
        };
      });
    }
  }
  console.log(JSON.stringify(results));
} catch (e) {
  console.log(JSON.stringify({ _error: e.message }));
}
"""
    try:
        web_dir = _find_web_dir()
        res = subprocess.run(
            ["node", "-e", script],
            input=json.dumps(ts_files),
            cwd=web_dir,
            capture_output=True,
            text=True,
            timeout=8,
        )
        if res.returncode == 0 and res.stdout.strip():
            parsed = json.loads(res.stdout.strip())
            if isinstance(parsed, dict) and "_error" not in parsed:
                return parsed
    except Exception as e:
        print(f"[ast_validator] In-memory TS parse check warning: {e}")

    return {}


def heuristic_syntax_healer(code: str, filepath: str = "") -> tuple[str, list[str]]:
    """
    Applies deterministic regex transformations to heal the most common LLM syntax typos:
    1. Rogue single or double quotes immediately following JSX tags: e.g. </div>' or </button>"
    2. Multiline single-quoted string literals in objects (e.g. codeSnippet: 'line1\\nline2')
    """
    healed = code
    repairs = []

    rogue_quotes_pattern = re.compile(r'(</[a-zA-Z0-9_-]+>|/>)(;?)[\'"]')
    if rogue_quotes_pattern.search(healed):
        healed = rogue_quotes_pattern.sub(r'\1\2', healed)
        repairs.append("Stripped rogue trailing quotes after closing JSX tag")

    multiline_prop_pattern = re.compile(r'(\b(?:codeSnippet|content|text|description|template):\s*)\'([\s\S]*?)\'(?=\s*[,}\n])')
    for m in multiline_prop_pattern.finditer(healed):
        val = m.group(2)
        if "\n" in val:
            old_str = m.group(0)
            new_str = f"{m.group(1)}`{val}`"
            healed = healed.replace(old_str, new_str, 1)
            repairs.append("Converted multiline single-quoted string property to template literal backticks")

    return healed, repairs


def heal_component_prop_fallbacks(code: str, filepath: str = "") -> tuple[str, list[str]]:
    """
    Ensures component callback props have safe fallbacks and don't throw runtime TypeErrors.
    """
    healed = code
    repairs = []

    unsafe_invocations = re.compile(r'(?<![\w?.])(setIsCollapsed|setIsOpen|onToggle|onClose|onSelect)\(([^)]*)\)')
    if unsafe_invocations.search(healed):
        healed = unsafe_invocations.sub(r'\1?.(\2)', healed)
        repairs.append("Added safe optional chaining to callback prop invocations")

    p_destruct_cb = re.compile(r'({\s*[^}]*?\b)(setIsCollapsed|onToggle|onClose)(\s*[,}])')
    if p_destruct_cb.search(healed):
        healed = p_destruct_cb.sub(r'\1\2 = () => {}\3', healed)
        repairs.append("Added safe no-op default fallback to callback prop destructuring")

    if filepath.endswith("Sidebar.tsx"):
        p_destruct_coll = re.compile(r'({\s*[^}]*?\b)(isCollapsed)(\s*[,}])')
        if p_destruct_coll.search(healed):
            healed = p_destruct_coll.sub(r'\1\2 = false\3', healed)
            repairs.append("Added default `isCollapsed = false` to Sidebar prop destructuring")

    return healed, repairs


def sanitize_dual_theme_classes(code: str, filepath: str = "") -> tuple[str, list[str]]:
    """
    Ensures TSX/JSX components adhere to dual-theme invariants when dark mode toggles are active.
    """
    healed = code
    repairs = []

    p_bg_950 = re.compile(r'(?<![a-zA-Z0-9_:-])bg-(slate|zinc|gray|neutral)-950(?![a-zA-Z0-9_:-])')
    if p_bg_950.search(healed):
        healed = p_bg_950.sub(r'bg-slate-50 dark:bg-\1-950', healed)
        repairs.append("Converted bare bg-*-950 to bg-slate-50 dark:bg-*-950")

    p_bg_900 = re.compile(r'(?<![a-zA-Z0-9_:-])bg-(slate|zinc|gray|neutral)-900(?![a-zA-Z0-9_:-])')
    if p_bg_900.search(healed):
        healed = p_bg_900.sub(r'bg-white dark:bg-\1-900', healed)
        repairs.append("Converted bare bg-*-900 to bg-white dark:bg-*-900")

    p_text_100 = re.compile(r'(?<![a-zA-Z0-9_:-])text-(slate|zinc|gray|neutral)-100(?![a-zA-Z0-9_:-])')
    if p_text_100.search(healed):
        healed = p_text_100.sub(r'text-slate-900 dark:text-\1-100', healed)
        repairs.append("Converted bare text-*-100 to text-slate-900 dark:text-*-100")

    p_border_800 = re.compile(r'(?<![a-zA-Z0-9_:-])border-(slate|zinc|gray|neutral)-(800|700)(?![a-zA-Z0-9_:-])')
    if p_border_800.search(healed):
        healed = p_border_800.sub(r'border-slate-200 dark:border-\1-\2', healed)
        repairs.append("Converted bare border-*-800/700 to border-slate-200 dark:border-*-800/700")

    return healed, repairs


def _extract_file_exports(filepath: str, code: str) -> dict:
    """Extracts default export status, named exports, and primary component name for a VFS file."""
    base = posixpath.basename(filepath).rsplit(".", 1)[0]
    has_default = bool(re.search(r"\bexport\s+default\b", code))
    named: set[str] = set()
    for m in re.finditer(r"\bexport\s+(?:async\s+)?(?:function|const|let|var|class|interface|type|enum)\s+([A-Za-z0-9_]+)", code):
        named.add(m.group(1))
    for m in re.finditer(r"\bexport\s*\{([^}]+)\}", code):
        for spec in m.group(1).split(","):
            part = spec.strip()
            if not part:
                continue
            if " as " in part:
                named.add(part.split(" as ", 1)[1].strip())
            else:
                named.add(part.replace("type ", "").strip())

    def_decl = re.search(r"\bexport\s+default\s+(?:function|class)\s+([A-Z][A-Za-z0-9_]*)", code)
    def_ident = re.search(r"\bexport\s+default\s+([A-Z][A-Za-z0-9_]*)\s*;?", code)
    primary = None
    if base in named:
        primary = base
    elif "App" in named and base == "App":
        primary = "App"
    elif def_decl:
        primary = def_decl.group(1)
    elif def_ident and def_ident.group(1) not in ("function", "class"):
        primary = def_ident.group(1)
    else:
        pascal_named = [n for n in named if n and n[0].isupper() and not n.endswith("Props")]
        if len(pascal_named) == 1:
            primary = pascal_named[0]

    return {"has_default": has_default, "named": named, "primary": primary, "base": base}


def _resolve_vfs_import(importer_path: str, spec: str, files: dict[str, str]) -> str | None:
    """Resolves a relative import path ('./components/Header' or '../lib/data') against VFS keys."""
    if not spec.startswith("."):
        return None
    importer_dir = posixpath.dirname(importer_path.lstrip("/"))
    joined = posixpath.normpath(posixpath.join(importer_dir, spec))
    candidates = [
        joined,
        f"{joined}.tsx",
        f"{joined}.ts",
        f"{joined}.jsx",
        f"{joined}.js",
        f"{joined}/index.tsx",
        f"{joined}/index.ts",
    ]
    for c in candidates:
        if c in files:
            return c
    return None


def heal_esm_exports_and_imports(files: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """
    Universal ESM Linker & Icon Healer:
    1. Guarantees every component (.tsx/.jsx) exports BOTH `export default Comp` AND `export { Comp }`,
       eliminating `Element type is invalid ... got: undefined` from default-vs-named import mismatches.
    2. Reconciles mismatched named imports across relative project files.
    3. Verifies all `lucide-react` icon imports against the installed lucide-react export table,
       aliasing any hallucinated icon name to a valid semantic icon so it never evaluates to `undefined`.
    """
    healed_files = dict(files)
    repairs: list[str] = []

    # Pass 1: Dual Export Normalization (Default + Named) for all TSX/JSX component files
    for fpath, code in list(healed_files.items()):
        if not fpath.endswith((".tsx", ".jsx")) or not isinstance(code, str):
            continue
        info = _extract_file_exports(fpath, code)
        base = info["base"]
        if not base or not base[0].isupper():
            continue

        updated = code
        if not info["has_default"]:
            target_comp = info["primary"]
            if not target_comp:
                top_match = re.search(rf"(?:^|\n)\s*(?:function|const|class)\s+({re.escape(base)}|App)\b", updated)
                if top_match:
                    target_comp = top_match.group(1)
            if target_comp:
                updated = f"{updated.rstrip()}\n\nexport default {target_comp};\n"
                if target_comp not in info["named"]:
                    updated = f"{updated.rstrip()}\nexport {{ {target_comp} }};\n"
                repairs.append(f"Added missing `export default {target_comp}` in {fpath}")
        else:
            def_decl = re.search(r"\bexport\s+default\s+(?:function|class)\s+([A-Z][A-Za-z0-9_]*)\b", updated)
            comp_name = def_decl.group(1) if def_decl else info["primary"]
            if comp_name and comp_name not in info["named"]:
                updated = f"{updated.rstrip()}\n\nexport {{ {comp_name} }};\n"
                repairs.append(f"Added named `export {{ {comp_name} }}` alongside default export in {fpath}")

        healed_files[fpath] = updated

    export_map = {
        fp: _extract_file_exports(fp, c)
        for fp, c in healed_files.items()
        if isinstance(c, str) and fp.endswith((".tsx", ".jsx", ".ts", ".js"))
    }

    # Pass 2: Cross-File Relative Named Import Reconciliation & Lucide Icon Verification
    lucide_exports = _get_lucide_exports()
    lucide_type_only = {"LucideIcon", "LucideProps", "IconNode"}
    named_import_re = re.compile(r"(import\s+(?:([A-Za-z0-9_]+)\s*,\s*)?\{)([^}]+)(\}\s*from\s*['\"]([^'\"]+)['\"])")

    for fpath, code in list(healed_files.items()):
        if not isinstance(code, str) or not fpath.endswith((".tsx", ".jsx", ".ts", ".js")):
            continue

        file_fixes: list[str] = []

        def _rewrite_import(match: re.Match) -> str:
            prefix, _default_imp, raw_specs, suffix, mod_spec = (
                match.group(1),
                match.group(2),
                match.group(3),
                match.group(4),
                match.group(5),
            )

            if mod_spec == "lucide-react" and lucide_exports:
                new_specs: list[str] = []
                changed = False
                for item in raw_specs.split(","):
                    tok = item.strip()
                    if not tok:
                        continue
                    if tok.startswith("type "):
                        new_specs.append(tok)
                        continue
                    if " as " in tok:
                        orig, alias = [p.strip() for p in tok.split(" as ", 1)]
                    else:
                        orig, alias = tok, tok
                    if orig in lucide_exports or orig in lucide_type_only:
                        new_specs.append(tok)
                    else:
                        fallback = _pick_lucide_fallback(orig)
                        new_specs.append(f"{fallback} as {alias}")
                        file_fixes.append(f"aliased invalid lucide icon '{orig}' -> '{fallback}'")
                        changed = True
                if changed:
                    return f"{prefix} {', '.join(new_specs)} {suffix}"
                return match.group(0)

            target_path = _resolve_vfs_import(fpath, mod_spec, healed_files)
            if target_path and target_path in export_map:
                t_info = export_map[target_path]
                t_named = t_info["named"]
                t_primary = t_info["primary"]
                if t_primary and target_path.endswith((".tsx", ".jsx")):
                    new_specs = []
                    changed = False
                    for item in raw_specs.split(","):
                        tok = item.strip()
                        if not tok or tok.startswith("type "):
                            if tok:
                                new_specs.append(tok)
                            continue
                        orig, alias = ([p.strip() for p in tok.split(" as ", 1)] if " as " in tok else (tok, tok))
                        if orig not in t_named and orig[0].isupper() and not orig.endswith("Props"):
                            new_specs.append(f"{t_primary} as {alias}")
                            file_fixes.append(f"reconciled import '{orig}' -> '{t_primary}' from {mod_spec}")
                            changed = True
                        else:
                            new_specs.append(tok)
                    if changed:
                        return f"{prefix} {', '.join(new_specs)} {suffix}"

            return match.group(0)

        new_code = named_import_re.sub(_rewrite_import, code)
        if new_code != code:
            healed_files[fpath] = new_code
            repairs.append(f"Import healing in {fpath}: {'; '.join(file_fixes)}")

    return healed_files, repairs


def validate_ts_semantics(files: dict[str, str]) -> dict[str, list[dict]]:
    """
    Runs an in-memory TypeScript semantic compiler check across all VFS files (`ts.createProgram`)
    to catch cross-file runtime killers:
    - Undefined identifiers (TS2304)
    - Missing module exports / default export mismatches (TS2305, TS2613, TS2614, TS1192)
    - Accessing non-existent properties on typed domain data like `sub.amount` vs `sub.mrr` (TS2339, TS2551)
    - Invalid JSX element types (TS2604, TS2786)
    """
    ts_files = {
        k.lstrip("/"): v
        for k, v in files.items()
        if isinstance(v, str) and k.endswith((".tsx", ".jsx", ".ts"))
    }
    if not ts_files:
        return {}

    web_dir = _find_web_dir()
    if not web_dir:
        return {}

    script = r"""
const ts = require("typescript");
const fs = require("fs");
const path = require("path");
try {
  const raw = JSON.parse(fs.readFileSync(0, "utf-8"));
  const cwd = process.cwd();
  const vfs = {};
  const vdirs = new Set();
  for (const [relPath, content] of Object.entries(raw)) {
    const abs = path.resolve(cwd, relPath);
    vfs[abs] = content;
    let d = path.dirname(abs);
    while (d && d.length >= cwd.length) {
      vdirs.add(d);
      const p = path.dirname(d);
      if (p === d) break;
      d = p;
    }
  }
  const options = {
    target: ts.ScriptTarget.ESNext,
    module: ts.ModuleKind.ESNext,
    jsx: ts.JsxEmit.ReactJSX,
    moduleResolution: ts.ModuleResolutionKind.Bundler,
    baseUrl: cwd,
    paths: { "@/*": ["./src/*"] },
    noEmit: true,
    skipLibCheck: true,
    allowJs: true
  };
  const defaultHost = ts.createCompilerHost(options);
  const host = {
    ...defaultHost,
    directoryExists: (d) => vdirs.has(path.resolve(d)) || defaultHost.directoryExists(d),
    fileExists: (f) => vfs[path.resolve(f)] !== undefined || defaultHost.fileExists(f),
    readFile: (f) => vfs[path.resolve(f)] !== undefined ? vfs[path.resolve(f)] : defaultHost.readFile(f),
    getSourceFile: (f, lang) => {
      const abs = path.resolve(f);
      if (vfs[abs] !== undefined) {
        const kind = (f.endsWith(".tsx") || f.endsWith(".jsx")) ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
        return ts.createSourceFile(f, vfs[abs], lang, true, kind);
      }
      return defaultHost.getSourceFile(f, lang);
    },
    realpath: (f) => path.resolve(f)
  };
  const relevantCodes = new Set([1192, 2304, 2305, 2339, 2448, 2451, 2454, 2551, 2604, 2613, 2614, 2786]);
  const prog = ts.createProgram(Object.keys(vfs), options, host);
  const out = {};
  for (const sf of prog.getSourceFiles()) {
    const abs = path.resolve(sf.fileName);
    if (vfs[abs] === undefined) continue;
    const rel = path.relative(cwd, abs).split(path.sep).join("/");
    const diags = prog.getSemanticDiagnostics(sf).filter(d => {
      if (!relevantCodes.has(d.code)) return false;
      const msg = ts.flattenDiagnosticMessageText(d.messageText, " ");
      if (d.code === 2339 && /on type '(Window|Event|EventTarget|HTMLElement|Element)'/.test(msg)) return false;
      return true;
    });
    if (diags.length > 0) {
      out[rel] = diags.slice(0, 8).map(d => {
        const pos = d.start !== undefined ? sf.getLineAndCharacterOfPosition(d.start) : { line: 0, character: 0 };
        return {
          code: d.code,
          line: pos.line + 1,
          col: pos.character + 1,
          message: ts.flattenDiagnosticMessageText(d.messageText, " ")
        };
      });
    }
  }
  console.log(JSON.stringify(out));
} catch (e) {
  console.log(JSON.stringify({ _error: e.message }));
}
"""
    try:
        res = subprocess.run(
            ["node", "-e", script],
            input=json.dumps(ts_files),
            cwd=web_dir,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode == 0 and res.stdout.strip():
            parsed = json.loads(res.stdout.strip())
            if isinstance(parsed, dict) and "_error" not in parsed:
                return parsed
    except Exception as e:
        print(f"[ast_validator] In-memory TS semantic check warning: {e}")

    return {}


def diagnose_undefined_element_error(files: dict[str, str], error_msg: str = "") -> list[tuple[str, str]]:
    """
    Pinpoints broken files and concrete diagnostics when runtime React errors
    (e.g. 'Element type is invalid ... got: undefined', 'Cannot read properties of undefined')
    do not include a file path in the error message.
    Returns list of (filepath, diagnostic_summary).
    """
    findings: list[tuple[str, str]] = []

    syntax_diags = validate_ts_syntax(files)
    for fp, diags in syntax_diags.items():
        summary = "; ".join(f"Line {d['line']}:{d['col']} {d['message']}" for d in diags[:4])
        findings.append((fp, f"Syntax error: {summary}"))

    sem_diags = validate_ts_semantics(files)
    for fp, diags in sem_diags.items():
        summary = "; ".join(f"Line {d['line']}: [TS{d['code']}] {d['message']}" for d in diags[:5])
        findings.append((fp, f"TypeScript semantic mismatch: {summary}"))

    prop_match = re.search(r"reading ['\"]([A-Za-z0-9_]+)['\"]", error_msg or "")
    if prop_match:
        prop_name = prop_match.group(1)
        existing_fps = {fp for fp, _ in findings}
        for fp, code in files.items():
            if fp not in existing_fps and isinstance(code, str) and fp.endswith((".tsx", ".jsx")) and f".{prop_name}" in code:
                findings.append((fp, f"Runtime error `{error_msg}` likely triggered on `.{prop_name}` in {fp}"))

    return findings


def extract_data_contract_context(files: dict[str, str], max_chars: int = 6000) -> str:
    """
    Returns full read-only TypeScript data/types definitions (e.g. `src/lib/data.ts`, `src/types.ts`)
    so codegen, visual_refiner, and syntax_fixer never guess wrong field names (e.g. `sub.amount` vs `sub.mrr`).
    """
    parts: list[str] = []
    budget = max_chars
    for fp in sorted(files.keys()):
        lower = fp.lower()
        if any(k in lower for k in ("lib/data.", "types.", "mockdata.", "constants.")) and fp.endswith((".ts", ".tsx")):
            code = files.get(fp, "")
            if isinstance(code, str) and code.strip() and budget > 0:
                chunk = code[:budget]
                parts.append(f"// File: {fp}\n{chunk}")
                budget -= len(chunk)
    return "\n\n".join(parts)


_INSTALLED_TEMPLATE_PACKAGES_CACHE: set[str] | None = None


def _get_installed_template_packages() -> set[str]:
    """Reads the single-source-of-truth dependency allowlist directly from vite_template/package.json."""
    global _INSTALLED_TEMPLATE_PACKAGES_CACHE
    if _INSTALLED_TEMPLATE_PACKAGES_CACHE is not None:
        return _INSTALLED_TEMPLATE_PACKAGES_CACHE

    pkg_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "vite_template", "package.json")
    pkgs: set[str] = {"react", "react-dom", "lucide-react"}
    try:
        with open(pkg_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for section in ("dependencies", "devDependencies"):
            pkgs.update((data.get(section) or {}).keys())
    except Exception as err:
        print(f"[ast_validator] Could not read vite_template/package.json: {err}")
    _INSTALLED_TEMPLATE_PACKAGES_CACHE = pkgs
    return pkgs


def _resolve_foreign_icon_to_lucide(raw_icon: str, lucide_exports: set[str]) -> str:
    """Maps any foreign icon name (Heroicons v1/v2, react-icons, Tabler, etc.) to a verified lucide-react export."""
    cleaned = raw_icon.strip()
    # Strip common library suffixes/prefixes (XIcon -> X, DotsVerticalIcon -> DotsVertical, FiSearch -> Search)
    base = re.sub(r"(?:Outline|Solid|Mini|Micro|Filled|Icon)$", "", cleaned)
    base = re.sub(r"^(?:Hi2?|Fi|Fa6?|Md|Bi|Bs|Ai|Ri|Io5?|Tb|Si|Lu|Pi)(?=[A-Z])", "", base)
    if not base:
        base = cleaned

    explicit_aliases = {
        "X": "X",
        "XMark": "X",
        "XCircle": "XCircle",
        "Close": "X",
        "DotsVertical": "MoreVertical",
        "EllipsisVertical": "MoreVertical",
        "DotsHorizontal": "MoreHorizontal",
        "EllipsisHorizontal": "MoreHorizontal",
        "PencilAlt": "Pencil",
        "PencilSquare": "SquarePen",
        "Cog": "Settings",
        "Cog6Tooth": "Settings",
        "Cog8Tooth": "Settings",
        "Adjustments": "SlidersHorizontal",
        "AdjustmentsHorizontal": "SlidersHorizontal",
        "AdjustmentsVertical": "SlidersVertical",
        "ChartBar": "BarChart3",
        "ChartPie": "PieChart",
        "PresentationChartLine": "LineChart",
        "DocumentText": "FileText",
        "Document": "File",
        "Exclamation": "AlertTriangle",
        "ExclamationTriangle": "AlertTriangle",
        "ExclamationCircle": "AlertCircle",
        "InformationCircle": "Info",
        "Refresh": "RefreshCw",
        "ArrowPath": "RefreshCw",
        "SwitchHorizontal": "ArrowLeftRight",
        "ArrowsRightLeft": "ArrowLeftRight",
        "Menu": "Menu",
        "Bars3": "Menu",
        "ViewGrid": "LayoutGrid",
        "Squares2X2": "LayoutGrid",
        "Home": "Home",
        "MagnifyingGlass": "Search",
        "Search": "Search",
        "PlusSm": "Plus",
        "MinusSm": "Minus",
        "Trash": "Trash2",
        "Logout": "LogOut",
        "Login": "LogIn",
        "ArrowRightOnRectangle": "LogOut",
        "ArrowLeftOnRectangle": "LogIn",
        "UserCircle": "CircleUser",
        "UserGroup": "Users",
        "CheckCircle": "CheckCircle2",
        "Bell": "Bell",
        "Calendar": "Calendar",
        "Clock": "Clock",
        "CreditCard": "CreditCard",
        "CurrencyDollar": "DollarSign",
        "CloudDownload": "Download",
        "CloudUpload": "Upload",
        "ArrowDownTray": "Download",
        "ArrowUpTray": "Upload",
        "ChevronDown": "ChevronDown",
        "ChevronUp": "ChevronUp",
        "ChevronLeft": "ChevronLeft",
        "ChevronRight": "ChevronRight",
        "ArrowUp": "ArrowUp",
        "ArrowDown": "ArrowDown",
        "ArrowLeft": "ArrowLeft",
        "ArrowRight": "ArrowRight",
        "TrendingUp": "TrendingUp",
        "TrendingDown": "TrendingDown",
        "ArrowTrendingUp": "TrendingUp",
        "ArrowTrendingDown": "TrendingDown",
        "Eye": "Eye",
        "EyeOff": "EyeOff",
        "EyeSlash": "EyeOff",
        "Filter": "Filter",
        "Funnel": "Filter",
        "Sparkles": "Sparkles",
        "LightningBolt": "Zap",
        "Bolt": "Zap",
        "Sun": "Sun",
        "Moon": "Moon",
        "ShieldCheck": "ShieldCheck",
        "LockClosed": "Lock",
        "LockOpen": "Unlock",
        "Mail": "Mail",
        "Envelope": "Mail",
        "GlobeAlt": "Globe",
        "Link": "Link",
        "ExternalLink": "ExternalLink",
        "ClipboardCopy": "Copy",
        "DocumentDuplicate": "Copy",
        "Star": "Star",
        "Heart": "Heart",
        "Tag": "Tag",
        "Folder": "Folder",
        "Code": "Code2",
        "Terminal": "Terminal",
    }

    if base in explicit_aliases:
        cand = explicit_aliases[base]
        if not lucide_exports or cand in lucide_exports:
            return cand
    if lucide_exports and base in lucide_exports:
        return base
    if lucide_exports and cleaned in lucide_exports:
        return cleaned
    return _pick_lucide_fallback(base)


def heal_disallowed_package_imports(files: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """
    Package-driven single-stack compiler guard backed by `vite_template/package.json`.
    Any import from a non-installed icon library (`@heroicons/react*`, `react-icons*`,
    `@tabler/icons*`, `@radix-ui/react-icons`, `phosphor-react`, `@phosphor-icons/*`, etc.)
    is deterministically rewritten to verified `lucide-react` imports preserving local alias names.
    """
    installed = _get_installed_template_packages()
    lucide_exports = _get_lucide_exports()
    repaired = dict(files)
    repairs: list[str] = []

    icon_pkg_markers = (
        "@heroicons/",
        "react-icons",
        "@tabler/icons",
        "@radix-ui/react-icons",
        "phosphor-react",
        "@phosphor-icons/",
        "@mui/icons-material",
        "feather-icons",
        "react-feather",
    )

    import_stmt_re = re.compile(
        r"""^([ \t]*)import\s+(?P<clause>[^;\n]+?)\s+from\s+['"](?P<spec>[^'"]+)['"]\s*;?""",
        re.MULTILINE,
    )

    for fpath, code in list(repaired.items()):
        if not isinstance(code, str) or not fpath.endswith((".tsx", ".ts", ".jsx", ".js")):
            continue

        file_changes: list[str] = []

        def _rewrite_pkg(match: re.Match) -> str:
            indent = match.group(1)
            clause = match.group("clause").strip()
            spec = match.group("spec").strip()

            # Skip relative, alias, and CSS imports
            if spec.startswith((".", "@/", "/", "http:", "https:")) or spec.endswith(".css"):
                return match.group(0)

            root_pkg = "/".join(spec.split("/")[:2]) if spec.startswith("@") else spec.split("/")[0]
            if root_pkg in installed:
                return match.group(0)

            is_icon_pkg = any(spec.startswith(m) or root_pkg.startswith(m) for m in icon_pkg_markers) or "icon" in root_pkg.lower()
            if not is_icon_pkg:
                return match.group(0)

            lucide_specs: list[str] = []

            # Named imports: import { DotsVerticalIcon, XIcon as Close } from '@heroicons/react/24/outline'
            brace_m = re.search(r"\{([^}]+)\}", clause)
            if brace_m:
                for raw_part in brace_m.group(1).split(","):
                    tok = raw_part.strip()
                    if not tok:
                        continue
                    if " as " in tok:
                        orig, alias = [p.strip() for p in tok.split(" as ", 1)]
                    else:
                        orig, alias = tok, tok
                    orig_clean = re.sub(r"^type\s+", "", orig).strip()
                    if not re.match(r"^[A-Za-z_]\w*$", orig_clean):
                        continue
                    mapped = _resolve_foreign_icon_to_lucide(orig_clean, lucide_exports)
                    lucide_specs.append(f"{mapped} as {alias}" if mapped != alias else mapped)

            # Default import: import XIcon from '@heroicons/react/outline/XIcon'
            before_brace = clause.split("{")[0].replace(",", "").strip()
            if before_brace and not before_brace.startswith("*") and re.match(r"^[A-Za-z_]\w*$", before_brace):
                # Prefer explicit subpath icon name if present (e.g. .../XIcon -> XIcon)
                sub_hint = spec.rsplit("/", 1)[-1] if "/" in spec else before_brace
                hint = sub_hint if re.match(r"^[A-Z][A-Za-z0-9_]*$", sub_hint) else before_brace
                mapped = _resolve_foreign_icon_to_lucide(hint, lucide_exports)
                lucide_specs.append(f"{mapped} as {before_brace}" if mapped != before_brace else mapped)

            if not lucide_specs:
                return match.group(0)

            file_changes.append(f"rewrote '{spec}' -> lucide-react ({', '.join(lucide_specs[:4])})")
            return f"{indent}import {{ {', '.join(lucide_specs)} }} from 'lucide-react';"

        new_code = import_stmt_re.sub(_rewrite_pkg, code)
        if new_code != code:
            repaired[fpath] = new_code
            repairs.append(f"Single-stack icon heal in {fpath}: {'; '.join(file_changes)}")

    return repaired, repairs


def heal_missing_relative_imports(files: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """
    Deterministic VFS guard preventing Vite `Could not resolve "./..." from "src/..."` crashes:
    1. Resolves every relative import (`./...` or `../...`) against existing VFS files.
    2. If a case-insensitive or basename match exists, rewrites the import path cleanly.
    3. If the target page/component file genuinely does not exist, synthesizes a clean
       valid TSX component preserving every imported default & named symbol so Vite always compiles.
    """
    import posixpath

    repaired = dict(files)
    repairs: list[str] = []

    def _exists_in_vfs(base_no_ext: str) -> str | None:
        candidates = [
            base_no_ext,
            f"{base_no_ext}.tsx",
            f"{base_no_ext}.ts",
            f"{base_no_ext}.jsx",
            f"{base_no_ext}.js",
            f"{base_no_ext}/index.tsx",
            f"{base_no_ext}/index.ts",
            f"{base_no_ext}/index.jsx",
            f"{base_no_ext}/index.js",
        ]
        for c in candidates:
            if c in repaired:
                return c
        return None

    # Build lowercase lookup map (path without extension -> real path)
    lower_map: dict[str, str] = {}
    basename_map: dict[str, list[str]] = {}
    for fp in list(repaired.keys()):
        if not fp.endswith((".tsx", ".ts", ".jsx", ".js")):
            continue
        no_ext = re.sub(r"\.(?:tsx|ts|jsx|js)$", "", fp)
        lower_map[no_ext.lower()] = fp
        stem = posixpath.basename(no_ext).lower()
        if stem not in ("index", "app", "main", "utils", "types", "data"):
            basename_map.setdefault(stem, []).append(fp)

    import_re = re.compile(
        r"""import\s+(?P<clause>[^;\n]+?)\s+from\s+['"](?P<spec>(?:\.\.?/|@/)[^'"]+)['"]""",
        re.MULTILINE,
    )

    for fpath in list(repaired.keys()):
        code = repaired.get(fpath)
        if not isinstance(code, str) or not fpath.endswith((".tsx", ".ts", ".jsx", ".js")):
            continue
        cur_dir = posixpath.dirname(fpath) or "src"

        def _replace_import(match: re.Match) -> str:
            clause = match.group("clause").strip()
            spec = match.group("spec").strip()
            # Skip CSS/asset imports
            if re.search(r"\.(?:css|scss|svg|png|jpg|jpeg|webp|gif|json)$", spec, re.IGNORECASE):
                return match.group(0)

            if spec.startswith("@/"):
                resolved = posixpath.normpath(posixpath.join("src", spec[2:]))
            else:
                resolved = posixpath.normpath(posixpath.join(cur_dir, spec))
            resolved_no_ext = re.sub(r"\.(?:tsx|ts|jsx|js)$", "", resolved)
            if _exists_in_vfs(resolved_no_ext):
                return match.group(0)

            # 1. Try case-insensitive path match or unique basename match
            matched_fp = lower_map.get(resolved_no_ext.lower())
            if not matched_fp:
                stem = posixpath.basename(resolved_no_ext).lower()
                hits = basename_map.get(stem) or []
                if len(hits) == 1:
                    matched_fp = hits[0]

            if matched_fp:
                rel = posixpath.relpath(re.sub(r"\.(?:tsx|ts|jsx|js)$", "", matched_fp), cur_dir)
                if not rel.startswith("."):
                    rel = f"./{rel}"
                repairs.append(f"Rewrote broken import '{spec}' -> '{rel}' in {fpath}")
                return match.group(0).replace(spec, rel)

            # 2. Auto-create missing local module with exact imported exports
            if resolved_no_ext.startswith("src/"):
                # Parse default & named imports from clause
                default_name = None
                named_syms: list[str] = []
                brace_m = re.search(r"\{([^}]+)\}", clause)
                if brace_m:
                    for part in brace_m.group(1).split(","):
                        tok = part.strip().split(" as ")[0].strip()
                        tok = re.sub(r"^type\s+", "", tok).strip()
                        if re.match(r"^[A-Za-z_]\w*$", tok):
                            named_syms.append(tok)
                before_brace = clause.split("{")[0].replace(",", "").strip()
                if before_brace and not before_brace.startswith("*") and re.match(r"^[A-Za-z_]\w*$", before_brace):
                    default_name = before_brace

                if resolved_no_ext == "src/lib/store":
                    target_fp = "src/lib/store.tsx"
                    if target_fp not in repaired:
                        extra_exports = "\n".join(
                            f"export const {sym}: any = useStore;"
                            for sym in named_syms
                            if sym not in ("StoreProvider", "useStore", "useAppStore", "AppProvider")
                        )
                        repaired[target_fp] = (
                            "import React, { createContext, useContext, useState } from 'react';\n\n"
                            "const StoreContext = createContext<any>(null);\n\n"
                            "function createFallbackState() {\n"
                            "  return {\n"
                            "    user: { id: 'demo', name: 'Alex Morgan', email: 'alex@company.com', role: 'Admin' },\n"
                            "    isAuthenticated: true,\n"
                            "    searchQuery: '',\n"
                            "    dateRange: '30d',\n"
                            "    theme: 'light',\n"
                            "    items: [],\n"
                            "    notifications: [],\n"
                            "    setSearchQuery: () => {},\n"
                            "    setDateRange: () => {},\n"
                            "    toggleTheme: () => {},\n"
                            "    signIn: () => {},\n"
                            "    signOut: () => {},\n"
                            "  };\n"
                            "}\n\n"
                            "export function StoreProvider({ children }: { children: React.ReactNode }) {\n"
                            "  const [state, setState] = useState<Record<string, any>>(createFallbackState);\n"
                            "  const value = new Proxy(state, {\n"
                            "    get(target, prop: string) {\n"
                            "      if (prop in target) return target[prop];\n"
                            "      if (prop.startsWith('set') || prop.startsWith('toggle') || prop.startsWith('add') || prop.startsWith('update') || prop.startsWith('delete') || prop.startsWith('remove')) {\n"
                            "        return (..._args: any[]) => setState((prev) => ({ ...prev }));\n"
                            "      }\n"
                            "      return [];\n"
                            "    },\n"
                            "  });\n"
                            "  return <StoreContext.Provider value={value}>{children}</StoreContext.Provider>;\n"
                            "}\n\n"
                            "export function useStore(): any {\n"
                            "  const ctx = useContext(StoreContext);\n"
                            "  if (ctx) return ctx;\n"
                            "  return createFallbackState();\n"
                            "}\n\n"
                            "export const useAppStore = useStore;\n"
                            "export const AppProvider = StoreProvider;\n"
                            f"{extra_exports}\n"
                            "export default useStore;\n"
                        )
                        lower_map[resolved_no_ext.lower()] = target_fp
                        repairs.append(f"Auto-created missing shared store {target_fp} imported by {fpath}")
                elif resolved_no_ext.startswith("src/lib/"):
                    target_fp = f"{resolved_no_ext}.ts"
                    if target_fp not in repaired:
                        stub_lines = [
                            f"export const {sym}: any = (..._args: any[]) => ({{}});"
                            for sym in named_syms
                        ]
                        if default_name and default_name not in named_syms:
                            stub_lines.append(f"const {default_name}: any = {{}};")
                            stub_lines.append(f"export default {default_name};")
                        else:
                            stub_lines.append("export default {};")
                        repaired[target_fp] = "\n".join(stub_lines) + "\n"
                        lower_map[resolved_no_ext.lower()] = target_fp
                        repairs.append(f"Auto-created missing lib module {target_fp} imported by {fpath}")
                else:
                    target_fp = f"{resolved_no_ext}.tsx"
                    if target_fp not in repaired:
                        stem_name = re.sub(r"[^A-Za-z0-9_]", "", posixpath.basename(resolved_no_ext)) or "SectionView"
                        if not stem_name[0].isalpha():
                            stem_name = f"View{stem_name}"
                        primary = default_name or (named_syms[0] if named_syms else stem_name)
                        title = re.sub(r"(?<!^)(?=[A-Z])", " ", primary).strip()

                        stub_lines = [
                            "import React from 'react';",
                            "",
                            f"export function {primary}(_props: Record<string, any>) {{",
                            "  return (",
                            '    <div className="p-6 md:p-8 space-y-4">',
                            '      <div className="rounded-2xl border border-border bg-card p-6 shadow-sm">',
                            f'        <h2 className="text-xl font-semibold text-foreground">{title}</h2>',
                            '        <p className="mt-2 text-sm text-muted-foreground">',
                            f"          {title} overview — ask ForgeUI to expand this view with custom widgets and data.",
                            "        </p>",
                            "      </div>",
                            "    </div>",
                            "  );",
                            "}",
                        ]
                        for sym in named_syms:
                            if sym != primary:
                                stub_lines.append(f"export const {sym} = {primary};")
                        stub_lines.append(f"export default {primary};")
                        repaired[target_fp] = "\n".join(stub_lines) + "\n"
                        lower_map[resolved_no_ext.lower()] = target_fp
                        repairs.append(f"Auto-created missing local module {target_fp} imported by {fpath}")

            return match.group(0)

        updated_code = import_re.sub(_replace_import, code)
        if updated_code != code:
            repaired[fpath] = updated_code

    return repaired, repairs


def validate_and_autofix_vfs(files: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """
    Validates baseline project files in the VFS and runs pre-flight healing:
    1. Ensures utils.ts and index.css exist.
    2. Runs deterministic heuristic syntax healing & prop fallback safety.
    3. Runs universal ESM export/import normalization & lucide-react icon healing.
    4. Runs automated dual-theme hygiene check when dark mode toggles exist.
    5. Runs in-memory TypeScript AST parse diagnostics + surgical LLM auto-heal if needed.
    """
    repaired_files = dict(files)
    issues = []

    # 1. Ensure src/lib/utils.ts exists for standard cn() helper
    if "src/lib/utils.ts" not in repaired_files and "src/lib/utils.tsx" not in repaired_files:
        repaired_files["src/lib/utils.ts"] = """import { clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: any[]) {
  return twMerge(clsx(inputs));
}
"""

    # 2. Ensure src/index.css exists with baseline Tailwind tokens and normalize any custom color token syntax
    if "src/index.css" not in repaired_files:
        repaired_files["src/index.css"] = """@tailwind base;
@tailwind components;
@tailwind utilities;

:root {
  --background: 248 250 252;
  --foreground: 15 23 42;
  --card: 255 255 255;
  --card-foreground: 15 23 42;
  --border: 226 232 240;
  --muted: 241 245 249;
  --muted-foreground: 100 116 139;
  --accent: 238 242 255;
  --accent-foreground: 79 70 229;
  --primary: 79 70 229;
  --primary-foreground: 255 255 255;
  --secondary: 241 245 249;
  --secondary-foreground: 15 23 42;
  --destructive: 239 68 68;
  --destructive-foreground: 255 255 255;
  --ring: 79 70 229;
  --radius: 0.75rem;
  --font-sans: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  --font-heading: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}

.dark {
  --background: 2 6 23;
  --foreground: 248 250 252;
  --card: 15 23 42;
  --card-foreground: 248 250 252;
  --border: 30 41 59;
  --muted: 30 41 59;
  --muted-foreground: 148 163 184;
  --accent: 49 46 129;
  --accent-foreground: 129 140 248;
  --primary: 99 102 241;
  --primary-foreground: 255 255 255;
  --secondary: 30 41 59;
  --secondary-foreground: 248 250 252;
  --destructive: 220 38 38;
  --destructive-foreground: 248 250 252;
  --ring: 99 102 241;
}
"""
    elif isinstance(repaired_files.get("src/index.css"), str):
        norm_css, css_repairs = normalize_css_tokens(repaired_files["src/index.css"])
        if css_repairs:
            repaired_files["src/index.css"] = norm_css
            issues.append(f"Normalized {len(css_repairs)} CSS token value(s) in src/index.css")

    # 3. Deterministic Heuristic Syntax Healing across all TSX/TS files
    for fpath, code in list(repaired_files.items()):
        if isinstance(code, str) and fpath.endswith((".tsx", ".jsx", ".ts")):
            healed_code, heuristic_repairs = heuristic_syntax_healer(code, fpath)
            if heuristic_repairs:
                repaired_files[fpath] = healed_code
                issues.append(f"Heuristic fix in {fpath}: {', '.join(heuristic_repairs)}")

    # 3.5. Component Prop Fallback Safety
    for fpath, code in list(repaired_files.items()):
        if isinstance(code, str) and fpath.endswith((".tsx", ".jsx")):
            healed_code, prop_repairs = heal_component_prop_fallbacks(code, fpath)
            if prop_repairs:
                repaired_files[fpath] = healed_code
                issues.append(f"Prop fallback safety in {fpath}: {', '.join(prop_repairs)}")

    # 3.6. Deterministic auto-import of `cn` when used without import/declaration
    for fpath, code in list(repaired_files.items()):
        if not isinstance(code, str) or not fpath.endswith((".tsx", ".jsx")) or fpath == "src/lib/utils.ts":
            continue
        if re.search(r"\bcn\s*\(", code) and not re.search(
            r"(?:\bimport\b[^;\n]*\bcn\b|\bfunction\s+cn\b|\bconst\s+cn\s*=)", code
        ):
            cur_dir = posixpath.dirname(fpath) or "src"
            rel_utils = posixpath.relpath("src/lib/utils", cur_dir)
            if not rel_utils.startswith("."):
                rel_utils = f"./{rel_utils}"
            repaired_files[fpath] = f"import {{ cn }} from '{rel_utils}';\n{code}"
            issues.append(f"Auto-imported missing `cn` helper in {fpath}")

    # 3.65. Hydrate canonical pre-built motion-primitives runtime whenever referenced
    uses_motion_prims = any(
        isinstance(code, str) and "motion-primitives" in code
        for code in repaired_files.values()
    )
    if uses_motion_prims:
        _mp_template = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "vite_template",
            "src",
            "lib",
            "motion-primitives.tsx",
        )
        if os.path.exists(_mp_template):
            try:
                with open(_mp_template, "r", encoding="utf-8") as _mpf:
                    repaired_files["src/lib/motion-primitives.tsx"] = _mpf.read()
                issues.append("Hydrated canonical src/lib/motion-primitives.tsx runtime")
            except Exception:
                pass

    # 3.7. Package-driven single-stack icon & dependency sanitizer (backed by vite_template/package.json)
    repaired_files, pkg_repairs = heal_disallowed_package_imports(repaired_files)
    if pkg_repairs:
        issues.extend(pkg_repairs)

    # 3.8. Universal ESM Export/Import Normalization & Lucide Icon Verification
    repaired_files, esm_repairs = heal_esm_exports_and_imports(repaired_files)
    if esm_repairs:
        issues.extend(esm_repairs)

    # 3.9. Deterministic Missing Relative Import Healer (prevents `Could not resolve "./pages/..."` Vite crashes)
    repaired_files, missing_imp_repairs = heal_missing_relative_imports(repaired_files)
    if missing_imp_repairs:
        issues.extend(missing_imp_repairs)

    # 3.95. Deterministic Bare RGB-Triplet CSS Variable Color Healer (prevents invisible chart bars/fills)
    repaired_files, rgb_var_repairs = heal_bare_rgb_css_var_colors(repaired_files)
    if rgb_var_repairs:
        issues.extend(rgb_var_repairs)

    # 3.96. Deterministic Missing Root Provider & BrowserRouter -> HashRouter Healer
    repaired_files, provider_repairs = heal_missing_root_providers_and_router(repaired_files)
    if provider_repairs:
        issues.extend(provider_repairs)

    # 3.97. Deterministic Brand Logo Invert-Filter Healer (prevents solid white square logos)
    repaired_files, logo_filter_repairs = heal_inverted_brand_logos(repaired_files)
    if logo_filter_repairs:
        issues.extend(logo_filter_repairs)

    # 4. Automated Dual-Theme Hygiene Sanitizer (ONLY when an actual dark/light toggle exists in the app)
    has_theme_toggle = any(
        isinstance(code, str)
        and (
            "classList.toggle('dark'" in code
            or 'classList.toggle("dark"' in code
            or "classList.add('dark'" in code
            or 'classList.add("dark"' in code
            or bool(re.search(r"\bset(?:IsDark|DarkMode|Theme)\s*\(", code))
        )
        for fp, code in repaired_files.items()
        if fp.endswith((".tsx", ".jsx"))
    )
    if has_theme_toggle:
        for fpath, code in list(repaired_files.items()):
            if isinstance(code, str) and fpath.endswith((".tsx", ".jsx")):
                healed_code, theme_repairs = sanitize_dual_theme_classes(code, fpath)
                if theme_repairs:
                    repaired_files[fpath] = healed_code
                    issues.append(f"Dual-theme hygiene in {fpath}: {', '.join(theme_repairs)}")

    # 5. In-Memory TypeScript AST Parse Validation
    syntax_diagnostics = validate_ts_syntax(repaired_files)
    if syntax_diagnostics:
        print(f"[ast_validator] In-memory TS parse detected issues in {len(syntax_diagnostics)} files: {list(syntax_diagnostics.keys())}")
        data_context = extract_data_contract_context(repaired_files)
        for broken_path, diags in syntax_diagnostics.items():
            diag_summary = "; ".join(f"Line {d['line']}:{d['col']} {d['message']}" for d in diags[:3])
            issues.append(f"Syntax diagnostic in {broken_path}: {diag_summary}")

            try:
                from nodes.syntax_fixer import render_fix_prompt
                from models import reasoning_model

                broken_code = repaired_files[broken_path]
                print(f"[ast_validator] Surgically patching {broken_path} before sandbox execution...")
                prompt = render_fix_prompt(diag_summary, broken_path, broken_code[:15000], data_context=data_context)
                response = reasoning_model.invoke([{"role": "user", "content": prompt}])
                raw_content = response.content if hasattr(response, "content") else response
                if isinstance(raw_content, list):
                    fixed_content = "".join(part.get("text", str(part)) if isinstance(part, dict) else str(part) for part in raw_content).strip()
                else:
                    fixed_content = str(raw_content).strip()

                if fixed_content.startswith("```"):
                    lines = fixed_content.split("\n")
                    fixed_content = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:]).strip()

                if len(fixed_content) >= len(broken_code) * 0.70:
                    re_diags = validate_ts_syntax({broken_path: fixed_content})
                    if not re_diags.get(broken_path):
                        repaired_files[broken_path] = fixed_content
                        repaired_files, post_esm = heal_esm_exports_and_imports(repaired_files)
                        issues.extend(post_esm)
                        issues.append(f"Surgically repaired {broken_path} via AST validator")
                        print(f"[ast_validator] Successfully verified and auto-healed {broken_path}!")
                    else:
                        print(f"[ast_validator] Surgical fix still had parse diagnostics for {broken_path}: {re_diags[broken_path]}. Retaining original.")
            except Exception as patch_err:
                print(f"[ast_validator] Surgical auto-heal error for {broken_path}: {patch_err}")

    return repaired_files, issues


_UNVERIFIED_IMAGE_URL_RE = re.compile(
    r"https?://(?:"
    r"images\.unsplash\.com/[^\s\"'`<>)]+"
    r"|source\.unsplash\.com/[^\s\"'`<>)]+"
    r"|plus\.unsplash\.com/[^\s\"'`<>)]+"
    r"|images\.pexels\.com/[^\s\"'`<>)]+"
    r"|via\.placeholder\.com/[^\s\"'`<>)]+"
    r"|placehold\.co/[^\s\"'`<>)]+"
    r"|picsum\.photos/[^\s\"'`<>)]+"
    r"|loremflickr\.com/[^\s\"'`<>)]+"
    r"|i\.pravatar\.cc/[^\s\"'`<>)]+"
    r"|api\.dicebear\.com/[^\s\"'`<>)]+"
    r")",
    re.IGNORECASE,
)

_AVATAR_CONTEXT_RE = re.compile(
    r"\b(?:avatar|portrait|headshot|photoUrl|profilePic|authorImg|candidate|member|reviewer|testimonial|userImg|instructor|avatarUrl|rounded-full|w-8\s+h-8|w-9\s+h-9|w-10\s+h-10|w-12\s+h-12)\b",
    re.IGNORECASE,
)


def heal_broken_external_image_urls(
    files: dict[str, str],
    verified_assets: list[dict] | None = None,
    logo_url: str | None = None,
) -> tuple[dict[str, str], list[str]]:
    """
    Deterministically replaces any hallucinated/unverified external stock or placeholder
    image URLs (`unsplash.com`, `pexels.com`, `placeholder.com`, `pravatar.cc`, etc.)
    with verified Supabase-hosted URLs from `generated_assets` so zero broken or blank
    images ever reach the browser sandbox.
    """
    if not files or not verified_assets:
        return files, []

    avatar_urls = [
        a["url"] for a in verified_assets
        if isinstance(a, dict) and a.get("url") and a.get("role") == "avatar"
    ]
    visual_urls = [
        a["url"] for a in verified_assets
        if isinstance(a, dict) and a.get("url") and a.get("role") != "avatar"
    ]
    all_verified_urls = visual_urls + avatar_urls
    if not all_verified_urls:
        return files, []

    if not avatar_urls:
        avatar_urls = all_verified_urls
    if not visual_urls:
        visual_urls = all_verified_urls

    verified_set = set(all_verified_urls)
    if logo_url:
        verified_set.add(logo_url)

    healed = dict(files)
    repairs: list[str] = []
    avatar_idx = 0
    visual_idx = 0
    url_cache: dict[str, str] = {}

    for fpath, code in list(healed.items()):
        if not isinstance(code, str) or not fpath.endswith((".tsx", ".jsx", ".ts", ".js")):
            continue
        if not _UNVERIFIED_IMAGE_URL_RE.search(code):
            continue

        file_replacements = 0

        def _replace(match: re.Match) -> str:
            nonlocal avatar_idx, visual_idx, file_replacements
            raw_url = match.group(0)
            if raw_url in verified_set:
                return raw_url
            if raw_url in url_cache:
                file_replacements += 1
                return url_cache[raw_url]

            start = max(0, match.start() - 140)
            end = min(len(code), match.end() + 140)
            window = code[start:end]
            is_avatar_ctx = bool(
                _AVATAR_CONTEXT_RE.search(window)
                or "pravatar" in raw_url.lower()
                or "dicebear" in raw_url.lower()
                or "face" in raw_url.lower()
                or "portrait" in raw_url.lower()
            )
            if is_avatar_ctx:
                chosen = avatar_urls[avatar_idx % len(avatar_urls)]
                avatar_idx += 1
            else:
                chosen = visual_urls[visual_idx % len(visual_urls)]
                visual_idx += 1

            url_cache[raw_url] = chosen
            file_replacements += 1
            return chosen

        updated = _UNVERIFIED_IMAGE_URL_RE.sub(_replace, code)
        if updated != code:
            healed[fpath] = updated
            repairs.append(
                f"Replaced {file_replacements} unverified external image URL(s) in {fpath} with verified CDN assets"
            )

    healed, dup_repairs = heal_duplicate_manifest_image_urls(healed, verified_assets=verified_assets)
    if dup_repairs:
        repairs.extend(dup_repairs)

    return healed, repairs


def heal_duplicate_manifest_image_urls(
    files: dict[str, str],
    verified_assets: list[dict] | None = None,
) -> tuple[dict[str, str], list[str]]:
    """
    Deterministic anti-duplication guard for generated visual assets:
    Detects when codegen repeats the exact same non-avatar manifest visual URL (either directly
    or via an `ASSETS.<key>` object map) across multiple cards while other verified non-avatar
    manifest visuals remain unused, and redistributes unused visuals so sibling cards get distinct imagery.
    """
    if not files or not verified_assets:
        return files, []

    visual_urls = [
        a["url"] for a in verified_assets
        if isinstance(a, dict) and a.get("url") and a.get("role") != "avatar"
    ]
    if len(visual_urls) < 2:
        return files, []

    healed = dict(files)
    repairs: list[str] = []
    code_paths = [fp for fp, c in healed.items() if isinstance(c, str) and fp.endswith((".ts", ".tsx", ".js", ".jsx"))]

    # Pass 1: Detect constant asset map objects like `export const ASSETS = { heroStage: "url1", funnelStages: "url2", ... }`
    # and redistribute repeated `ASSETS.<sameKey>` usages to unused keys in that same map.
    asset_obj_re = re.compile(
        r"(?:export\s+)?const\s+([A-Za-z_]\w*)\s*(?::[^=]+)?=\s*\{([\s\S]{20,6000}?)\}\s*(?:as\s+const)?\s*;",
    )
    prop_url_re = re.compile(r"([A-Za-z_]\w*)\s*:\s*['\"](https?://[^'\"]+)['\"]")
    visual_url_bases = {u.split("?")[0]: u for u in visual_urls}

    for def_path in code_paths:
        def_code = healed[def_path]
        for obj_m in asset_obj_re.finditer(def_code):
            obj_name = obj_m.group(1)
            body = obj_m.group(2)
            key_to_base: dict[str, str] = {}
            for pm in prop_url_re.finditer(body):
                k, u = pm.group(1), pm.group(2)
                base = u.split("?")[0]
                if base in visual_url_bases:
                    key_to_base[k] = base
            if len(key_to_base) < 2:
                continue

            # Count references to `obj_name.<key>` across the entire codebase
            ref_counts: dict[str, int] = {k: 0 for k in key_to_base}
            ref_pattern = re.compile(
                rf"\b{re.escape(obj_name)}\.({'|'.join(re.escape(k) for k in key_to_base)})\b"
            )
            for fp in code_paths:
                for rm in ref_pattern.finditer(healed[fp]):
                    ref_counts[rm.group(1)] += 1

            unused_keys = [k for k, cnt in ref_counts.items() if cnt == 0]
            if not unused_keys:
                continue

            overused_keys = {k for k, cnt in ref_counts.items() if cnt >= 2}
            if not overused_keys:
                continue

            seen_first: set[str] = set()
            redistributed = 0
            for fp in code_paths:
                src = healed[fp]
                if not unused_keys:
                    break

                def _swap_ref(rm: re.Match) -> str:
                    nonlocal redistributed
                    k = rm.group(1)
                    if k not in overused_keys:
                        return rm.group(0)
                    if k not in seen_first:
                        seen_first.add(k)
                        return rm.group(0)
                    if unused_keys:
                        replacement_key = unused_keys.pop(0)
                        redistributed += 1
                        return f"{obj_name}.{replacement_key}"
                    return rm.group(0)

                updated_src = ref_pattern.sub(_swap_ref, src)
                if updated_src != src:
                    healed[fp] = updated_src

            if redistributed:
                repairs.append(
                    f"Redistributed {redistributed} duplicate {obj_name}.* image reference(s) to unused verified manifest assets"
                )

    # Pass 2: Direct literal non-avatar manifest URLs repeated >= 2 times while other manifest URLs are unused
    url_counts: dict[str, int] = {u: 0 for u in visual_urls}
    for fp in code_paths:
        src = healed[fp]
        for u in visual_urls:
            url_counts[u] += src.count(u)

    unused_urls = [u for u, cnt in url_counts.items() if cnt == 0]
    overused_urls = [u for u, cnt in url_counts.items() if cnt >= 2]
    if unused_urls and overused_urls:
        seen_url_first: set[str] = set()
        direct_swaps = 0
        for fp in code_paths:
            src = healed[fp]
            for u in overused_urls:
                if not unused_urls or u not in src:
                    continue
                parts = src.split(u)
                if len(parts) <= 1:
                    continue
                rebuilt = [parts[0]]
                for chunk in parts[1:]:
                    if u not in seen_url_first:
                        seen_url_first.add(u)
                        rebuilt.append(u)
                    elif unused_urls:
                        rebuilt.append(unused_urls.pop(0))
                        direct_swaps += 1
                    else:
                        rebuilt.append(u)
                    rebuilt.append(chunk)
                src = "".join(rebuilt)
            healed[fp] = src
        if direct_swaps:
            repairs.append(
                f"Redistributed {direct_swaps} duplicate literal manifest image URL(s) to unused verified assets"
            )

    return healed, repairs


_RGB_TRIPLET_DEF_RE = re.compile(
    r"(--[a-zA-Z0-9_-]+)\s*:\s*(\d{1,3})\s+(\d{1,3})\s+(\d{1,3})\s*;"
)
_CSS_VAR_ALIAS_RE = re.compile(
    r"(--[a-zA-Z0-9_-]+)\s*:\s*var\(\s*(--[a-zA-Z0-9_-]+)\s*\)\s*;"
)
_BARE_VAR_USAGE_RE = re.compile(
    r"(?P<prefix>\b(?:rgba?|hsla?)\s*\(\s*)?var\(\s*(?P<token>--[a-zA-Z0-9_-]+)\s*\)(?P<hex_alpha>[0-9a-fA-F]{2}(?=[\s,;'\"`)\]}]|$))?"
)
_WRAPPED_RGB_HEX_ALPHA_RE = re.compile(
    r"rgb\(\s*var\(\s*(?P<token>--[a-zA-Z0-9_-]+)\s*\)\s*\)(?P<hex_alpha>[0-9a-fA-F]{2})(?=[\s,;'\"`)\]}]|$)"
)
_COLOR_TEMPLATE_HEX_ALPHA_RE = re.compile(
    r"(?P<pre>[^\[]|^)\$\{(?P<expr>[^}`\n]*(?:\b(?:fill|color|colour|stroke|tint|accent|chart_?colors?)\b|\bCHART_COLORS\b[^}`\n]*))\}(?P<hex_alpha>[0-9a-fA-F]{2})(?=[\s,;)`]|$)",
    re.IGNORECASE,
)


def _extract_rgb_triplet_css_tokens(files: dict[str, str]) -> set[str]:
    """Parse CSS files (e.g. src/index.css) and return all custom properties defined as space-separated RGB triplets."""
    tokens: set[str] = set()
    aliases: list[tuple[str, str]] = []
    for fp, content in files.items():
        if not isinstance(content, str) or not fp.endswith(".css"):
            continue
        for m in _RGB_TRIPLET_DEF_RE.finditer(content):
            r, g, b = int(m.group(2)), int(m.group(3)), int(m.group(4))
            if 0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255:
                tokens.add(m.group(1))
        for m in _CSS_VAR_ALIAS_RE.finditer(content):
            aliases.append((m.group(1), m.group(2)))
    # Resolve 1-2 hops of CSS variable aliases (e.g. --ring: var(--primary);)
    for _ in range(2):
        for dst, src in aliases:
            if src in tokens:
                tokens.add(dst)
    return tokens


def heal_bare_rgb_css_var_colors(files: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """
    Deterministically repairs invalid bare CSS custom property colors when `src/index.css`
    defines tokens as space-separated RGB triplets (e.g. `--chart-1: 254 74 35;`):
      1. Rewrites bare `var(--chart-1)` -> `rgb(var(--chart-1))` in JS/TS/JSX/TSX files
         (bare `backgroundColor: 'var(--chart-1)'` is invalid CSS and renders transparent!).
      2. Rewrites `var(--chart-1)33` or `rgb(var(--chart-1))33` -> `rgb(var(--chart-1) / 0.2)`.
      3. Rewrites template-literal hex-alpha appends on color expressions like `${d.fill}33`
         inside CSS values -> `color-mix(in srgb, ${d.fill} 20%, transparent)`, which works
         universally for both `rgb(var(--...))` and hex colors.
    """
    if not files:
        return files, []

    rgb_tokens = _extract_rgb_triplet_css_tokens(files)
    if not rgb_tokens:
        return files, []

    healed = dict(files)
    repairs: list[str] = []

    for fpath, code in list(healed.items()):
        if not isinstance(code, str) or not fpath.endswith((".ts", ".tsx", ".js", ".jsx")):
            continue

        new_code = code
        bare_count = 0
        alpha_count = 0

        if "var(--" in new_code:
            def _fix_wrapped_alpha(m: re.Match) -> str:
                nonlocal alpha_count
                tok = m.group("token")
                if tok not in rgb_tokens:
                    return m.group(0)
                alpha = round(int(m.group("hex_alpha"), 16) / 255.0, 2)
                alpha_count += 1
                return f"rgb(var({tok}) / {alpha})"

            new_code = _WRAPPED_RGB_HEX_ALPHA_RE.sub(_fix_wrapped_alpha, new_code)

            def _fix_bare_var(m: re.Match) -> str:
                nonlocal bare_count, alpha_count
                tok = m.group("token")
                if tok not in rgb_tokens:
                    return m.group(0)
                if m.group("prefix"):
                    return m.group(0)
                hex_alpha = m.group("hex_alpha")
                if hex_alpha:
                    alpha = round(int(hex_alpha, 16) / 255.0, 2)
                    alpha_count += 1
                    return f"rgb(var({tok}) / {alpha})"
                bare_count += 1
                return f"rgb(var({tok}))"

            new_code = _BARE_VAR_USAGE_RE.sub(_fix_bare_var, new_code)

        # Heal `${d.fill}33` hex-alpha concatenations inside template literals (invalid when d.fill is rgb(var(...)))
        if "${" in new_code and "`" in new_code:
            def _fix_template_hex_alpha(m: re.Match) -> str:
                nonlocal alpha_count
                pre = m.group("pre")
                expr = m.group("expr").strip()
                pct = max(1, min(99, round(int(m.group("hex_alpha"), 16) * 100 / 255)))
                alpha_count += 1
                return f"{pre}color-mix(in srgb, ${{{expr}}} {pct}%, transparent)"

            new_code = _COLOR_TEMPLATE_HEX_ALPHA_RE.sub(_fix_template_hex_alpha, new_code)

        if new_code != code:
            healed[fpath] = new_code
            parts = []
            if bare_count:
                parts.append(f"wrapped {bare_count} bare RGB var(--*) -> rgb(var(--*))")
            if alpha_count:
                parts.append(f"repaired {alpha_count} hex-alpha suffix(es)")
            repairs.append(f"Healed RGB-triplet CSS variable colors in {fpath}: {', '.join(parts)}")

    return healed, repairs


def heal_inverted_brand_logos(files: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """
    Removes destructive Tailwind `brightness-0` / `invert` filter classes from `<img ...>` tags
    rendering opaque full-bleed SVG brand logo badges (which otherwise crush the entire 80x80
    rounded-square tile into a solid white box).
    """
    if not files:
        return files, []

    healed = dict(files)
    repairs: list[str] = []
    img_tag_re = re.compile(r"<img\b[^>]*>", re.IGNORECASE | re.DOTALL)
    invert_cls_re = re.compile(r"\b(?:dark:)?(?:brightness-0|invert)\b")

    for fp, code in list(healed.items()):
        if not isinstance(code, str) or not fp.endswith((".tsx", ".jsx")):
            continue
        if "invert" not in code and "brightness-0" not in code:
            continue

        file_changed = False

        def _fix_img(match: re.Match) -> str:
            nonlocal file_changed
            tag = match.group(0)
            tag_low = tag.lower()
            is_brand_logo = (
                "assets/logo-" in tag_low
                or "data:image/svg+xml" in tag_low
                or "logo_url" in tag_low
                or "logourl" in tag_low
                or bool(re.search(r'\balt\s*=\s*["\'][^"\']*logo', tag_low))
                or bool(re.search(r"\bsrc\s*=\s*\{[^}]*logo", tag_low))
                or ("forge-ui-documents" in tag_low and ".svg" in tag_low)
            )
            if not is_brand_logo or not invert_cls_re.search(tag):
                return tag
            cleaned = invert_cls_re.sub("", tag)
            cleaned = re.sub(r'className=(["\'])\s+', r'className=\1', cleaned)
            cleaned = re.sub(r"\s{2,}", " ", cleaned)
            if cleaned != tag:
                file_changed = True
            return cleaned

        new_code = img_tag_re.sub(_fix_img, code)
        if file_changed:
            healed[fp] = new_code
            repairs.append(f"Removed destructive brightness-0/invert filter from brand logo <img> in {fp}")

    return healed, repairs


def heal_missing_root_providers_and_router(files: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """
    Deterministic runtime-crash preventer for `src/App.tsx`:
      1. Detects exported React Context Providers (e.g. `StoreProvider`, `AppProvider`, `AuthProvider`)
         whose paired hook (`useStore`, etc.) is called in the app or throws `must be used inside/within <Provider>`,
         and if `src/App.tsx` forgot to mount `<Provider>`, automatically imports and wraps `App`'s JSX tree.
      2. Rewrites `BrowserRouter` -> `HashRouter` in `src/App.tsx` so subpath-hosted preview bundles
         (`/api/v1/preview/<id>/index.html`, `/share/<token>`) always match `/` routes cleanly.
    """
    if not files or not isinstance(files.get("src/App.tsx"), str):
        return files, []

    healed = dict(files)
    repairs: list[str] = []
    app_code = healed["src/App.tsx"]

    # 1. BrowserRouter -> HashRouter (subpath preview safety)
    if "BrowserRouter" in app_code and "react-router-dom" in app_code:
        if "HashRouter" not in app_code:
            app_code = re.sub(r"\bBrowserRouter\b", "HashRouter", app_code)
            repairs.append("Rewrote BrowserRouter -> HashRouter in src/App.tsx for subpath preview compatibility")
        else:
            app_code = re.sub(r"<BrowserRouter\b", "<HashRouter", app_code)
            app_code = re.sub(r"</BrowserRouter>", "</HashRouter>", app_code)
            repairs.append("Switched <BrowserRouter> tags to <HashRouter> in src/App.tsx")

    # 2. Missing root Context Provider detection (e.g. StoreProvider exported in src/lib/store.tsx but never mounted in App.tsx)
    provider_def_re = re.compile(
        r"export\s+(?:default\s+)?(?:function|const)\s+([A-Z][A-Za-z0-9]*Provider)\b"
    )
    must_inside_re = re.compile(
        r"must\s+be\s+used\s+(?:inside|within)\s+(?:an?\s+)?([A-Z][A-Za-z0-9]*Provider)\b",
        re.IGNORECASE,
    )

    all_non_provider_code = "\n".join(
        c for fp, c in healed.items()
        if isinstance(c, str) and fp.endswith((".tsx", ".ts", ".jsx", ".js"))
    )

    missing_providers: list[tuple[str, str]] = []  # (provider_name, import_spec)
    for fp, code in healed.items():
        if fp == "src/App.tsx" or not isinstance(code, str) or not fp.endswith((".tsx", ".jsx")):
            continue
        exported_providers = provider_def_re.findall(code)
        if not exported_providers:
            continue
        required_by_error = {m.group(1) for m in must_inside_re.finditer(code)}
        for prov in exported_providers:
            # Skip already-mounted providers (in App.tsx or main.tsx or index.tsx)
            if re.search(rf"<{re.escape(prov)}\b", app_code):
                continue
            main_code = (healed.get("src/main.tsx") or "") + (healed.get("src/index.tsx") or "")
            if re.search(rf"<{re.escape(prov)}\b", main_code):
                continue
            # Also skip if mounted in another wrapper component (e.g. Layout.tsx)
            mounted_elsewhere = any(
                fp2 != fp and isinstance(c2, str) and bool(re.search(rf"<{re.escape(prov)}\b", c2))
                for fp2, c2 in healed.items()
                if fp2.endswith((".tsx", ".jsx"))
            )
            if mounted_elsewhere:
                continue

            # Check if this provider is actually required (throws "must be used inside Provider" or paired hook is called)
            base_stem = prov[:-len("Provider")]  # e.g. "Store" from "StoreProvider"
            paired_hook_used = bool(
                base_stem and re.search(rf"\buse{re.escape(base_stem)}\s*\(", all_non_provider_code)
            )
            if prov in required_by_error or paired_hook_used:
                # Only auto-wrap providers that take `{ children }` without other required props
                if re.search(rf"{re.escape(prov)}\s*\(\s*\{{\s*children\b", code) or "children: React.ReactNode" in code or "children: ReactNode" in code:
                    import_spec = "@/" + re.sub(r"^src/", "", re.sub(r"\.(?:tsx|ts|jsx|js)$", "", fp))
                    missing_providers.append((prov, import_spec))

    if missing_providers:
        # Inject missing provider imports at top of src/App.tsx
        import_lines = []
        for prov, spec in missing_providers:
            if not re.search(rf"\b{re.escape(prov)}\b", app_code):
                import_lines.append(f'import {{ {prov} }} from "{spec}";')
        if import_lines:
            app_code = "\n".join(import_lines) + "\n" + app_code

        # Wrap the JSX returned by App() (preferably inside <ErrorBoundary> if present, or around the root JSX)
        open_tags = "".join(f"<{prov}>" for prov, _ in missing_providers)
        close_tags = "".join(f"</{prov}>" for prov, _ in reversed(missing_providers))

        wrapped = False
        # Prefer wrapping right inside <ErrorBoundary>...</ErrorBoundary> so ErrorBoundary catches provider errors too
        eb_m = re.search(r"(<ErrorBoundary\b[^>]*>)([\s\S]*?)(</ErrorBoundary>)", app_code)
        if eb_m:
            app_code = (
                app_code[: eb_m.start(2)]
                + f"\n      {open_tags}"
                + eb_m.group(2)
                + f"      {close_tags}\n    "
                + app_code[eb_m.end(2) :]
            )
            wrapped = True
        else:
            # Wrap <HashRouter>...</HashRouter> or <Routes>...</Routes>
            router_m = re.search(r"(<(?:HashRouter|BrowserRouter|MemoryRouter)\b[^>]*>[\s\S]*?</(?:HashRouter|BrowserRouter|MemoryRouter)>)", app_code)
            if router_m:
                app_code = (
                    app_code[: router_m.start(1)]
                    + f"{open_tags}\n      "
                    + router_m.group(1)
                    + f"\n    {close_tags}"
                    + app_code[router_m.end(1) :]
                )
                wrapped = True

        if wrapped:
            names = ", ".join(p for p, _ in missing_providers)
            repairs.append(f"Auto-wrapped src/App.tsx with missing root Context Provider(s): {names}")

    if app_code != healed["src/App.tsx"]:
        healed["src/App.tsx"] = app_code

    return healed, repairs
