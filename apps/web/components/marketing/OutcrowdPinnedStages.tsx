'use client';

import * as React from 'react';
import Link from 'next/link';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { useGSAP } from '@gsap/react';
import {
  ArrowRight,
  CheckCircle2,
  Code2,
  Eye,
  FileCode2,
  GitBranch,
  Layers,
  Moon,
  ScanEye,
  Sparkles,
  Sun,
  Terminal,
  Zap,
} from 'lucide-react';
import { ForgeLogo } from '@/components/ui/forge-logo';
import { cn } from 'cn';

gsap.registerPlugin(ScrollTrigger, useGSAP);

type PreviewTab = 'overview' | 'cohorts' | 'billing';

const TAB_DATA: Record<
  PreviewTab,
  {
    route: string;
    heading: string;
    metrics: { label: string; value: string; delta: string }[];
    line: string;
    area: string;
  }
> = {
  overview: {
    route: '/dashboard',
    heading: 'Revenue Overview',
    metrics: [
      { label: 'MRR', value: '$84.6k', delta: '+18.4%' },
      { label: 'ACTIVE SEATS', value: '2,418', delta: '+9.2%' },
      { label: 'NET RETENTION', value: '114%', delta: '+3.1%' },
    ],
    line: 'M 4 64 C 34 58, 56 40, 92 44 C 128 48, 152 24, 194 28 C 232 32, 260 12, 316 8',
    area: 'M 4 64 C 34 58, 56 40, 92 44 C 128 48, 152 24, 194 28 C 232 32, 260 12, 316 8 L 316 74 L 4 74 Z',
  },
  cohorts: {
    route: '/cohorts',
    heading: 'Retention Cohorts',
    metrics: [
      { label: 'WEEK 4', value: '82.1%', delta: '+4.6%' },
      { label: 'WEEK 8', value: '74.8%', delta: '+6.1%' },
      { label: 'CHURN', value: '1.4%', delta: '-0.5%' },
    ],
    line: 'M 4 56 C 42 52, 74 36, 114 32 C 156 28, 190 34, 232 20 C 268 10, 292 14, 316 6',
    area: 'M 4 56 C 42 52, 74 36, 114 32 C 156 28, 190 34, 232 20 C 268 10, 292 14, 316 6 L 316 74 L 4 74 Z',
  },
  billing: {
    route: '/billing',
    heading: 'Usage & Plans',
    metrics: [
      { label: 'PRO PLANS', value: '612', delta: '+14.0%' },
      { label: 'ARPU', value: '$138', delta: '+7.8%' },
      { label: 'UPGRADES', value: '47', delta: '+21%' },
    ],
    line: 'M 4 66 C 40 60, 72 54, 116 42 C 160 30, 196 36, 238 18 C 272 8, 294 12, 316 5',
    area: 'M 4 66 C 40 60, 72 54, 116 42 C 160 30, 196 36, 238 18 C 272 8, 294 12, 316 5 L 316 74 L 4 74 Z',
  },
};

const FLOATING_CHIPS = [
  { label: 'Playwright QA · Pass', pos: 'left-[4%] top-[54%]', speed: -340, tone: 'text-emerald-300 border-emerald-400/30 bg-emerald-500/10' },
  { label: 'Vite Build · 482ms', pos: 'right-[5%] top-[52%]', speed: -410, tone: 'text-cyan-300 border-cyan-400/30 bg-cyan-500/10' },
  { label: 'WCAG AA · 7.4:1', pos: 'left-[7%] top-[72%]', speed: -490, tone: 'text-indigo-300 border-indigo-400/30 bg-indigo-500/10' },
  { label: 'v3 Restore · $0', pos: 'right-[7%] top-[70%]', speed: -450, tone: 'text-violet-300 border-violet-400/30 bg-violet-500/10' },
  { label: 'LangGraph 4-Stage', pos: 'left-[13%] top-[36%]', speed: -370, tone: 'text-blue-300 border-blue-400/30 bg-blue-500/10' },
  { label: 'Seamless Theme Engine', pos: 'right-[12%] top-[35%]', speed: -530, tone: 'text-cyan-200 border-cyan-400/25 bg-white/[0.04]' },
];

/**
 * SECTION 1 — Exact Outcrowd Hero Choreography:
 * Tall pinned scroll container (240vh) where the headline lifts out,
 * 6 floating chips parallax upward at staggered speeds (-340px to -530px),
 * and the centered rounded studio showcase frame scrubs 1:1 to 100% edge-to-edge full-bleed.
 */
export function OutcrowdHero({ isAuthenticated }: { isAuthenticated: boolean }) {
  const heroWrapRef = React.useRef<HTMLElement>(null);
  const [activeTab, setActiveTab] = React.useState<PreviewTab>('overview');
  const [previewLight, setPreviewLight] = React.useState(false);

  const primaryHref = isAuthenticated ? '/studio' : '/login?next=/studio';
  const data = TAB_DATA[activeTab];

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

        // 1. Headline lifts upward and fades cleanly out of the top as showcase rises into center
        tl.to(
          '.hero-heading-block',
          {
            y: -300,
            opacity: 0,
            scale: 0.94,
            ease: 'none',
            duration: 0.5,
          },
          0
        );

        // 2. Floating chips parallax upward at staggered Outcrowd speeds
        gsap.utils.toArray<HTMLElement>('.hero-parallax-chip').forEach((chip) => {
          const speed = Number(chip.dataset.speed || -400);
          tl.to(
            chip,
            {
              y: speed,
              opacity: 0,
              ease: 'none',
              duration: 0.55,
            },
            0
          );
        });

        // 3. Signature Outcrowd Showreel Expansion: 58% rounded frame -> 100% full-bleed centered cleanly in viewport
        tl.fromTo(
          '.hero-showreel-frame',
          {
            width: '58%',
            borderRadius: '26px',
            y: 0,
          },
          {
            width: '100%',
            borderRadius: '0px',
            y: '-36vh',
            ease: 'power1.inOut',
            duration: 0.72,
          },
          0.1
        );

        // Outer frame border softens as it hits full-bleed
        tl.to(
          '.hero-showreel-bezel',
          {
            borderColor: 'rgba(255,255,255,0.05)',
            duration: 0.3,
          },
          0.55
        );
      });

      return () => mm.revert();
    },
    { scope: heroWrapRef }
  );

  return (
    <section
      ref={heroWrapRef}
      className="relative min-h-screen md:h-[235vh] bg-[#080A10]"
    >
      {/* Sticky full-viewport stage */}
      <div className="md:sticky md:top-0 md:h-screen flex flex-col items-center justify-start pt-26 sm:pt-28 md:overflow-hidden">
        {/* Ambient indigo-cyan glow */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-24 left-1/2 -translate-x-1/2 w-[780px] h-[420px] rounded-full blur-[130px] opacity-35"
          style={{
            background:
              'radial-gradient(circle, rgba(99,102,241,0.7), rgba(34,211,238,0.35) 55%, transparent 75%)',
          }}
        />

        {/* Floating Staggered Parallax Chips (desktop) */}
        {FLOATING_CHIPS.map((chip) => (
          <div
            key={chip.label}
            data-speed={chip.speed}
            className={cn(
              'hero-parallax-chip hidden xl:inline-flex items-center gap-2 fixed-none absolute z-20 rounded-full border backdrop-blur-md px-3.5 py-1.5 text-[11px] font-mono shadow-lg pointer-events-none',
              chip.pos,
              chip.tone
            )}
          >
            <span className="size-1.5 rounded-full bg-current" />
            <span>{chip.label}</span>
          </div>
        ))}

        {/* Hero Typography Block */}
        <div className="hero-heading-block relative z-10 mx-auto max-w-4xl px-6 text-center">
          <div className="inline-flex items-center gap-2.5 rounded-full border border-white/[0.11] bg-[#101524]/80 backdrop-blur-md px-4 py-1.5 text-[11px] font-mono uppercase tracking-[0.16em] text-neutral-300">
            <ForgeLogo size={16} />
            <span>Public Beta · Autonomous UI Studio</span>
          </div>

          <h1 className="mt-4 text-4xl sm:text-6xl lg:text-[68px] font-heading font-extrabold tracking-[-0.04em] leading-[1.03] text-white">
            Prompt once. Forge{' '}
            <span className="inline-block italic font-semibold bg-gradient-to-r from-[#818CF8] via-[#4F7CF6] to-[#22D3EE] bg-clip-text text-transparent pr-[0.14em] pb-[0.04em]">
              production UIs
            </span>{' '}
            that ship.
          </h1>

          <p className="mx-auto mt-4 max-w-xl text-sm sm:text-base text-neutral-400 leading-relaxed">
            Multi-agent LangGraph architecture, live Vite + Tailwind compilation, and Playwright visual QA — built for teams moving from prompt to prototype in minutes.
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

        {/* Expanding Showreel Studio Window (scrubs 58% -> 100% edge-to-edge) */}
        <div className="hero-showreel-frame shrink-0 relative z-20 mt-7 sm:mt-8 w-[94%] md:w-[58%] mx-auto overflow-hidden rounded-[26px] shadow-[0_32px_100px_rgba(0,0,0,0.75)]">
          <div className="hero-showreel-bezel border border-white/[0.12] bg-[#0B0F19] overflow-hidden">
            {/* Window Bar */}
            <div className="flex flex-wrap items-center justify-between gap-2 px-4 sm:px-5 py-3 border-b border-white/[0.07] bg-[#0E1320]">
              <div className="flex items-center gap-3">
                <div className="flex items-center gap-1.5">
                  <span className="size-2.5 rounded-full bg-rose-500/80" />
                  <span className="size-2.5 rounded-full bg-amber-400/80" />
                  <span className="size-2.5 rounded-full bg-emerald-400/80" />
                </div>
                <span className="hidden sm:inline-flex items-center gap-2 rounded-full bg-white/[0.04] border border-white/[0.07] px-3 py-1 text-[11px] font-mono text-neutral-300">
                  <span className="size-1.5 rounded-full bg-emerald-400" />
                  forgeui.studio / atlas-saas{data.route}
                </span>
              </div>

              <div className="flex items-center gap-2">
                <div className="flex items-center rounded-xl bg-white/[0.04] border border-white/[0.07] p-0.5 text-[11px]">
                  {(['overview', 'cohorts', 'billing'] as PreviewTab[]).map((tab) => (
                    <button
                      key={tab}
                      type="button"
                      onClick={() => setActiveTab(tab)}
                      className={cn(
                        'px-2.5 py-1 rounded-lg capitalize font-medium transition-all cursor-pointer',
                        activeTab === tab
                          ? 'bg-gradient-to-r from-[#6366F1] to-[#22D3EE] text-white'
                          : 'text-neutral-400 hover:text-white'
                      )}
                    >
                      {tab}
                    </button>
                  ))}
                </div>

                <button
                  type="button"
                  onClick={() => setPreviewLight((v) => !v)}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-white/[0.05] hover:bg-white/[0.1] border border-white/[0.09] px-2.5 py-1.5 text-[11px] text-neutral-200 cursor-pointer"
                >
                  {previewLight ? <Moon className="size-3.5 text-indigo-400" /> : <Sun className="size-3.5 text-amber-300" />}
                  <span className="hidden sm:inline">{previewLight ? 'Dark' : 'Light'}</span>
                </button>
              </div>
            </div>

            {/* Split Workspace Content */}
            <div className="grid grid-cols-1 lg:grid-cols-12">
              {/* Left Agent Stepper */}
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
                    {[
                      ['Architecture & 3 Routes', '1.1s'],
                      ['Multi-File React Codegen', '9 files'],
                      ['Vite Production Bundle', '482ms'],
                      ['Playwright Visual QA', '0 issues'],
                    ].map(([label, meta]) => (
                      <div key={label} className="flex items-center justify-between gap-2">
                        <span className="flex items-center gap-2 text-neutral-300 truncate">
                          <CheckCircle2 className="size-3.5 text-emerald-400 shrink-0" />
                          <span className="truncate">{label}</span>
                        </span>
                        <span className="font-mono text-[10px] text-neutral-500">{meta}</span>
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

              {/* Right Compiled Preview */}
              <div
                className={cn(
                  'lg:col-span-8 p-5 sm:p-7 transition-colors duration-500 flex flex-col justify-between',
                  previewLight ? 'bg-[#F8FAFC] text-slate-900' : 'bg-[#070A11] text-white'
                )}
              >
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
                    <div>
                      <span
                        className={cn(
                          'inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-mono',
                          previewLight
                            ? 'bg-indigo-100 text-indigo-700'
                            : 'bg-indigo-500/15 text-indigo-300 border border-indigo-400/25'
                        )}
                      >
                        <Zap className="size-2.5" />
                        Live Vite Preview · {data.route}
                      </span>
                      <h3 className="mt-1.5 text-xl sm:text-2xl font-heading font-bold tracking-tight">
                        {data.heading}
                      </h3>
                    </div>
                    <span
                      className={cn(
                        'rounded-xl px-3 py-1.5 text-[11px] font-mono border',
                        previewLight
                          ? 'bg-white border-slate-200 text-emerald-700'
                          : 'bg-white/[0.03] border-white/[0.08] text-emerald-300'
                      )}
                    >
                      WCAG AA 7.4:1 · 0 overflow
                    </span>
                  </div>

                  <div className="grid grid-cols-3 gap-3 mb-5">
                    {data.metrics.map((m) => (
                      <div
                        key={m.label}
                        className={cn(
                          'rounded-2xl border p-3.5 sm:p-4',
                          previewLight
                            ? 'bg-white border-slate-200 shadow-xs'
                            : 'bg-[#0D121F] border-white/[0.07]'
                        )}
                      >
                        <p className={cn('text-[10px] font-mono', previewLight ? 'text-slate-500' : 'text-neutral-500')}>
                          {m.label}
                        </p>
                        <p className="mt-1.5 text-lg sm:text-2xl font-heading font-bold">{m.value}</p>
                        <p className="mt-0.5 text-[11px] font-mono text-emerald-500">{m.delta}</p>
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
                    <span className={previewLight ? 'text-slate-500' : 'text-neutral-400'}>
                      30-DAY VELOCITY
                    </span>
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

const ORBIT_STAGES = [
  {
    num: '01',
    kicker: 'PLAN & CLARIFY',
    title: 'Lock architecture before writing code.',
    body: 'Plan Mode surfaces one-click clarifying questions, maps every route, and establishes WCAG-safe color tokens before code generation starts.',
  },
  {
    num: '02',
    kicker: 'PHASED CODEGEN',
    title: 'Modular multi-file React + Tailwind v4.',
    body: 'Synthesizes clean TypeScript components, shared layouts, and semantic CSS variables in AST-validated phases — never a fragile single-file dump.',
  },
  {
    num: '03',
    kicker: 'LIVE VITE BUNDLE',
    title: 'Real Vite preview with zero CDN drift.',
    body: 'Compiles your app into a cached Vite production bundle in under 500ms, synced with non-destructive v1 → v2 → v3 instant restore at $0 cost.',
  },
  {
    num: '04',
    kicker: 'PLAYWRIGHT VISUAL QA',
    title: 'Headless Chromium audits every pixel.',
    body: 'Renders desktop & mobile viewports, audits WCAG contrast, broken images, and horizontal overflow, and auto-refines defects before handoff.',
  },
];

/**
 * SECTION 3 — Exact Outcrowd 4.0vh Pinned Split-Screen + Giant Rotating Orbital Stage:
 * Left narrative scrubs vertically upward (+18% -> -66%) while right giant circular orbit
 * rotates (-30deg -> +16deg), crossfading 4 live ForgeUI visuals, then dissolving its dark bg.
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

        // Intro heading lifts cleanly out of top
        tl.to('.orbital-intro-heading', { yPercent: -120, opacity: 0, duration: 0.16, ease: 'none' }, 0.04);

        // Left narrative stack scrubs upward continuously across the 4 stages
        tl.fromTo(
          '.orbital-left-track',
          { yPercent: 18 },
          { yPercent: -68, duration: 0.85, ease: 'none' },
          0.08
        );

        // Giant circular orbital arc rotates continuously (-30deg -> +18deg)
        tl.fromTo(
          '.orbital-ring-carrier',
          { rotate: -30, yPercent: 6 },
          { rotate: 18, yPercent: -4, duration: 0.9, ease: 'none' },
          0.05
        );

        // 4 showcase cards crossfade cleanly in sync with scroll progress
        tl.fromTo('.orbital-visual-0', { opacity: 1, scale: 1 }, { opacity: 0, scale: 0.94, duration: 0.12 }, 0.24);
        tl.fromTo('.orbital-visual-1', { opacity: 0, scale: 0.94 }, { opacity: 1, scale: 1, duration: 0.1 }, 0.26);
        tl.to('.orbital-visual-1', { opacity: 0, scale: 0.94, duration: 0.12 }, 0.48);
        tl.fromTo('.orbital-visual-2', { opacity: 0, scale: 0.94 }, { opacity: 1, scale: 1, duration: 0.1 }, 0.5);
        tl.to('.orbital-visual-2', { opacity: 0, scale: 0.94, duration: 0.12 }, 0.72);
        tl.fromTo('.orbital-visual-3', { opacity: 0, scale: 0.94 }, { opacity: 1, scale: 1, duration: 0.1 }, 0.74);

        // Seamless Outcrowd exit dissolve: right showcase bg melts into page bg (#111625 -> #080A10)
        tl.to(
          '.orbital-right-stage',
          {
            backgroundColor: '#080A10',
            duration: 0.1,
          },
          0.9
        );
      });

      return () => mm.revert();
    },
    { scope: sectionRef }
  );

  return (
    <section
      id="pipeline"
      ref={sectionRef}
      className="relative lg:h-[360vh] bg-[#080A10]"
    >
      <div className="lg:sticky lg:top-0 lg:h-screen lg:overflow-hidden grid grid-cols-1 lg:grid-cols-12">
        {/* Left Scrubbing Narrative Column */}
        <div className="lg:col-span-6 relative px-6 sm:px-12 lg:px-16 py-20 lg:py-0 flex flex-col justify-start lg:overflow-hidden">
          <div className="orbital-intro-heading lg:pt-24 mb-10 lg:mb-0">
            <span className="inline-flex items-center gap-2 rounded-full border border-indigo-400/25 bg-indigo-500/10 px-3.5 py-1 text-[11px] font-mono uppercase tracking-[0.18em] text-indigo-300">
              <Eye className="size-3.5 text-cyan-400" />
              Engine Pipeline
            </span>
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
                <p className="text-sm sm:text-base text-neutral-400 leading-relaxed">
                  {stage.body}
                </p>
              </div>
            ))}
          </div>
        </div>

        {/* Right Giant Rotating Orbital Showcase Stage */}
        <div className="orbital-right-stage lg:col-span-6 relative min-h-[460px] lg:h-full bg-[#101524] overflow-hidden flex items-center justify-center p-6 sm:p-12 border-t lg:border-t-0 lg:border-l border-white/[0.06]">
          {/* Giant rotating Outcrowd circular orbit */}
          <div
            aria-hidden="true"
            className="orbital-ring-carrier pointer-events-none absolute -right-[55%] top-1/2 -translate-y-1/2 size-[980px] rounded-full border border-dashed border-cyan-400/20 flex items-center justify-center"
          >
            <div className="size-[760px] rounded-full border border-indigo-400/20 relative">
              <span className="absolute -top-2 left-1/2 -translate-x-1/2 size-4 rounded-full bg-cyan-400 shadow-[0_0_24px_rgba(34,211,238,0.9)]" />
              <span className="absolute top-1/2 -left-2 -translate-y-1/2 size-3 rounded-full bg-indigo-400 shadow-[0_0_20px_rgba(99,102,241,0.9)]" />
              <span className="absolute -bottom-2 left-1/2 -translate-x-1/2 size-3.5 rounded-full bg-violet-400 shadow-[0_0_20px_rgba(167,139,250,0.9)]" />
            </div>
          </div>

          {/* 4 Crossfading Live ForgeUI Stage Mockups */}
          <div className="relative z-10 w-full max-w-md h-[320px]">
            {/* Visual 0: Plan & Clarify */}
            <div className="orbital-visual-0 absolute inset-0 rounded-3xl border border-white/[0.1] bg-[#090D18]/95 backdrop-blur-xl p-6 shadow-2xl flex flex-col justify-between">
              <div className="flex items-center justify-between text-xs font-mono text-cyan-300">
                <span className="inline-flex items-center gap-1.5">
                  <Sparkles className="size-4" />
                  01 · Plan Mode
                </span>
                <span className="rounded-full bg-indigo-500/20 border border-indigo-400/30 px-2.5 py-0.5 text-[10px]">
                  Interactive
                </span>
              </div>
              <div className="space-y-3">
                <p className="text-sm text-neutral-200 font-medium">
                  Select your workspace navigation & chart density:
                </p>
                <div className="flex flex-wrap gap-2">
                  {['Sidebar + KPI Grid ✓', 'Top Nav + Split', 'Compact Dense'].map((opt, idx) => (
                    <span
                      key={opt}
                      className={cn(
                        'rounded-xl px-3 py-1.5 text-xs border',
                        idx === 0
                          ? 'bg-gradient-to-r from-indigo-500/25 to-cyan-500/25 border-cyan-400/40 text-white'
                          : 'bg-white/[0.03] border-white/[0.08] text-neutral-400'
                      )}
                    >
                      {opt}
                    </span>
                  ))}
                </div>
              </div>
              <div className="grid grid-cols-3 gap-2 font-mono text-[11px] text-neutral-300">
                {['/overview', '/cohorts', '/billing'].map((r) => (
                  <div key={r} className="rounded-xl bg-white/[0.03] border border-white/[0.07] px-2.5 py-2 flex items-center gap-1.5">
                    <GitBranch className="size-3 text-indigo-400 shrink-0" />
                    <span className="truncate">{r}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Visual 1: Phased Multi-File Codegen */}
            <div className="orbital-visual-1 opacity-0 absolute inset-0 rounded-3xl border border-white/[0.1] bg-[#090D18]/95 backdrop-blur-xl p-6 shadow-2xl flex flex-col justify-between">
              <div className="flex items-center justify-between text-xs font-mono text-indigo-300">
                <span className="inline-flex items-center gap-1.5">
                  <Code2 className="size-4" />
                  02 · Phased Codegen
                </span>
                <span className="text-emerald-400">AST Verified</span>
              </div>
              <div className="space-y-2 font-mono text-xs">
                {[
                  ['src/index.css', 'Semantic tokens', 'text-cyan-300'],
                  ['src/components/Shell.tsx', 'Layout + nav', 'text-indigo-300'],
                  ['src/pages/Dashboard.tsx', 'Charts & KPIs', 'text-blue-300'],
                  ['src/pages/Cohorts.tsx', 'Filterable grid', 'text-violet-300'],
                  ['src/App.tsx', 'Route tree', 'text-emerald-300'],
                ].map(([f, note, color]) => (
                  <div key={f} className="flex items-center justify-between rounded-xl bg-white/[0.03] border border-white/[0.06] px-3 py-2">
                    <span className="flex items-center gap-2 text-neutral-200 truncate">
                      <FileCode2 className={cn('size-3.5 shrink-0', color)} />
                      <span className="truncate">{f}</span>
                    </span>
                    <span className="text-[10px] text-neutral-500">{note}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Visual 2: Live Vite Production Bundle */}
            <div className="orbital-visual-2 opacity-0 absolute inset-0 rounded-3xl border border-white/[0.1] bg-[#090D18]/95 backdrop-blur-xl p-6 shadow-2xl flex flex-col justify-between">
              <div className="flex items-center justify-between text-xs font-mono text-cyan-300">
                <span className="inline-flex items-center gap-1.5">
                  <Zap className="size-4" />
                  03 · Vite Production Build
                </span>
                <span className="text-emerald-400">482ms</span>
              </div>
              <div className="space-y-4">
                <div className="rounded-2xl bg-white/[0.03] border border-white/[0.07] p-4 space-y-2.5">
                  <div className="flex justify-between text-xs font-mono">
                    <span className="text-neutral-400">dist/assets/index.js</span>
                    <span className="text-cyan-300">Compiled ✓</span>
                  </div>
                  <div className="h-2 rounded-full bg-white/[0.06] overflow-hidden">
                    <div className="h-full w-full bg-gradient-to-r from-[#6366F1] via-[#4F7CF6] to-[#22D3EE]" />
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-2xl bg-white/[0.03] border border-white/[0.07] p-3">
                    <p className="font-mono text-[10px] text-neutral-500">RESTORE</p>
                    <p className="mt-1 font-semibold text-white">Instant · $0 Cost</p>
                  </div>
                  <div className="rounded-2xl bg-white/[0.03] border border-white/[0.07] p-3">
                    <p className="font-mono text-[10px] text-neutral-500">PARITY</p>
                    <p className="mt-1 font-semibold text-emerald-300">Zero CDN Drift</p>
                  </div>
                </div>
              </div>
            </div>

            {/* Visual 3: Playwright Visual QA */}
            <div className="orbital-visual-3 opacity-0 absolute inset-0 rounded-3xl border border-white/[0.1] bg-[#090D18]/95 backdrop-blur-xl p-6 shadow-2xl flex flex-col justify-between">
              <div className="flex items-center justify-between text-xs font-mono text-emerald-300">
                <span className="inline-flex items-center gap-1.5">
                  <ScanEye className="size-4" />
                  04 · Playwright Visual QA
                </span>
                <span className="rounded-full bg-emerald-500/15 border border-emerald-400/30 px-2.5 py-0.5 text-[10px]">
                  Verified
                </span>
              </div>
              <div className="space-y-2.5 text-xs">
                {[
                  ['WCAG Pixel Contrast Audit', '7.4:1 avg'],
                  ['Desktop 1440px & Mobile 390px', '0px overflow'],
                  ['Broken Images & SVGs', '0 defects'],
                  ['Light / Dark Border Calibration', 'Calibrated'],
                ].map(([label, score]) => (
                  <div key={label} className="flex items-center justify-between rounded-xl bg-white/[0.03] border border-white/[0.06] px-3.5 py-2.5">
                    <span className="flex items-center gap-2 text-neutral-200">
                      <CheckCircle2 className="size-3.5 text-emerald-400 shrink-0" />
                      <span>{label}</span>
                    </span>
                    <span className="font-mono text-[10px] text-cyan-300">{score}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
