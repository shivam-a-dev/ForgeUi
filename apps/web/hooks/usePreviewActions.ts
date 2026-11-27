// hooks/usePreviewActions.ts
'use client';

interface UsePreviewActionsOptions {
  generatedFiles?: Record<string, string> | null;
  reactCode?: string | null;
  generatedDependencies?: Record<string, string> | null;
  currentRoute?: string;
  viewMode?: 'desktop' | 'mobile';
}

export function usePreviewActions({
  generatedFiles,
  reactCode,
  generatedDependencies,
  currentRoute = '/',
  viewMode = 'desktop',
}: UsePreviewActionsOptions) {
  const handleOpenNewTab = async () => {
    const hasFiles = generatedFiles && Object.keys(generatedFiles).length > 0;
    if (!hasFiles && !reactCode) return;

    const previewId = crypto.randomUUID();

    // Open new tab immediately to avoid browser popup blocker
    const newTab = typeof window !== 'undefined' ? window.open('about:blank', '_blank') : null;
    if (newTab) {
      try {
        newTab.document.write(`
          <!DOCTYPE html>
          <html>
            <head>
              <title>Opening Preview...</title>
              <style>
                body {
                  background: #07090E;
                  color: #94A3B8;
                  font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
                  display: flex;
                  flex-direction: column;
                  align-items: center;
                  justify-content: center;
                  height: 100vh;
                  margin: 0;
                }
                .spinner {
                  width: 32px;
                  height: 32px;
                  border: 3px solid rgba(255,255,255,0.08);
                  border-top-color: #38bdf8;
                  border-radius: 50%;
                  animation: spin 0.8s linear infinite;
                  margin-bottom: 16px;
                }
                @keyframes spin {
                  to { transform: rotate(360deg); }
                }
                .label {
                  font-size: 13px;
                  letter-spacing: -0.01em;
                }
              </style>
            </head>
            <body>
              <div class="spinner"></div>
              <div class="label">Loading live preview...</div>
            </body>
          </html>
        `);
      } catch (_) {}
    }

    // Persist to localStorage for instant client-side resiliency
    const filesToSave = generatedFiles || (reactCode ? { 'src/App.tsx': reactCode } : {});
    const previewData = {
      files: filesToSave,
      dependencies: generatedDependencies || {},
      reactCode: reactCode || undefined,
      currentRoute,
      viewMode,
      createdAt: Date.now(),
    };
    try {
      localStorage.setItem(`forge_preview_${previewId}`, JSON.stringify(previewData));
      localStorage.setItem('forge_preview_latest', JSON.stringify(previewData));
    } catch (_) {}

    // Synchronize preview session with server store
    const queryParams = new URLSearchParams();
    if (currentRoute && currentRoute !== '/') {
      queryParams.set('route', currentRoute);
    }
    if (viewMode === 'mobile') {
      queryParams.set('viewMode', 'mobile');
    }
    const queryString = queryParams.toString() ? `?${queryParams.toString()}` : '';
    const previewUrl = `/preview-render/${previewId}${queryString}`;

    try {
      await fetch('/api/preview', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          previewId,
          files: generatedFiles || undefined,
          reactCode: reactCode || undefined,
          dependencies: generatedDependencies || {},
        }),
      });

      if (newTab && !newTab.closed) {
        newTab.location.href = previewUrl;
      } else {
        window.open(previewUrl, '_blank');
      }
    } catch (err) {
      console.error('Failed to sync preview session with server:', err);
      if (newTab && !newTab.closed) {
        newTab.location.href = previewUrl;
      } else {
        window.open(previewUrl, '_blank');
      }
    }
  };

  const handleRefreshPreview = () => {
    const iframes = document.querySelectorAll('iframe');
    iframes.forEach((iframe) => {
      try {
        iframe.contentWindow?.postMessage({ type: 'refresh' }, '*');
      } catch (_) {}
    });
  };

  return {
    handleOpenNewTab,
    handleRefreshPreview,
  };
}
