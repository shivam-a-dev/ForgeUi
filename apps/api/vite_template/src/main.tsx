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

const ResolvedApp =
  (AppModule as Record<string, unknown>).default ||
  (AppModule as Record<string, unknown>).App ||
  Object.values(AppModule).find((v) => typeof v === 'function');

class PreviewErrorBoundary extends Component<
  { children: React.ReactNode },
  { error: Error | null }
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error) {
    window.__RENDER_ERROR__ = error?.message || String(error);
    window.__PREVIEW_STATUS__ = 'ERROR';
    window.__PREVIEW_READY__ = true;
  }

  render() {
    if (this.state.error) {
      return (
        <div style={{ padding: 24, fontFamily: 'ui-monospace, monospace', color: '#fecaca', background: '#1e1b2e', minHeight: '100vh' }}>
          <h2 style={{ margin: '0 0 12px', fontSize: 16, color: '#f87171' }}>Preview Runtime Error</h2>
          <pre style={{ whiteSpace: 'pre-wrap', fontSize: 13 }}>{this.state.error.message}</pre>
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
