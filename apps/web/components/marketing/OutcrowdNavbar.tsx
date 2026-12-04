'use client';

import * as React from 'react';
import Link from 'next/link';
import gsap from 'gsap';
import { ArrowRight } from 'lucide-react';
import { ForgeBrand } from '@/components/ui/forge-logo';
import { cn } from 'cn';

interface OutcrowdNavbarProps {
  isAuthenticated: boolean;
}

export function OutcrowdNavbar({ isAuthenticated }: OutcrowdNavbarProps) {
  const pillRef = React.useRef<HTMLDivElement>(null);
  const linksRef = React.useRef<HTMLDivElement>(null);
  const compactRef = React.useRef(false);

  React.useEffect(() => {
    let lastY = window.scrollY;
    let ticking = false;

    const setCompact = (nextCompact: boolean) => {
      if (compactRef.current === nextCompact) return;
      compactRef.current = nextCompact;

      // Only run horizontal pill morph on desktop (md+)
      if (window.innerWidth < 768) return;

      if (linksRef.current) {
        gsap.to(linksRef.current, {
          width: nextCompact ? 0 : 'auto',
          opacity: nextCompact ? 0 : 1,
          scale: nextCompact ? 0.72 : 1,
          marginLeft: nextCompact ? 0 : 20,
          marginRight: nextCompact ? 0 : 20,
          duration: 0.6,
          ease: 'power3.out',
          overwrite: 'auto',
        });
      }
      if (pillRef.current) {
        gsap.to(pillRef.current, {
          paddingLeft: nextCompact ? 14 : 18,
          paddingRight: nextCompact ? 10 : 14,
          duration: 0.6,
          ease: 'power3.out',
          overwrite: 'auto',
        });
      }
    };

    const onScroll = () => {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(() => {
        ticking = false;
        const y = window.scrollY;
        const delta = y - lastY;
        if (y < 100) {
          setCompact(false);
        } else if (delta > 6) {
          setCompact(true);
        } else if (delta < -6) {
          setCompact(false);
        }
        lastY = y;
      });
    };

    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  const primaryHref = isAuthenticated ? '/studio' : '/login?next=/studio';
  const primaryLabel = isAuthenticated ? 'Open Studio' : 'Try Beta Free';

  return (
    <header className="fixed top-4 left-0 right-0 z-50 flex justify-center px-4 pointer-events-none">
      <div
        ref={pillRef}
        className={cn(
          'pointer-events-auto flex items-center rounded-2xl py-2 pl-4.5 pr-3.5',
          'bg-[#111521]/85 backdrop-blur-2xl border border-white/[0.11]',
          'shadow-[0_14px_45px_rgba(0,0,0,0.6),inset_0_1px_0_rgba(255,255,255,0.09)]'
        )}
      >
        <Link href="/" className="flex items-center gap-2 shrink-0">
          <ForgeBrand size={22} />
          <span className="rounded-md bg-cyan-400/12 border border-cyan-400/30 px-1.5 py-0.5 text-[9px] font-mono font-semibold uppercase tracking-wider text-cyan-300">
            Beta
          </span>
        </Link>

        {/* Direction-aware collapsing links (Outcrowd pill morph) */}
        <div
          ref={linksRef}
          className="hidden md:flex items-center gap-6 mx-5 overflow-hidden whitespace-nowrap text-xs font-medium text-neutral-300"
        >
          <a href="#features" className="hover:text-white transition-colors">
            Features
          </a>
          <a href="#pipeline" className="hover:text-white transition-colors">
            Pipeline
          </a>
          <a href="#upcoming" className="hover:text-white transition-colors flex items-center gap-1.5">
            <span>Upcoming</span>
            <span className="size-1.5 rounded-full bg-cyan-400" />
          </a>
        </div>

        <div className="flex items-center gap-2 ml-3 md:ml-0 shrink-0">
          {!isAuthenticated && (
            <Link
              href="/login?next=/studio"
              className="hidden sm:inline-flex items-center px-3 py-1.5 rounded-xl text-xs font-medium text-neutral-300 hover:text-white hover:bg-white/[0.07] transition-colors"
            >
              Sign in
            </Link>
          )}
          <Link
            href={primaryHref}
            className="group relative inline-flex items-center gap-1.5 overflow-hidden rounded-xl px-3.5 py-1.5 text-xs font-semibold text-white bg-gradient-to-r from-[#6366F1] via-[#4F7CF6] to-[#22D3EE] shadow-[0_6px_20px_rgba(79,124,246,0.35),inset_0_1px_0_rgba(255,255,255,0.28)] hover:brightness-110 transition-all"
          >
            <span>{primaryLabel}</span>
            <ArrowRight className="size-3.5 transition-transform duration-300 group-hover:translate-x-0.5" />
          </Link>
        </div>
      </div>
    </header>
  );
}
