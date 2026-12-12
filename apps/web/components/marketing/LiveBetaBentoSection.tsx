'use client';

import * as React from 'react';
import { Layers, Moon, RotateCcw, Sun } from 'lucide-react';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { SpotlightBentoCard } from '@/components/marketing/SpotlightBentoCard';
import {
  BENTO_CARDS,
  EXPORT_FORMATS,
  PRESENCE_AVATARS,
  VERSION_DEMO_CAPTIONS,
  type BentoCardSpec,
  type ExportFormat,
} from '@/components/marketing/marketingData';
import { cn } from 'cn';

/**
 * SECTION 4 — "Live in Beta" Header + Dual-Spotlight Feature Bento.
 * Preserves `.beta-header-wrap`, `.beta-mega-title`, `.beta-glow-line`, `.beta-subtitle`,
 * and `.spotlight-bento-card` + `--mx` / `--my` hover spotlight behavior verbatim.
 */
export function LiveBetaBentoSection() {
  const bentoGridRef = React.useRef<HTMLDivElement>(null);
  const [themeCardLight, setThemeCardLight] = React.useState(false);
  const [activeVersionDemo, setActiveVersionDemo] = React.useState<1 | 2 | 3>(3);
  const [selectedExport, setSelectedExport] = React.useState<ExportFormat>('zip');

  const activeExportInfo = EXPORT_FORMATS[selectedExport];
  const ActiveExportIcon = activeExportInfo.icon;

  const handleBentoMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    const grid = bentoGridRef.current;
    if (!grid) return;
    const cards = grid.querySelectorAll<HTMLElement>('.spotlight-bento-card');
    cards.forEach((card) => {
      const rect = card.getBoundingClientRect();
      card.style.setProperty('--mx', `${e.clientX - rect.left}px`);
      card.style.setProperty('--my', `${e.clientY - rect.top}px`);
    });
  };

  const renderCardSlots = (
    card: BentoCardSpec
  ): {
    headerRight?: React.ReactNode;
    midSlot?: React.ReactNode;
    footerSlot?: React.ReactNode;
  } => {
    switch (card.interactiveKind) {
      case 'theme':
        return {
          headerRight: (
            <Button
              type="button"
              variant="outline"
              size="xs"
              onClick={() => setThemeCardLight((v) => !v)}
              className="h-auto gap-1.5 rounded-full border-white/[0.12] bg-white/[0.05] hover:bg-white/[0.1] px-3 py-1 text-[11px] font-medium text-neutral-200 shadow-none"
            >
              {themeCardLight ? (
                <Moon className="size-3 text-indigo-400" />
              ) : (
                <Sun className="size-3 text-amber-300" />
              )}
              <span>{themeCardLight ? 'Switch Dark' : 'Switch Light'}</span>
            </Button>
          ),
          footerSlot: (
            <div
              className={cn(
                'relative z-10 mt-8 rounded-2xl border p-4 transition-colors duration-500',
                themeCardLight
                  ? 'bg-slate-50 border-slate-200 text-slate-900'
                  : 'bg-[#080B13] border-white/[0.08] text-white'
              )}
            >
              <div className="flex items-center justify-between text-xs font-semibold">
                <span>{themeCardLight ? 'Crisp Light Palette' : 'Tactile Midnight Dark'}</span>
                <span className="font-mono text-[10px] text-cyan-500">WCAG Calibrated</span>
              </div>
              <div className="mt-3 flex gap-2">
                <span className="h-2.5 flex-1 rounded-full bg-indigo-500" />
                <span className="h-2.5 flex-1 rounded-full bg-cyan-400" />
                <span className="h-2.5 flex-1 rounded-full bg-emerald-400" />
              </div>
            </div>
          ),
        };

      case 'versions':
        return {
          footerSlot: (
            <div className="relative z-10 mt-8 rounded-2xl border border-white/[0.07] bg-[#080B13] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  {([1, 2, 3] as const).map((v) => (
                    <Button
                      key={v}
                      type="button"
                      variant="outline"
                      size="xs"
                      onClick={() => setActiveVersionDemo(v)}
                      className={cn(
                        'h-auto gap-1 rounded-xl px-3 py-1.5 text-xs font-mono shadow-none',
                        activeVersionDemo === v
                          ? 'bg-gradient-to-r from-indigo-500/25 to-cyan-500/25 border-cyan-400/40 text-white hover:text-white'
                          : 'bg-white/[0.03] border-white/[0.07] text-neutral-400 hover:text-white'
                      )}
                    >
                      <Layers className="size-3" />
                      v{v}
                    </Button>
                  ))}
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="xs"
                  onClick={() => setActiveVersionDemo((p) => (p === 1 ? 3 : ((p - 1) as 1 | 2)))}
                  className="h-auto gap-1.5 rounded-xl border-white/[0.09] bg-white/[0.04] hover:bg-white/[0.09] px-3 py-1.5 text-[11px] text-neutral-200 shadow-none"
                >
                  <RotateCcw className="size-3 text-cyan-400" />
                  Restore
                </Button>
              </div>
              <p className="mt-3 font-mono text-[11px] text-neutral-400">
                {VERSION_DEMO_CAPTIONS[activeVersionDemo]}
              </p>
            </div>
          ),
        };

      case 'presence':
        return {
          footerSlot: (
            <div className="relative z-10 mt-8 rounded-2xl border border-white/[0.08] bg-[#080B13] p-4 space-y-2.5">
              <div className="flex items-center justify-between gap-3">
                <div className="flex -space-x-2">
                  {PRESENCE_AVATARS.map((member) => (
                    <Avatar
                      key={member.initial}
                      className="size-7 ring-2 ring-[#080B13] after:hidden"
                    >
                      <AvatarFallback
                        className={cn(
                          'text-[11px] font-bold text-white bg-gradient-to-br',
                          member.gradient
                        )}
                      >
                        {member.initial}
                      </AvatarFallback>
                    </Avatar>
                  ))}
                </div>
                <span className="inline-flex items-center gap-1.5 text-[11px] text-emerald-300 font-mono">
                  <span className="size-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  3 active now
                </span>
              </div>
              <div className="flex justify-between text-[11px] font-mono text-cyan-300 pt-1 border-t border-white/[0.06]">
                <span>Owner · Editor · Viewer</span>
                <span className="text-neutral-400">/share/live</span>
              </div>
            </div>
          ),
        };

      case 'export':
        return {
          midSlot: (
            <div className="mt-4 flex flex-wrap gap-2">
              {(['zip', 'html'] as ExportFormat[]).map((fmt) => (
                <Button
                  key={fmt}
                  type="button"
                  variant="outline"
                  size="xs"
                  onClick={() => setSelectedExport(fmt)}
                  className={cn(
                    'h-auto rounded-xl px-3 py-1.5 text-xs font-medium shadow-none',
                    selectedExport === fmt
                      ? 'bg-gradient-to-r from-indigo-500/25 to-cyan-500/25 border-cyan-400/45 text-white hover:text-white'
                      : 'bg-white/[0.03] border-white/[0.08] text-neutral-400 hover:text-white'
                  )}
                >
                  {EXPORT_FORMATS[fmt].label}
                </Button>
              ))}
            </div>
          ),
          footerSlot: (
            <div className="relative z-10 mt-6 rounded-2xl border border-white/[0.07] bg-[#080B13] p-4 flex items-start gap-3">
              <span className="inline-flex items-center justify-center size-9 rounded-xl bg-white/[0.05] border border-white/[0.08] text-cyan-300 shrink-0">
                <ActiveExportIcon className="size-4" />
              </span>
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold text-white">{activeExportInfo.label}</span>
                  <span className="font-mono text-[10px] text-cyan-300">{activeExportInfo.ext}</span>
                </div>
                <p className="text-xs text-neutral-400 mt-1">{activeExportInfo.desc}</p>
              </div>
            </div>
          ),
        };

      case 'github':
        return {
          footerSlot: (
            <div className="relative z-10 shrink-0 rounded-2xl border border-white/[0.08] bg-[#080B13] p-5 min-w-[280px] space-y-2.5 font-mono text-[11px]">
              <div className="flex items-center justify-between text-white">
                <span>forgeui-workspace/app</span>
                <Badge
                  variant="outline"
                  className="h-auto rounded-md bg-white/[0.05] border-white/[0.08] px-2 py-0.5 text-[10px] font-mono text-cyan-300"
                >
                  main
                </Badge>
              </div>
              <div className="flex items-center justify-between text-emerald-300 pt-1 border-t border-white/[0.06]">
                <span>✓ Git SHA-1 Diff</span>
                <span>Atomic Push</span>
              </div>
            </div>
          ),
        };

      default:
        return {};
    }
  };

  return (
    <section id="features" className="relative bg-[#080A10] py-28 sm:py-36 px-6">
      <div className="mx-auto max-w-6xl">
        <div className="beta-header-wrap mb-16 sm:mb-24 grid grid-cols-1 lg:grid-cols-12 gap-8 items-end">
          <div className="lg:col-span-8">
            <Badge
              variant="outline"
              className="h-auto gap-2 rounded-full border-emerald-400/25 bg-emerald-500/10 px-3.5 py-1 text-[11px] font-mono uppercase tracking-[0.18em] text-emerald-300 mb-5"
            >
              <span className="size-1.5 rounded-full bg-emerald-400" />
              Working Today in Beta
            </Badge>
            <h2 className="beta-mega-title text-5xl sm:text-7xl lg:text-[112px] font-heading font-extrabold tracking-[-0.045em] leading-[0.98] text-white">
              Live in{' '}
              <span className="inline-block italic font-semibold bg-gradient-to-r from-[#818CF8] via-[#4F7CF6] to-[#22D3EE] bg-clip-text text-transparent pr-[0.14em] pb-[0.04em]">
                Beta
              </span>
            </h2>
          </div>

          <div className="lg:col-span-4 flex items-stretch gap-5">
            <div className="beta-glow-line w-0.5 shrink-0 rounded-full bg-gradient-to-b from-[#6366F1] via-[#4F7CF6] to-[#22D3EE]" />
            <p className="beta-subtitle text-sm sm:text-base text-neutral-400 leading-relaxed">
              Every feature below is live and ready in the ForgeUI studio right now — backed by real Vite builds, headless Chromium QA, and isolated user workspaces.
            </p>
          </div>
        </div>

        <div
          ref={bentoGridRef}
          onMouseMove={handleBentoMouseMove}
          className="grid grid-cols-1 md:grid-cols-2 gap-6"
        >
          {BENTO_CARDS.map((card) => {
            const slots = renderCardSlots(card);
            return (
              <SpotlightBentoCard
                key={card.id}
                icons={card.icons}
                badge={card.badge}
                title={card.title}
                description={card.description}
                staggered={card.staggered}
                spanFull={card.spanFull}
                spotlightPrimary={card.spotlightPrimary}
                spotlightSecondary={card.spotlightSecondary}
                tags={card.tags}
                checks={card.checks}
                headerRight={slots.headerRight}
                midSlot={slots.midSlot}
                footerSlot={slots.footerSlot}
              />
            );
          })}
        </div>
      </div>
    </section>
  );
}
