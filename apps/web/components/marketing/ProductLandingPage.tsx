'use client';

import * as React from 'react';
import Link from 'next/link';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { useGSAP } from '@gsap/react';
import Lenis from 'lenis';
import { ArrowRight } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { ForgeBrand, ForgeLogo } from '@/components/ui/forge-logo';
import { LiveBetaBentoSection } from '@/components/marketing/LiveBetaBentoSection';
import { OutcrowdNavbar } from '@/components/marketing/OutcrowdNavbar';
import {
  OutcrowdHero,
  OutcrowdOrbitalPipeline,
} from '@/components/marketing/OutcrowdPinnedStages';
import { RoadmapSection } from '@/components/marketing/RoadmapSection';
import { ScrubText } from '@/components/marketing/ScrubText';
import {
  FANNING_STATS,
  FOOTER_ANCHOR_LINKS,
} from '@/components/marketing/marketingData';
import { cn } from 'cn';

gsap.registerPlugin(ScrollTrigger, useGSAP);

interface ProductLandingPageProps {
  isAuthenticated: boolean;
}

export function ProductLandingPage({ isAuthenticated }: ProductLandingPageProps) {
  const rootRef = React.useRef<HTMLDivElement>(null);
  const primaryHref = isAuthenticated ? '/studio' : '/login?next=/studio';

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

  useGSAP(
    () => {
      const mm = gsap.matchMedia();

      mm.add('(prefers-reduced-motion: no-preference)', () => {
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

        [
          { selector: '.fan-card-left', xPercent: -34, rotate: -14 },
          { selector: '.fan-card-right', xPercent: 34, rotate: 14 },
        ].forEach(({ selector, xPercent, rotate }) => {
          gsap.utils.toArray<HTMLElement>(selector).forEach((card) => {
            gsap.fromTo(
              card,
              { xPercent, rotate, opacity: 0.25 },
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
        });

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

  return (
    <div
      ref={rootRef}
      className="relative min-h-screen w-full bg-[#080A10] text-[#F8FAFC] overflow-x-clip selection:bg-indigo-500/30 selection:text-indigo-200"
    >
      <OutcrowdNavbar isAuthenticated={isAuthenticated} />

      <main className="relative z-10">
        <OutcrowdHero isAuthenticated={isAuthenticated} />

        {/* ── SECTION 2: Scrubbed Manifesto + 4 Angled Fanning Cards ── */}
        <section className="relative z-20 bg-[#080A10] py-28 sm:py-36 px-6 overflow-x-clip border-t border-white/[0.06]">
          <div className="mx-auto max-w-6xl">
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

        <OutcrowdOrbitalPipeline />
        <LiveBetaBentoSection />
        <RoadmapSection />

        {/* ── SECTION 6: Final CTA Card + Rising Gradient Curtain ── */}
        <section className="relative bg-[#080A10] py-24 sm:py-32 px-6">
          <div className="cta-finale-card relative mx-auto max-w-6xl overflow-hidden rounded-[32px] border border-white/[0.11] bg-[#0C101B] px-8 py-20 sm:px-16 sm:py-28 text-center shadow-[0_32px_100px_rgba(0,0,0,0.7)]">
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

      <footer className="relative z-10 border-t border-white/[0.07] bg-[#06080D] px-6 py-10">
        <div className="mx-auto max-w-6xl flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <ForgeBrand size={22} />
            <Badge
              variant="outline"
              className="h-auto rounded-md bg-white/[0.05] border-white/[0.08] px-2 py-0.5 text-[10px] font-mono text-cyan-300 uppercase"
            >
              Public Beta
            </Badge>
          </div>
          <div className="flex items-center gap-6 text-xs text-neutral-400">
            {FOOTER_ANCHOR_LINKS.map((item) => (
              <a key={item.href} href={item.href} className="hover:text-white transition-colors">
                {item.label}
              </a>
            ))}
            <Link href={primaryHref} className="text-cyan-300 hover:text-cyan-200 font-medium transition-colors">
              {isAuthenticated ? 'Studio' : 'Sign in'}
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
