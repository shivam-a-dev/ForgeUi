// components/chat/ShimmerLoadingText.tsx
'use client';

import * as React from 'react';
import { cn } from 'cn';

interface ShimmerLoadingTextProps {
  text?: string;
  className?: string;
}

/**
 * Text that displays generation loading state via a theme gradient animation flowing from left to right.
 * Eliminates the legacy bouncing dots indicator in favor of typography-driven shimmer.
 */
export function ShimmerLoadingText({
  text = 'Architecting and building your UI prototype...',
  className,
}: ShimmerLoadingTextProps) {
  return (
    <div className={cn('py-1 select-none flex items-center', className)}>
      <span className="text-sm font-medium animate-shimmer-text tracking-wide italic">
        {text}
      </span>
    </div>
  );
}
