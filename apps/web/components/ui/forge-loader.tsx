'use client';

import * as React from 'react';
import { cn } from 'cn';
import { ForgeLogo } from './forge-logo';

export interface ForgeLoaderProps {
  label?: string;
  sublabel?: string;
  size?: 'sm' | 'default' | 'lg' | 'xl';
  variant?: 'inline' | 'card' | 'fullscreen';
  showSteps?: boolean;
  className?: string;
}

const SIZE_MAP = {
  sm: { logo: 32, labelSize: 'text-xs', sublabelSize: 'text-[10px]' },
  default: { logo: 56, labelSize: 'text-sm', sublabelSize: 'text-xs' },
  lg: { logo: 84, labelSize: 'text-base', sublabelSize: 'text-xs' },
  xl: { logo: 112, labelSize: 'text-lg', sublabelSize: 'text-sm' },
};

const DEFAULT_CRAFT_STEPS = [
  'Synthesizing layout architecture...',
  'Resolving tactile midnight tokens...',
  'Compiling live preview canvas...',
];

export function ForgeLoader({
  label = 'Forge UI Studio',
  sublabel,
  size = 'default',
  variant = 'card',
  showSteps = false,
  className,
}: ForgeLoaderProps) {
  const { logo: logoSize, labelSize, sublabelSize } = SIZE_MAP[size];
  const [currentStepIndex, setCurrentStepIndex] = React.useState(0);

  React.useEffect(() => {
    if (!showSteps) return;
    const interval = setInterval(() => {
      setCurrentStepIndex((prev) => (prev + 1) % DEFAULT_CRAFT_STEPS.length);
    }, 1800);
    return () => clearInterval(interval);
  }, [showSteps]);

  const activeSublabel = sublabel || (showSteps ? DEFAULT_CRAFT_STEPS[currentStepIndex] : undefined);

  if (variant === 'inline') {
    return (
      <div className={cn('inline-flex items-center gap-2.5 text-neutral-300 select-none', className)}>
        <div className="relative flex items-center justify-center">
          <ForgeLogo size={logoSize} glow={false} />
          <span className="absolute -inset-1 rounded-xl bg-cyan-500/20 blur-xs animate-pulse" />
        </div>
        {label && <span className={cn('font-mono font-medium text-neutral-300', labelSize)}>{label}</span>}
      </div>
    );
  }

  const containerClasses =
    variant === 'fullscreen'
      ? 'fixed inset-0 z-50 flex flex-col items-center justify-center bg-[#090B10]/95 backdrop-blur-xl'
      : 'w-full h-full min-h-[220px] flex flex-col items-center justify-center bg-transparent';

  return (
    <div className={cn(containerClasses, 'p-6 select-none relative overflow-hidden', className)}>
      {/* Background ambient radial glow in Electric Indigo & Cyan Chalk */}
      <div className="absolute pointer-events-none w-72 h-72 rounded-full bg-indigo-600/10 blur-3xl -translate-y-4 animate-pulse" />
      <div className="absolute pointer-events-none w-48 h-48 rounded-full bg-cyan-500/10 blur-2xl translate-y-6" />

      {/* Main Logo Container with Neumorphic Rim & Specular Highlight */}
      <div className="relative flex items-center justify-center mb-5 group">
        {/* Animated breathing outer neon aura ring */}
        <div
          className="absolute -inset-3 rounded-3xl bg-linear-to-tr from-indigo-500/30 via-cyan-400/25 to-purple-500/30 blur-lg animate-pulse"
          style={{ animationDuration: '2.5s' }}
        />

        {/* Orbiting electric particle spark */}
        <div
          className="absolute -inset-1.5 rounded-2xl border border-cyan-400/30 opacity-70 animate-spin"
          style={{ animationDuration: '8s' }}
        />

        {/* The Signature Forge Squircle Logo */}
        <div className="relative transition-transform duration-300 transform group-hover:scale-105">
          <ForgeLogo size={logoSize} glow={true} animated={true} />
        </div>
      </div>

      {/* Loading Label & Status */}
      <div className="flex flex-col items-center text-center max-w-sm z-10 space-y-1.5">
        <div className="flex items-center gap-2">
          <h4 className={cn('font-heading font-semibold text-white tracking-tight', labelSize)}>
            {label}
          </h4>
          <span className="flex h-2 w-2 relative">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-cyan-400 opacity-75" />
            <span className="relative inline-flex rounded-full h-2 w-2 bg-cyan-500" />
          </span>
        </div>

        {activeSublabel && (
          <p
            key={activeSublabel}
            className={cn(
              'font-mono text-cyan-400/90 transition-opacity duration-300',
              sublabelSize
            )}
          >
            {activeSublabel}
          </p>
        )}

        {/* Tactile Progress Indicator Bar */}
        <div className="w-36 h-1 bg-[#151A24] border border-white/5 rounded-full overflow-hidden mt-3 relative">
          <div
            className="h-full bg-linear-to-r from-indigo-500 via-cyan-400 to-purple-500 rounded-full animate-progress-shimmer"
            style={{
              width: '45%',
              animation: 'forgeLoaderProgress 2s ease-in-out infinite',
            }}
          />
        </div>
      </div>
    </div>
  );
}

export default ForgeLoader;
