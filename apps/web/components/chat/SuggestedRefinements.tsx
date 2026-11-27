// components/chat/SuggestedRefinements.tsx
'use client';

import * as React from 'react';
import { Button } from '@/components/ui/button';
import { Sparkles } from 'lucide-react';
import { cn } from 'cn';

interface SuggestedRefinementsProps {
  suggestions?: string[];
  onSelectSuggestion?: (prompt: string) => void;
  disabled?: boolean;
  className?: string;
}

/**
 * Renders suggested refinement pills for a completed chat turn.
 * Gated to only display when suggestions are present and generation was successful.
 */
export function SuggestedRefinements({
  suggestions,
  onSelectSuggestion,
  disabled = false,
  className,
}: SuggestedRefinementsProps) {
  if (!suggestions || suggestions.length === 0) return null;

  return (
    <div className={cn('mt-4 pt-3.5 border-t border-white/[0.06]', className)}>
      <div className="text-[10px] font-mono font-semibold uppercase tracking-wider text-amber-400 mb-2.5 flex items-center gap-1.5">
        <Sparkles size={11} className="text-amber-400" />
        <span>Suggested Refinements</span>
      </div>
      <div className="flex flex-wrap gap-2">
        {suggestions.map((chip, chipIdx) => {
          const cleanText = chip.replace(/^\+\s*/, '');
          return (
            <Button
              key={chipIdx}
              type="button"
              variant="outline"
              size="xs"
              onClick={() => onSelectSuggestion?.(cleanText)}
              disabled={disabled}
              className="text-xs h-auto py-1.5 px-3 rounded-full bg-gradient-to-b from-[#161C29] to-[#0F131D] hover:from-[#1C2333] hover:to-[#131824] border border-white/[0.08] hover:border-cyan-500/40 text-neutral-200 hover:text-white transition-all shadow-[0_2px_6px_rgba(0,0,0,0.35),inset_0_1px_0_rgba(255,255,255,0.12),inset_0_-1px_0_rgba(0,0,0,0.35)] active:translate-y-px active:shadow-[inset_0_1px_3px_rgba(0,0,0,0.6)] cursor-pointer flex items-center gap-1.5 group select-none"
            >
              <Sparkles size={11} className="text-cyan-400 group-hover:scale-110 transition-transform shrink-0" />
              <span>{cleanText}</span>
            </Button>
          );
        })}
      </div>
    </div>
  );
}
