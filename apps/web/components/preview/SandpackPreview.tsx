// components/preview/SandpackPreview.tsx
'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { RefreshCw, AlertTriangle, Loader2 } from 'lucide-react';
import { cn } from '@/lib/utils';

declare global {
  interface Window {
    __PREVIEW_STATUS__?: 'BOOTING' | 'BUNDLING' | 'READY' | 'ERROR';
    __PREVIEW_ERROR__?: string | null;
    __PREVIEW_READY__?: boolean;
    __RENDER_ERROR__?: string | null;
  }
}

const API_ORIGIN = (
  process.env.NEXT_PUBLIC_API_ORIGIN || 'http://localhost:8000'
).replace(/\/$/, '');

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
 * Unified Local Vite + Tailwind PostCSS Preview Panel.
 *
 * Builds (or hits the instant 0ms disk cache for) the exact same compiled Vite
 * production bundle that Playwright & the Critic audited — eliminating Sandpack
 * ESM / Tailwind Play CDN drift completely.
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
  const iframeRef = useRef<HTMLIFrameElement | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [buildError, setBuildError] = useState<string | null>(null);
  const [isBuilding, setIsBuilding] = useState<boolean>(false);
  const [buildMeta, setBuildMeta] = useState<{ ms: number; cached: boolean } | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  const normalizedFiles = useMemo(() => {
    if (generatedFiles && Object.keys(generatedFiles).length > 0) {
      return generatedFiles;
    }
    if (reactCode && reactCode.trim()) {
      return { 'src/App.tsx': reactCode };
    }
    return null;
  }, [generatedFiles, reactCode]);

  const filesSignature = useMemo(() => {
    if (!normalizedFiles) return '';
    const keys = Object.keys(normalizedFiles).sort();
    let hash = 0;
    for (const k of keys) {
      const code = normalizedFiles[k] || '';
      hash = ((hash << 5) - hash + k.length + code.length) | 0;
      // Sample start/middle/end chars so same-length edits also invalidate cleanly
      if (code.length > 0) {
        hash = ((hash << 5) - hash + code.charCodeAt(0) + code.charCodeAt(code.length >> 1) + code.charCodeAt(code.length - 1)) | 0;
      }
    }
    return `${projectId || 'preview'}:${keys.join('|')}:${hash}:${reloadNonce}`;
  }, [projectId, normalizedFiles, reloadNonce]);

  const signalHeadless = useCallback(
    (status: 'BOOTING' | 'BUNDLING' | 'READY' | 'ERROR', errorMsg?: string | null) => {
      if (!headless || typeof window === 'undefined') return;
      window.__PREVIEW_STATUS__ = status;
      if (errorMsg !== undefined) {
        window.__PREVIEW_ERROR__ = errorMsg;
        window.__RENDER_ERROR__ = errorMsg;
      }
      if (status === 'READY' || status === 'ERROR') {
        window.__PREVIEW_READY__ = true;
      }
    },
    [headless]
  );

  // Trigger unified Vite + Tailwind PostCSS build (hits ~1ms backend disk cache when already audited)
  useEffect(() => {
    if (!normalizedFiles) {
      setPreviewUrl(null);
      setBuildError(null);
      setIsBuilding(false);
      return;
    }

    const controller = new AbortController();
    let cancelled = false;

    const runBuild = async () => {
      setIsBuilding(true);
      setBuildError(null);
      signalHeadless('BUNDLING', null);

      try {
        const res = await fetch(`${API_ORIGIN}/api/v1/vite-preview/build`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            files: normalizedFiles,
            dependencies: generatedDependencies || {},
            projectId: projectId || undefined,
          }),
          signal: controller.signal,
        });

        const data = await res.json();
        if (cancelled) return;

        if (!res.ok || !data.ok) {
          const err = data?.error || data?.detail || `Vite build failed (HTTP ${res.status})`;
          setBuildError(err);
          setPreviewUrl(null);
          signalHeadless('ERROR', err);
        } else {
          const fullUrl = `${API_ORIGIN}${data.previewPath}`;
          setPreviewUrl(fullUrl);
          setBuildMeta({ ms: data.buildMs ?? 0, cached: Boolean(data.cached) });
          setBuildError(null);
        }
      } catch (err: unknown) {
        if (cancelled || (err instanceof Error && err.name === 'AbortError')) return;
        const msg = err instanceof Error ? err.message : 'Failed to reach Vite preview builder.';
        setBuildError(msg);
        setPreviewUrl(null);
        signalHeadless('ERROR', msg);
      } finally {
        if (!cancelled) {
          setIsBuilding(false);
        }
      }
    };

    runBuild();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [filesSignature, normalizedFiles, generatedDependencies, projectId, signalHeadless]);

  // Synchronize ForgeUI Preview Toolbar route dropdown -> Vite iframe HashRouter
  const postRouteToIframe = useCallback(() => {
    if (!currentRoute || !iframeRef.current?.contentWindow) return;
    try {
      iframeRef.current.contentWindow.postMessage(
        {
          type: 'forge-route-change',
          route: currentRoute,
          path: currentRoute,
        },
        '*'
      );
    } catch (_) {}
  }, [currentRoute]);

  useEffect(() => {
    if (!currentRoute || !previewUrl) return;
    postRouteToIframe();
    const t1 = setTimeout(postRouteToIframe, 250);
    return () => clearTimeout(t1);
  }, [currentRoute, previewUrl, postRouteToIframe]);

  const handleIframeLoad = () => {
    postRouteToIframe();
    signalHeadless('READY', null);
  };

  const isMobile = !headless && viewMode === 'mobile';

  return (
    <div
      className={cn(
        'w-full h-full flex flex-col bg-slate-950 overflow-hidden relative',
        isMobile && 'items-center justify-center p-4 bg-slate-900/60'
      )}
    >
      <div
        className={cn(
          'transition-all duration-300 h-full w-full relative bg-slate-950',
          isMobile
            ? 'max-w-[390px] max-h-[820px] rounded-[44px] border-[10px] border-slate-800/90 shadow-2xl overflow-hidden ring-1 ring-white/10'
            : ''
        )}
      >
        {isMobile && (
          <div className="absolute top-2 left-1/2 -translate-x-1/2 w-28 h-4 bg-slate-800 rounded-full z-30 pointer-events-none" />
        )}

        {buildError ? (
          <div className="w-full h-full flex items-center justify-center p-6 bg-slate-950 text-slate-200">
            <div className="max-w-xl w-full rounded-2xl border border-rose-500/30 bg-rose-950/20 p-5 space-y-3">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2 text-rose-400 font-semibold text-sm">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  <span>Vite Build Error</span>
                </div>
                <button
                  type="button"
                  onClick={() => setReloadNonce((n) => n + 1)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/5 px-2.5 py-1 text-xs text-slate-200 hover:bg-white/10 transition-colors cursor-pointer"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  Retry
                </button>
              </div>
              <pre className="text-xs font-mono text-rose-200/90 whitespace-pre-wrap break-words max-h-72 overflow-y-auto rounded-lg bg-black/40 p-3 border border-white/5">
                {buildError}
              </pre>
            </div>
          </div>
        ) : previewUrl ? (
          <>
            <iframe
              ref={iframeRef}
              key={previewUrl}
              src={previewUrl}
              title="ForgeUI Vite Preview"
              onLoad={handleIframeLoad}
              className="w-full h-full border-0 bg-white"
              sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-modals allow-downloads"
            />
            {isBuilding && (
              <div className="absolute top-3 right-3 z-20 inline-flex items-center gap-2 rounded-full bg-slate-900/90 border border-white/10 px-3 py-1.5 text-xs text-slate-200 shadow-lg backdrop-blur">
                <Loader2 className="w-3.5 h-3.5 animate-spin text-cyan-400" />
                <span>Rebuilding Vite bundle…</span>
              </div>
            )}
            {!headless && !isBuilding && (
              <button
                type="button"
                onClick={() => setReloadNonce((n) => n + 1)}
                title={
                  buildMeta
                    ? `Reload Vite preview (${buildMeta.cached ? 'cached' : `${buildMeta.ms}ms`})`
                    : 'Reload Vite preview'
                }
                className="absolute bottom-3 right-3 z-20 flex items-center justify-center h-8 w-8 rounded-full bg-slate-900/80 border border-white/10 text-slate-300 hover:text-white hover:bg-slate-800 shadow-md backdrop-blur transition-colors cursor-pointer"
              >
                <RefreshCw className="w-3.5 h-3.5" />
              </button>
            )}
          </>
        ) : (
          <div className="w-full h-full flex flex-col items-center justify-center gap-3 text-slate-400 bg-slate-950">
            <Loader2 className="w-6 h-6 animate-spin text-cyan-400" />
            <span className="text-xs font-medium tracking-wide">
              {isBuilding ? 'Compiling Vite + Tailwind preview…' : 'Preparing preview…'}
            </span>
          </div>
        )}
      </div>
    </div>
  );
}
