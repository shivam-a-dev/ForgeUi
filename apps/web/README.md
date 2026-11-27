# ForgeUI Web (`apps/web`)

Next.js App Router frontend and live Sandpack execution environment for **ForgeUI**.

## Key Modules
- `app/(dashboard)/`: Authenticated studio workspace, project sidebar, chat streaming panel, and live preview canvas.
- `app/(preview)/preview-render/[previewId]/`: Dedicated headless Sandpack preview route driven by Playwright during automated visual & responsive audits.
- `components/preview/SandpackPreview.tsx`: Interactive multi-file React + Tailwind Sandpack runtime with automatic bare-import dependency detection.
- `components/preview/LiveAgentViewer.tsx`: Real-time 30 FPS CDP screencast viewer showing the autonomous QA browser agent testing the prototype.
- `lib/sandpackTransform.ts`: Multi-file VFS to Sandpack bundler bridge with automatic dual ESM export normalization (`export default` + named exports).

## Local Development

1. Configure environment variables:
   ```bash
   cp .env.example .env
   ```
2. Run from monorepo root (`make dev-web`) or directly inside `apps/web`:
   ```bash
   npm run dev
   ```
3. Run bundler transform unit tests:
   ```bash
   node --test lib/sandpackTransform.test.mjs
   ```
