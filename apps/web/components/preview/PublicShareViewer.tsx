'use client';

import * as React from 'react';
import Link from 'next/link';
import {
  ArrowUpRight,
  Eye,
  Lock,
  Monitor,
  RotateCw,
  Smartphone,
} from 'lucide-react';
import { getPublicSharedProject, PublicSharedProject } from '@/lib/api';
import { API_ORIGIN } from '@/lib/apiConfig';
import { ForgeBrand } from '@/components/ui/forge-logo';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { CommonCard } from '@/components/ui/common-card';
import { CommonTabs, TabOption } from '@/components/ui/common-tabs';
import { CommonSelect } from '@/components/ui/common-select';
import { CommonLoader } from '@/components/ui/common-loader';
import { Tooltip } from '@/components/ui/tooltip';
import { cn } from 'cn';

type ViewportMode = 'desktop' | 'mobile';

const VIEWPORT_TABS: TabOption<ViewportMode>[] = [
  { value: 'desktop', icon: <Monitor className="size-3.5" />, tooltip: 'Desktop view' },
  { value: 'mobile', icon: <Smartphone className="size-3.5" />, tooltip: 'Mobile view (390px)' },
];

export function PublicShareViewer({ token }: { token: string }) {
  const [data, setData] = React.useState<PublicSharedProject | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [viewport, setViewport] = React.useState<ViewportMode>('desktop');
  const [currentRoute, setCurrentRoute] = React.useState('/');
  const [reloadNonce, setReloadNonce] = React.useState(0);

  React.useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    getPublicSharedProject(token)
      .then((res) => {
        if (cancelled) return;
        setData(res);
        setCurrentRoute(res.routes?.[0]?.path || '/');
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : 'Unable to load shared preview.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  const iframeSrc = React.useMemo(() => {
    if (!data?.preview_path) return null;
    const hash = currentRoute && currentRoute !== '/' ? `#${currentRoute}` : '';
    const sep = data.preview_path.includes('?') ? '&' : '?';
    return `${API_ORIGIN}${data.preview_path}${reloadNonce ? `${sep}r=${reloadNonce}` : ''}${hash}`;
  }, [data?.preview_path, currentRoute, reloadNonce]);

  const routeOptions = React.useMemo(() => {
    const routes = data?.routes?.length ? data.routes : [{ path: '/', label: 'Overview' }];
    return routes.map((r) => ({ value: r.path, label: r.label || r.path }));
  }, [data?.routes]);

  return (
    <div className="flex flex-col h-screen w-screen overflow-hidden bg-[#080A10] text-white">
      {/* Minimal Read-Only Public Header */}
      <header className="h-13 px-4 border-b border-white/[0.08] bg-[#0B0E17]/95 backdrop-blur-md flex items-center justify-between gap-3 shrink-0">
        <div className="flex items-center gap-3 min-w-0">
          <Link href="/" className="shrink-0 hover:opacity-90 transition-opacity">
            <ForgeBrand size={20} />
          </Link>
          <span className="h-4 w-px bg-white/[0.1] hidden sm:inline-block" />
          <div className="min-w-0 flex items-center gap-2">
            <h1 className="text-xs sm:text-sm font-semibold text-white truncate">
              {data?.title || 'Shared Prototype'}
            </h1>
            <Badge
              variant="outline"
              className="hidden sm:inline-flex h-5 px-2 text-[10px] font-mono border-emerald-400/25 bg-emerald-500/10 text-emerald-300 gap-1 shrink-0"
            >
              <Eye className="size-2.5" /> Read-only
            </Badge>
          </div>
        </div>

        {/* Center Viewport & Route Controls */}
        {data?.has_preview && (
          <div className="flex items-center gap-2 shrink-0">
            <CommonTabs value={viewport} onChange={setViewport} options={VIEWPORT_TABS} />
            {routeOptions.length > 1 && (
              <CommonSelect
                size="xs"
                value={currentRoute}
                onChange={setCurrentRoute}
                options={routeOptions}
                contentClassName="w-40 p-1 bg-[#0E131F] border border-white/[0.1] rounded-xl shadow-2xl z-50"
              />
            )}
            <Tooltip title="Reload preview" side="bottom">
              <Button
                type="button"
                variant="ghost"
                size="icon-xs"
                onClick={() => setReloadNonce((n) => n + 1)}
                className="size-7.5 rounded-lg bg-[#0F131D] hover:bg-[#161C2A] border border-white/[0.07] text-neutral-400 hover:text-white cursor-pointer"
              >
                <RotateCw className="size-3.5" />
              </Button>
            </Tooltip>
          </div>
        )}

        {/* Right CTA */}
        <Link href="/login?next=/studio" className="shrink-0">
          <Button variant="gradient" size="xs" className="h-8 px-3.5 rounded-full text-xs gap-1 cursor-pointer">
            <span className="hidden sm:inline">Build with ForgeUI</span>
            <span className="sm:hidden">Try ForgeUI</span>
            <ArrowUpRight className="size-3.5" />
          </Button>
        </Link>
      </header>

      {/* Live Preview Canvas */}
      <main className="flex-1 min-h-0 relative flex items-center justify-center bg-[#090B10] bg-drafting-grid overflow-hidden">
        {loading ? (
          <CommonLoader
            label="Loading shared prototype..."
            sublabel="Preparing live compiled preview..."
            showSteps={false}
          />
        ) : error ? (
          <CommonCard
            size="sm"
            className="max-w-md w-full mx-4 rounded-2xl bg-[#0D111C] ring-1 ring-white/[0.1] text-center"
            contentClassName="p-7 space-y-4 flex flex-col items-center"
          >
            <div className="size-12 rounded-2xl bg-white/[0.05] border border-white/[0.1] flex items-center justify-center text-neutral-400">
              <Lock className="size-5" />
            </div>
            <div className="space-y-1.5">
              <h2 className="text-base font-semibold text-white">Preview unavailable</h2>
              <p className="text-xs text-neutral-400 leading-relaxed">{error}</p>
            </div>
            <Link href="/">
              <Button variant="gradient" size="sm" className="rounded-xl cursor-pointer">
                Explore ForgeUI
              </Button>
            </Link>
          </CommonCard>
        ) : !iframeSrc ? (
          <CommonCard
            size="sm"
            className="max-w-md w-full mx-4 rounded-2xl bg-[#0D111C] ring-1 ring-white/[0.1] text-center"
            contentClassName="p-7 space-y-3"
          >
            <h2 className="text-base font-semibold text-white">No preview published yet</h2>
            <p className="text-xs text-neutral-400">
              The owner hasn&apos;t generated a UI build for this project yet.
            </p>
          </CommonCard>
        ) : (
          <div
            className={cn(
              'transition-all duration-300 bg-white overflow-hidden',
              viewport === 'mobile'
                ? 'w-[390px] h-[min(844px,calc(100%-32px))] rounded-[32px] border-[6px] border-[#1A2030] shadow-[0_24px_80px_rgba(0,0,0,0.75)]'
                : 'w-full h-full'
            )}
          >
            <iframe
              key={`${data?.bundle_id}-${reloadNonce}`}
              src={iframeSrc}
              title={data?.title || 'Shared ForgeUI Prototype'}
              className="w-full h-full border-0 bg-white"
              sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-modals"
            />
          </div>
        )}
      </main>
    </div>
  );
}

export default PublicShareViewer;
