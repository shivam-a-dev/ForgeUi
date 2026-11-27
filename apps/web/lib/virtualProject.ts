// lib/virtualProject.ts
import { transformForSandpack } from './sandpackTransform';

export interface VirtualFile {
  path: string; // e.g. '/src/App.tsx'
  name: string; // e.g. 'App.tsx'
  content: string;
  readOnly?: boolean;
}

export interface VirtualTreeNode {
  id: string;
  name: string;
  path: string;
  type: 'file' | 'folder';
  children?: VirtualTreeNode[];
}

/**
 * Builds the complete virtual project file map.
 *
 * NEW: When `generatedFiles` is provided (multi-file project from backend),
 * merges those files with scaffolding (package.json, vite config, etc.).
 *
 * LEGACY: When only `reactCode` is provided, transforms it and places it
 * at `/src/App.tsx`.
 */
export function buildVirtualProjectFiles(
  reactCode: string,
  projectTitle = 'ForgeUI Prototype',
  generatedFiles?: Record<string, string> | null,
  generatedDependencies?: Record<string, string> | null,
): Record<string, string> {
  const appPackageName =
    projectTitle
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '') || 'my-app';

  // Merge base + generated dependencies for package.json
  const baseDeps: Record<string, string> = {
    react: '^18.3.1',
    'react-dom': '^18.3.1',
    'lucide-react': '^0.460.0',
    clsx: '^2.1.1',
    'tailwind-merge': '^2.5.4',
  };
  const allDeps = { ...baseDeps, ...(generatedDependencies || {}) };

  // Scaffolding files shared by both paths
  const scaffolding: Record<string, string> = {
    '/.forge/project.json': JSON.stringify(
      {
        schemaVersion: 1,
        template: 'react_tailwind_vite',
        revision: 'forge_v1_live',
        name: projectTitle,
        framework: 'react',
        styling: 'tailwind-v3',
      },
      null,
      2
    ),
    '/public/favicon.ico': '',
    '/public/robots.txt': 'User-agent: *\nAllow: /\n',
    '/src/main.tsx': `import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import './styles.css';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
`,
    '/src/styles.css': `@tailwind base;
@tailwind components;
@tailwind utilities;

:root {
  color-scheme: dark;
}

body {
  margin: 0;
  min-height: 100vh;
  background-color: #090a0f;
  color: #f8fafc;
  font-family: system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
}
`,
    '/package.json': JSON.stringify(
      {
        name: appPackageName,
        private: true,
        version: '0.1.0',
        type: 'module',
        scripts: {
          dev: 'vite',
          build: 'tsc && vite build',
          preview: 'vite preview',
        },
        dependencies: allDeps,
        devDependencies: {
          '@types/react': '^18.3.5',
          '@types/react-dom': '^18.3.0',
          '@vitejs/plugin-react': '^4.3.1',
          autoprefixer: '^10.4.20',
          postcss: '^8.4.47',
          tailwindcss: '^3.4.11',
          typescript: '^5.5.3',
          vite: '^5.4.2',
        },
      },
      null,
      2
    ),
    '/components.json': JSON.stringify(
      {
        $schema: 'https://ui.shadcn.com/schema.json',
        style: 'default',
        rsc: false,
        tsx: true,
        tailwind: {
          config: 'tailwind.config.js',
          css: 'src/styles.css',
          baseColor: 'slate',
          cssVariables: true,
        },
      },
      null,
      2
    ),
    '/vite.config.ts': `import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
});
`,
    '/tsconfig.json': JSON.stringify(
      {
        compilerOptions: {
          target: 'ES2020',
          useDefineForClassFields: true,
          lib: ['ES2020', 'DOM', 'DOM.Iterable'],
          module: 'ESNext',
          skipLibCheck: true,
          moduleResolution: 'bundler',
          allowImportingTsExtensions: true,
          resolveJsonModule: true,
          isolatedModules: true,
          noEmit: true,
          jsx: 'react-jsx',
          strict: true,
        },
        include: ['src'],
      },
      null,
      2
    ),
    '/.env': 'VITE_APP_TITLE=ForgeUI Prototype\n',
    '/.gitignore': 'node_modules\ndist\n.DS_Store\n',
    '/.prettierrc': JSON.stringify(
      {
        semi: true,
        singleQuote: true,
        trailingComma: 'es5',
      },
      null,
      2
    ),
    '/AGENTS.md': `# Agent Directives
- Standard ForgeUI React component repository
- Main implementation: /src/App.tsx
`,
  };

  // ── Multi-file path (new) ──────────────────────────────────
  if (generatedFiles && Object.keys(generatedFiles).length > 0) {
    const result = { ...scaffolding };
    for (const [path, code] of Object.entries(generatedFiles)) {
      const key = path.startsWith('/') ? path : `/${path}`;
      result[key] = code;

      // If generated files include their own index.css, merge into styles.css import
      if (path === 'src/index.css' && !result['/src/styles.css']?.includes(path)) {
        // Append the import to main.tsx if not already there
        if (result['/src/main.tsx'] && !result['/src/main.tsx'].includes('./index.css')) {
          result['/src/main.tsx'] = result['/src/main.tsx'].replace(
            "import './styles.css';",
            "import './styles.css';\nimport './index.css';"
          );
        }
      }
    }
    return result;
  }

  // ── Legacy single-file path (backward compat) ──────────────
  const transformedApp = reactCode ? transformForSandpack(reactCode) : `import React from 'react';

export default function App() {
  return (
    <div className="flex h-screen items-center justify-center bg-slate-950 text-white">
      <h1 className="text-xl font-semibold">Ready to build</h1>
    </div>
  );
}
`;

  return {
    ...scaffolding,
    '/src/App.tsx': transformedApp,
  };
}

/**
 * Transforms flat file keys into a hierarchical tree structure.
 */
export function buildFileTree(files: Record<string, string>): VirtualTreeNode[] {
  const root: VirtualTreeNode = {
    id: 'root',
    name: 'root',
    path: '',
    type: 'folder',
    children: [],
  };

  const sortedPaths = Object.keys(files).sort();

  for (const rawPath of sortedPaths) {
    const cleanPath = rawPath.startsWith('/') ? rawPath.slice(1) : rawPath;
    const parts = cleanPath.split('/');
    let current = root;

    let accumulatedPath = '';
    for (let i = 0; i < parts.length; i++) {
      const part = parts[i];
      accumulatedPath += '/' + part;
      const isFile = i === parts.length - 1;

      if (isFile) {
        current.children = current.children || [];
        current.children.push({
          id: accumulatedPath,
          name: part,
          path: accumulatedPath,
          type: 'file',
        });
      } else {
        current.children = current.children || [];
        let folder = current.children.find(
          (c) => c.name === part && c.type === 'folder'
        );
        if (!folder) {
          folder = {
            id: accumulatedPath,
            name: part,
            path: accumulatedPath,
            type: 'folder',
            children: [],
          };
          current.children.push(folder);
        }
        current = folder;
      }
    }
  }

  // Sort: folders first, then files alphabetically
  const sortNodes = (nodes: VirtualTreeNode[]) => {
    nodes.sort((a, b) => {
      if (a.type !== b.type) {
        return a.type === 'folder' ? -1 : 1;
      }
      return a.name.localeCompare(b.name);
    });
    nodes.forEach((node) => {
      if (node.children) sortNodes(node.children);
    });
  };

  if (root.children) {
    sortNodes(root.children);
    return root.children;
  }
  return [];
}

/**
 * Filter tree nodes by search query.
 */
export function filterFileTree(
  nodes: VirtualTreeNode[],
  query: string
): VirtualTreeNode[] {
  if (!query.trim()) return nodes;
  const q = query.toLowerCase().trim();

  const results: VirtualTreeNode[] = [];

  for (const node of nodes) {
    if (node.type === 'file') {
      if (node.name.toLowerCase().includes(q) || node.path.toLowerCase().includes(q)) {
        results.push(node);
      }
    } else if (node.type === 'folder' && node.children) {
      const filteredChildren = filterFileTree(node.children, query);
      if (
        filteredChildren.length > 0 ||
        node.name.toLowerCase().includes(q) ||
        node.path.toLowerCase().includes(q)
      ) {
        results.push({
          ...node,
          children: filteredChildren.length > 0 ? filteredChildren : node.children,
        });
      }
    }
  }

  return results;
}
