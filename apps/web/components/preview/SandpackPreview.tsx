// components/preview/SandpackPreview.tsx
'use client';

import { useEffect, useMemo, useRef } from 'react';
import {
  SandpackProvider,
  SandpackPreview as SandpackPreviewPane,
  SandpackLayout,
  useSandpack,
} from '@codesandbox/sandpack-react';
import { buildSandpackFiles, buildSandpackFilesFromProject } from '@/lib/sandpackTransform';
import { cn } from '@/lib/utils';

declare global {
  interface Window {
    __PREVIEW_STATUS__?: 'BOOTING' | 'BUNDLING' | 'READY' | 'ERROR';
    __PREVIEW_ERROR__?: string | null;
    __PREVIEW_READY__?: boolean;
    __RENDER_ERROR__?: string | null;
  }
}

interface SandpackPreviewProps {
  projectId?: string;
  reactCode?: string;
  generatedFiles?: Record<string, string> | null;
  generatedDependencies?: Record<string, string> | null;
  currentRoute?: string;
  viewMode?: 'desktop' | 'mobile';
  headless?: boolean;
}

/**
 * Notifier component that observes Sandpack status and signals Playwright
 * via a deterministic state machine: BOOTING -> BUNDLING -> READY | ERROR.
 */
function SandpackNotifier() {
  const { sandpack, listen } = useSandpack();
  const hasStartedRef = useRef(false);

  const setStatus = (status: 'BOOTING' | 'BUNDLING' | 'READY' | 'ERROR', errorMsg?: string | null) => {
    window.__PREVIEW_STATUS__ = status;
    if (errorMsg !== undefined) {
      let cleanMsg = errorMsg;
      if (cleanMsg && cleanMsg.includes("Cannot assign to read only property 'message' of object '")) {
        const match = cleanMsg.match(/Cannot assign to read only property 'message' of object '([\s\S]*?)'(?:\s|$)/);
        if (match && match[1]) {
          cleanMsg = match[1];
        }
      }
      window.__PREVIEW_ERROR__ = cleanMsg;
      window.__RENDER_ERROR__ = cleanMsg;
    }
    if (status === 'READY' || status === 'ERROR') {
      window.__PREVIEW_READY__ = true;
    }
  };

  useEffect(() => {
    const unsubscribe = listen((msg) => {
      // 1. Sandpack bundler has started
      if (
        msg.type === 'start' ||
        (msg.type === 'status' && ((msg.status as string) === 'initializing' || (msg.status as string) === 'bundling'))
      ) {
        hasStartedRef.current = true;
        setStatus('BUNDLING');
      }

      // 2. Sandpack bundler is done and React component has mounted
      if (
        hasStartedRef.current &&
        ((msg.type === 'status' && (msg.status === 'idle' || msg.status === 'done')) ||
          msg.type === 'done')
      ) {
        setStatus('READY');
      }

      // 3. Sandpack error action
      if (msg.type === 'action' && (msg as { action?: string }).action === 'show-error') {
        const errorMsg =
          (msg as { title?: string; message?: string }).title ||
          (msg as { title?: string; message?: string }).message ||
          'Sandpack render error';
        setStatus('ERROR', errorMsg);
      }
    });

    return () => {
      unsubscribe();
    };
  }, [listen]);

  useEffect(() => {
    if (sandpack.error) {
      setStatus('ERROR', sandpack.error.message);
    }
  }, [sandpack.error]);

  useEffect(() => {
    if ((sandpack.status as string) === 'initializing' || (sandpack.status as string) === 'bundling') {
      hasStartedRef.current = true;
      setStatus('BUNDLING');
    } else if (hasStartedRef.current && (sandpack.status === 'idle' || sandpack.status === 'done')) {
      setStatus('READY');
    }
  }, [sandpack.status]);

  useEffect(() => {
    // Safety fallback: if nothing completed after 15s, mark ERROR so Playwright doesn't hang
    const fallbackTimeout = setTimeout(() => {
      if (window.__PREVIEW_STATUS__ !== 'READY') {
        setStatus('ERROR', 'Sandpack preview timed out after 15 seconds.');
      }
    }, 15000);

    return () => {
      clearTimeout(fallbackTimeout);
    };
  }, []);

  return null;
}

/**
 * Live interactive preview powered by Sandpack.
 *
 * Supports multi-file projects (generatedFiles), single-file components (reactCode),
 * responsive desktop/mobile view modes, and an automated headless mode for Playwright audits.
 */
export default function SandpackPreview({
  projectId,
  reactCode,
  generatedFiles,
  generatedDependencies,
  currentRoute,
  viewMode = 'desktop',
  headless = false,
}: SandpackPreviewProps) {
  const files = useMemo(() => {
    if (generatedFiles && Object.keys(generatedFiles).length > 0) {
      return buildSandpackFilesFromProject(generatedFiles);
    }
    return buildSandpackFiles(reactCode || '');
  }, [generatedFiles, reactCode]);

  // Deterministic key so SandpackProvider cleanly resets its internal VFS & iframe
  // whenever switching projects or when the file manifest changes (since autoReload is false).
  const sandpackKey = useMemo(() => {
    const fileListKey = Object.keys(files).sort().join('|');
    let contentHash = 0;
    for (const [k, v] of Object.entries(files)) {
      const code = typeof v === 'string' ? v : v.code || '';
      contentHash = ((contentHash << 5) - contentHash + k.length + code.length) | 0;
    }
    return `${projectId || 'preview'}:${fileListKey}:${contentHash}`;
  }, [projectId, files]);

  // Synchronize route navigation to Sandpack preview iframe
  useEffect(() => {
    if (!currentRoute) return;
    const postRoute = () => {
      const iframes = document.querySelectorAll('iframe');
      iframes.forEach((iframe) => {
        try {
          iframe.contentWindow?.postMessage(
            {
              type: 'forge-route-change',
              route: currentRoute,
              path: currentRoute,
            },
            '*'
          );
        } catch (_) {}
      });
    };

    postRoute();
    const t1 = setTimeout(postRoute, 300);
    const t2 = setTimeout(postRoute, 800);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
    };
  }, [currentRoute, files]);

  // Auto-detect bare npm imports from all generated files so Sandpack never
  // crashes with "Could not find dependency" — even if the LLM imports something
  // unexpected, it gets auto-resolved with 'latest'.
  const dependencies = useMemo(() => {
    const baseDeps: Record<string, string> = {
      'lucide-react': '^0.460.0',
      clsx: '^2.1.1',
      'tailwind-merge': '^2.5.4',
      recharts: '^2.12.0',
      '@tanstack/react-table': '^8.20.0',
      'framer-motion': '^11.0.0',
      'date-fns': '^3.6.0',
      ...(generatedDependencies || {}),
    };

    // Scan all generated files for bare imports not already covered
    if (generatedFiles) {
      const importRegex = /(?:import\s+.*?from\s+|import\s+)['"]([^'"./][^'"]*)['"]/g;
      for (const code of Object.values(generatedFiles)) {
        let match: RegExpExecArray | null;
        while ((match = importRegex.exec(code)) !== null) {
          const raw = match[1];
          // Skip relative paths
          if (raw.startsWith('.') || raw.startsWith('/')) continue;
          // Extract package name (handles scoped @org/pkg)
          const parts = raw.split('/');
          const pkgName = raw.startsWith('@') ? `${parts[0]}/${parts[1]}` : parts[0];
          // Skip React internals that Sandpack bundles
          if (['react', 'react-dom', 'react/jsx-runtime'].includes(pkgName)) continue;
          if (pkgName && !baseDeps[pkgName]) {
            baseDeps[pkgName] = 'latest';
          }
        }
      }
    }

    return baseDeps;
  }, [generatedDependencies, generatedFiles]);

  useEffect(() => {
    if (headless) {
      window.__PREVIEW_STATUS__ = 'BOOTING';
      window.__PREVIEW_ERROR__ = null;
      window.__PREVIEW_READY__ = false;
      window.__RENDER_ERROR__ = null;
    }
  }, [headless]);

  const isMobile = !headless && viewMode === 'mobile';

  return (
    <div
      className={cn(
        'w-full h-full flex flex-col bg-slate-950 overflow-hidden',
        isMobile && 'items-center justify-center p-4 bg-slate-900/60'
      )}
    >
      <div
        className={cn(
          'transition-all duration-300 h-full w-full',
          isMobile
            ? 'max-w-[390px] max-h-[820px] rounded-[44px] border-[10px] border-slate-800/90 shadow-2xl overflow-hidden ring-1 ring-white/10 relative'
            : ''
        )}
      >
        {isMobile && (
          <div className="absolute top-2 left-1/2 -translate-x-1/2 w-28 h-4 bg-slate-800 rounded-full z-30 pointer-events-none" />
        )}
        <SandpackProvider
          key={sandpackKey}
          template="react"
          files={files}
          customSetup={{
            dependencies,
          }}
          options={{
            externalResources: ['https://cdn.tailwindcss.com'],
            autorun: true,
            autoReload: false,
            recompileMode: headless ? 'immediate' : 'delayed',
            recompileDelay: headless ? 0 : 300,
          }}
          theme="dark"
          className="h-full w-full"
          style={{ height: '100%', width: '100%' }}
        >
          <SandpackNotifier />
          <SandpackLayout
            style={{
              borderRadius: 0,
              border: 'none',
              background: 'transparent',
              height: '100%',
              width: '100%',
            }}
          >
            <SandpackPreviewPane
              showOpenInCodeSandbox={false}
              showRefreshButton={!headless}
              style={{ height: '100%' }}
            />
          </SandpackLayout>
        </SandpackProvider>
      </div>
    </div>
  );
}
