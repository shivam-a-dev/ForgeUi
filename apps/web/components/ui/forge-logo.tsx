'use client';

import * as React from 'react';
import { cn } from 'cn';

export interface ForgeLogoProps extends React.SVGProps<SVGSVGElement> {
  size?: number | string;
  className?: string;
  glow?: boolean;
  animated?: boolean;
  variant?: 'squircle' | 'bare';
}

/**
 * Forge UI Signature Logo Mark
 * Tactile Midnight Squircle with stylized electric neon "F" cut by lightning bolt.
 */
export function ForgeLogo({
  size = 36,
  className,
  glow = true,
  animated = false,
  variant = 'squircle',
  ...props
}: ForgeLogoProps) {
  const filterId = React.useId();
  const boltFilterId = React.useId();
  const gradFId = React.useId();
  const gradBoltId = React.useId();
  const gradBgId = React.useId();
  const gradRimId = React.useId();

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
        {/* Deep tactile midnight background gradient */}
        <linearGradient id={gradBgId} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#141824" />
          <stop offset="45%" stopColor="#0E121A" />
          <stop offset="100%" stopColor="#080A0F" />
        </linearGradient>

        {/* Squircle specular rim highlight */}
        <linearGradient id={gradRimId} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="rgba(255, 255, 255, 0.28)" />
          <stop offset="30%" stopColor="rgba(99, 102, 241, 0.45)" />
          <stop offset="70%" stopColor="rgba(6, 182, 212, 0.25)" />
          <stop offset="100%" stopColor="rgba(255, 255, 255, 0.05)" />
        </linearGradient>

        {/* F glyph neon cyan-to-electric-blue gradient */}
        <linearGradient id={gradFId} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#38BDF8" />
          <stop offset="50%" stopColor="#0284C7" />
          <stop offset="100%" stopColor="#4F46E5" />
        </linearGradient>

        {/* Electric lightning bolt neon gradient (purple/magenta to cyan) */}
        <linearGradient id={gradBoltId} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#C084FC" />
          <stop offset="45%" stopColor="#A855F7" />
          <stop offset="85%" stopColor="#38BDF8" />
          <stop offset="100%" stopColor="#06B6D4" />
        </linearGradient>

        {/* Ambient neon bloom filter */}
        {glow && (
          <>
            <filter id={filterId} x="-20%" y="-20%" width="140%" height="140%">
              <feDropShadow dx="0" dy="2" stdDeviation="4" floodColor="#0284C7" floodOpacity="0.45" />
            </filter>
            <filter id={boltFilterId} x="-30%" y="-30%" width="160%" height="160%">
              <feDropShadow dx="0" dy="1" stdDeviation="3.5" floodColor="#C084FC" floodOpacity="0.65" />
            </filter>
          </>
        )}
      </defs>

      {/* Tactile Midnight Squircle Container */}
      {variant === 'squircle' && (
        <g>
          {/* External soft ambient drop shadow */}
          <rect
            x="3.5"
            y="3.5"
            width="57"
            height="57"
            rx="16"
            fill="none"
            className="filter drop-shadow-md"
          />
          {/* Squircle body */}
          <rect
            x="3.5"
            y="3.5"
            width="57"
            height="57"
            rx="16"
            fill={`url(#${gradBgId})`}
            stroke={`url(#${gradRimId})`}
            strokeWidth="1.25"
          />
          {/* Top specular reflection rim */}
          <path
            d="M 18 5 Q 32 3.8 46 5"
            stroke="rgba(255, 255, 255, 0.28)"
            strokeWidth="0.8"
            strokeLinecap="round"
          />
        </g>
      )}

      {/* Stylized Forge "F" with sharp modern geometry & cut notch */}
      <g filter={glow ? `url(#${filterId})` : undefined}>
        {/* Main "F" Path */}
        <path
          d="M 18 16.5 C 18 15.1 19.1 14 20.5 14 L 44 14 C 45.4 14 46.5 15.1 46.5 16.5 L 46.5 22 C 46.5 23.4 45.4 24.5 44 24.5 L 26.5 24.5 L 26.5 28.5 L 38 28.5 C 39.4 28.5 40.5 29.6 40.5 31 L 40.5 34.5 C 40.5 35.5 39.9 36.4 39 36.8 L 33.5 39.2 L 26.5 42 L 26.5 47.5 C 26.5 48.9 25.4 50 24 50 L 20.5 50 C 19.1 50 18 48.9 18 47.5 Z"
          fill={`url(#${gradFId})`}
          className={cn(animated && 'transition-all duration-300')}
        />

        {/* Inner specular bevel highlight on F top edge */}
        <path
          d="M 20.5 15 L 43.5 15"
          stroke="rgba(255, 255, 255, 0.45)"
          strokeWidth="0.8"
          strokeLinecap="round"
        />
      </g>

      {/* Electric Lightning Bolt cutting across crossbar */}
      <g filter={glow ? `url(#${boltFilterId})` : undefined}>
        <path
          d="M 43.5 26 L 33 39 L 39.5 38.5 L 30 52.5 L 37.5 41 L 32 41.5 Z"
          fill={`url(#${gradBoltId})`}
          className={cn(animated && 'animate-pulse')}
        />
        {/* Core electric spark highlight */}
        <path
          d="M 41 28.5 L 34.5 38 L 38.5 37.8 L 31.5 50"
          stroke="#FFFFFF"
          strokeWidth="0.8"
          strokeLinecap="round"
          strokeLinejoin="round"
          opacity="0.85"
        />
      </g>
    </svg>
  );
}

/**
 * Full Brand Badge Header (Logo + Forge UI text + FORGE V3.2 pill)
 * Matches the top-left corner in the user's screenshot exactly!
 */
export function ForgeBrand({
  size = 32,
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
          Forge UI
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
