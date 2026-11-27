// components/chat/GenerationFailureCard.tsx
'use client';

import * as React from 'react';
import { Button } from '@/components/ui/button';
import { AlertCircle, Clock, RotateCcw } from 'lucide-react';
import { cn } from 'cn';

interface GenerationFailureCardProps {
  userPrompt: string;
  errorText?: string | null;
  onRetry?: (prompt: string) => void;
  isGenerating?: boolean;
  className?: string;
}

/**
 * Dedicated failure state card when generation is interrupted by connection loss,
 * backend error, or API rate limit / quota exhaustion.
 */
export function GenerationFailureCard({
  userPrompt,
  errorText,
  onRetry,
  isGenerating = false,
  className,
}: GenerationFailureCardProps) {
  const isRateLimit = Boolean(
    errorText &&
      /rate\s*limit|quota|resource_exhausted|429|too many requests/i.test(errorText)
  );

  return (
    <div className={cn('flex flex-col items-start w-full', className)}>
      <div
        className={cn(
          'w-full rounded-2xl p-4 shadow-[0_8px_24px_rgba(0,0,0,0.5),inset_0_1px_0_rgba(255,255,255,0.08)] text-neutral-200 transition-all',
          isRateLimit
            ? 'bg-gradient-to-b from-[#1C160F] to-[#120E0A] border border-amber-500/30'
            : 'bg-gradient-to-b from-[#181116] to-[#100C11] border border-rose-500/30'
        )}
      >
        <div className="flex items-start gap-3">
          <div
            className={cn(
              'size-8 rounded-lg flex items-center justify-center shrink-0 mt-0.5 border',
              isRateLimit
                ? 'bg-amber-500/15 border-amber-500/30 text-amber-400'
                : 'bg-rose-500/15 border-rose-500/30 text-rose-400'
            )}
          >
            {isRateLimit ? <Clock size={18} /> : <AlertCircle size={18} />}
          </div>
          <div className="flex-1 min-w-0">
            <div className="flex items-center justify-between mb-1">
              <h4
                className={cn(
                  'text-xs font-semibold tracking-tight font-heading',
                  isRateLimit ? 'text-amber-300' : 'text-rose-300'
                )}
              >
                {isRateLimit ? 'API Rate Limit Reached' : 'Generation Interrupted'}
              </h4>
              <span
                className={cn(
                  'text-[10px] font-mono px-2 py-0.5 rounded-full border',
                  isRateLimit
                    ? 'bg-amber-500/10 text-amber-400 border-amber-500/20'
                    : 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                )}
              >
                {isRateLimit ? 'Gemini Quota Exceeded' : 'Connection Error'}
              </span>
            </div>
            <p className="text-xs text-neutral-300 leading-relaxed mb-3">
              {isRateLimit
                ? 'Google Gemini free tier requests are temporarily throttled. Please wait 30–60 seconds before retrying, or switch your Google API key to a paid tier.'
                : errorText ||
                  'The pipeline connection was closed before completing. Your prompt and canvas state are preserved.'}
            </p>

            <div className="flex items-center gap-3">
              <Button
                type="button"
                variant="gradient"
                size="xs"
                onClick={() => onRetry?.(userPrompt)}
                disabled={isGenerating}
                className="text-xs px-3 py-1.5 flex items-center gap-1.5 rounded-lg shadow-md cursor-pointer"
              >
                <RotateCcw size={12} className="stroke-[2.5]" />
                <span>Retry Prompt</span>
              </Button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
