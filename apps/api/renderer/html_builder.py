# renderer/html_builder.py
"""
HTML template builder for the ForgeUI sandbox.

Creates a self-contained HTML page with React + Babel + Tailwind via CDN
that renders the generated component. This IS the sandbox — it does exactly
what Sandpack does internally, just as a standalone HTML file.
"""

import json
import re


def clean_react_code(code: str) -> str:
    code = code.strip()
    # Strip markdown fences if present
    if code.startswith("```"):
        first_newline = code.find("\n")
        if first_newline != -1:
            code = code[first_newline + 1:]
        if code.endswith("```"):
            code = code[:-3]
        code = code.strip()
    return code


def build_html(safe_code: str, generated_files: dict[str, str] | None = None) -> str:
    # Prepare all files in the project
    files_map = {}
    if generated_files and len(generated_files) > 0:
        for p, c in generated_files.items():
            clean_c = clean_react_code(c)
            files_map[p.lstrip("/")] = clean_c

    # Ensure src/App.tsx is present
    if "src/App.tsx" not in files_map and safe_code:
        files_map["src/App.tsx"] = clean_react_code(safe_code)

    # Ensure src/lib/utils.ts exists for standard shadcn cn() helper
    if "src/lib/utils.ts" not in files_map and "src/lib/utils.tsx" not in files_map:
        files_map["src/lib/utils.ts"] = """import { clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';
export function cn(...inputs) {
    return twMerge(clsx(inputs));
}
"""

    files_json = json.dumps(files_map)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ForgeUI Render</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <script>
        tailwind.config = {{
            darkMode: 'class',
            theme: {{
                extend: {{
                    colors: {{
                        background: 'rgb(var(--background) / <alpha-value>)',
                        foreground: 'rgb(var(--foreground) / <alpha-value>)',
                        card: {{
                            DEFAULT: 'rgb(var(--card) / <alpha-value>)',
                            foreground: 'rgb(var(--card-foreground) / <alpha-value>)',
                        }},
                        border: 'rgb(var(--border) / <alpha-value>)',
                        muted: {{
                            DEFAULT: 'rgb(var(--muted) / <alpha-value>)',
                            foreground: 'rgb(var(--muted-foreground) / <alpha-value>)',
                        }},
                        accent: {{
                            DEFAULT: 'rgb(var(--accent) / <alpha-value>)',
                            foreground: 'rgb(var(--accent-foreground) / <alpha-value>)',
                        }},
                        primary: {{
                            DEFAULT: 'rgb(var(--primary) / <alpha-value>)',
                            foreground: 'rgb(var(--primary-foreground) / <alpha-value>)',
                        }},
                        secondary: {{
                            DEFAULT: 'rgb(var(--secondary) / <alpha-value>)',
                            foreground: 'rgb(var(--secondary-foreground) / <alpha-value>)',
                        }},
                        destructive: {{
                            DEFAULT: 'rgb(var(--destructive) / <alpha-value>)',
                            foreground: 'rgb(var(--destructive-foreground) / <alpha-value>)',
                        }},
                        ring: 'rgb(var(--ring) / <alpha-value>)',
                    }},
                    fontFamily: {{
                        sans: ['var(--font-sans)', 'ui-sans-serif', 'system-ui', 'sans-serif'],
                        heading: ['var(--font-heading)', 'var(--font-sans)', 'ui-sans-serif', 'system-ui', 'sans-serif'],
                        mono: ['var(--font-mono)', 'ui-monospace', 'SFMono-Regular', 'monospace'],
                    }},
                    borderRadius: {{
                        DEFAULT: 'var(--radius)',
                        lg: 'calc(var(--radius) + 4px)',
                        xl: 'calc(var(--radius) + 8px)',
                    }},
                }},
            }},
        }};
    </script>
    <script src="https://unpkg.com/react@18/umd/react.development.js" crossorigin></script>
    <script src="https://unpkg.com/react-dom@18/umd/react-dom.development.js" crossorigin></script>
    <script src="https://unpkg.com/@babel/standalone/babel.min.js"></script>
    <style>
        :root {{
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
        }}
        .dark {{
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
        }}
        html {{
            margin: 0;
            padding: 0;
            overflow-x: clip;
        }}
        body {{
            margin: 0;
            padding: 0;
            width: 100%;
            min-height: 100vh;
            overflow-x: clip;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }}
        #root {{
            width: 100%;
            min-height: 100vh;
        }}
        pre {{
            white-space: pre-wrap !important;
            word-break: break-all !important;
            max-width: 100% !important;
            overflow: hidden !important;
        }}
        @keyframes fadeIn {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
        .animate-fade-in {{ animation: fadeIn 0.3s ease-in-out; }}
    </style>
</head>
<body class="bg-transparent text-foreground">
    <div id="root"></div>
    <script>
        // Global error reporting
        window.__RENDER_ERROR__ = null;
        window.onerror = function(msg, src, line, col, err) {{
            console.error("[Page Error]", msg, "at line", line, err);
            window.__RENDER_ERROR__ = String(msg || (err && err.message) || err);
            const root = document.getElementById('root');
            if (root && (!root.children || root.children.length === 0)) {{
                root.innerHTML = '<div style="background:#fee2e2;color:#991b1b;padding:24px;margin:20px;border-radius:8px;font-family:monospace;white-space:pre-wrap;word-break:break-all;"><h2>Render Error</h2><pre>' + (msg || err) + '</pre></div>';
            }}
        }};

        // Safe Proxy for Lucide Icons (returns SVG element placeholder)
        window.lucideReact = new Proxy({{}}, {{
            get: (target, prop) => {{
                if (typeof prop === 'string' && prop !== 'then') {{
                    return (props) => React.createElement('svg', {{
                        xmlns: "http://www.w3.org/2000/svg",
                        width: (props && props.size) || 20,
                        height: (props && props.size) || 20,
                        viewBox: "0 0 24 24",
                        fill: "none",
                        stroke: "currentColor",
                        strokeWidth: 2,
                        strokeLinecap: "round",
                        strokeLinejoin: "round",
                        className: (props && props.className) || "",
                        style: Object.assign({{ display: 'inline-block', verticalAlign: 'middle' }}, props && props.style)
                    }}, React.createElement('circle', {{ cx: 12, cy: 12, r: 9 }}));
                }}
                return undefined;
            }}
        }});

        // Robust clsx and tailwind-merge shims
        function createClsx() {{
            function fn() {{
                var str = '';
                for (var i = 0; i < arguments.length; i++) {{
                    var x = arguments[i];
                    if (!x) continue;
                    if (typeof x === 'string') {{
                        str += (str ? ' ' : '') + x;
                    }} else if (Array.isArray(x)) {{
                        var inner = fn.apply(null, x);
                        if (inner) str += (str ? ' ' : '') + inner;
                    }} else if (typeof x === 'object') {{
                        for (var k in x) {{
                            if (x[k]) str += (str ? ' ' : '') + k;
                        }}
                    }}
                }}
                return str;
            }}
            fn.clsx = fn;
            fn.default = fn;
            return fn;
        }}
        const clsxShim = createClsx();

        function createTwMerge() {{
            function fn() {{
                return Array.from(arguments).flat(Infinity).filter(Boolean).join(' ');
            }}
            fn.twMerge = fn;
            fn.default = fn;
            return fn;
        }}
        const twMergeShim = createTwMerge();

        // Make React hooks available globally on window
        window.useState = React.useState;
        window.useMemo = React.useMemo;
        window.useEffect = React.useEffect;
        window.useRef = React.useRef;
        window.useCallback = React.useCallback;

        // In-memory module registry & cache
        const files = {files_json};
        const moduleCache = {{}};

        function resolvePath(fromPath, req) {{
            let target = req;
            // Handle @/ alias pointing to src/
            if (target.startsWith('@/')) {{
                target = 'src/' + target.slice(2);
            }} else if (target.startsWith('.')) {{
                const parts = fromPath.split('/');
                parts.pop(); // remove file name
                for (const seg of target.split('/')) {{
                    if (seg === '.') continue;
                    if (seg === '..') parts.pop();
                    else parts.push(seg);
                }}
                target = parts.join('/');
            }} else {{
                return target;
            }}

            for (const ext of ['', '.tsx', '.ts', '.jsx', '.js', '/index.tsx', '/index.ts', '/index.js']) {{
                if (files[target + ext]) return target + ext;
            }}
            return target;
        }}

        const IGNORED_REACT_PROPS = new Set([
            'prototype', 'isReactComponent', 'contextTypes', 'childContextTypes',
            'contextType', 'defaultProps', 'propTypes', 'PropTypes',
            'getDerivedStateFromProps', 'getDerivedStateFromError', 'getSnapshotBeforeUpdate',
            '$$typeof'
        ]);

        // Universal callable mock proxy for missing external libraries or helpers
        const createCallableMock = (name) => {{
            function MockComponent(props) {{
                const style = Object.assign({{ minHeight: 20 }}, props && props.style);
                if (props && props.children) {{
                    return React.createElement('div', {{
                        className: (props && props.className) || '',
                        style: style,
                        'data-mock': name
                    }}, props.children);
                }}
                return React.createElement('div', {{
                    className: (props && props.className) || '',
                    style: style,
                    'data-mock': name
                }});
            }}
            MockComponent.displayName = name;

            return new Proxy(MockComponent, {{
                get: (target, prop) => {{
                    if (prop === '__esModule') return true;
                    if (prop === 'default') return MockComponent;
                    if (prop === 'name' || prop === 'displayName') return name;
                    if (prop === 'toString') return () => name;
                    if (typeof prop === 'symbol' || IGNORED_REACT_PROPS.has(prop)) {{
                        return undefined;
                    }}
                    return createCallableMock(name + '.' + String(prop));
                }},
                apply: (target, thisArg, args) => {{
                    return MockComponent(args[0]);
                }},
                construct: (target, args) => {{
                    return createCallableMock(name + 'Instance');
                }}
            }});
        }};

        // Rich Recharts Shim with realistic telemetry/metrics SVG curves
        function createRechartsShim() {{
            function ChartSvg(props) {{
                const height = (props && props.height) || 220;
                return React.createElement('div', {{
                    className: 'w-full relative flex flex-col justify-between overflow-hidden rounded-lg bg-slate-900/50 border border-slate-800/80 p-3 my-2',
                    style: {{ minHeight: height, height: '100%' }}
                }}, [
                    React.createElement('div', {{ key: 'head', className: 'flex justify-between items-center text-xs text-slate-400 mb-2' }}, [
                        React.createElement('span', {{ key: 'title' }}, (props && props.title) || 'Telemetry / Performance Stream'),
                        React.createElement('span', {{ key: 'badge', className: 'px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-400 font-mono text-[10px]' }}, 'LIVE')
                    ]),
                    React.createElement('svg', {{
                        key: 'svg',
                        viewBox: '0 0 500 160',
                        className: 'w-full h-36 overflow-visible'
                    }}, [
                        React.createElement('defs', {{ key: 'defs' }}, [
                            React.createElement('linearGradient', {{ id: 'rechartsGrad', x1: '0', y1: '0', x2: '0', y2: '1', key: 'g' }}, [
                                React.createElement('stop', {{ offset: '0%', stopColor: '#10b981', stopOpacity: '0.3', key: 's1' }}),
                                React.createElement('stop', {{ offset: '100%', stopColor: '#10b981', stopOpacity: '0.0', key: 's2' }}),
                            ])
                        ]),
                        React.createElement('line', {{ x1: '0', y1: '130', x2: '500', y2: '130', stroke: '#1e293b', strokeDasharray: '3 3', key: 'l1' }}),
                        React.createElement('line', {{ x1: '0', y1: '80', x2: '500', y2: '80', stroke: '#1e293b', strokeDasharray: '3 3', key: 'l2' }}),
                        React.createElement('line', {{ x1: '0', y1: '30', x2: '500', y2: '30', stroke: '#1e293b', strokeDasharray: '3 3', key: 'l3' }}),
                        React.createElement('path', {{
                            d: 'M 0,110 Q 75,40 150,90 T 300,50 T 420,80 T 500,30 L 500,140 L 0,140 Z',
                            fill: 'url(#rechartsGrad)',
                            key: 'p1'
                        }}),
                        React.createElement('path', {{
                            d: 'M 0,110 Q 75,40 150,90 T 300,50 T 420,80 T 500,30',
                            fill: 'none',
                            stroke: '#10b981',
                            strokeWidth: '2.5',
                            key: 'p2'
                        }})
                    ]),
                    React.createElement('div', {{ key: 'children', style: {{ display: 'none' }} }}, props && props.children)
                ]);
            }}

            function ResponsiveContainer(props) {{
                const height = (props && props.height) || 240;
                return React.createElement('div', {{
                    className: 'w-full h-full min-h-[200px]',
                    style: {{ width: '100%', height: height }}
                }}, props && props.children);
            }}

            const chartComponents = [
                'AreaChart', 'LineChart', 'BarChart', 'PieChart', 'RadarChart', 'ScatterChart', 'ComposedChart'
            ];
            const shim = {{
                ResponsiveContainer: ResponsiveContainer,
                default: {{ ResponsiveContainer: ResponsiveContainer }}
            }};
            chartComponents.forEach(name => {{
                shim[name] = ChartSvg;
            }});

            return new Proxy(shim, {{
                get: (target, prop) => {{
                    if (prop === '__esModule') return true;
                    if (prop in target) return target[prop];
                    if (typeof prop === 'symbol' || IGNORED_REACT_PROPS.has(prop)) return undefined;
                    return createCallableMock('recharts.' + String(prop));
                }}
            }});
        }}
        const rechartsShim = createRechartsShim();

        // Rich TanStack Table Shim
        const tanstackTableShim = {{
            useReactTable: function(opts) {{
                const columns = (opts && opts.columns) || [];
                const data = (opts && opts.data) || [];
                return {{
                    getHeaderGroups: () => [{{
                        id: 'header-group-0',
                        headers: columns.map((col, idx) => ({{
                            id: col.id || col.accessorKey || ('col-' + idx),
                            column: {{ columnDef: col }},
                            getContext: () => ({{}}),
                        }}))
                    }}],
                    getRowModel: () => ({{
                        rows: data.map((row, rIdx) => ({{
                            id: 'row-' + rIdx,
                            getVisibleCells: () => columns.map((col, cIdx) => ({{
                                id: 'cell-' + rIdx + '-' + cIdx,
                                column: {{ columnDef: col }},
                                getContext: () => ({{ getValue: () => row[col.accessorKey] }}),
                            }}))
                        }}))
                    }}),
                    getState: () => ({{ pagination: {{ pageIndex: 0, pageSize: 10 }} }}),
                    setPageIndex: () => {{}},
                    getCanPreviousPage: () => false,
                    getCanNextPage: () => false,
                    getPageCount: () => 1,
                }};
            }},
            flexRender: function(Comp, ctx) {{
                if (!Comp) return null;
                if (typeof Comp === 'function') {{
                    try {{ return Comp(ctx); }} catch(e) {{ return null; }}
                }}
                return Comp;
            }},
            getCoreRowModel: () => () => {{}},
            getPaginationRowModel: () => () => {{}},
            getSortedRowModel: () => () => {{}},
            getFilteredRowModel: () => () => {{}},
        }};

        function makeRequire(fromFile) {{
            return function req(moduleName) {{
                if (moduleName === 'react') return window.React;
                if (moduleName === 'react-dom') return window.ReactDOM;
                if (moduleName === 'react-dom/client') return window.ReactDOM;
                if (moduleName === 'lucide-react') return window.lucideReact;
                if (moduleName === 'clsx') return clsxShim;
                if (moduleName === 'tailwind-merge') return twMergeShim;
                if (moduleName === 'recharts') return rechartsShim;
                if (moduleName === '@tanstack/react-table') return tanstackTableShim;

                const resolved = resolvePath(fromFile, moduleName);
                if (moduleCache[resolved]) return moduleCache[resolved].exports;

                if (!files[resolved]) {{
                    console.warn('[Renderer] External or missing module:', moduleName, 'from', fromFile, 'resolved as:', resolved);
                    return createCallableMock(String(moduleName));
                }}

                try {{
                    const compiled = Babel.transform(files[resolved], {{
                        filename: resolved,
                        presets: [
                            ['env', {{ modules: 'commonjs' }}],
                            ['react', {{ runtime: 'classic' }}],
                            'typescript'
                        ]
                    }}).code;

                    const mod = {{ exports: {{}} }};
                    moduleCache[resolved] = mod;
                    const fn = new Function('require', 'exports', 'module', compiled);
                    fn(makeRequire(resolved), mod.exports, mod);
                    return mod.exports;
                }} catch(err) {{
                    console.error('[Renderer Module Error in ' + resolved + ']', err);
                    return {{ default: () => React.createElement('div', {{ style: {{ color: 'red' }} }}, 'Error in ' + resolved + ': ' + err.message) }};
                }}
            }};
        }}

        try {{
            // Determine project entry point
            let entryPath = 'src/App.tsx';
            if (!files[entryPath]) {{
                for (const k of Object.keys(files)) {{
                    if (k.endsWith('App.tsx') || k.endsWith('App.jsx') || k.endsWith('App.js')) {{
                        entryPath = k;
                        break;
                    }}
                }}
            }}
            if (!files[entryPath] && Object.keys(files).length > 0) {{
                entryPath = Object.keys(files)[0];
            }}

            const rootReq = makeRequire(entryPath);
            const entryFileName = './' + entryPath.split('/').pop().replace(/\\.[^/.]+$/, '');
            const appMod = rootReq(entryFileName);
            const RootComponent = appMod.default || appMod;

            if (RootComponent && typeof RootComponent === 'function') {{
                ReactDOM.createRoot(document.getElementById('root')).render(React.createElement(RootComponent));
                console.log("[Renderer] Successfully mounted RootComponent from " + entryPath);
            }} else {{
                throw new Error("Could not find default export component in " + entryPath);
            }}
        }} catch(err) {{
            console.error("[Compilation/Runtime Error]", err);
            window.__RENDER_ERROR__ = String(err.message || err);
            const root = document.getElementById('root');
            if (root) {{
                root.innerHTML = '<div style="background:#fee2e2;color:#991b1b;padding:24px;margin:20px;border-radius:8px;font-family:monospace;white-space:pre-wrap;word-break:break-all;"><h2>Render/Babel Error</h2><pre>' + (err.stack || err.message) + '</pre></div>';
            }}
        }}
    </script>
</body>
</html>"""
