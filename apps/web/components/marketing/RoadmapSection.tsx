'use client';

import * as React from 'react';
import { Wand2 } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { ScrubText } from '@/components/marketing/ScrubText';
import { ROADMAP_ITEMS } from '@/components/marketing/marketingData';
import { cn } from 'cn';

/**
 * SECTION 5 — Upcoming Roadmap Manifesto + Staggered Scale-In Cards.
 * Preserves `.manifesto-2`, `.scrub-char-2`, `.roadmap-grid`, and `.roadmap-scale-card`
 * GSAP ScrollTrigger selectors verbatim.
 */
export function RoadmapSection() {
  return (
    <section id="upcoming" className="relative bg-[#0B0F1A] py-28 sm:py-36 px-6 border-t border-white/[0.07]">
      <div className="mx-auto max-w-6xl">
        <div className="manifesto-2 max-w-4xl mb-16 sm:mb-24">
          <Badge
            variant="outline"
            className="h-auto gap-2 rounded-full border-violet-400/30 bg-violet-500/12 px-3.5 py-1 text-[11px] font-mono uppercase tracking-[0.18em] text-violet-300 mb-5"
          >
            <Wand2 className="size-3.5 text-cyan-300" />
            Upcoming Roadmap
          </Badge>
          <h2 className="text-3xl sm:text-5xl lg:text-[52px] font-heading font-semibold tracking-[-0.03em] leading-[1.14] text-white">
            <ScrubText
              charClass="scrub-char-2"
              text="Ready for teams, GitHub sync, and code handoff today. Expanding next into MCP tool servers, canvas comments, and custom domain publishing."
            />
          </h2>
        </div>

        <div className="roadmap-grid grid grid-cols-1 lg:grid-cols-12 gap-6">
          {ROADMAP_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.id}
                className="roadmap-scale-card lg:col-span-4 rounded-[28px] border border-dashed border-white/[0.14] bg-[#090D16]/90 p-7 sm:p-8 flex flex-col justify-between shadow-xl"
              >
                <div>
                  <div className="flex items-center justify-between mb-5">
                    <span className={cn('inline-flex items-center justify-center size-11 rounded-2xl border', item.iconTone)}>
                      <Icon className="size-5" />
                    </span>
                    <Badge
                      variant="outline"
                      className={cn(
                        'h-auto rounded-full bg-white/[0.05] border-white/[0.09] px-3 py-1 text-[10px] font-mono uppercase',
                        item.badgeTone
                      )}
                    >
                      Upcoming
                    </Badge>
                  </div>
                  <h3 className="text-2xl font-heading font-bold text-white tracking-tight">{item.title}</h3>
                  <p className="mt-2.5 text-sm text-neutral-400 leading-relaxed">{item.description}</p>
                </div>

                {item.footerType === 'comment' ? (
                  <div className={cn('mt-6 rounded-xl border border-white/[0.06] bg-[#0D121F] px-4 py-3 text-xs flex items-center gap-2', item.footerTone)}>
                    <span className="size-2 rounded-full bg-amber-400 shrink-0" />
                    <span className="truncate">{item.footerText}</span>
                  </div>
                ) : (
                  <div className={cn('mt-6 rounded-xl border border-white/[0.06] bg-[#0D121F] px-4 py-3 font-mono text-xs', item.footerTone)}>
                    {item.footerText}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
