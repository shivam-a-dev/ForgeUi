// lib/sandpackTransform.ts

/**
 * NEW: Builds Sandpack file map directly from a multi-file project.
 *
 * When the backend produces proper ESM files with imports/exports,
 * no heuristic transformation is needed — just map paths to Sandpack format.
 */
function ensureDualComponentExports(filePath: string, rawCode: string): string {
  if (!/\.(tsx|jsx)$/.test(filePath) || typeof rawCode !== 'string') {
    return rawCode;
  }
  const baseName = filePath.split('/').pop()?.replace(/\.(tsx|jsx)$/, '') || '';
  if (!baseName || !/^[A-Z]/.test(baseName)) {
    return rawCode;
  }

  let code = rawCode;
  const hasDefaultExport = /\bexport\s+default\b/.test(code);

  if (!hasDefaultExport) {
    // Check if file exports a named component matching baseName (or App)
    const namedRegex = new RegExp(`\\bexport\\s+(?:function|const|class)\\s+(${baseName}|App)\\b`);
    const match = code.match(namedRegex);
    if (match && match[1]) {
      code = `${code.trimEnd()}\n\nexport default ${match[1]};\n`;
    } else {
      // Check if there is a single exported PascalCase function/const component
      const allNamed = Array.from(code.matchAll(/\bexport\s+(?:function|const|class)\s+([A-Z][A-Za-z0-9_]*)\b/g)).map(m => m[1]);
      if (allNamed.length === 1) {
        code = `${code.trimEnd()}\n\nexport default ${allNamed[0]};\n`;
      }
    }
  } else {
    // Has `export default function Foo()` or `export default class Foo` -> also expose named `{ Foo }` if not already named-exported
    const defDeclMatch = code.match(/\bexport\s+default\s+(?:function|class)\s+([A-Z][A-Za-z0-9_]*)\b/);
    if (defDeclMatch && defDeclMatch[1]) {
      const compName = defDeclMatch[1];
      const alreadyNamed = new RegExp(`\\bexport\\s+(?:\\{[^}]*\\b${compName}\\b|(?:function|const|class)\\s+${compName}\\b)`).test(code);
      if (!alreadyNamed) {
        code = `${code.trimEnd()}\n\nexport { ${compName} };\n`;
      }
    }
  }

  return code;
}

export function buildSandpackFilesFromProject(
  files: Record<string, string>,
  entryFile = 'src/App.tsx'
): Record<string, { code: string; active?: boolean }> {
  const sandpackFiles: Record<string, { code: string; active?: boolean }> = {};

  for (const [path, code] of Object.entries(files)) {
    // Sandpack expects paths with leading slash
    const key = path.startsWith('/') ? path : `/${path}`;
    sandpackFiles[key] = {
      code: ensureDualComponentExports(key, code),
      active: path === entryFile || key === `/${entryFile}`,
    };
  }

  // Primary entry file relative to root /
  let rootMainApp = './src/App';
  if (sandpackFiles['/src/App.tsx'] || sandpackFiles['/src/App.jsx'] || sandpackFiles['/src/App.js']) {
    rootMainApp = './src/App';
  } else {
    for (const k of Object.keys(sandpackFiles)) {
      if (k.endsWith('App.tsx') || k.endsWith('App.jsx') || k.endsWith('App.js')) {
        rootMainApp = '.' + k.replace(/\.[^/.]+$/, '');
        break;
      }
    }
  }

  // Primary entry file relative to /src/
  let srcMainApp = './App';
  if (sandpackFiles['/src/App.tsx'] || sandpackFiles['/src/App.jsx'] || sandpackFiles['/src/App.js']) {
    srcMainApp = './App';
  } else if (rootMainApp.startsWith('./src/')) {
    srcMainApp = './' + rootMainApp.slice('./src/'.length);
  } else if (rootMainApp.startsWith('/src/')) {
    srcMainApp = './' + rootMainApp.slice('/src/'.length);
  } else {
    srcMainApp = rootMainApp;
  }

  // SAFETY INVARIANTS: Guard against corrupt paths (e.g. './pp' or bare identifiers)
  if (srcMainApp === './pp' || !srcMainApp.startsWith('.')) {
    srcMainApp = './App';
  }
  if (!rootMainApp.startsWith('.')) {
    rootMainApp = './src/App';
  }

  const createBridgeCode = (importTarget: string) =>
    `import * as _AppModule from '${importTarget}';\n` +
    `const App = (_AppModule as any).default || (_AppModule as any).App || Object.values(_AppModule).find((v) => typeof v === 'function');\n` +
    `export { App };\n` +
    `export default App;\n`;

  // Explicitly override Sandpack's built-in /App.js and /App.tsx
  // so Sandpack's default template ("Hello world") is never rendered!
  if (rootMainApp !== './App' && rootMainApp !== '/App') {
    sandpackFiles['/App.js'] = {
      code: `import * as _AppModule from '${rootMainApp}';\nconst App = _AppModule.default || _AppModule.App || Object.values(_AppModule).find((v) => typeof v === 'function');\nexport { App };\nexport default App;\n`,
      active: false,
    };
    sandpackFiles['/App.tsx'] = {
      code: createBridgeCode(rootMainApp),
      active: false,
    };
  }

  // Bridge /src/App.js if only /src/App.tsx or /src/App.jsx was generated
  if ((sandpackFiles['/src/App.tsx'] || sandpackFiles['/src/App.jsx']) && !sandpackFiles['/src/App.js']) {
    const target = sandpackFiles['/src/App.tsx'] ? './App.tsx' : './App.jsx';
    sandpackFiles['/src/App.js'] = {
      code: `import * as _AppModule from '${target}';\nconst App = _AppModule.default || _AppModule.App || Object.values(_AppModule).find((v) => typeof v === 'function');\nexport { App };\nexport default App;\n`,
      active: false,
    };
  }

  const TAILWIND_TOKENS_CONFIG_JSON = JSON.stringify({
    darkMode: 'class',
    theme: {
      extend: {
        colors: {
          background: 'rgb(var(--background) / <alpha-value>)',
          foreground: 'rgb(var(--foreground) / <alpha-value>)',
          card: {
            DEFAULT: 'rgb(var(--card) / <alpha-value>)',
            foreground: 'rgb(var(--card-foreground) / <alpha-value>)',
          },
          border: 'rgb(var(--border) / <alpha-value>)',
          muted: {
            DEFAULT: 'rgb(var(--muted) / <alpha-value>)',
            foreground: 'rgb(var(--muted-foreground) / <alpha-value>)',
          },
          accent: {
            DEFAULT: 'rgb(var(--accent) / <alpha-value>)',
            foreground: 'rgb(var(--accent-foreground) / <alpha-value>)',
          },
          primary: {
            DEFAULT: 'rgb(var(--primary) / <alpha-value>)',
            foreground: 'rgb(var(--primary-foreground) / <alpha-value>)',
          },
          secondary: {
            DEFAULT: 'rgb(var(--secondary) / <alpha-value>)',
            foreground: 'rgb(var(--secondary-foreground) / <alpha-value>)',
          },
          destructive: {
            DEFAULT: 'rgb(var(--destructive) / <alpha-value>)',
            foreground: 'rgb(var(--destructive-foreground) / <alpha-value>)',
          },
          ring: 'rgb(var(--ring) / <alpha-value>)',
        },
        fontFamily: {
          sans: ['var(--font-sans)', 'ui-sans-serif', 'system-ui', 'sans-serif'],
          heading: ['var(--font-heading)', 'var(--font-sans)', 'ui-sans-serif', 'system-ui', 'sans-serif'],
          mono: ['var(--font-mono)', 'ui-monospace', 'SFMono-Regular', 'monospace'],
        },
        borderRadius: {
          DEFAULT: 'var(--radius)',
          lg: 'calc(var(--radius) + 4px)',
          xl: 'calc(var(--radius) + 8px)',
        },
      },
    },
  });

  const createEntryCode = (appImportPath: string, cssImportPath: string) => `import React, { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import * as _AppModule from "${appImportPath}";
${cssImportPath ? `import "${cssImportPath}";` : ''}
const App = _AppModule.default || _AppModule.App || Object.values(_AppModule).find((v) => typeof v === "function");

// CRITICAL: Configure Tailwind for class-based dark mode & semantic design tokens
if (typeof window !== "undefined") {
  window.tailwind = window.tailwind || {};
  window.tailwind.config = Object.assign(window.tailwind.config || {}, ${TAILWIND_TOKENS_CONFIG_JSON});

  // Helper to apply route changes inside the Sandpack iframe
  function applyForgeRouteChange(targetRoute, targetLabel) {
    if (!targetRoute) return;
    const normalizedRoute = targetRoute.startsWith('/') ? targetRoute : '/' + targetRoute;
    const usesHashRouter = Boolean(document.querySelector('a[href^="#/"]')) || window.location.hash.startsWith('#/');

    try {
      const nextHash = '#' + normalizedRoute;
      if (window.location.hash !== nextHash) {
        window.location.hash = nextHash;
      }
    } catch (_) {}

    if (!usesHashRouter) {
      try {
        if (window.location.pathname !== normalizedRoute) {
          window.history.pushState({ route: normalizedRoute }, '', normalizedRoute + '#' + normalizedRoute);
        }
      } catch (_) {}
    }

    window.dispatchEvent(new CustomEvent('forge-route-change', {
      detail: { route: normalizedRoute, path: normalizedRoute, label: targetLabel }
    }));
    window.dispatchEvent(new PopStateEvent('popstate', { state: { route: normalizedRoute } }));

    // Skip legacy DOM-click fallback when react-router-dom HashRouter handles the hash directly
    if (usesHashRouter) return;

    // DOM click fallback for legacy tab/screen state buttons
    setTimeout(() => {
      const cleanRoute = (targetRoute || '').replace(/^\\//, '').toLowerCase().trim();
      const cleanLabel = (targetLabel || '').toLowerCase().trim();
      const isRoot = !cleanRoute || cleanRoute === 'home' || cleanRoute === 'overview';
      const singularRoute = cleanRoute.endsWith('s') ? cleanRoute.slice(0, -1) : cleanRoute;

      const clickables = Array.from(document.querySelectorAll('button, a, [role="button"], [role="tab"], [data-route], [data-tab]'));

      for (const el of clickables) {
        const href = (el.getAttribute('href') || '').toLowerCase().trim();
        const dRoute = (el.getAttribute('data-route') || '').toLowerCase().trim();
        const dTab = (el.getAttribute('data-tab') || '').toLowerCase().trim();
        if (
          (href && (href === targetRoute.toLowerCase() || href === cleanRoute || href === '/' + cleanRoute)) ||
          (dRoute && (dRoute === targetRoute.toLowerCase() || dRoute === cleanRoute || dRoute === '/' + cleanRoute)) ||
          (dTab && (dTab === targetRoute.toLowerCase() || dTab === cleanRoute || dTab === '/' + cleanRoute))
        ) {
          el.click();
          return;
        }
      }

      for (const el of clickables) {
        const text = (el.textContent || '').trim().toLowerCase();
        if (!text || text.length > 50) continue;

        if (isRoot) {
          if (text === 'overview' || text === 'home' || text === 'dashboard' || text === 'projects' || text === 'catalog') {
            el.click();
            return;
          }
        } else {
          if (cleanLabel && (text === cleanLabel || text.startsWith(cleanLabel))) {
            el.click();
            return;
          }
          if (cleanRoute && (text === cleanRoute || text.startsWith(cleanRoute))) {
            el.click();
            return;
          }
          if (singularRoute && singularRoute.length >= 3 && (text === singularRoute || text.startsWith(singularRoute))) {
            el.click();
            return;
          }
        }
      }
    }, 100);
  }

  // Cross-frame theme and route switcher listeners for instant Preview Toolbar switching
  window.addEventListener('message', (event) => {
    if (event.data && event.data.type === 'forge-theme-change') {
      const isDark = event.data.theme === 'dark';
      document.documentElement.classList.toggle('dark', isDark);
      try { localStorage.setItem('theme', event.data.theme); } catch (_) {}
    } else if (event.data && event.data.type === 'forge-route-change') {
      applyForgeRouteChange(event.data.route || event.data.path, event.data.label);
    }
  });
}

const rootElement = document.getElementById("root") || document.body;
const root = createRoot(rootElement);
root.render(
  <StrictMode>
    <App />
  </StrictMode>
);
`;

  // Root entry points (evaluated relative to /)
  const rootCss = sandpackFiles['/src/index.css'] ? './src/index.css' : '';
  sandpackFiles['/index.js'] = { code: createEntryCode(rootMainApp, rootCss), active: false };
  sandpackFiles['/index.tsx'] = { code: createEntryCode(rootMainApp, rootCss), active: false };

  // Src entry points (evaluated relative to /src/)
  const srcCss = sandpackFiles['/src/index.css'] ? './index.css' : '';
  sandpackFiles['/src/index.js'] = { code: createEntryCode(srcMainApp, srcCss), active: false };
  sandpackFiles['/src/index.tsx'] = { code: createEntryCode(srcMainApp, srcCss), active: false };

  // Helper: unwrap `@layer base|components|utilities { ... }` blocks so custom project classes
  // (e.g. `.bg-brand-gradient`, `.shadow-card`) are not overridden by Tailwind Play CDN's unlayered preflight.
  const unwrapCssLayers = (css: string): string => {
    let result = css;
    const layerHeader = /@layer\s+(?:base|components|utilities)\s*\{/gi;
    let match: RegExpExecArray | null;
    while ((match = layerHeader.exec(result)) !== null) {
      const start = match.index;
      const bodyStart = match.index + match[0].length;
      let depth = 1;
      let pos = bodyStart;
      while (pos < result.length && depth > 0) {
        if (result[pos] === '{') depth++;
        else if (result[pos] === '}') depth--;
        pos++;
      }
      if (depth === 0) {
        const inner = result.slice(bodyStart, pos - 1);
        result = result.slice(0, start) + inner + result.slice(pos);
        layerHeader.lastIndex = start;
      } else {
        break;
      }
    }
    return result;
  };

  // Ensure index.css is imported if present, stripping raw @tailwind directives (Tailwind CDN is already loaded in index.html),
  // unwrapping @layer blocks so custom button/card utilities beat CDN preflight, and inlining AFTER fallback :root tokens.
  const rawProjectCss = sandpackFiles['/src/index.css']?.code || '';
  const cleanedProjectCss = unwrapCssLayers(
    rawProjectCss.replace(/^\s*@tailwind\s+(?:base|components|utilities)\s*;\s*$/gm, '')
  )
    .replace(
      /(html\s*,\s*body\s*,\s*#root\s*\{[^}]*?)height\s*:\s*100%\s*;?/gi,
      '$1min-height: 100vh;'
    )
    .trim();
  if (sandpackFiles['/src/index.css']) {
    sandpackFiles['/src/index.css'] = {
      ...sandpackFiles['/src/index.css'],
      code: cleanedProjectCss || rawProjectCss,
    };
    sandpackFiles['/styles.css'] = {
      code: `@import './src/index.css';\n`,
      active: false,
    };
    sandpackFiles['/src/styles.css'] = {
      code: `@import './index.css';\n`,
      active: false,
    };
  }
  const safeInlineProjectCss = cleanedProjectCss.replace(/<\/style/gi, '<\\/style');

  // Explicitly provide both /index.html and /public/index.html with responsive viewport meta tag and Tailwind CDN
  const htmlTemplate = `<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>ForgeUI Preview</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <script>
      if (window.tailwind) {
        window.tailwind.config = Object.assign(window.tailwind.config || {}, ${TAILWIND_TOKENS_CONFIG_JSON});
      }
      window.addEventListener('message', function(event) {
        if (event.data && event.data.type === 'forge-theme-change') {
          var isDark = event.data.theme === 'dark';
          document.documentElement.classList.toggle('dark', isDark);
          try { localStorage.setItem('theme', event.data.theme); } catch (_) {}
        } else if (event.data && event.data.type === 'forge-route-change') {
          var targetRoute = event.data.route || event.data.path;
          var targetLabel = event.data.label || '';
          if (targetRoute) {
            var normalizedRoute = targetRoute.charAt(0) === '/' ? targetRoute : '/' + targetRoute;
            try {
              var nextHash = '#' + normalizedRoute;
              if (window.location.hash !== nextHash) {
                window.location.hash = nextHash;
              }
            } catch (_) {}
            window.dispatchEvent(new CustomEvent('forge-route-change', {
              detail: { route: normalizedRoute, path: normalizedRoute, label: targetLabel }
            }));
            window.dispatchEvent(new PopStateEvent('popstate', { state: { route: normalizedRoute } }));
          }
        }
      });
    </script>
    <style>
      :root {
        --background: 248 250 252;
        --foreground: 15 23 42;
        --card: 255 255 255;
        --card-foreground: 15 23 42;
        --border: 226 232 240;
        --muted: 241 245 249;
        --muted-foreground: 100 116 139;
        --accent: 241 245 249;
        --accent-foreground: 15 23 42;
        --primary: 15 23 42;
        --primary-foreground: 255 255 255;
        --secondary: 241 245 249;
        --secondary-foreground: 15 23 42;
        --destructive: 239 68 68;
        --destructive-foreground: 255 255 255;
        --ring: 15 23 42;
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
      *, *::before, *::after { box-sizing: border-box; }
      html {
        margin: 0;
        padding: 0;
        overflow-x: clip;
      }
      body {
        margin: 0;
        padding: 0;
        min-height: 100vh;
        width: 100%;
        overflow-x: clip;
      }
      #root {
        min-height: 100vh;
        width: 100%;
      }
    </style>
    ${safeInlineProjectCss ? `<style id="forge-project-tokens">\n${safeInlineProjectCss}\n    </style>` : ''}
  </head>
  <body class="bg-transparent text-foreground antialiased">
    <div id="root"></div>
  </body>
</html>`;

  sandpackFiles['/index.html'] = { code: htmlTemplate, active: false };
  sandpackFiles['/public/index.html'] = { code: htmlTemplate, active: false };

  return sandpackFiles;
}


// ── DEPRECATED: Legacy single-file heuristic transform ──────────
// Kept for backward compatibility with old projects that only have reactCode.

/**
 * @deprecated Use buildSandpackFilesFromProject() for new multi-file projects.
 *
 * Transforms raw React code (produced by the legacy single-file codegen) into
 * proper ESM code compatible with Sandpack.
 */
export function transformForSandpack(rawCode: string): string {
  let code = rawCode.trim();

  // 1. Strip markdown fences if present
  if (code.startsWith('```')) {
    const firstNewline = code.indexOf('\n');
    if (firstNewline !== -1) {
      code = code.slice(firstNewline + 1);
    }
    if (code.endsWith('```')) {
      code = code.slice(0, -3);
    }
    code = code.trim();
  }

  // 2. Extract component name BEFORE stripping export statements!
  let componentName: string | null = null;

  // Look for `export default function Name` or `export default Name`
  const defaultExportMatch = code.match(/export\s+default\s+(?:function\s+)?([A-Za-z0-9_]+)/);
  if (defaultExportMatch && defaultExportMatch[1] && defaultExportMatch[1] !== 'function') {
    componentName = defaultExportMatch[1];
  }

  // If not found, look for functions/classes named ForgeUIPrototype or App
  if (!componentName) {
    if (/function\s+ForgeUIPrototype|const\s+ForgeUIPrototype/.test(code)) {
      componentName = 'ForgeUIPrototype';
    } else if (/function\s+App|const\s+App/.test(code)) {
      componentName = 'App';
    }
  }

  // If still not found, find the last top-level function or const definition
  if (!componentName) {
    const matches = Array.from(code.matchAll(/(?:function|const|class)\s+([A-Z][A-Za-z0-9_]*)/g));
    if (matches.length > 0) {
      componentName = matches[matches.length - 1][1];
    }
  }

  // Fallback
  if (!componentName) {
    componentName = 'App';
  }

  // 3. Collect lucide-react icon names from destructuring: const { X, Y } = lucideReact;
  const iconNames = new Set<string>();
  const destructureRegex = /const\s*\{([^}]+)\}\s*=\s*lucideReact\s*;?/g;
  let match: RegExpExecArray | null;
  while ((match = destructureRegex.exec(code)) !== null) {
    match[1]
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)
      .forEach((name) => iconNames.add(name));
  }
  // Remove the destructuring lines
  code = code.replace(/const\s*\{[^}]+\}\s*=\s*lucideReact\s*;?\s*\n?/g, '');

  // 4. Collect lucide-react icon names from direct references: lucideReact.IconName
  code = code.replace(/lucideReact\.([A-Z]\w*)/g, (_, name) => {
    iconNames.add(name);
    return name;
  });

  // 5. Also collect lucide-react icons from existing imports: import { A, B } from 'lucide-react'
  const lucideImportRegex = /import\s*\{([^}]+)\}\s*from\s*['"]lucide-react['"]\s*;?/g;
  while ((match = lucideImportRegex.exec(code)) !== null) {
    match[1]
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)
      .forEach((name) => iconNames.add(name));
  }

  // 6. Strip any existing import/export statements
  code = code.replace(/import\s+[\s\S]*?from\s+['"][^'"]*['"]\s*;?\n?/g, '');
  code = code.replace(/import\s+['"][^'"]*['"]\s*;?\n?/g, '');
  code = code.replace(/export\s+default\s+/g, '');
  code = code.replace(/export\s+(?=(function|const|let|var|class|type|interface))/g, '');

  // 7. Build import block
  const imports: string[] = [
    `import React, { useState, useEffect, useRef, useMemo, useCallback, Fragment } from 'react';`,
  ];
  if (iconNames.size > 0) {
    imports.push(
      `import { ${Array.from(iconNames).sort().join(', ')} } from 'lucide-react';`
    );
  }

  // 8. Assemble final code — only add export if not already exported
  const exportLine = `\nexport default ${componentName};\n`;

  return imports.join('\n') + '\n\n' + code.trim() + exportLine;
}

/**
 * @deprecated Use buildSandpackFilesFromProject() for new multi-file projects.
 *
 * Builds the complete Sandpack file map from a single transformed code string.
 */
export function buildSandpackFiles(reactCode: string) {
  const appCode = transformForSandpack(reactCode);

  return {
    '/App.js': { code: appCode, active: true },
  };
}

