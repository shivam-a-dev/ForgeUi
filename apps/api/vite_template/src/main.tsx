import React, { Component, StrictMode, useEffect } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';
import * as AppModule from './App';

declare global {
  interface Window {
    __PREVIEW_STATUS__?: 'BOOTING' | 'BUNDLING' | 'READY' | 'ERROR';
    __PREVIEW_READY__?: boolean;
    __RENDER_ERROR__?: string | null;
  }
}

function formatRichError(error: Error | unknown, componentStack?: string): string {
  const msg = error instanceof Error ? (error.message || String(error)) : String(error);
  const parts: string[] = [msg];
  if (componentStack) {
    const compLines = componentStack
      .split('\n')
      .map((l) => l.trim())
      .filter(Boolean)
      .slice(0, 4);
    if (compLines.length > 0) {
      parts.push(`Component stack: ${compLines.join(' <- ')}`);
    }
  }
  if (error instanceof Error && error.stack) {
    const stackLines = error.stack
      .split('\n')
      .map((l) => l.trim())
      .filter((l) => l && !l.includes(msg))
      .slice(0, 3);
    if (stackLines.length > 0) {
      parts.push(`Stack: ${stackLines.join(' | ')}`);
    }
  }
  return parts.join('\n').slice(0, 1200);
}

// Capture uncaught async / effect errors in addition to render-tree crashes
window.addEventListener('error', (ev) => {
  if (!window.__RENDER_ERROR__ && (ev.error || ev.message)) {
    window.__RENDER_ERROR__ = formatRichError(ev.error || ev.message);
    window.__PREVIEW_STATUS__ = 'ERROR';
    window.__PREVIEW_READY__ = true;
  }
});

window.addEventListener('unhandledrejection', (ev) => {
  if (!window.__RENDER_ERROR__ && ev.reason) {
    window.__RENDER_ERROR__ = formatRichError(ev.reason);
    window.__PREVIEW_STATUS__ = 'ERROR';
    window.__PREVIEW_READY__ = true;
  }
});

const ResolvedApp =
  (AppModule as Record<string, unknown>).default ||
  (AppModule as Record<string, unknown>).App ||
  Object.values(AppModule).find((v) => typeof v === 'function');

class PreviewErrorBoundary extends Component<
  { children: React.ReactNode },
  { error: Error | null; componentStack: string }
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { error: null, componentStack: '' };
  }

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, errorInfo: React.ErrorInfo) {
    const compStack = errorInfo?.componentStack || '';
    this.setState({ componentStack: compStack });
    window.__RENDER_ERROR__ = formatRichError(error, compStack);
    window.__PREVIEW_STATUS__ = 'ERROR';
    window.__PREVIEW_READY__ = true;
  }

  render() {
    if (this.state.error) {
      return (
        <div style={{ padding: 24, fontFamily: 'ui-monospace, monospace', color: '#fecaca', background: '#1e1b2e', minHeight: '100vh' }}>
          <h2 style={{ margin: '0 0 12px', fontSize: 16, color: '#f87171' }}>Preview Runtime Error</h2>
          <pre style={{ whiteSpace: 'pre-wrap', fontSize: 13 }}>{this.state.error.message}</pre>
          {this.state.componentStack && (
            <pre style={{ whiteSpace: 'pre-wrap', fontSize: 11, opacity: 0.75, marginTop: 12 }}>
              {this.state.componentStack}
            </pre>
          )}
        </div>
      );
    }
    return this.props.children;
  }
}

function ReadySignal({ children }: { children: React.ReactNode }) {
  useEffect(() => {
    if (window.__PREVIEW_STATUS__ !== 'ERROR') {
      window.__PREVIEW_STATUS__ = 'READY';
      window.__PREVIEW_READY__ = true;
    }
  }, []);
  return <>{children}</>;
}

const AppComponent = ResolvedApp as React.ComponentType;
const rootEl = document.getElementById('root') || document.body;

if (typeof AppComponent !== 'function') {
  window.__RENDER_ERROR__ = 'src/App.tsx does not export a valid React component.';
  window.__PREVIEW_STATUS__ = 'ERROR';
  window.__PREVIEW_READY__ = true;
} else {
  createRoot(rootEl).render(
    <StrictMode>
      <PreviewErrorBoundary>
        <ReadySignal>
          <AppComponent />
        </ReadySignal>
      </PreviewErrorBoundary>
    </StrictMode>
  );
}
