'use client';

import * as React from 'react';
import Link from 'next/link';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { useGSAP } from '@gsap/react';
import {
  ArrowRight,
  CheckCircle2,
  Eye,
  Layers,
  Moon,
  Sparkles,
  Sun,
  Terminal,
  Zap,
} from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { ForgeLogo } from '@/components/ui/forge-logo';
import { OrbitalShowcaseStage } from '@/components/marketing/OrbitalShowcaseStage';
import {
  FLOATING_CHIPS,
  HERO_PIPELINE_CHECKS,
  HERO_TAB_DATA,
  HERO_TABS,
  ORBIT_STAGES,
  type PreviewTab,
} from '@/components/marketing/marketingData';
import { cn } from 'cn';

gsap.registerPlugin(ScrollTrigger, useGSAP);

/**
 * SECTION 1 — Pinned Hero Choreography:
 * Tall pinned scroll container (235vh) where the headline lifts out,
 * 6 floating chips parallax upward, and the centered studio frame scrubs to 100% full-bleed.
 */
export function OutcrowdHero({ isAuthenticated }: { isAuthenticated: boolean }) {
  const heroWrapRef = React.useRef<HTMLElement>(null);
  const [activeTab, setActiveTab] = React.useState<PreviewTab>('overview');
  const [previewLight, setPreviewLight] = React.useState(false);

  const primaryHref = isAuthenticated ? '/studio' : '/login?next=/studio';
  const data = HERO_TAB_DATA[activeTab];

  useGSAP(
    () => {
      const mm = gsap.matchMedia();

      mm.add('(min-width: 768px) and (prefers-reduced-motion: no-preference)', () => {
        const tl = gsap.timeline({
          scrollTrigger: {
            trigger: heroWrapRef.current,
            start: 'top top',
            end: 'bottom bottom',
            scrub: 0.6,
          },
        });

        tl.to(
          '.hero-heading-block',
          { y: -300, opacity: 0, scale: 0.94, ease: 'none', duration: 0.5 },
          0
        );

        gsap.utils.toArray<HTMLElement>('.hero-parallax-chip').forEach((chip) => {
          const speed = Number(chip.dataset.speed || -400);
          tl.to(chip, { y: speed, opacity: 0, ease: 'none', duration: 0.55 }, 0);
        });

        tl.fromTo(
          '.hero-showreel-frame',
          { width: '58%', borderRadius: '26px', y: 0 },
          { width: '100%', borderRadius: '0px', y: '-36vh', ease: 'power1.inOut', duration: 0.72 },
          0.1
        );

        tl.to('.hero-showreel-bezel', { borderColor: 'rgba(255,255,255,0.05)', duration: 0.3 }, 0.55);
      });

      return () => mm.revert();
    },
    { scope: heroWrapRef }
  );

  return (
    <section ref={heroWrapRef} className="relative min-h-screen md:h-[235vh] bg-[#080A10]">
      <div className="md:sticky md:top-0 md:h-screen flex flex-col items-center justify-start pt-26 sm:pt-28 md:overflow-hidden">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-24 left-1/2 -translate-x-1/2 w-[780px] h-[420px] rounded-full blur-[130px] opacity-35"
          style={{
            background:
              'radial-gradient(circle, rgba(99,102,241,0.7), rgba(34,211,238,0.35) 55%, transparent 75%)',
          }}
        />

        {FLOATING_CHIPS.map((chip) => (
          <Badge
            key={chip.label}
            variant="outline"
            data-speed={chip.speed}
            className={cn(
              'hero-parallax-chip hidden xl:inline-flex items-center gap-2 fixed-none absolute z-20 h-auto rounded-full backdrop-blur-md px-3.5 py-1.5 text-[11px] font-mono shadow-lg pointer-events-none',
              chip.pos,
              chip.tone
            )}
          >
            <span className="size-1.5 rounded-full bg-current" />
            <span>{chip.label}</span>
          </Badge>
        ))}

        {/* Hero Typography Block */}
        <div className="hero-heading-block relative z-10 mx-auto max-w-4xl px-6 text-center">
          <Badge
            variant="outline"
            className="h-auto gap-2.5 rounded-full border-white/[0.11] bg-[#101524]/80 backdrop-blur-md px-4 py-1.5 text-[11px] font-mono uppercase tracking-[0.16em] text-neutral-300"
          >
            <ForgeLogo size={16} />
            <span>Public Beta · Autonomous UI Studio</span>
          </Badge>

          <h1 className="mt-4 text-4xl sm:text-6xl lg:text-[68px] font-heading font-extrabold tracking-[-0.04em] leading-[1.03] text-white">
            Prompt once. Forge{' '}
            <span className="inline-block italic font-semibold bg-gradient-to-r from-[#818CF8] via-[#4F7CF6] to-[#22D3EE] bg-clip-text text-transparent pr-[0.14em] pb-[0.04em]">
              production UIs
            </span>{' '}
            that ship.
          </h1>

          <p className="mx-auto mt-4 max-w-xl text-sm sm:text-base text-neutral-400 leading-relaxed">
            Multi-agent LangGraph architecture, live Vite + Tailwind compilation, Playwright visual QA, and 1-click GitHub sync — built for teams moving from prompt to prototype in minutes.
          </p>

          <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
            <Link
              href={primaryHref}
              className="group inline-flex items-center gap-2 rounded-2xl px-6 py-3 text-sm font-semibold text-white bg-gradient-to-r from-[#6366F1] via-[#4F7CF6] to-[#22D3EE] shadow-[0_12px_36px_rgba(79,124,246,0.42),inset_0_1px_0_rgba(255,255,255,0.28)] hover:brightness-110 transition-all"
            >
              <span>{isAuthenticated ? 'Open Studio Workspace' : 'Launch ForgeUI Beta'}</span>
              <ArrowRight className="size-4 transition-transform group-hover:translate-x-1" />
            </Link>
            <a
              href="#features"
              className="inline-flex items-center gap-2 rounded-2xl border border-white/[0.12] bg-white/[0.04] hover:bg-white/[0.08] px-5 py-3 text-sm font-medium text-neutral-200 transition-colors"
            >
              See Live Features
            </a>
          </div>
        </div>

        {/* Expanding Showreel Studio Window */}
        <div className="hero-showreel-frame shrink-0 relative z-20 mt-7 sm:mt-8 w-[94%] md:w-[58%] mx-auto overflow-hidden rounded-[26px] shadow-[0_32px_100px_rgba(0,0,0,0.75)]">
          <div className="hero-showreel-bezel border border-white/[0.12] bg-[#0B0F19] overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 px-4 sm:px-5 py-3 border-b border-white/[0.07] bg-[#0E1320]">
              <div className="flex items-center gap-3">
                <div className="flex items-center gap-1.5">
                  <span className="size-2.5 rounded-full bg-rose-500/80" />
                  <span className="size-2.5 rounded-full bg-amber-400/80" />
                  <span className="size-2.5 rounded-full bg-emerald-400/80" />
                </div>
                <Badge
                  variant="outline"
                  className="hidden sm:inline-flex h-auto gap-2 rounded-full bg-white/[0.04] border-white/[0.07] px-3 py-1 text-[11px] font-mono text-neutral-300"
                >
                  <span className="size-1.5 rounded-full bg-emerald-400" />
                  forgeui.studio / atlas-saas{data.route}
                </Badge>
              </div>

              <div className="flex items-center gap-2">
                <div className="flex items-center rounded-xl bg-white/[0.04] border border-white/[0.07] p-0.5 text-[11px]">
                  {HERO_TABS.map((tab) => (
                    <Button
                      key={tab}
                      type="button"
                      variant="ghost"
                      size="xs"
                      onClick={() => setActiveTab(tab)}
                      className={cn(
                        'h-auto px-2.5 py-1 rounded-lg capitalize font-medium text-[11px] shadow-none',
                        activeTab === tab
                          ? 'bg-gradient-to-r from-[#6366F1] to-[#22D3EE] text-white hover:text-white'
                          : 'text-neutral-400 hover:text-white hover:bg-transparent'
                      )}
                    >
                      {tab}
                    </Button>
                  ))}
                </div>

                <Button
                  type="button"
                  variant="outline"
                  size="xs"
                  onClick={() => setPreviewLight((v) => !v)}
                  className="h-auto gap-1.5 rounded-xl bg-white/[0.05] hover:bg-white/[0.1] border-white/[0.09] px-2.5 py-1.5 text-[11px] text-neutral-200 shadow-none"
                >
                  {previewLight ? <Moon className="size-3.5 text-indigo-400" /> : <Sun className="size-3.5 text-amber-300" />}
                  <span className="hidden sm:inline">{previewLight ? 'Dark' : 'Light'}</span>
                </Button>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-12">
              <div className="lg:col-span-4 border-b lg:border-b-0 lg:border-r border-white/[0.07] p-5 bg-[#090D16] flex flex-col justify-between gap-4">
                <div className="space-y-4">
                  <div className="rounded-2xl border border-indigo-400/20 bg-gradient-to-br from-indigo-500/12 to-cyan-500/10 p-3.5">
                    <div className="flex items-center justify-between text-[10px] font-mono text-cyan-300 mb-1.5">
                      <span className="inline-flex items-center gap-1">
                        <Sparkles className="size-3" />
                        BUILD MODE
                      </span>
                      <span className="text-neutral-400">v3</span>
                    </div>
                    <p className="text-xs sm:text-[13px] text-white/95 leading-relaxed">
                      Create a multi-page SaaS analytics dashboard with revenue cohorts, usage billing, and instant light/dark mode.
                    </p>
                  </div>

                  <div className="rounded-2xl border border-white/[0.06] bg-[#0D121F] p-3.5 space-y-2.5 text-xs">
                    <div className="flex items-center justify-between font-mono text-[11px] text-neutral-400">
                      <span className="inline-flex items-center gap-1.5 text-neutral-200">
                        <Terminal className="size-3.5 text-cyan-400" />
                        LangGraph Pipeline
                      </span>
                      <span className="text-emerald-400">Pass</span>
                    </div>
                    {HERO_PIPELINE_CHECKS.map((item) => (
                      <div key={item.label} className="flex items-center justify-between gap-2">
                        <span className="flex items-center gap-2 text-neutral-300 truncate">
                          <CheckCircle2 className="size-3.5 text-emerald-400 shrink-0" />
                          <span className="truncate">{item.label}</span>
                        </span>
                        <span className="font-mono text-[10px] text-neutral-500">{item.meta}</span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="flex items-center justify-between rounded-xl border border-white/[0.06] bg-white/[0.025] px-3 py-2 text-[11px]">
                  <span className="flex items-center gap-1.5 text-neutral-300">
                    <Layers className="size-3.5 text-indigo-400" />
                    v1 → v2 → <strong className="text-white">v3</strong>
                  </span>
                  <span className="font-mono text-[10px] text-cyan-300">Restore · $0</span>
                </div>
              </div>

              <div
                className={cn(
                  'lg:col-span-8 p-5 sm:p-7 transition-colors duration-500 flex flex-col justify-between',
                  previewLight ? 'bg-[#F8FAFC] text-slate-900' : 'bg-[#070A11] text-white'
                )}
              >
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
                    <div>
                      <Badge
                        variant="outline"
                        className={cn(
                          'h-auto gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-mono border',
                          previewLight
                            ? 'bg-indigo-100 text-indigo-700 border-transparent'
                            : 'bg-indigo-500/15 text-indigo-300 border-indigo-400/25'
                        )}
                      >
                        <Zap className="size-2.5" />
                        Live Vite Preview · {data.route}
                      </Badge>
                      <h3 className="mt-1.5 text-xl sm:text-2xl font-heading font-bold tracking-tight">
                        {data.heading}
                      </h3>
                    </div>
                    <Badge
                      variant="outline"
                      className={cn(
                        'h-auto rounded-xl px-3 py-1.5 text-[11px] font-mono',
                        previewLight
                          ? 'bg-white border-slate-200 text-emerald-700'
                          : 'bg-white/[0.03] border-white/[0.08] text-emerald-300'
                      )}
                    >
                      WCAG AA 7.4:1 · 0 overflow
                    </Badge>
                  </div>

                  <div className="grid grid-cols-3 gap-3 mb-5">
                    {data.metrics.map((metric) => (
                      <div
                        key={metric.label}
                        className={cn(
                          'rounded-2xl border p-3.5 sm:p-4',
                          previewLight
                            ? 'bg-white border-slate-200 shadow-xs'
                            : 'bg-[#0D121F] border-white/[0.07]'
                        )}
                      >
                        <p className={cn('text-[10px] font-mono', previewLight ? 'text-slate-500' : 'text-neutral-500')}>
                          {metric.label}
                        </p>
                        <p className="mt-1.5 text-lg sm:text-2xl font-heading font-bold">{metric.value}</p>
                        <p className="mt-0.5 text-[11px] font-mono text-emerald-500">{metric.delta}</p>
                      </div>
                    ))}
                  </div>
                </div>

                <div
                  className={cn(
                    'rounded-2xl border p-4',
                    previewLight ? 'bg-white border-slate-200' : 'bg-[#0D121F] border-white/[0.07]'
                  )}
                >
                  <div className="flex items-center justify-between text-[11px] font-mono mb-2">
                    <span className={previewLight ? 'text-slate-500' : 'text-neutral-400'}>30-DAY VELOCITY</span>
                    <span className="text-cyan-500 font-semibold">Tailwind v4 Tokens</span>
                  </div>
                  <svg viewBox="0 0 320 76" className="w-full h-24 overflow-visible">
                    <defs>
                      <linearGradient id="outcrowdHeroStroke" x1="0%" y1="0%" x2="100%" y2="0%">
                        <stop offset="0%" stopColor="#6366F1" />
                        <stop offset="50%" stopColor="#4F7CF6" />
                        <stop offset="100%" stopColor="#22D3EE" />
                      </linearGradient>
                      <linearGradient id="outcrowdHeroFill" x1="0%" y1="0%" x2="0%" y2="100%">
                        <stop offset="0%" stopColor="#4F7CF6" stopOpacity="0.3" />
                        <stop offset="100%" stopColor="#22D3EE" stopOpacity="0" />
                      </linearGradient>
                    </defs>
                    <path d={data.area} fill="url(#outcrowdHeroFill)" />
                    <path
                      d={data.line}
                      fill="none"
                      stroke="url(#outcrowdHeroStroke)"
                      strokeWidth="2.6"
                      strokeLinecap="round"
                    />
                    <circle cx="316" cy="8" r="4" fill="#22D3EE" />
                  </svg>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

/**
 * SECTION 3 — Pinned Split-Screen + Rotating Orbital Stage.
 */
export function OutcrowdOrbitalPipeline() {
  const sectionRef = React.useRef<HTMLElement>(null);

  useGSAP(
    () => {
      const mm = gsap.matchMedia();

      mm.add('(min-width: 1024px) and (prefers-reduced-motion: no-preference)', () => {
        const tl = gsap.timeline({
          scrollTrigger: {
            trigger: sectionRef.current,
            start: 'top top',
            end: 'bottom bottom',
            scrub: 0.7,
          },
        });

        tl.to('.orbital-intro-heading', { yPercent: -120, opacity: 0, duration: 0.16, ease: 'none' }, 0.04);
        tl.fromTo('.orbital-left-track', { yPercent: 18 }, { yPercent: -68, duration: 0.85, ease: 'none' }, 0.08);
        tl.fromTo('.orbital-ring-carrier', { rotate: -30, yPercent: 6 }, { rotate: 18, yPercent: -4, duration: 0.9, ease: 'none' }, 0.05);

        tl.fromTo('.orbital-visual-0', { opacity: 1, scale: 1 }, { opacity: 0, scale: 0.94, duration: 0.12 }, 0.24);
        tl.fromTo('.orbital-visual-1', { opacity: 0, scale: 0.94 }, { opacity: 1, scale: 1, duration: 0.1 }, 0.26);
        tl.to('.orbital-visual-1', { opacity: 0, scale: 0.94, duration: 0.12 }, 0.48);
        tl.fromTo('.orbital-visual-2', { opacity: 0, scale: 0.94 }, { opacity: 1, scale: 1, duration: 0.1 }, 0.5);
        tl.to('.orbital-visual-2', { opacity: 0, scale: 0.94, duration: 0.12 }, 0.72);
        tl.fromTo('.orbital-visual-3', { opacity: 0, scale: 0.94 }, { opacity: 1, scale: 1, duration: 0.1 }, 0.74);
        tl.to('.orbital-right-stage', { backgroundColor: '#080A10', duration: 0.1 }, 0.9);
      });

      return () => mm.revert();
    },
    { scope: sectionRef }
  );

  return (
    <section id="pipeline" ref={sectionRef} className="relative lg:h-[360vh] bg-[#080A10]">
      <div className="lg:sticky lg:top-0 lg:h-screen lg:overflow-hidden grid grid-cols-1 lg:grid-cols-12">
        <div className="lg:col-span-6 relative px-6 sm:px-12 lg:px-16 py-20 lg:py-0 flex flex-col justify-start lg:overflow-hidden">
          <div className="orbital-intro-heading lg:pt-24 mb-10 lg:mb-0">
            <Badge
              variant="outline"
              className="h-auto gap-2 rounded-full border-indigo-400/25 bg-indigo-500/10 px-3.5 py-1 text-[11px] font-mono uppercase tracking-[0.18em] text-indigo-300"
            >
              <Eye className="size-3.5 text-cyan-400" />
              Engine Pipeline
            </Badge>
            <h2 className="mt-4 text-3xl sm:text-5xl lg:text-[50px] font-heading font-extrabold tracking-[-0.035em] leading-[1.08] text-white">
              Stages of autonomous
              <br />
              <span className="inline-block italic font-semibold bg-gradient-to-r from-[#818CF8] to-[#22D3EE] bg-clip-text text-transparent pr-[0.16em] pb-[0.06em]">
                UI engineering
              </span>
            </h2>
          </div>

          <div className="orbital-left-track space-y-12 lg:space-y-32 lg:pt-10 max-w-lg">
            {ORBIT_STAGES.map((stage) => (
              <div key={stage.num} className="space-y-3">
                <div className="flex items-center gap-3">
                  <span className="inline-flex items-center justify-center size-9 rounded-xl bg-gradient-to-br from-[#6366F1] to-[#22D3EE] font-mono text-xs font-bold text-white shadow-[0_0_20px_rgba(79,124,246,0.4)]">
                    {stage.num}
                  </span>
                  <span className="font-mono text-xs uppercase tracking-[0.18em] text-cyan-300">
                    {stage.kicker}
                  </span>
                </div>
                <h3 className="text-2xl sm:text-4xl font-heading font-bold tracking-tight text-white leading-[1.12]">
                  {stage.title}
                </h3>
                <p className="text-sm sm:text-base text-neutral-400 leading-relaxed">{stage.body}</p>
              </div>
            ))}
          </div>
        </div>

        <OrbitalShowcaseStage />
      </div>
    </section>
  );
}
