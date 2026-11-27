// components/preview/PreviewClientWrapper.tsx
'use client';

import { useEffect, useState } from 'react';
import dynamic from 'next/dynamic';

const SandpackPreview = dynamic(
  () => import('@/components/preview/SandpackPreview'),
  {
    ssr: false,
    loading: () => (
      <div className="w-screen h-screen flex items-center justify-center bg-slate-950 text-slate-400 font-mono text-sm">
        Initializing Sandpack preview environment...
      </div>
    ),
  }
);

interface PreviewClientWrapperProps {
  previewId?: string;
  files?: Record<string, string> | null;
  dependencies?: Record<string, string> | null;
  reactCode?: string;
  currentRoute?: string;
  viewMode?: 'desktop' | 'mobile';
  headless?: boolean;
}

export default function PreviewClientWrapper({
  previewId,
  files: initialFiles,
  dependencies: initialDependencies,
  reactCode: initialReactCode,
  currentRoute: initialRoute,
  viewMode = 'desktop',
  headless = false,
}: PreviewClientWrapperProps) {
  const [files, setFiles] = useState<Record<string, string> | null | undefined>(initialFiles);
  const [dependencies, setDependencies] = useState<Record<string, string> | null | undefined>(initialDependencies);
  const [reactCode, setReactCode] = useState<string | undefined>(initialReactCode);
  const [currentRoute, setCurrentRoute] = useState<string | undefined>(initialRoute);
  const [isClientReady, setIsClientReady] = useState(false);

  useEffect(() => {
    setIsClientReady(true);
    // If files or reactCode already provided, nothing else needed
    if (initialFiles && Object.keys(initialFiles).length > 0) return;
    if (initialReactCode) return;

    // Client fallback: check localStorage for session
    try {
      const stored =
        (previewId && localStorage.getItem(`forge_preview_${previewId}`)) ||
        localStorage.getItem('forge_preview_latest');

      if (stored) {
        const parsed = JSON.parse(stored);
        if (parsed.files) setFiles(parsed.files);
        if (parsed.dependencies) setDependencies(parsed.dependencies);
        if (parsed.reactCode) setReactCode(parsed.reactCode);
        if (!initialRoute && parsed.currentRoute) setCurrentRoute(parsed.currentRoute);
      }
    } catch (err) {
      console.warn('Failed to recover preview session from localStorage', err);
    }
  }, [previewId, initialFiles, initialReactCode, initialRoute]);

  const hasContent = Boolean(
    (files && Object.keys(files).length > 0) || reactCode || (initialFiles && Object.keys(initialFiles).length > 0)
  );

  if (!hasContent && isClientReady) {
    return (
      <div className="w-screen h-screen flex flex-col items-center justify-center bg-slate-950 text-red-400 p-8 font-mono">
        <h1 className="text-xl font-bold mb-2">Preview Session Unavailable</h1>
        <p className="text-sm text-slate-400">
          Preview session {previewId ? `"${previewId}"` : ''} not found or has expired.
        </p>
      </div>
    );
  }

  return (
    <SandpackPreview
      reactCode={reactCode}
      generatedFiles={files}
      generatedDependencies={dependencies}
      currentRoute={currentRoute}
      viewMode={viewMode}
      headless={headless}
    />
  );
}
