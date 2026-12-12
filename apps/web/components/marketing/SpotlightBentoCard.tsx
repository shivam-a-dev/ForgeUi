'use client';

import * as React from 'react';
import { Badge } from '@/components/ui/badge';
import type { BentoIconTile } from '@/components/marketing/marketingData';
import { cn } from 'cn';

function InlineCodeText({ text }: { text: string }) {
  const parts = text.split(/(`[^`]+`)/g);
  return (
    <>
      {parts.map((part, idx) =>
        part.startsWith('`') && part.endsWith('`') ? (
          <code key={idx} className="font-mono text-[0.9em] text-neutral-200">
            {part.slice(1, -1)}
          </code>
        ) : (
          <React.Fragment key={idx}>{part}</React.Fragment>
        )
      )}
    </>
  );
}

interface SpotlightBentoCardProps {
  icons: BentoIconTile[];
  badge?: { label: string; tone: string };
  headerRight?: React.ReactNode;
  title: string;
  description: string;
  staggered?: boolean;
  spanFull?: boolean;
  spotlightPrimary?: string;
  spotlightSecondary?: string;
  tags?: { label: string; tone?: string }[];
  checks?: { label: string; value: string; tone?: string }[];
  midSlot?: React.ReactNode;
  footerSlot?: React.ReactNode;
}

/**
 * Shared cursor-tracked spotlight card used by all Section 4 Beta Bento cards.
 * Preserves `.spotlight-bento-card` + `--mx` / `--my` dual radial spotlight behavior.
 */
export function SpotlightBentoCard({
  icons,
  badge,
  headerRight,
  title,
  description,
  staggered = false,
  spanFull = false,
  spotlightPrimary,
  spotlightSecondary,
  tags,
  checks,
  midSlot,
  footerSlot,
}: SpotlightBentoCardProps) {
  const primaryGlowRadius = spanFull ? '700px' : '600px';
  const primaryGlowCutoff = spanFull ? '45%' : '40%';

  const renderedHeaderRight = headerRight ?? (
    badge ? (
      <Badge
        variant="outline"
        className={cn('h-auto rounded-full px-2.5 py-1 text-[10px] font-mono uppercase', badge.tone)}
      >
        {badge.label}
      </Badge>
    ) : null
  );

  const renderIconBadges = () => (
    <div className="flex items-center gap-3">
      {icons.map((item, idx) => {
        const Icon = item.icon;
        return (
          <span
            key={idx}
            className={cn(
              'inline-flex items-center justify-center size-11 rounded-2xl border',
              item.tone
            )}
          >
            <Icon className="size-5" />
          </span>
        );
      })}
    </div>
  );

  return (
    <div
      style={{ '--mx': '50%', '--my': '0%' } as React.CSSProperties}
      className={cn(
        'spotlight-bento-card group relative rounded-[28px] p-px bg-white/[0.08] overflow-hidden',
        staggered && 'md:mt-12',
        spanFull && 'md:col-span-2'
      )}
    >
      {spotlightPrimary && (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-300"
          style={{
            background: `radial-gradient(${primaryGlowRadius} circle at var(--mx) var(--my), ${spotlightPrimary}, transparent ${primaryGlowCutoff})`,
          }}
        />
      )}

      <div
        className={cn(
          'relative h-full rounded-[27px] bg-[#0D111C] p-7 sm:p-9 overflow-hidden flex flex-col',
          spanFull
            ? 'lg:flex-row lg:items-center lg:justify-between gap-8'
            : 'justify-between'
        )}
      >
        {spotlightSecondary && (
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-300"
            style={{
              background: `radial-gradient(760px circle at var(--mx) var(--my), ${spotlightSecondary}, transparent 45%)`,
            }}
          />
        )}

        <div className={cn('relative z-10', spanFull && 'max-w-2xl')}>
          {spanFull ? (
            <div className="flex items-center gap-3 mb-5">
              {renderIconBadges()}
              {renderedHeaderRight}
            </div>
          ) : (
            <div className="flex items-center justify-between mb-6">
              {renderIconBadges()}
              {renderedHeaderRight}
            </div>
          )}

          <h3 className="text-2xl sm:text-3xl font-heading font-bold text-white tracking-tight">
            {title}
          </h3>
          <p className="mt-3 text-sm sm:text-[15px] text-neutral-400 leading-relaxed">
            <InlineCodeText text={description} />
          </p>
          {midSlot}
        </div>

        {tags && tags.length > 0 && (
          <div className="relative z-10 mt-8 grid grid-cols-3 gap-2.5 font-mono text-[11px]">
            {tags.map((tag) => (
              <div
                key={tag.label}
                className={cn(
                  'rounded-2xl border border-white/[0.07] bg-white/[0.03] px-3 py-2.5 text-center',
                  tag.tone ?? 'text-cyan-300'
                )}
              >
                {tag.label}
              </div>
            ))}
          </div>
        )}

        {checks && checks.length > 0 && (
          <div className="relative z-10 mt-8 rounded-2xl border border-white/[0.07] bg-[#080B13] p-4 space-y-2 text-xs font-mono">
            {checks.map((check) => (
              <div key={check.label} className={cn('flex justify-between', check.tone ?? 'text-emerald-300')}>
                <span>{check.label}</span>
                <span>{check.value}</span>
              </div>
            ))}
          </div>
        )}

        {footerSlot}
      </div>
    </div>
  );
}
