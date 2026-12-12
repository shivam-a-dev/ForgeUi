// components/preview/PreviewRouteSelect.tsx
'use client';

import * as React from 'react';
import { ChevronDown, ChevronUp, RotateCw, Search } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { CommonDropdown } from '@/components/ui/common-dropdown';
import { cn } from 'cn';

export interface RouteOption {
  path: string;
  label?: string;
  hasInspect?: boolean;
}

export function PreviewRouteSelect({
  currentRoute,
  routes,
  isRefreshing,
  onSelectRoute,
  onRefreshClick,
}: {
  currentRoute: string;
  routes: RouteOption[];
  isRefreshing: boolean;
  onSelectRoute: (path: string) => void;
  onRefreshClick: (e: React.MouseEvent) => void;
}) {
  const [open, setOpen] = React.useState(false);
  const [searchQuery, setSearchQuery] = React.useState('');

  const handleOpenChange = (next: boolean) => {
    setOpen(next);
    setSearchQuery('');
  };

  const handleSelect = (path: string) => {
    onSelectRoute(path);
    setOpen(false);
    setSearchQuery('');
  };

  return (
    <CommonDropdown
      open={open}
      onOpenChange={handleOpenChange}
      value={currentRoute}
      onChange={handleSelect}
      searchable
      searchQuery={searchQuery}
      onSearchChange={setSearchQuery}
      searchPlaceholder="Search routes..."
      onSearchSubmit={(val) => handleSelect(val.startsWith('/') ? val : `/${val}`)}
      checkPlacement="left"
      options={routes.map((route) => ({
        value: route.path,
        label: (
          <div className="flex items-center justify-between w-full gap-2">
            <span className="font-sans text-xs text-neutral-200">{route.label || route.path}</span>
            <span className="font-mono text-[11px] text-neutral-500">{route.path}</span>
          </div>
        ),
        endIcon: route.hasInspect ? <Search size={12} /> : undefined,
      }))}
      filterOption={(opt, q) => {
        if (!q) return true;
        const term = q.toLowerCase();
        const matchingRoute = routes.find((r) => r.path === opt.value);
        return (
          String(opt.value).toLowerCase().includes(term) ||
          (matchingRoute?.label || '').toLowerCase().includes(term)
        );
      }}
      side="bottom"
      align="center"
      sideOffset={6}
      contentClassName="w-60 p-1.5 bg-[#0E131F] border border-[#1A2338] rounded-2xl shadow-2xl backdrop-blur-md z-50 outline-none font-mono text-xs"
      itemClassName="px-2.5 py-1.5 rounded-xl text-xs font-mono text-neutral-300 hover:text-white hover:bg-[#151D2E] group cursor-pointer"
      trigger={
        <Button
          type="button"
          variant="outline"
          size="xs"
          className={cn(
            'h-7.5 px-3 bg-gradient-to-b from-[#0A0D15] to-[#06080E] hover:from-[#0F1422] hover:to-[#090D16] text-neutral-200 text-xs font-mono flex items-center gap-2 rounded-full cursor-pointer transition-all border border-white/[0.08] shadow-[inset_0_2px_5px_rgba(0,0,0,0.7),0_1px_1px_rgba(255,255,255,0.06)] select-none',
            'aria-expanded:bg-[#111726] aria-expanded:text-white aria-expanded:border-cyan-500/40 aria-expanded:ring-1 aria-expanded:ring-cyan-500/30',
            'data-popup-open:bg-[#111726] data-popup-open:text-white data-popup-open:border-cyan-500/40 data-popup-open:ring-1 data-popup-open:ring-cyan-500/30',
            open && 'bg-[#111726] text-white ring-1 ring-cyan-500/30'
          )}
        >
          <span
            role="button"
            tabIndex={0}
            onClick={onRefreshClick}
            title="Reload preview"
            className="h-4 w-4 p-0 hover:bg-transparent text-neutral-400 hover:text-white shrink-0 inline-flex items-center justify-center cursor-pointer transition-colors"
          >
            <RotateCw
              size={12}
              className={cn('transition-transform duration-500', isRefreshing && 'animate-spin text-white')}
            />
          </span>
          <span className="font-mono text-neutral-200 tracking-tight">{currentRoute}</span>
          {open ? <ChevronUp size={12} className="text-neutral-400 shrink-0" /> : <ChevronDown size={12} className="text-neutral-400 shrink-0" />}
        </Button>
      }
    />
  );
}
