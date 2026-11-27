// apps/web/lib/sandpackTransform.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { buildSandpackFilesFromProject } from './sandpackTransform.ts';

test('Scenario 1: Standard multi-file project with src/App.tsx and components', () => {
  const files = {
    'src/App.tsx': 'export default function App() { return <div>App</div>; }',
    'src/components/Header.tsx': 'export default function Header() { return <header>Header</header>; }',
    'src/components/Sidebar.tsx': 'export default function Sidebar() { return <aside>Sidebar</aside>; }',
  };

  const sandpack = buildSandpackFilesFromProject(files);

  // 1. Invariant: /src/index.js MUST import from './App' — NEVER './pp'
  assert.ok(sandpack['/src/index.js'], '/src/index.js must exist');
  assert.match(
    sandpack['/src/index.js'].code,
    /import \* as _AppModule from "\.\/App";/,
    'Entrypoint /src/index.js MUST import "./App"'
  );
  assert.doesNotMatch(
    sandpack['/src/index.js'].code,
    /\.\/pp/,
    'Entrypoint MUST NEVER import "./pp"'
  );

  // 2. Invariant: /index.js MUST import from './src/App'
  assert.ok(sandpack['/index.js'], '/index.js must exist');
  assert.match(
    sandpack['/index.js'].code,
    /import \* as _AppModule from "\.\/src\/App";/,
    'Entrypoint /index.js MUST import "./src/App"'
  );

  // 3. Invariant: /src/App.js bridge must exist to avoid missing module resolution
  assert.ok(sandpack['/src/App.js'], '/src/App.js bridge must exist');
  assert.match(
    sandpack['/src/App.js'].code,
    /import \* as _AppModule from '\.\/App\.tsx';/,
    'Bridge /src/App.js must import ./App.tsx'
  );

  // 4. Invariant: /App.js and /App.tsx must override Sandpack defaults
  assert.ok(sandpack['/App.js'], '/App.js override must exist');
  assert.ok(sandpack['/App.tsx'], '/App.tsx override must exist');
  assert.match(sandpack['/App.js'].code, /import \* as _AppModule from '\.\/src\/App';/);
});

test('Scenario 2: Project with src/App.jsx instead of .tsx', () => {
  const files = {
    'src/App.jsx': 'export default function App() { return <div>JSX App</div>; }',
  };

  const sandpack = buildSandpackFilesFromProject(files);

  assert.match(
    sandpack['/src/index.js'].code,
    /import \* as _AppModule from "\.\/App";/,
    'Entrypoint /src/index.js MUST import "./App"'
  );
  assert.doesNotMatch(sandpack['/src/index.js'].code, /\.\/pp/);
  assert.ok(sandpack['/src/App.js'], '/src/App.js bridge must bridge JSX');
  assert.match(sandpack['/src/App.js'].code, /import \* as _AppModule from '\.\/App\.jsx';/);
});

test('Scenario 3: Project with root App.tsx (no /src/ prefix)', () => {
  const files = {
    'App.tsx': 'export default function App() { return <div>Root App</div>; }',
  };

  const sandpack = buildSandpackFilesFromProject(files);

  // Invariant: Must NOT generate self-referencing circular import in /App.tsx
  assert.ok(sandpack['/App.tsx'], '/App.tsx must exist');
  assert.doesNotMatch(
    sandpack['/App.tsx'].code,
    /import \* as _AppModule from '\.\/App';/,
    '/App.tsx must NOT contain self-referencing import cycle'
  );
  assert.match(sandpack['/src/index.js'].code, /import \* as _AppModule from "\.\/App";/);
});

test('Scenario 4: CSS presence injection verification', () => {
  const filesWithCss = {
    'src/App.tsx': 'export default function App() { return <div>App</div>; }',
    'src/index.css': 'body { background: black; }',
  };

  const sandpackWithCss = buildSandpackFilesFromProject(filesWithCss);
  assert.match(
    sandpackWithCss['/src/index.js'].code,
    /import "\.\/index\.css";/,
    'Must import ./index.css when CSS is present'
  );
  assert.match(
    sandpackWithCss['/index.js'].code,
    /import "\.\/src\/index\.css";/,
    'Must import ./src/index.css when CSS is present'
  );

  const filesWithoutCss = {
    'src/App.tsx': 'export default function App() { return <div>App</div>; }',
  };

  const sandpackWithoutCss = buildSandpackFilesFromProject(filesWithoutCss);
  assert.doesNotMatch(
    sandpackWithoutCss['/src/index.js'].code,
    /import "\.\/index\.css";/,
    'Must NOT import CSS when not present'
  );
});

test('Scenario 5: Safety invariant guard against corrupted or arbitrary inputs', () => {
  const files = {
    'src/Random.tsx': 'export default function Random() { return <div>Random</div>; }',
  };

  const sandpack = buildSandpackFilesFromProject(files);
  // Must safely fall back to ./App and never produce undefined, empty string, or ./pp
  assert.match(sandpack['/src/index.js'].code, /import \* as _AppModule from "\.\/App";/);
  assert.doesNotMatch(sandpack['/src/index.js'].code, /\.\/pp/);
});

test('Scenario 6: Dual export normalization prevents Element type is invalid (undefined) when App or components omit export default', () => {
  const files = {
    'src/App.tsx': 'export function App() { return <div>Named App</div>; }',
    'src/components/Header.tsx': 'export const Header = () => <header>Named Header</header>;',
    'src/components/Sidebar.tsx': 'export default function Sidebar() { return <aside>Default Sidebar</aside>; }',
  };

  const sandpack = buildSandpackFilesFromProject(files);
  assert.match(sandpack['/src/App.tsx'].code, /export default App;/);
  assert.match(sandpack['/src/components/Header.tsx'].code, /export default Header;/);
  assert.match(sandpack['/src/components/Sidebar.tsx'].code, /export \{ Sidebar \};/);
});
