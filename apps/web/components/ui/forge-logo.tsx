'use client';

import * as React from 'react';
import { cn } from 'cn';

export interface ForgeLogoProps extends React.SVGProps<SVGSVGElement> {
  size?: number | string;
  className?: string;
  glow?: boolean;
  animated?: boolean;
  variant?: 'bare' | 'squircle';
}

/**
 * ForgeUI Signature Logo Mark
 * Electric purple-to-cyan outlined Anvil with integrated 4-point star sparkle & floating cyan spark.
 */
export function ForgeLogo({
  size = 36,
  className,
  glow = true,
  animated = false,
  variant = 'bare',
  ...props
}: ForgeLogoProps) {
  const uid = React.useId();
  const anvilGradId = `${uid}-anvil`;
  const sparkleGradId = `${uid}-sparkle`;
  const glowFilterId = `${uid}-glow`;
  const bgGradId = `${uid}-bg`;
  const rimGradId = `${uid}-rim`;

  const isSquircle = variant === 'squircle';

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={cn('shrink-0 select-none overflow-visible', className)}
      {...props}
    >
      <defs>
        <linearGradient id={anvilGradId} x1="8" y1="48" x2="56" y2="14" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#8B5CF6" />
          <stop offset="48%" stopColor="#4F7CF6" />
          <stop offset="100%" stopColor="#22D3EE" />
        </linearGradient>

        <linearGradient id={sparkleGradId} x1="44" y1="22" x2="58" y2="8" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#38BDF8" />
          <stop offset="100%" stopColor="#22D3EE" />
        </linearGradient>

        {isSquircle && (
          <>
            <linearGradient id={bgGradId} x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#141824" />
              <stop offset="45%" stopColor="#0E121A" />
              <stop offset="100%" stopColor="#080A0F" />
            </linearGradient>
            <linearGradient id={rimGradId} x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="rgba(255, 255, 255, 0.25)" />
              <stop offset="35%" stopColor="rgba(139, 92, 246, 0.45)" />
              <stop offset="70%" stopColor="rgba(34, 211, 238, 0.30)" />
              <stop offset="100%" stopColor="rgba(255, 255, 255, 0.05)" />
            </linearGradient>
          </>
        )}

        {glow && (
          <filter id={glowFilterId} x="-22%" y="-22%" width="144%" height="144%">
            <feDropShadow dx="0" dy="1" stdDeviation="2" floodColor="#38BDF8" floodOpacity="0.35" />
          </filter>
        )}
      </defs>

      {isSquircle && (
        <g>
          <rect
            x="3"
            y="3"
            width="58"
            height="58"
            rx="16"
            fill={`url(#${bgGradId})`}
            stroke={`url(#${rimGradId})`}
            strokeWidth="1.25"
          />
          <path
            d="M 18 4.5 Q 32 3.4 46 4.5"
            stroke="rgba(255, 255, 255, 0.24)"
            strokeWidth="0.8"
            strokeLinecap="round"
          />
        </g>
      )}

      <g
        transform={isSquircle ? 'translate(6.4 6.4) scale(0.8)' : undefined}
        filter={glow ? `url(#${glowFilterId})` : undefined}
      >
        {/* Continuous Anvil Silhouette + Integrated 4-Point Sparkle Cutout */}
        <path
          d="M 8 28.5
             L 23.5 28.5
             L 23.5 25
             L 32.5 25
             Q 40.8 24.4 42 15.2
             Q 43.2 24.4 51.5 25
             L 54.5 25
             C 54.2 30.8 49 32.8 42.5 35.6
             C 40.4 37.8 39.8 40.4 40.2 42.8
             C 40.6 45.6 43 47.4 45.5 48
             L 45.5 52.5
             L 21.5 52.5
             L 21.5 48
             C 24.8 47.2 27.6 45.2 27.6 41.6
             C 27.6 38.6 25.6 36.8 22.8 36.2
             C 15 35.2 9.4 32.2 8 28.5 Z"
          stroke={`url(#${anvilGradId})`}
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
          className={cn(animated && 'transition-all duration-300')}
        />

        {/* Horn-to-body vertical step divider */}
        <path
          d="M 23.5 28.5 L 23.5 36.2"
          stroke={`url(#${anvilGradId})`}
          strokeWidth="3"
          strokeLinecap="round"
        />

        {/* Lower inner arcs completing the integrated 4-point star sparkle */}
        <path
          d="M 32.5 25 Q 40.8 25.8 42 35.4 Q 43.2 25.8 51.5 25"
          stroke={`url(#${anvilGradId})`}
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
        />

        {/* Floating Cyan 4-Point Sparkle */}
        <path
          d="M 51.2 9.2 Q 52 14.5 57.2 15.3 Q 52 16.1 51.2 21.4 Q 50.4 16.1 45.2 15.3 Q 50.4 14.5 51.2 9.2 Z"
          fill={`url(#${sparkleGradId})`}
          className={cn(animated && 'animate-pulse')}
        />
      </g>
    </svg>
  );
}

/**
 * Full Brand Header (Anvil + Sparkle Mark + ForgeUI wordmark + optional version pill)
 */
export function ForgeBrand({
  size = 30,
  version = '',
  className,
}: {
  size?: number;
  version?: string;
  className?: string;
}) {
  return (
    <div className={cn('inline-flex items-center gap-2.5 select-none', className)}>
      <ForgeLogo size={size} />
      <div className="flex items-center gap-2">
        <span className="font-heading font-bold text-white text-base tracking-tight">
          ForgeUI
        </span>
        {version && (
          <span className="text-[10px] font-mono font-semibold px-1.5 py-0.5 rounded-full bg-indigo-950/70 text-indigo-300 border border-indigo-500/30 shadow-xs tracking-wider">
            {version}
          </span>
        )}
      </div>
    </div>
  );
}

export default ForgeLogo;
