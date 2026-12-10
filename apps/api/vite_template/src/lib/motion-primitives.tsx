import React, { useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import Lenis from 'lenis';

if (typeof window !== 'undefined') {
  gsap.registerPlugin(ScrollTrigger);
}

function prefersReducedMotion(): boolean {
  if (typeof window === 'undefined' || !window.matchMedia) return false;
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

function extractPlainText(node: React.ReactNode): string {
  if (node == null || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(extractPlainText).join(' ');
  if (React.isValidElement<{ children?: React.ReactNode }>(node)) {
    return extractPlainText(node.props?.children);
  }
  return '';
}

function renderSafeNode(value: unknown): React.ReactNode {
  if (value == null || typeof value === 'boolean') return null;
  if (React.isValidElement(value) || typeof value === 'string' || typeof value === 'number') {
    return value;
  }
  if (Array.isArray(value)) {
    return value.map((item, idx) => <React.Fragment key={idx}>{renderSafeNode(item)}</React.Fragment>);
  }
  if (typeof value === 'object') {
    const obj = value as Record<string, unknown>;
    const eyebrow = obj.eyebrow || obj.badge || obj.kicker;
    const headline = obj.headline || obj.title || obj.heading || obj.name || obj.label;
    const subcopy = obj.subcopy || obj.subtitle || obj.description || obj.copy || obj.text;
    if (eyebrow || headline || subcopy) {
      return (
        <div className="space-y-3">
          {eyebrow ? (
            <p className="text-xs font-mono uppercase tracking-[0.2em] opacity-70">{renderSafeNode(eyebrow)}</p>
          ) : null}
          {headline ? (
            <h2 className="text-4xl sm:text-5xl md:text-6xl font-bold tracking-tight leading-[1.08]">
              {renderSafeNode(headline)}
            </h2>
          ) : null}
          {subcopy ? (
            <p className="text-base sm:text-lg opacity-75 max-w-2xl mx-auto leading-relaxed">
              {renderSafeNode(subcopy)}
            </p>
          ) : null}
        </div>
      );
    }
    return null;
  }
  return null;
}

function renderActionOrLinkNode(item: unknown, idx: number, isAction: boolean): React.ReactNode {
  if (item == null || typeof item === 'boolean') return null;
  if (React.isValidElement(item) || typeof item === 'string' || typeof item === 'number') {
    return <React.Fragment key={idx}>{item}</React.Fragment>;
  }
  if (typeof item === 'object') {
    const obj = item as {
      label?: string;
      text?: string;
      title?: string;
      href?: string;
      onClick?: () => void;
      variant?: string;
      primary?: boolean;
    };
    const label = obj.label || obj.text || obj.title || '';
    if (!label) return null;
    const isPrimary = obj.primary || obj.variant === 'primary' || obj.variant === 'cta';
    const cls = isAction
      ? isPrimary
        ? 'px-4 py-1.5 rounded-full bg-primary text-primary-foreground text-xs sm:text-sm font-medium hover:opacity-90 transition cursor-pointer'
        : 'px-3.5 py-1.5 rounded-full border border-current/20 text-xs sm:text-sm font-medium hover:bg-current/10 transition cursor-pointer'
      : 'text-sm opacity-80 hover:opacity-100 transition cursor-pointer';
    if (obj.href && !obj.href.startsWith('#')) {
      return (
        <a key={idx} href={obj.href} className={cls}>
          {label}
        </a>
      );
    }
    return (
      <button
        key={idx}
        type="button"
        onClick={() => {
          if (typeof obj.onClick === 'function') {
            obj.onClick();
          } else if (obj.href && obj.href.startsWith('#')) {
            document.getElementById(obj.href.slice(1))?.scrollIntoView({ behavior: 'smooth' });
          }
        }}
        className={cls}
      >
        {label}
      </button>
    );
  }
  return null;
}

function renderSlotList(slot: unknown, isAction: boolean): React.ReactNode {
  if (slot == null || typeof slot === 'boolean') return null;
  if (Array.isArray(slot)) {
    return slot.map((item, idx) => renderActionOrLinkNode(item, idx, isAction));
  }
  if (React.isValidElement(slot) || typeof slot === 'string' || typeof slot === 'number') {
    return slot;
  }
  return renderActionOrLinkNode(slot, 0, isAction);
}

/* ============================================================================
 * 1. SmoothScrollProvider — Lenis Momentum Scroll synced to GSAP ScrollTrigger
 * ============================================================================ */
export interface SmoothScrollProviderProps {
  children?: React.ReactNode;
  lerp?: number;
  wheelMultiplier?: number;
  enabled?: boolean;
  className?: string;
}

export function SmoothScrollProvider({
  children,
  lerp = 0.09,
  wheelMultiplier = 0.8,
  enabled = true,
  className = '',
}: SmoothScrollProviderProps) {
  useEffect(() => {
    if (!enabled || prefersReducedMotion()) return;

    const lenis = new Lenis({
      lerp,
      wheelMultiplier,
      smoothWheel: true,
    });

    const onScroll = () => ScrollTrigger.update();
    lenis.on('scroll', onScroll);

    const tick = (time: number) => {
      lenis.raf(time * 1000);
    };
    gsap.ticker.add(tick);
    gsap.ticker.lagSmoothing(0);

    const refreshTimer = window.setTimeout(() => ScrollTrigger.refresh(), 120);

    return () => {
      window.clearTimeout(refreshTimer);
      gsap.ticker.remove(tick);
      lenis.off('scroll', onScroll);
      lenis.destroy();
    };
  }, [enabled, lerp, wheelMultiplier]);

  return (
    <div data-smooth-scroll={enabled ? 'lenis' : 'native'} className={`overflow-x-clip ${className}`}>
      {children}
    </div>
  );
}

/* ============================================================================
 * 2. MorphingPillNav — Full-width header -> Compact Floating Glass Pill
 * ============================================================================ */
export interface MorphingPillNavProps {
  brand?: React.ReactNode;
  logo?: React.ReactNode;
  links?: React.ReactNode | unknown[];
  navItems?: React.ReactNode | unknown[];
  actions?: React.ReactNode | unknown[];
  children?: React.ReactNode;
  thresholdPx?: number;
  dark?: boolean;
  className?: string;
  pattern?: string;
}

export function MorphingPillNav({
  brand,
  logo,
  links,
  navItems,
  actions,
  children,
  thresholdPx = 90,
  dark = true,
  className = '',
}: MorphingPillNavProps) {
  const [compact, setCompact] = useState(false);

  useEffect(() => {
    let lastY = window.scrollY || 0;
    const update = () => {
      const curY = window.scrollY || 0;
      const delta = curY - lastY;
      if (curY <= thresholdPx) {
        setCompact(false);
      } else if (delta > 6) {
        setCompact(true);
      } else if (delta < -10) {
        setCompact(false);
      }
      lastY = curY;
    };
    update();
    window.addEventListener('scroll', update, { passive: true });
    return () => window.removeEventListener('scroll', update);
  }, [thresholdPx]);

  const shellSurface = dark
    ? compact
      ? 'bg-neutral-950/85 border-white/15 text-white shadow-[0_14px_40px_rgba(0,0,0,0.45)] backdrop-blur-xl'
      : 'bg-transparent border-transparent text-white'
    : compact
      ? 'bg-white/90 border-slate-200/90 text-slate-900 shadow-[0_14px_40px_rgba(15,23,42,0.12)] backdrop-blur-xl'
      : 'bg-transparent border-transparent text-slate-900';

  const resolvedBrand = renderSafeNode(brand ?? logo);
  const resolvedLinks = renderSlotList(links ?? navItems, false);
  const resolvedActions = renderSlotList(actions, true);

  return (
    <header
      data-motion-stage="morphing_pill_nav"
      className={`fixed top-0 left-0 right-0 z-50 flex justify-center pointer-events-none transition-all duration-500 ${
        compact ? 'pt-3 px-4' : 'pt-4 px-6'
      } ${className}`}
    >
      <nav
        data-motion-target="true"
        data-compact={compact ? 'true' : 'false'}
        style={{
          transform: compact ? 'translateY(0px) scale(0.985)' : 'translateY(0px) scale(1)',
          borderRadius: compact ? '9999px' : '16px',
        }}
        className={`pointer-events-auto flex items-center justify-between gap-4 border transition-all duration-500 ease-out ${
          compact ? 'w-full max-w-2xl px-4 py-2' : 'w-full max-w-6xl px-5 py-3'
        } ${shellSurface}`}
      >
        {resolvedBrand && <div className="flex items-center gap-2 shrink-0 font-semibold">{resolvedBrand}</div>}
        {resolvedLinks && (
          <div
            className={`hidden md:flex items-center gap-6 text-sm transition-all duration-300 ${
              compact ? 'opacity-90 gap-4' : 'opacity-100'
            }`}
          >
            {resolvedLinks}
          </div>
        )}
        {children}
        {resolvedActions && <div className="flex items-center gap-2 shrink-0">{resolvedActions}</div>}
      </nav>
    </header>
  );
}

/* ============================================================================
 * 3. PinnedHeroStage — Tall Runway + Sticky Expanding Showcase Frame
 * ============================================================================ */
export interface PinnedHeroStageProps {
  header?: React.ReactNode;
  showcase?: React.ReactNode;
  children?: React.ReactNode;
  floatingAccents?: React.ReactNode | boolean;
  runwayVh?: number;
  initialScale?: number;
  scrub?: number;
  className?: string;
  pattern?: string;
}

const HeroRunwayContext = React.createContext<React.RefObject<HTMLElement> | null>(null);

export function PinnedHeroStage({
  header,
  showcase,
  children,
  floatingAccents,
  runwayVh = 220,
  initialScale = 0.86,
  scrub = 0.75,
  className = '',
}: PinnedHeroStageProps) {
  const runwayRef = useRef<HTMLElement>(null);
  const headerRef = useRef<HTMLDivElement>(null);
  const frameRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (prefersReducedMotion() || !runwayRef.current) return;
    const ctx = gsap.context(() => {
      const tl = gsap.timeline({
        scrollTrigger: {
          trigger: runwayRef.current,
          start: 'top top',
          end: 'bottom bottom',
          scrub,
        },
      });

      if (headerRef.current) {
        tl.to(headerRef.current, { y: -96, opacity: 0.2, ease: 'none' }, 0);
      }
      if (frameRef.current) {
        tl.fromTo(
          frameRef.current,
          { scale: initialScale, y: 28, borderRadius: '28px' },
          { scale: 1.06, y: -20, borderRadius: '14px', ease: 'none' },
          0
        );
      }
    }, runwayRef);
    return () => ctx.revert();
  }, [initialScale, scrub]);

  const resolvedHeader = renderSafeNode(header);
  const resolvedShowcase = renderSafeNode(showcase ?? children);
  const resolvedAccents = typeof floatingAccents === 'boolean' ? null : renderSafeNode(floatingAccents);

  return (
    <HeroRunwayContext.Provider value={runwayRef}>
      <section
        ref={runwayRef}
        data-motion-stage="pinned_hero_expand"
        style={{ minHeight: `${Math.max(150, runwayVh)}vh` }}
        className={`relative w-full ${className}`}
      >
        <div className="sticky top-0 min-h-screen flex flex-col items-center justify-center px-4 sm:px-6 pt-24 pb-10">
          {resolvedHeader && (
            <div ref={headerRef} className="w-full max-w-4xl mx-auto text-center relative z-10 will-change-transform">
              {resolvedHeader}
            </div>
          )}
          <div className="relative w-full max-w-6xl mx-auto mt-8">
            <div
              ref={frameRef}
              data-motion-target="true"
              className="relative z-10 w-full origin-center will-change-transform overflow-hidden"
            >
              {resolvedShowcase}
            </div>
            {resolvedAccents && (
              <div className="pointer-events-none absolute inset-0 z-20 overflow-visible">
                {resolvedAccents}
              </div>
            )}
          </div>
        </div>
      </section>
    </HeroRunwayContext.Provider>
  );
}

/* ============================================================================
 * 4. ScrubbedTextReveal — Word-by-Word Scrubbed Kinetic Manifesto
 * ============================================================================ */
export interface ScrubbedTextRevealProps {
  text?: string;
  content?: string;
  words?: string[] | string;
  children?: React.ReactNode;
  eyebrow?: string;
  highlightWords?: string[];
  highlightClassName?: string;
  scrub?: number;
  className?: string;
  textClassName?: string;
  pattern?: string;
}

export function ScrubbedTextReveal({
  text,
  content,
  words: wordsProp,
  children,
  eyebrow,
  highlightWords = [],
  highlightClassName = 'text-cyan-400',
  scrub = 0.65,
  className = '',
  textClassName = 'text-3xl sm:text-5xl md:text-6xl font-semibold tracking-tight leading-[1.12]',
}: ScrubbedTextRevealProps) {
  const sectionRef = useRef<HTMLElement>(null);

  const rawText =
    typeof text === 'string' && text.trim()
      ? text
      : typeof content === 'string' && content.trim()
        ? content
        : Array.isArray(wordsProp)
          ? wordsProp.map((w) => String(w ?? '')).join(' ')
          : typeof wordsProp === 'string' && wordsProp.trim()
            ? wordsProp
            : extractPlainText(children);

  const words = (rawText || '').trim().split(/\s+/).filter(Boolean);
  const highlightSet = new Set(
    (Array.isArray(highlightWords) ? highlightWords : []).map((w) => String(w).toLowerCase())
  );

  useEffect(() => {
    if (prefersReducedMotion() || !sectionRef.current || words.length === 0) return;
    const ctx = gsap.context(() => {
      const spans = sectionRef.current?.querySelectorAll('.forge-scrub-word');
      if (!spans || spans.length === 0) return;
      gsap.fromTo(
        spans,
        { opacity: 0.22, y: 12 },
        {
          opacity: 1,
          y: 0,
          stagger: 0.08,
          ease: 'none',
          scrollTrigger: {
            trigger: sectionRef.current,
            start: 'top 80%',
            end: 'bottom 45%',
            scrub,
          },
        }
      );
    }, sectionRef);
    return () => ctx.revert();
  }, [rawText, scrub, words.length]);

  return (
    <section
      ref={sectionRef}
      data-motion-stage="scrubbed_text_reveal"
      className={`relative w-full py-24 sm:py-36 px-6 ${className}`}
    >
      <div className="max-w-5xl mx-auto">
        {eyebrow && (
          <p className="text-xs font-mono uppercase tracking-[0.22em] opacity-70 mb-6">{eyebrow}</p>
        )}
        <p className={textClassName}>
          {words.map((word, idx) => {
            const clean = word.replace(/[^a-zA-Z0-9-]/g, '').toLowerCase();
            const isHi = highlightSet.has(clean);
            return (
              <span
                key={`${word}-${idx}`}
                data-motion-target={idx === Math.floor(words.length / 2) ? 'true' : undefined}
                className={`forge-scrub-word inline-block mr-[0.28em] will-change-transform ${
                  isHi ? highlightClassName : ''
                }`}
              >
                {word}
              </span>
            );
          })}
        </p>
      </div>
    </section>
  );
}

/* ============================================================================
 * 5. AngledCardFan — Tilted Cards Scrubbing Upright into Clean Alignment
 * ============================================================================ */
export interface AngledCardFanProps {
  children?: React.ReactNode;
  cards?: React.ReactNode[];
  items?: React.ReactNode[];
  tiltDegrees?: number;
  scrub?: number;
  className?: string;
  gridClassName?: string;
  pattern?: string;
}

export function AngledCardFan({
  children,
  cards,
  items: itemsProp,
  tiltDegrees = 11,
  scrub = 0.75,
  className = '',
  gridClassName = 'grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6',
}: AngledCardFanProps) {
  const sectionRef = useRef<HTMLElement>(null);
  const resolvedSource = children ?? cards ?? itemsProp ?? [];
  const items = React.Children.toArray(resolvedSource as React.ReactNode);

  useEffect(() => {
    if (prefersReducedMotion() || !sectionRef.current || items.length === 0) return;
    const ctx = gsap.context(() => {
      const cardEls = sectionRef.current?.querySelectorAll('.forge-fan-card');
      if (!cardEls || cardEls.length === 0) return;

      cardEls.forEach((card, idx) => {
        const dir = idx % 2 === 0 ? -1 : 1;
        const startRot = dir * (tiltDegrees - Math.min(idx, 2) * 1.5);
        const startY = 36 + (idx % 3) * 18;
        gsap.fromTo(
          card,
          { rotate: startRot, y: startY, scale: 0.94, opacity: 0.78 },
          {
            rotate: 0,
            y: 0,
            scale: 1,
            opacity: 1,
            ease: 'none',
            scrollTrigger: {
              trigger: sectionRef.current,
              start: 'top 85%',
              end: 'top 25%',
              scrub,
            },
          }
        );
      });
    }, sectionRef);
    return () => ctx.revert();
  }, [tiltDegrees, scrub, items.length]);

  return (
    <section
      ref={sectionRef}
      data-motion-stage="angled_card_fan"
      className={`relative w-full py-20 px-6 ${className}`}
    >
      <div className={`max-w-6xl mx-auto ${gridClassName}`}>
        {items.map((child, idx) => (
          <div
            key={idx}
            data-motion-target={idx === 0 ? 'true' : undefined}
            className="forge-fan-card will-change-transform"
          >
            {child}
          </div>
        ))}
      </div>
    </section>
  );
}

/* ============================================================================
 * 6. PinnedOrbitalShowcase — Pinned Rotating Orbital Wheel + Active Stage Sync
 * ============================================================================ */
export interface OrbitalStepItem {
  id?: string;
  label?: string;
  title?: string;
  description?: string;
  badge?: string;
}

export interface PinnedOrbitalShowcaseProps {
  eyebrow?: string;
  heading?: React.ReactNode;
  steps?: OrbitalStepItem[];
  items?: OrbitalStepItem[];
  runwayVh?: number;
  scrub?: number;
  accentColor?: string;
  className?: string;
  pattern?: string;
}

export function PinnedOrbitalShowcase({
  eyebrow,
  heading,
  steps: stepsProp,
  items: itemsProp,
  runwayVh = 260,
  scrub = 0.8,
  accentColor = '#22d3ee',
  className = '',
}: PinnedOrbitalShowcaseProps) {
  const runwayRef = useRef<HTMLElement>(null);
  const wheelRef = useRef<HTMLDivElement>(null);
  const steps = Array.isArray(stepsProp) && stepsProp.length > 0
    ? stepsProp
    : Array.isArray(itemsProp)
      ? itemsProp
      : [];
  const [activeIndex, setActiveIndex] = useState(0);

  useEffect(() => {
    if (prefersReducedMotion() || !runwayRef.current || steps.length === 0) return;
    const ctx = gsap.context(() => {
      if (wheelRef.current) {
        gsap.fromTo(
          wheelRef.current,
          { rotate: 0 },
          {
            rotate: 270,
            ease: 'none',
            scrollTrigger: {
              trigger: runwayRef.current,
              start: 'top top',
              end: 'bottom bottom',
              scrub,
              onUpdate: (self) => {
                const idx = Math.min(
                  steps.length - 1,
                  Math.max(0, Math.floor(self.progress * steps.length))
                );
                setActiveIndex(idx);
              },
            },
          }
        );
      }
    }, runwayRef);
    return () => ctx.revert();
  }, [steps.length, scrub]);

  const active = steps[activeIndex] || steps[0];

  return (
    <section
      ref={runwayRef}
      data-motion-stage="pinned_orbital_showcase"
      style={{ minHeight: `${Math.max(180, runwayVh)}vh` }}
      className={`relative w-full ${className}`}
    >
      <div className="sticky top-0 min-h-screen flex items-center px-6 py-20">
        <div className="max-w-6xl mx-auto w-full grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-5 flex flex-col items-center justify-center">
            <div className="relative w-64 h-64 sm:w-80 sm:h-80 flex items-center justify-center">
              <div
                ref={wheelRef}
                data-motion-target="true"
                className="absolute inset-0 rounded-full border border-dashed border-current/25 will-change-transform"
              >
                {steps.map((s, i) => {
                  const angle = (i / Math.max(steps.length, 1)) * Math.PI * 2 - Math.PI / 2;
                  const x = 50 + Math.cos(angle) * 48;
                  const y = 50 + Math.sin(angle) * 48;
                  const isActive = i === activeIndex;
                  return (
                    <span
                      key={s.id || String(i)}
                      style={{
                        left: `${x}%`,
                        top: `${y}%`,
                        backgroundColor: isActive ? accentColor : undefined,
                      }}
                      className={`absolute -translate-x-1/2 -translate-y-1/2 w-4 h-4 rounded-full border-2 border-current/40 transition-transform duration-300 ${
                        isActive ? 'scale-125 shadow-lg' : 'bg-current/15'
                      }`}
                    />
                  );
                })}
              </div>
              <div className="relative z-10 text-center px-6">
                <span className="text-xs font-mono uppercase tracking-widest opacity-60">
                  0{activeIndex + 1} / 0{Math.max(steps.length, 1)}
                </span>
                <p className="text-lg font-semibold mt-1">{active?.label || active?.title || ''}</p>
              </div>
            </div>
          </div>

          <div className="lg:col-span-7 space-y-6">
            {eyebrow && <p className="text-xs font-mono uppercase tracking-[0.2em] opacity-65">{eyebrow}</p>}
            {heading && <div>{renderSafeNode(heading)}</div>}
            <div className="space-y-3 pt-2">
              {steps.map((step, idx) => {
                const isActive = idx === activeIndex;
                return (
                  <button
                    key={step.id || String(idx)}
                    type="button"
                    onClick={() => setActiveIndex(idx)}
                    className={`w-full text-left p-4 rounded-2xl border transition-all duration-300 ${
                      isActive
                        ? 'border-current/30 bg-current/[0.06] scale-[1.01]'
                        : 'border-current/10 opacity-60 hover:opacity-85'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-3">
                      <span className="font-semibold text-base">{step.title || step.label}</span>
                      {step.badge && (
                        <span className="text-[11px] font-mono px-2 py-0.5 rounded-full border border-current/20">
                          {step.badge}
                        </span>
                      )}
                    </div>
                    {step.description && (
                      <p className="text-sm opacity-80 mt-1.5 leading-relaxed">{step.description}</p>
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

/* ============================================================================
 * 7. HorizontalScrollTrack — Vertical Scroll Scrubbed into Horizontal Track
 * ============================================================================ */
export interface HorizontalScrollTrackProps {
  header?: React.ReactNode;
  children?: React.ReactNode;
  items?: React.ReactNode[];
  cards?: React.ReactNode[];
  runwayVh?: number;
  scrub?: number;
  className?: string;
  pattern?: string;
  surface?: string;
}

export function HorizontalScrollTrack({
  header,
  children,
  items,
  cards,
  runwayVh = 220,
  scrub = 0.8,
  className = '',
}: HorizontalScrollTrackProps) {
  const runwayRef = useRef<HTMLElement>(null);
  const trackRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (prefersReducedMotion() || !runwayRef.current || !trackRef.current) return;
    const ctx = gsap.context(() => {
      const track = trackRef.current;
      if (!track) return;
      gsap.fromTo(
        track,
        { x: 0 },
        {
          x: () => -Math.max(120, track.scrollWidth - window.innerWidth + 96),
          ease: 'none',
          scrollTrigger: {
            trigger: runwayRef.current,
            start: 'top top',
            end: 'bottom bottom',
            scrub,
            invalidateOnRefresh: true,
          },
        }
      );
    }, runwayRef);
    return () => ctx.revert();
  }, [scrub]);

  const content = children ?? cards ?? items;

  return (
    <section
      ref={runwayRef}
      data-motion-stage="horizontal_scroll_track"
      style={{ minHeight: `${Math.max(170, runwayVh)}vh` }}
      className={`relative w-full ${className}`}
    >
      <div className="sticky top-0 min-h-screen flex flex-col justify-center overflow-hidden py-20">
        {header && <div className="max-w-6xl mx-auto w-full px-6 mb-10">{renderSafeNode(header)}</div>}
        <div
          ref={trackRef}
          data-motion-target="true"
          className="flex items-stretch gap-6 px-6 md:px-16 w-max will-change-transform"
        >
          {content}
        </div>
      </div>
    </section>
  );
}

/* ============================================================================
 * 8. StickySplitNarrative — Sticky Visual Pane + Scrolling Story Steps
 * ============================================================================ */
export interface StickySplitNarrativeProps {
  stickyVisual?: React.ReactNode;
  left?: React.ReactNode;
  children?: React.ReactNode;
  steps?: React.ReactNode[];
  reverse?: boolean;
  scrub?: number;
  runwayVh?: number;
  tiltDegrees?: number;
  className?: string;
  pattern?: string;
}

export function StickySplitNarrative({
  stickyVisual,
  left,
  children,
  steps,
  reverse = false,
  scrub = 0.65,
  className = '',
}: StickySplitNarrativeProps) {
  const sectionRef = useRef<HTMLElement>(null);

  useEffect(() => {
    if (prefersReducedMotion() || !sectionRef.current) return;
    const ctx = gsap.context(() => {
      const blocks = sectionRef.current?.querySelectorAll('.forge-split-step');
      blocks?.forEach((el) => {
        gsap.fromTo(
          el,
          { y: 32, opacity: 0.45 },
          {
            y: 0,
            opacity: 1,
            ease: 'none',
            scrollTrigger: {
              trigger: el,
              start: 'top 85%',
              end: 'top 40%',
              scrub,
            },
          }
        );
      });
    }, sectionRef);
    return () => ctx.revert();
  }, [scrub]);

  const resolvedVisual = renderSafeNode(stickyVisual ?? left);
  const items = React.Children.toArray((children ?? steps ?? []) as React.ReactNode);

  return (
    <section
      ref={sectionRef}
      data-motion-stage="sticky_split_narrative"
      className={`relative w-full py-24 px-6 ${className}`}
    >
      <div className="max-w-6xl mx-auto grid grid-cols-1 lg:grid-cols-12 gap-12 items-start">
        {resolvedVisual && (
          <div className={`lg:col-span-5 lg:sticky lg:top-28 pt-2 ${reverse ? 'lg:order-2' : ''}`}>
            {resolvedVisual}
          </div>
        )}
        <div className={`${resolvedVisual ? 'lg:col-span-7' : 'lg:col-span-12'} space-y-20 lg:space-y-32 pb-16 ${reverse ? 'lg:order-1' : ''}`}>
          {items.map((child, idx) => (
            <div
              key={idx}
              data-motion-target={idx === 0 ? 'true' : undefined}
              className="forge-split-step will-change-transform"
            >
              {child}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

/* ============================================================================
 * 9. ParallaxLayer — Scrubbed Depth Parallax Wrapper for Floating Accents
 * ============================================================================ */
export interface ParallaxLayerProps {
  children?: React.ReactNode;
  speedY?: number;
  speedX?: number;
  rotateDelta?: number;
  scrub?: number;
  className?: string;
}

export function ParallaxLayer({
  children,
  speedY = -50,
  speedX = 0,
  rotateDelta = 0,
  scrub = 0.7,
  className = '',
}: ParallaxLayerProps) {
  const ref = useRef<HTMLDivElement>(null);
  const heroRunwayRef = React.useContext(HeroRunwayContext);

  useEffect(() => {
    if (prefersReducedMotion() || !ref.current) return;
    const triggerEl = heroRunwayRef?.current || ref.current;
    const isInsideHeroRunway = Boolean(heroRunwayRef?.current);
    const ctx = gsap.context(() => {
      gsap.fromTo(
        ref.current,
        { y: 0, x: 0, rotate: 0 },
        {
          y: speedY,
          x: speedX,
          rotate: rotateDelta,
          ease: 'none',
          scrollTrigger: {
            trigger: triggerEl,
            start: isInsideHeroRunway ? 'top top' : 'top bottom',
            end: isInsideHeroRunway ? 'bottom bottom' : 'bottom top',
            scrub,
          },
        }
      );
    }, ref);
    return () => ctx.revert();
  }, [heroRunwayRef, speedY, speedX, rotateDelta, scrub]);

  const hasInsetPos = /(?:^|\s)(?:-?(?:top|bottom|left|right|inset)-)/.test(className);
  const hasExplicitPos = /(?:^|\s)(?:absolute|fixed|relative|sticky|static)(?:\s|$)/.test(className);
  const autoPosClass = hasInsetPos && !hasExplicitPos ? 'absolute w-fit pointer-events-auto' : 'pointer-events-auto';

  return (
    <div
      ref={ref}
      data-motion-stage="parallax_float_layer"
      data-motion-target="true"
      className={`will-change-transform ${autoPosClass} ${className}`}
    >
      {children}
    </div>
  );
}

/* ============================================================================
 * 10. StaggerScaleGrid — Scroll-Scrubbed Staggered Card Scale & Lift Grid
 * ============================================================================ */
export interface StaggerScaleGridProps {
  children?: React.ReactNode;
  cards?: React.ReactNode[];
  items?: React.ReactNode[];
  scrub?: number;
  stagger?: number;
  initialScale?: number;
  className?: string;
  gridClassName?: string;
  pattern?: string;
}

export function StaggerScaleGrid({
  children,
  cards,
  items: itemsProp,
  scrub = 0.65,
  stagger = 0.1,
  initialScale = 0.94,
  className = '',
  gridClassName = 'grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6',
}: StaggerScaleGridProps) {
  const sectionRef = useRef<HTMLElement>(null);
  const items = React.Children.toArray((children ?? cards ?? itemsProp ?? []) as React.ReactNode);

  useEffect(() => {
    if (prefersReducedMotion() || !sectionRef.current || items.length === 0) return;
    const ctx = gsap.context(() => {
      const cardEls = sectionRef.current?.querySelectorAll('.forge-stagger-card');
      if (!cardEls || cardEls.length === 0) return;
      gsap.fromTo(
        cardEls,
        { y: 40, scale: initialScale, opacity: 0.55 },
        {
          y: 0,
          scale: 1,
          opacity: 1,
          stagger,
          ease: 'none',
          scrollTrigger: {
            trigger: sectionRef.current,
            start: 'top 86%',
            end: 'top 30%',
            scrub,
          },
        }
      );
    }, sectionRef);
    return () => ctx.revert();
  }, [scrub, stagger, initialScale, items.length]);

  return (
    <section
      ref={sectionRef}
      data-motion-stage="stagger_scale_grid"
      className={`relative w-full py-20 px-6 ${className}`}
    >
      <div className={`max-w-6xl mx-auto ${gridClassName}`}>
        {items.map((child, idx) => (
          <div
            key={idx}
            data-motion-target={idx === 0 ? 'true' : undefined}
            className="forge-stagger-card will-change-transform"
          >
            {child}
          </div>
        ))}
      </div>
    </section>
  );
}
