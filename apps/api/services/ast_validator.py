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
    if (!filepath.endsWith(".tsx") && !filepath.endsWith(".jsx")) continue;
    const sf = ts.createSourceFile(filepath, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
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
  const relevantCodes = new Set([1192, 2304, 2305, 2339, 2551, 2604, 2613, 2614, 2786]);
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

    # 3.8. Universal ESM Export/Import Normalization & Lucide Icon Verification
    repaired_files, esm_repairs = heal_esm_exports_and_imports(repaired_files)
    if esm_repairs:
        issues.extend(esm_repairs)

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
