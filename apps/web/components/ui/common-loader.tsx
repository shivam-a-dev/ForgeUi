'use client';

import * as React from 'react';
import { Loader2 } from 'lucide-react';
import { cn } from 'cn';
import { ForgeLoader } from './forge-loader';

export interface CommonLoaderProps {
  label?: string;
  sublabel?: string;
  size?: 'sm' | 'default' | 'lg';
  className?: string;
  spinnerClassName?: string;
  centered?: boolean;
  useLogo?: boolean;
  showSteps?: boolean;
}

export function CommonLoader({
  label,
  sublabel,
  size = 'default',
  className,
  spinnerClassName,
  centered = true,
  useLogo = true,
  showSteps = false,
}: CommonLoaderProps) {
  // When centered and useLogo is enabled (default), use the signature Forge Logo Loader!
  if (useLogo && centered) {
    return (
      <ForgeLoader
        label={label || 'Forge UI Studio'}
        sublabel={sublabel}
        size={size === 'sm' ? 'sm' : size === 'lg' ? 'lg' : 'default'}
        variant="card"
        showSteps={showSteps}
        className={className}
      />
    );
  }

  // Inline fallback or spinner
  const iconSize = size === 'sm' ? 16 : size === 'lg' ? 32 : 20;
  const textSize = size === 'sm' ? 'text-xs' : size === 'lg' ? 'text-sm' : 'text-xs';

  return (
    <div
      className={cn(
        centered ? 'w-full h-full min-h-[160px] flex flex-col items-center justify-center' : 'inline-flex items-center',
        'gap-2.5 text-neutral-400 select-none',
        className
      )}
    >
      <Loader2
        size={iconSize}
        className={cn('animate-spin text-cyan-400 shrink-0', spinnerClassName)}
      />
      {label && <p className={cn('font-mono font-medium text-neutral-300 tracking-tight', textSize)}>{label}</p>}
    </div>
  );
}

export default CommonLoader;
