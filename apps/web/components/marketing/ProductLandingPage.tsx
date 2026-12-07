'use client';

import * as React from 'react';
import Link from 'next/link';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { useGSAP } from '@gsap/react';
import Lenis from 'lenis';
import {
  ArrowRight,
  Code2,
  Download,
  FileCode,
  FileUp,
  FolderArchive,
  Globe,
  History,
  Image as ImageIcon,
  Layers,
  Lock,
  MessageSquarePlus,
  Mic,
  Moon,
  Palette,
  Plug,
  RotateCcw,
  ScanEye,
  Sparkles,
  Sun,
  Users,
  Wand2,
} from 'lucide-react';
import { ForgeBrand, ForgeLogo } from '@/components/ui/forge-logo';
import { OutcrowdNavbar } from '@/components/marketing/OutcrowdNavbar';
import {
  OutcrowdHero,
  OutcrowdOrbitalPipeline,
} from '@/components/marketing/OutcrowdPinnedStages';
import { cn } from 'cn';

gsap.registerPlugin(ScrollTrigger, useGSAP);

interface ProductLandingPageProps {
  isAuthenticated: boolean;
}

/**
 * Splits a sentence into word-grouped character spans so GSAP ScrollTrigger
 * can scrub character-by-character opacity 1:1 with scroll (exact Outcrowd [animate] effect)
 * without ever breaking words awkwardly across lines.
 */
function ScrubText({
  text,
  charClass,
}: {
  text: string;
  charClass: string;
}) {
  const words = text.split(' ');
  return (
    <>
      {words.map((word, wIdx) => (
        <span key={wIdx} className="inline-block whitespace-nowrap mr-[0.26em]">
          {word.split('').map((ch, cIdx) => (
            <span key={cIdx} className={cn(charClass, 'inline-block')}>
              {ch}
            </span>
          ))}
        </span>
      ))}
    </>
  );
}

const FANNING_STATS = [
  {
    side: 'left' as const,
    offsetClass: '',
    stat: '4-Stage',
    label: 'Autonomous LangGraph Engine',
    detail: 'Plan, bespoke visual assets, multi-file codegen, real Vite compilation, and Playwright QA orchestrated in one closed loop.',
    accent: 'from-indigo-500/25 via-blue-500/10 to-transparent',
    statColor: 'from-[#A5B4FC] via-[#60A5FA] to-[#22D3EE]',
  },
  {
    side: 'right' as const,
    offsetClass: 'md:mt-20',
    stat: '100%',
    label: 'tsc + Vite Compiler Gate',
    detail: 'Every turn runs real TypeScript checking and Vite bundling backed by a 4-turn multi-file Repair Agent before Chromium renders.',
    accent: 'from-cyan-500/25 via-blue-500/10 to-transparent',
    statColor: 'from-[#22D3EE] via-[#60A5FA] to-[#818CF8]',
  },
  {
    side: 'left' as const,
    offsetClass: '',
    stat: '$0',
    label: 'Instant Non-Destructive Restore',
    detail: 'Preview any earlier version, undo latest edits, or edit-and-resend prompts cleanly without re-spending tokens.',
    accent: 'from-violet-500/25 via-indigo-500/10 to-transparent',
    statColor: 'from-[#C4B5FD] via-[#818CF8] to-[#38BDF8]',
  },
  {
    side: 'right' as const,
    offsetClass: 'md:mt-20',
    stat: '0',
    label: 'Broken Images or Motion Failures',
    detail: 'Parallel AI imagery, bespoke SVG marks, GSAP scroll-stage sweeps, and WCAG contrast checks verify every screen before handoff.',
    accent: 'from-emerald-500/20 via-cyan-500/10 to-transparent',
    statColor: 'from-[#6EE7B7] via-[#22D3EE] to-[#60A5FA]',
  },
];

type ExportFormat = 'html' | 'png' | 'zip';

const EXPORT_FORMATS: Record<
  ExportFormat,
  {
    label: string;
    ext: string;
    desc: string;
    icon: React.ComponentType<{ className?: string }>;
  }
> = {
  html: {
    label: 'Standalone HTML',
    ext: 'index.html',
    desc: 'Single self-contained, zero-dependency HTML bundle ready to drop or share anywhere.',
    icon: FileCode,
  },
  png: {
    label: 'High-Res PNG',
    ext: 'capture@2x.png',
    desc: 'Retina full-page & viewport PNG snapshots captured directly from Playwright Chromium.',
    icon: ImageIcon,
  },
  zip: {
    label: 'Whole Project',
    ext: 'forgeui-app.zip',
    desc: 'Complete runnable Vite + React + TypeScript + Tailwind v4 repository with package.json.',
    icon: FolderArchive,
  },
};

export function ProductLandingPage({ isAuthenticated }: ProductLandingPageProps) {
  const rootRef = React.useRef<HTMLDivElement>(null);
  const bentoGridRef = React.useRef<HTMLDivElement>(null);

  const [themeCardLight, setThemeCardLight] = React.useState(false);
  const [activeVersionDemo, setActiveVersionDemo] = React.useState<1 | 2 | 3>(3);
  const [selectedExport, setSelectedExport] = React.useState<ExportFormat>('html');

  const primaryHref = isAuthenticated ? '/studio' : '/login?next=/studio';
  const activeExportInfo = EXPORT_FORMATS[selectedExport];
  const ActiveExportIcon = activeExportInfo.icon;

  // 1. Outcrowd's exact Lenis smooth inertia synced to GSAP ticker & ScrollTrigger
  React.useEffect(() => {
    if (typeof window === 'undefined') return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

    const lenis = new Lenis({
      lerp: 0.09,
      smoothWheel: true,
      wheelMultiplier: 0.7,
      gestureOrientation: 'vertical',
    });

    lenis.on('scroll', ScrollTrigger.update);

    const onTick = (time: number) => {
      lenis.raf(time * 1000);
    };

    gsap.ticker.add(onTick);
    gsap.ticker.lagSmoothing(0);

    return () => {
      gsap.ticker.remove(onTick);
      lenis.destroy();
    };
  }, []);

  // 2. All GSAP ScrollTrigger scrubbed animations (matching Outcrowd's exact motion signatures)
  useGSAP(
    () => {
      const mm = gsap.matchMedia();

      mm.add('(prefers-reduced-motion: no-preference)', () => {
        // A. Manifesto #1 — Character-by-character 1:1 scrubbed opacity reveal (Outcrowd [animate])
        gsap.fromTo(
          '.scrub-char-1',
          { opacity: 0.14 },
          {
            opacity: 1,
            ease: 'power2.out',
            stagger: 0.04,
            scrollTrigger: {
              trigger: '.manifesto-1',
              start: 'top 86%',
              end: 'bottom 32%',
              scrub: true,
            },
          }
        );

        // B. 4 Angled Fanning Stat Cards (±15deg -> 0deg flying in from left/right on scrub)
        gsap.utils.toArray<HTMLElement>('.fan-card-left').forEach((card) => {
          gsap.fromTo(
            card,
            { xPercent: -34, rotate: -14, opacity: 0.25 },
            {
              xPercent: 0,
              rotate: 0,
              opacity: 1,
              ease: 'power2.out',
              scrollTrigger: {
                trigger: card,
                start: 'top 94%',
                end: 'top 38%',
                scrub: 0.65,
              },
            }
          );
        });

        gsap.utils.toArray<HTMLElement>('.fan-card-right').forEach((card) => {
          gsap.fromTo(
            card,
            { xPercent: 34, rotate: 14, opacity: 0.25 },
            {
              xPercent: 0,
              rotate: 0,
              opacity: 1,
              ease: 'power2.out',
              scrollTrigger: {
                trigger: card,
                start: 'top 94%',
                end: 'top 38%',
                scrub: 0.65,
              },
            }
          );
        });

        // C. Massive "Live in Beta" Header — Theatrical Reveal + Vertical Glow Line Sweep
        const featHeaderTl = gsap.timeline({
          scrollTrigger: {
            trigger: '.beta-header-wrap',
            start: 'top 88%',
            end: 'top 25%',
            scrub: 0.6,
          },
        });
        featHeaderTl
          .fromTo('.beta-mega-title', { y: 80, opacity: 0.1 }, { y: 0, opacity: 1, ease: 'power2.out' }, 0)
          .fromTo('.beta-glow-line', { scaleY: 0, transformOrigin: 'top center' }, { scaleY: 1, ease: 'none' }, 0.15)
          .fromTo('.beta-subtitle', { y: 36, opacity: 0 }, { y: 0, opacity: 1, ease: 'power2.out' }, 0.25);

        // D. Manifesto #2 (Upcoming Section) — Second Char-by-Char Scrubbed Reveal (Outcrowd [animate-2])
        gsap.fromTo(
          '.scrub-char-2',
          { opacity: 0.14 },
          {
            opacity: 1,
            ease: 'power2.out',
            stagger: 0.04,
            scrollTrigger: {
              trigger: '.manifesto-2',
              start: 'top 86%',
              end: 'bottom 35%',
              scrub: true,
            },
          }
        );

        // E. Upcoming Roadmap Cards — Exact Outcrowd Staggered Scale Pop-In (scale 0.58 -> 1.0 scrubbed)
        gsap.utils.toArray<HTMLElement>('.roadmap-scale-card').forEach((card, idx) => {
          gsap.fromTo(
            card,
            { scale: 0.62, y: 40, opacity: 0.15 },
            {
              scale: 1,
              y: 0,
              opacity: 1,
              ease: 'power2.out',
              scrollTrigger: {
                trigger: '.roadmap-grid',
                start: `top ${92 - (idx % 3) * 5}%`,
                end: `top ${32 - (idx % 3) * 4}%`,
                scrub: 0.7,
              },
            }
          );
        });

        // F. Final CTA Card — Outcrowd Rising Scrubbed Gradient Curtain (yPercent 100 -> 0)
        gsap.fromTo(
          '.cta-rising-gradient',
          { yPercent: 100, opacity: 0.2 },
          {
            yPercent: 0,
            opacity: 1,
            ease: 'none',
            scrollTrigger: {
              trigger: '.cta-finale-card',
              start: 'top 95%',
              end: 'top 25%',
              scrub: 0.6,
            },
          }
        );
      });

      return () => mm.revert();
    },
    { scope: rootRef }
  );

  // Outcrowd's exact #cards cursor-tracked dual radial spotlight across neighboring cards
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

  return (
    <div
      ref={rootRef}
      className="relative min-h-screen w-full bg-[#080A10] text-[#F8FAFC] overflow-x-clip selection:bg-indigo-500/30 selection:text-indigo-200"
    >
      {/* Floating Direction-Aware Outcrowd Pill Navbar */}
      <OutcrowdNavbar isAuthenticated={isAuthenticated} />

      <main className="relative z-10">
        {/* ── SECTION 1: Pinned Hero + Expanding Full-Bleed Showcase + Parallax Chips ── */}
        <OutcrowdHero isAuthenticated={isAuthenticated} />

        {/* ── SECTION 2: Scrubbed Char-by-Char Manifesto + 4 Angled Fanning Cards ── */}
        <section className="relative z-20 bg-[#080A10] py-28 sm:py-36 px-6 overflow-x-clip border-t border-white/[0.06]">
          <div className="mx-auto max-w-6xl">
            {/* Scrubbed Character-by-Character Editorial Manifesto */}
            <div className="manifesto-1 max-w-4xl mx-auto text-center sm:text-left mb-24 sm:mb-32">
              <p className="text-xs font-mono uppercase tracking-[0.2em] text-cyan-400 mb-5">
                Engineered for real prototypes
              </p>
              <h2 className="text-3xl sm:text-5xl lg:text-[54px] font-heading font-semibold tracking-[-0.03em] leading-[1.14] text-white">
                <ScrubText
                  charClass="scrub-char-1"
                  text="We plan, architect, compile, and visually audit every screen so your ideas become production-grade React UIs in minutes."
                />
              </h2>
            </div>

            {/* 4 Giant Staggered Angled Fanning Stat Cards (±14deg -> 0deg) */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6 sm:gap-8">
              {FANNING_STATS.map((item) => (
                <div
                  key={item.label}
                  className={cn(
                    item.side === 'left' ? 'fan-card-left' : 'fan-card-right',
                    item.offsetClass,
                    'relative overflow-hidden rounded-[28px] border border-white/[0.09] bg-[#0D111C] p-8 sm:p-11 min-h-[340px] sm:min-h-[390px] flex flex-col justify-between shadow-[0_24px_70px_rgba(0,0,0,0.55),inset_0_1px_0_rgba(255,255,255,0.08)]'
                  )}
                >
                  <div
                    aria-hidden="true"
                    className={cn(
                      'pointer-events-none absolute -top-20 -right-20 size-72 rounded-full blur-3xl bg-gradient-to-br opacity-80',
                      item.accent
                    )}
                  />
                  <div className="relative z-10">
                    <span
                      className={cn(
                        'inline-block text-6xl sm:text-8xl lg:text-[92px] font-heading font-extrabold tracking-[-0.045em] leading-[1.08] pb-2 pr-2 bg-gradient-to-r bg-clip-text text-transparent',
                        item.statColor
                      )}
                    >
                      {item.stat}
                    </span>
                  </div>
                  <div className="relative z-10 mt-10">
                    <h3 className="text-xl sm:text-2xl font-heading font-bold text-white tracking-tight">
                      {item.label}
                    </h3>
                    <p className="mt-2.5 text-sm sm:text-[15px] text-neutral-400 leading-relaxed max-w-md">
                      {item.detail}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* ── SECTION 3: Long Pinned Split-Screen + Giant Rotating Orbital Stage ── */}
        <OutcrowdOrbitalPipeline />

        {/* ── SECTION 4: Massive "Live in Beta" Header + Dual-Spotlight Feature Bento ── */}
        <section id="features" className="relative bg-[#080A10] py-28 sm:py-36 px-6">
          <div className="mx-auto max-w-6xl">
            {/* Theatrical Outcrowd Section Header */}
            <div className="beta-header-wrap mb-16 sm:mb-24 grid grid-cols-1 lg:grid-cols-12 gap-8 items-end">
              <div className="lg:col-span-8">
                <div className="inline-flex items-center gap-2 rounded-full border border-emerald-400/25 bg-emerald-500/10 px-3.5 py-1 text-[11px] font-mono uppercase tracking-[0.18em] text-emerald-300 mb-5">
                  <span className="size-1.5 rounded-full bg-emerald-400" />
                  Working Today in Beta
                </div>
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

            {/* Outcrowd-style Staggered 2-Col Spotlight Cards (#cards) */}
            <div
              ref={bentoGridRef}
              onMouseMove={handleBentoMouseMove}
              className="grid grid-cols-1 md:grid-cols-2 gap-6"
            >
              {/* Card 1: Multi-Page React + Live Vite Engine */}
              <div
                style={{ '--mx': '50%', '--my': '0%' } as React.CSSProperties}
                className="spotlight-bento-card group relative rounded-[28px] p-px bg-white/[0.08] overflow-hidden"
              >
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-300"
                  style={{
                    background:
                      'radial-gradient(600px circle at var(--mx) var(--my), rgba(34,211,238,0.35), transparent 40%)',
                  }}
                />
                <div className="relative h-full rounded-[27px] bg-[#0D111C] p-7 sm:p-9 flex flex-col justify-between overflow-hidden">
                  <div
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-300"
                    style={{
                      background:
                        'radial-gradient(760px circle at var(--mx) var(--my), rgba(99,102,241,0.12), transparent 45%)',
                    }}
                  />
                  <div className="relative z-10">
                    <div className="flex items-center justify-between mb-6">
                      <span className="inline-flex items-center justify-center size-11 rounded-2xl bg-indigo-500/15 border border-indigo-400/25 text-indigo-300">
                        <Code2 className="size-5" />
                      </span>
                      <span className="rounded-full bg-emerald-500/10 border border-emerald-400/25 px-2.5 py-1 text-[10px] font-mono text-emerald-300 uppercase">
                        Live
                      </span>
                    </div>
                    <h3 className="text-2xl sm:text-3xl font-heading font-bold text-white tracking-tight">
                      Compiler-Gated React + Vite Engine
                    </h3>
                    <p className="mt-3 text-sm sm:text-[15px] text-neutral-400 leading-relaxed">
                      Generates modular TypeScript & Tailwind apps verified by a live <code>tsc --noEmit</code> + Vite compiler gate and a 4-turn multi-file Repair Agent before preview boot.
                    </p>
                  </div>
                  <div className="relative z-10 mt-8 grid grid-cols-3 gap-2.5 font-mono text-[11px]">
                    {['tsc --noEmit', 'Vite Bundle', '4-Turn Repair'].map((f) => (
                      <div key={f} className="rounded-2xl border border-white/[0.07] bg-white/[0.03] px-3 py-2.5 text-cyan-300 text-center">
                        {f}
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {/* Card 2: Playwright Visual QA Critic (Staggered) */}
              <div
                style={{ '--mx': '50%', '--my': '0%' } as React.CSSProperties}
                className="spotlight-bento-card md:mt-12 group relative rounded-[28px] p-px bg-white/[0.08] overflow-hidden"
              >
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-300"
                  style={{
                    background:
                      'radial-gradient(600px circle at var(--mx) var(--my), rgba(99,102,241,0.35), transparent 40%)',
                  }}
                />
                <div className="relative h-full rounded-[27px] bg-[#0D111C] p-7 sm:p-9 flex flex-col justify-between overflow-hidden">
                  <div
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-300"
                    style={{
                      background:
                        'radial-gradient(760px circle at var(--mx) var(--my), rgba(34,211,238,0.11), transparent 45%)',
                    }}
                  />
                  <div className="relative z-10">
                    <div className="flex items-center justify-between mb-6">
                      <span className="inline-flex items-center justify-center size-11 rounded-2xl bg-cyan-500/15 border border-cyan-400/25 text-cyan-300">
                        <ScanEye className="size-5" />
                      </span>
                      <span className="rounded-full bg-cyan-500/10 border border-cyan-400/25 px-2.5 py-1 text-[10px] font-mono text-cyan-300 uppercase">
                        Auto-Repair
                      </span>
                    </div>
                    <h3 className="text-2xl sm:text-3xl font-heading font-bold text-white tracking-tight">
                      Playwright Visual QA Critic
                    </h3>
                    <p className="mt-3 text-sm sm:text-[15px] text-neutral-400 leading-relaxed">
                      Renders every generated app in headless Chromium to detect WCAG contrast defects, broken images, harsh borders, and mobile overflow — then self-heals automatically.
                    </p>
                  </div>
                  <div className="relative z-10 mt-8 rounded-2xl border border-white/[0.07] bg-[#080B13] p-4 space-y-2 text-xs font-mono">
                    <div className="flex justify-between text-emerald-300">
                      <span>✓ Pixel Contrast Audit</span>
                      <span>7.4:1</span>
                    </div>
                    <div className="flex justify-between text-emerald-300">
                      <span>✓ Mobile 390px Overflow</span>
                      <span>0px</span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Card 3: Seamless Light/Dark Theme Engine (Interactive!) */}
              <div
                style={{ '--mx': '50%', '--my': '0%' } as React.CSSProperties}
                className="spotlight-bento-card group relative rounded-[28px] p-px bg-white/[0.08] overflow-hidden"
              >
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-300"
                  style={{
                    background:
                      'radial-gradient(600px circle at var(--mx) var(--my), rgba(167,139,250,0.35), transparent 40%)',
                  }}
                />
                <div className="relative h-full rounded-[27px] bg-[#0D111C] p-7 sm:p-9 flex flex-col justify-between overflow-hidden">
                  <div className="relative z-10">
                    <div className="flex items-center justify-between mb-6">
                      <span className="inline-flex items-center justify-center size-11 rounded-2xl bg-violet-500/15 border border-violet-400/25 text-violet-300">
                        <Palette className="size-5" />
                      </span>
                      <button
                        type="button"
                        onClick={() => setThemeCardLight((v) => !v)}
                        className="inline-flex items-center gap-1.5 rounded-full border border-white/[0.12] bg-white/[0.05] hover:bg-white/[0.1] px-3 py-1 text-[11px] font-medium text-neutral-200 cursor-pointer"
                      >
                        {themeCardLight ? <Moon className="size-3 text-indigo-400" /> : <Sun className="size-3 text-amber-300" />}
                        <span>{themeCardLight ? 'Switch Dark' : 'Switch Light'}</span>
                      </button>
                    </div>
                    <h3 className="text-2xl sm:text-3xl font-heading font-bold text-white tracking-tight">
                      Seamless Theme Engine
                    </h3>
                    <p className="mt-3 text-sm sm:text-[15px] text-neutral-400 leading-relaxed">
                      Swap full apps between crisp light and dark palettes with 2-step frozen CSS calibration and zero leftover dark/light residue.
                    </p>
                  </div>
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
                </div>
              </div>

              {/* Card 4: Non-Destructive Version History (Interactive, Staggered) */}
              <div
                style={{ '--mx': '50%', '--my': '0%' } as React.CSSProperties}
                className="spotlight-bento-card md:mt-12 group relative rounded-[28px] p-px bg-white/[0.08] overflow-hidden"
              >
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-300"
                  style={{
                    background:
                      'radial-gradient(600px circle at var(--mx) var(--my), rgba(34,211,238,0.35), transparent 40%)',
                  }}
                />
                <div className="relative h-full rounded-[27px] bg-[#0D111C] p-7 sm:p-9 flex flex-col justify-between overflow-hidden">
                  <div className="relative z-10">
                    <div className="flex items-center justify-between mb-6">
                      <span className="inline-flex items-center justify-center size-11 rounded-2xl bg-blue-500/15 border border-blue-400/25 text-blue-300">
                        <History className="size-5" />
                      </span>
                      <span className="rounded-full bg-white/[0.05] border border-white/[0.1] px-2.5 py-1 text-[10px] font-mono text-cyan-300">
                        $0 Restore
                      </span>
                    </div>
                    <h3 className="text-2xl sm:text-3xl font-heading font-bold text-white tracking-tight">
                      Version History, Undo & Edit-Resend
                    </h3>
                    <p className="mt-3 text-sm sm:text-[15px] text-neutral-400 leading-relaxed">
                      Preview any past turn, restore older versions instantaneously at zero LLM cost, or edit and resend earlier prompts while reverted history stays 1-click restorable.
                    </p>
                  </div>
                  <div className="relative z-10 mt-8 rounded-2xl border border-white/[0.07] bg-[#080B13] p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        {([1, 2, 3] as const).map((v) => (
                          <button
                            key={v}
                            type="button"
                            onClick={() => setActiveVersionDemo(v)}
                            className={cn(
                              'inline-flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-mono border cursor-pointer transition-all',
                              activeVersionDemo === v
                                ? 'bg-gradient-to-r from-indigo-500/25 to-cyan-500/25 border-cyan-400/40 text-white'
                                : 'bg-white/[0.03] border-white/[0.07] text-neutral-400 hover:text-white'
                            )}
                          >
                            <Layers className="size-3" />
                            v{v}
                          </button>
                        ))}
                      </div>
                      <button
                        type="button"
                        onClick={() => setActiveVersionDemo((p) => (p === 1 ? 3 : ((p - 1) as 1 | 2)))}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-white/[0.09] bg-white/[0.04] hover:bg-white/[0.09] px-3 py-1.5 text-[11px] text-neutral-200 cursor-pointer"
                      >
                        <RotateCcw className="size-3 text-cyan-400" />
                        Restore
                      </button>
                    </div>
                    <p className="mt-3 font-mono text-[11px] text-neutral-400">
                      {activeVersionDemo === 1 && 'v1 — Initial multi-route layout & scaffold'}
                      {activeVersionDemo === 2 && 'v2 — Added revenue cohorts & filters'}
                      {activeVersionDemo === 3 && 'v3 — Light/dark switch + Playwright QA pass'}
                    </p>
                  </div>
                </div>
              </div>

              {/* Card 5: Plan/Build Modes + Whisper Voice */}
              <div
                style={{ '--mx': '50%', '--my': '0%' } as React.CSSProperties}
                className="spotlight-bento-card group relative rounded-[28px] p-px bg-white/[0.08] overflow-hidden"
              >
                <div className="relative h-full rounded-[27px] bg-[#0D111C] p-7 sm:p-9 flex flex-col justify-between">
                  <div>
                    <div className="inline-flex items-center justify-center size-11 rounded-2xl bg-cyan-500/15 border border-cyan-400/25 text-cyan-300 mb-6">
                      <Mic className="size-5" />
                    </div>
                    <h3 className="text-2xl sm:text-3xl font-heading font-bold text-white tracking-tight">
                      Plan / Build Modes & Voice Input
                    </h3>
                    <p className="mt-3 text-sm sm:text-[15px] text-neutral-400 leading-relaxed">
                      Use guided Plan Mode for interactive clarifying questions before generation, switch to instant Build Mode anytime, or dictate prompts hands-free with Whisper transcription.
                    </p>
                  </div>
                </div>
              </div>

              {/* Card 6: Docs, Collections, Images & Isolated Auth (Staggered) */}
              <div
                style={{ '--mx': '50%', '--my': '0%' } as React.CSSProperties}
                className="spotlight-bento-card md:mt-12 group relative rounded-[28px] p-px bg-white/[0.08] overflow-hidden"
              >
                <div className="relative h-full rounded-[27px] bg-[#0D111C] p-7 sm:p-9 flex flex-col justify-between">
                  <div>
                    <div className="flex items-center gap-3 mb-6">
                      <span className="inline-flex items-center justify-center size-11 rounded-2xl bg-indigo-500/15 border border-indigo-400/25 text-indigo-300">
                        <FileUp className="size-5" />
                      </span>
                      <span className="inline-flex items-center justify-center size-11 rounded-2xl bg-violet-500/15 border border-violet-400/25 text-violet-300">
                        <Lock className="size-5" />
                      </span>
                    </div>
                    <h3 className="text-2xl sm:text-3xl font-heading font-bold text-white tracking-tight">
                      Docs, Images & Private Workspaces
                    </h3>
                    <p className="mt-3 text-sm sm:text-[15px] text-neutral-400 leading-relaxed">
                      Upload PRDs, PDFs, and UI reference screenshots into organized collections — with passwordless Magic Link, Google, and GitHub sign-in keeping every user&apos;s workspace strictly isolated.
                    </p>
                  </div>
                </div>
              </div>

              {/* Card 7: AI Visual Assets & Bespoke Geometric SVG Brand Marks */}
              <div
                style={{ '--mx': '50%', '--my': '0%' } as React.CSSProperties}
                className="spotlight-bento-card group relative rounded-[28px] p-px bg-white/[0.08] overflow-hidden"
              >
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-300"
                  style={{
                    background:
                      'radial-gradient(600px circle at var(--mx) var(--my), rgba(249,115,22,0.32), transparent 40%)',
                  }}
                />
                <div className="relative h-full rounded-[27px] bg-[#0D111C] p-7 sm:p-9 flex flex-col justify-between overflow-hidden">
                  <div className="relative z-10">
                    <div className="flex items-center justify-between mb-6">
                      <span className="inline-flex items-center justify-center size-11 rounded-2xl bg-amber-500/15 border border-amber-400/25 text-amber-300">
                        <ImageIcon className="size-5" />
                      </span>
                      <span className="rounded-full bg-amber-500/10 border border-amber-400/25 px-2.5 py-1 text-[10px] font-mono text-amber-300 uppercase">
                        Auto-Hosted
                      </span>
                    </div>
                    <h3 className="text-2xl sm:text-3xl font-heading font-bold text-white tracking-tight">
                      AI Visual Assets &amp; Bespoke SVG Marks
                    </h3>
                    <p className="mt-3 text-sm sm:text-[15px] text-neutral-400 leading-relaxed">
                      Concurrently crafts geometric SVG brand logos, art-directed hero &amp; product photography, and 4 studio portrait avatars hosted on permanent CDN — with a broken-URL shield so zero blank images ship.
                    </p>
                  </div>
                  <div className="relative z-10 mt-8 grid grid-cols-3 gap-2.5 font-mono text-[11px]">
                    {['Bespoke SVG', 'Editorial AI', '4× Avatars'].map((tag) => (
                      <div key={tag} className="rounded-2xl border border-white/[0.07] bg-white/[0.03] px-3 py-2.5 text-amber-200 text-center">
                        {tag}
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {/* Card 8: Scroll Choreography & URL Motion Inspector (Staggered) */}
              <div
                style={{ '--mx': '50%', '--my': '0%' } as React.CSSProperties}
                className="spotlight-bento-card md:mt-12 group relative rounded-[28px] p-px bg-white/[0.08] overflow-hidden"
              >
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-300"
                  style={{
                    background:
                      'radial-gradient(600px circle at var(--mx) var(--my), rgba(16,185,129,0.32), transparent 40%)',
                  }}
                />
                <div className="relative h-full rounded-[27px] bg-[#0D111C] p-7 sm:p-9 flex flex-col justify-between overflow-hidden">
                  <div className="relative z-10">
                    <div className="flex items-center justify-between mb-6">
                      <span className="inline-flex items-center justify-center size-11 rounded-2xl bg-emerald-500/15 border border-emerald-400/25 text-emerald-300">
                        <Sparkles className="size-5" />
                      </span>
                      <span className="rounded-full bg-emerald-500/10 border border-emerald-400/25 px-2.5 py-1 text-[10px] font-mono text-emerald-300 uppercase">
                        GSAP + Lenis
                      </span>
                    </div>
                    <h3 className="text-2xl sm:text-3xl font-heading font-bold text-white tracking-tight">
                      Scroll Choreography &amp; URL Motion Inspector
                    </h3>
                    <p className="mt-3 text-sm sm:text-[15px] text-neutral-400 leading-relaxed">
                      Paste any public webpage URL to extract live DOM tokens, a 12-stop scroll scan, and a typed MotionIR — compiled onto GSAP ScrollTrigger + Lenis primitives and verified across 0% → 50% → 100% sweeps.
                    </p>
                  </div>
                  <div className="relative z-10 mt-8 rounded-2xl border border-white/[0.07] bg-[#080B13] p-4 space-y-2 text-xs font-mono">
                    <div className="flex justify-between text-emerald-300">
                      <span>✓ MotionIR Stage Sweep</span>
                      <span>0% → 50% → 100%</span>
                    </div>
                    <div className="flex justify-between text-cyan-300">
                      <span>✓ Smooth Scroll Runtime</span>
                      <span>Lenis + GSAP</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* ── SECTION 5: UPCOMING ROADMAP — Second Char Reveal + Staggered Scale Pop-In ── */}
        <section id="upcoming" className="relative bg-[#0B0F1A] py-28 sm:py-36 px-6 border-t border-white/[0.07]">
          <div className="mx-auto max-w-6xl">
            {/* Second Outcrowd Scrubbed Character Manifesto */}
            <div className="manifesto-2 max-w-4xl mb-16 sm:mb-24">
              <div className="inline-flex items-center gap-2 rounded-full border border-violet-400/30 bg-violet-500/12 px-3.5 py-1 text-[11px] font-mono uppercase tracking-[0.18em] text-violet-300 mb-5">
                <Wand2 className="size-3.5 text-cyan-300" />
                Upcoming Roadmap
              </div>
              <h2 className="text-3xl sm:text-5xl lg:text-[52px] font-heading font-semibold tracking-[-0.03em] leading-[1.14] text-white">
                <ScrubText
                  charClass="scrub-char-2"
                  text="Built for solo builders today. Expanding next into multiplayer collaboration, universal exports, MCP, canvas comments, and one-click publishing."
                />
              </h2>
            </div>

            {/* Staggered Scale-In Roadmap Cards (scale 0.62 -> 1.0 scrubbed 1:1) */}
            <div className="roadmap-grid grid grid-cols-1 lg:grid-cols-12 gap-6">
              {/* Upcoming 1: Real-Time Collaborators */}
              <div className="roadmap-scale-card lg:col-span-6 rounded-[28px] border border-dashed border-white/[0.14] bg-[#090D16]/90 p-7 sm:p-9 flex flex-col justify-between shadow-2xl">
                <div>
                  <div className="flex items-center justify-between mb-5">
                    <span className="inline-flex items-center justify-center size-11 rounded-2xl bg-violet-500/15 border border-violet-400/30 text-violet-300">
                      <Users className="size-5" />
                    </span>
                    <span className="rounded-full bg-violet-500/15 border border-violet-400/30 px-3 py-1 text-[10px] font-mono uppercase tracking-wider text-violet-200">
                      Coming Soon
                    </span>
                  </div>
                  <h3 className="text-2xl font-heading font-bold text-white tracking-tight">
                    Real-Time Collaborators
                  </h3>
                  <p className="mt-2.5 text-sm text-neutral-400 leading-relaxed">
                    Invite teammates by email or share link with Owner, Editor, and Viewer roles, live presence avatars, and synchronized prompt turns.
                  </p>
                </div>
                <div className="mt-6 rounded-2xl border border-white/[0.07] bg-[#0D121F] p-4 flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <div className="flex -space-x-2">
                      {[
                        ['S', 'from-indigo-500 to-blue-500'],
                        ['M', 'from-cyan-400 to-teal-500'],
                        ['A', 'from-violet-500 to-fuchsia-500'],
                      ].map(([init, grad]) => (
                        <span
                          key={init}
                          className={cn(
                            'size-7 rounded-full flex items-center justify-center text-[11px] font-bold text-white ring-2 ring-[#0D121F] bg-gradient-to-br',
                            grad
                          )}
                        >
                          {init}
                        </span>
                      ))}
                    </div>
                    <span className="text-xs text-neutral-300">3 collaborators active</span>
                  </div>
                  <span className="font-mono text-[10px] text-cyan-300">Invite Link</span>
                </div>
              </div>

              {/* Upcoming 2: Universal Export (Standalone HTML, PNG, Whole Project) */}
              <div className="roadmap-scale-card lg:col-span-6 rounded-[28px] border border-dashed border-white/[0.14] bg-[#090D16]/90 p-7 sm:p-9 flex flex-col justify-between shadow-2xl">
                <div>
                  <div className="flex items-center justify-between mb-5">
                    <span className="inline-flex items-center justify-center size-11 rounded-2xl bg-cyan-500/15 border border-cyan-400/30 text-cyan-300">
                      <Download className="size-5" />
                    </span>
                    <span className="rounded-full bg-cyan-500/15 border border-cyan-400/30 px-3 py-1 text-[10px] font-mono uppercase tracking-wider text-cyan-200">
                      Coming Soon
                    </span>
                  </div>
                  <h3 className="text-2xl font-heading font-bold text-white tracking-tight">
                    Export: Standalone HTML, PNG & Whole Project
                  </h3>
                  <p className="mt-2.5 text-sm text-neutral-400 leading-relaxed">
                    Download your work in any format with zero lock-in — inspect each upcoming target:
                  </p>
                  <div className="mt-4 flex flex-wrap gap-2">
                    {(['html', 'png', 'zip'] as ExportFormat[]).map((fmt) => (
                      <button
                        key={fmt}
                        type="button"
                        onClick={() => setSelectedExport(fmt)}
                        className={cn(
                          'rounded-xl px-3 py-1.5 text-xs font-medium border transition-all cursor-pointer',
                          selectedExport === fmt
                            ? 'bg-gradient-to-r from-indigo-500/25 to-cyan-500/25 border-cyan-400/45 text-white'
                            : 'bg-white/[0.03] border-white/[0.08] text-neutral-400 hover:text-white'
                        )}
                      >
                        {EXPORT_FORMATS[fmt].label}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="mt-5 rounded-2xl border border-white/[0.07] bg-[#0D121F] p-4 flex items-start gap-3">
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
              </div>

              {/* Upcoming 3: MCP */}
              <div className="roadmap-scale-card lg:col-span-4 rounded-[28px] border border-dashed border-white/[0.14] bg-[#090D16]/90 p-7 flex flex-col justify-between shadow-xl">
                <div>
                  <div className="flex items-center justify-between mb-5">
                    <span className="inline-flex items-center justify-center size-10 rounded-2xl bg-indigo-500/15 border border-indigo-400/30 text-indigo-300">
                      <Plug className="size-4.5" />
                    </span>
                    <span className="rounded-full bg-white/[0.05] border border-white/[0.09] px-2.5 py-0.5 text-[10px] font-mono text-indigo-300 uppercase">
                      Upcoming
                    </span>
                  </div>
                  <h3 className="text-xl font-heading font-bold text-white">MCP Integration</h3>
                  <p className="mt-2 text-xs sm:text-sm text-neutral-400 leading-relaxed">
                    Connect Model Context Protocol servers to bring live design systems, schemas, and internal tools directly into ForgeUI generation.
                  </p>
                </div>
                <div className="mt-6 rounded-xl border border-white/[0.06] bg-[#0D121F] px-3 py-2 font-mono text-[11px] text-indigo-300">
                  mcp://design-tokens · ready
                </div>
              </div>

              {/* Upcoming 4: Comment on UI */}
              <div className="roadmap-scale-card lg:col-span-4 rounded-[28px] border border-dashed border-white/[0.14] bg-[#090D16]/90 p-7 flex flex-col justify-between shadow-xl">
                <div>
                  <div className="flex items-center justify-between mb-5">
                    <span className="inline-flex items-center justify-center size-10 rounded-2xl bg-cyan-500/15 border border-cyan-400/30 text-cyan-300">
                      <MessageSquarePlus className="size-4.5" />
                    </span>
                    <span className="rounded-full bg-white/[0.05] border border-white/[0.09] px-2.5 py-0.5 text-[10px] font-mono text-cyan-300 uppercase">
                      Upcoming
                    </span>
                  </div>
                  <h3 className="text-xl font-heading font-bold text-white">Comment on UI</h3>
                  <p className="mt-2 text-xs sm:text-sm text-neutral-400 leading-relaxed">
                    Pin threaded feedback directly onto any component or pixel in the live preview — and turn comments into instant visual edits.
                  </p>
                </div>
                <div className="mt-6 rounded-xl border border-white/[0.06] bg-[#0D121F] px-3 py-2 text-[11px] text-neutral-300 flex items-center gap-2">
                  <span className="size-2 rounded-full bg-amber-400 shrink-0" />
                  <span className="truncate">&ldquo;Shift this KPI card to cyan&rdquo;</span>
                </div>
              </div>

              {/* Upcoming 5: Publish */}
              <div className="roadmap-scale-card lg:col-span-4 rounded-[28px] border border-dashed border-white/[0.14] bg-[#090D16]/90 p-7 flex flex-col justify-between shadow-xl">
                <div>
                  <div className="flex items-center justify-between mb-5">
                    <span className="inline-flex items-center justify-center size-10 rounded-2xl bg-emerald-500/15 border border-emerald-400/30 text-emerald-300">
                      <Globe className="size-4.5" />
                    </span>
                    <span className="rounded-full bg-white/[0.05] border border-white/[0.09] px-2.5 py-0.5 text-[10px] font-mono text-emerald-300 uppercase">
                      Upcoming
                    </span>
                  </div>
                  <h3 className="text-xl font-heading font-bold text-white">One-Click Publish</h3>
                  <p className="mt-2 text-xs sm:text-sm text-neutral-400 leading-relaxed">
                    Deploy any verified prototype to a live public URL straight from the preview toolbar for instant stakeholder demos.
                  </p>
                </div>
                <div className="mt-6 rounded-xl border border-white/[0.06] bg-[#0D121F] px-3 py-2 font-mono text-[11px] text-emerald-300 truncate">
                  https://atlas.forgeui.app
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* ── SECTION 6: Outcrowd Final CTA Card ("Forge with us") + Rising Gradient Curtain ── */}
        <section className="relative bg-[#080A10] py-24 sm:py-32 px-6">
          <div className="cta-finale-card relative mx-auto max-w-6xl overflow-hidden rounded-[32px] border border-white/[0.11] bg-[#0C101B] px-8 py-20 sm:px-16 sm:py-28 text-center shadow-[0_32px_100px_rgba(0,0,0,0.7)]">
            {/* GSAP Scrubbed Rising Gradient Curtain (Outcrowd cta-scroll) */}
            <div
              aria-hidden="true"
              className="cta-rising-gradient pointer-events-none absolute inset-0"
              style={{
                background:
                  'radial-gradient(80% 70% at 50% 100%, rgba(99,102,241,0.42), rgba(79,124,246,0.22) 45%, rgba(34,211,238,0.16) 72%, transparent 95%)',
              }}
            />

            <div className="relative z-10 flex flex-col items-center">
              <div className="mb-7 inline-flex items-center justify-center size-16 rounded-2xl bg-white/[0.05] border border-white/[0.12] shadow-[0_0_40px_rgba(79,124,246,0.3)]">
                <ForgeLogo size={38} glow={true} />
              </div>

              <h2 className="text-5xl sm:text-7xl lg:text-[96px] font-heading font-extrabold tracking-[-0.045em] leading-[1.0] text-white">
                Forge{' '}
                <span className="inline-block italic font-semibold bg-gradient-to-r from-[#818CF8] via-[#4F7CF6] to-[#22D3EE] bg-clip-text text-transparent pr-[0.14em] pb-[0.04em]">
                  with us
                </span>
              </h2>

              <p className="mt-5 max-w-xl text-sm sm:text-base text-neutral-300/85 leading-relaxed">
                Start building in ForgeUI Beta today — sign in with Google, GitHub, or a one-click email magic link and watch your next interface compile itself.
              </p>

              <Link
                href={primaryHref}
                className="group mt-9 inline-flex items-center gap-2.5 rounded-2xl px-8 py-4 text-sm sm:text-base font-semibold text-white bg-gradient-to-r from-[#6366F1] via-[#4F7CF6] to-[#22D3EE] shadow-[0_14px_45px_rgba(79,124,246,0.45),inset_0_1px_0_rgba(255,255,255,0.3)] hover:brightness-110 transition-all"
              >
                <span>{isAuthenticated ? 'Open Studio Workspace' : 'Launch ForgeUI Beta'}</span>
                <ArrowRight className="size-4.5 transition-transform duration-300 group-hover:translate-x-1" />
              </Link>
            </div>
          </div>
        </section>
      </main>

      {/* ── Minimal Studio Footer ── */}
      <footer className="relative z-10 border-t border-white/[0.07] bg-[#06080D] px-6 py-10">
        <div className="mx-auto max-w-6xl flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <ForgeBrand size={22} />
            <span className="rounded-md bg-white/[0.05] border border-white/[0.08] px-2 py-0.5 text-[10px] font-mono text-cyan-300 uppercase">
              Public Beta
            </span>
          </div>
          <div className="flex items-center gap-6 text-xs text-neutral-400">
            <a href="#features" className="hover:text-white transition-colors">
              Live Features
            </a>
            <a href="#pipeline" className="hover:text-white transition-colors">
              Pipeline
            </a>
            <a href="#upcoming" className="hover:text-white transition-colors">
              Upcoming
            </a>
            <Link href={primaryHref} className="text-cyan-300 hover:text-cyan-200 font-medium transition-colors">
              {isAuthenticated ? 'Studio' : 'Sign in'}
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
