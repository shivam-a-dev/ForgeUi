// components/chat/ClarificationCard.tsx
'use client';

import { useState } from 'react';
import { ClarificationData, ClarificationSuggestion } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Card } from '@/components/ui/card';
import { CommonCard } from '@/components/ui/common-card';
import { 
  Sparkles, 
  Palette, 
  Target, 
  Zap, 
  HelpCircle, 
  ArrowRight, 
  Loader2, 
  FastForward,
  CornerDownLeft
} from 'lucide-react';
import { cn } from 'cn';

interface ClarificationCardProps {
  projectId: string;
  clarification: ClarificationData;
  onAnswer: (
    answer: string,
    action?: 'answer' | 'skip',
    category?: string,
    payload?: Record<string, any>
  ) => Promise<void> | void;
  disabled?: boolean;
}

export function ClarificationCard({
  projectId,
  clarification,
  onAnswer,
  disabled = false,
}: ClarificationCardProps) {
  const [customInput, setCustomInput] = useState('');
  const [selectedOption, setSelectedOption] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const getCategoryMeta = (cat: ClarificationData['category']) => {
    switch (cat) {
      case 'brand_identity':
        return {
          icon: Sparkles,
          label: 'Brand & Logo Design Fork',
          badgeClass: 'bg-rose-500/10 text-rose-300 border-rose-500/30',
          glowClass: 'from-rose-500/20 via-transparent to-transparent',
        };
      case 'design_fork':
        return {
          icon: Palette,
          label: 'Design Direction Fork',
          badgeClass: 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30',
          glowClass: 'from-emerald-500/20 via-transparent to-transparent',
        };
      case 'product_concept':
        return {
          icon: Target,
          label: 'Product Scope',
          badgeClass: 'bg-cyan-500/10 text-cyan-300 border-cyan-500/30',
          glowClass: 'from-cyan-500/20 via-transparent to-transparent',
        };
      case 'design_aesthetic':
        return {
          icon: Palette,
          label: 'Design & Aesthetic',
          badgeClass: 'bg-purple-500/10 text-purple-300 border-purple-500/30',
          glowClass: 'from-purple-500/20 via-transparent to-transparent',
        };
      case 'features_and_pages':
        return {
          icon: Zap,
          label: 'Features & Architecture',
          badgeClass: 'bg-amber-500/10 text-amber-300 border-amber-500/30',
          glowClass: 'from-amber-500/20 via-transparent to-transparent',
        };
      default:
        return {
          icon: HelpCircle,
          label: 'Clarification',
          badgeClass: 'bg-indigo-500/10 text-indigo-300 border-indigo-500/30',
          glowClass: 'from-indigo-500/20 via-transparent to-transparent',
        };
    }
  };

  const meta = getCategoryMeta(clarification.category);
  const CategoryIcon = meta.icon;

  const handleSelect = async (opt: ClarificationSuggestion) => {
    if (disabled || isSubmitting) return;
    const answerText = opt.description ? `${opt.title}: ${opt.description}` : opt.title;
    setSelectedOption(opt.title);
    setIsSubmitting(true);
    try {
      await onAnswer(answerText, 'answer', clarification.category, opt.payload);
    } catch {
      setIsSubmitting(false);
      setSelectedOption(null);
    }
  };

  const handleCustomSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const trimmed = customInput.trim();
    if (!trimmed || disabled || isSubmitting) return;

    setSelectedOption(trimmed);
    setIsSubmitting(true);
    try {
      await onAnswer(trimmed, 'answer', clarification.category);
      setCustomInput('');
    } catch {
      setIsSubmitting(false);
      setSelectedOption(null);
    }
  };

  const handleSkip = async () => {
    if (disabled || isSubmitting) return;
    setIsSubmitting(true);
    try {
      const first = clarification.suggestions?.[0];
      await onAnswer(
        'Use smart defaults and proceed with build.',
        'skip',
        clarification.category,
        first?.payload,
      );
    } catch {
      setIsSubmitting(false);
    }
  };

  return (
    <Card className="relative overflow-hidden rounded-2xl border border-cyan-500/30 bg-gradient-to-b from-[#131724] to-[#0A0D15] p-5 shadow-[0_12px_36px_rgba(0,0,0,0.6),inset_0_1px_0_rgba(255,255,255,0.1)] transition-all">
      {/* Subtle Ambient Background Gradient */}
      <div
        className={cn(
          'pointer-events-none absolute -top-24 -right-24 h-56 w-56 rounded-full bg-gradient-to-br blur-3xl opacity-20',
          meta.glowClass
        )}
      />

      {/* Header: Category Badge, Step Counter */}
      <div className="flex items-center justify-between gap-3 mb-3">
        <div className="flex items-center gap-2">
          <span
            className={cn(
              'inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border shadow-xs',
              meta.badgeClass
            )}
          >
            <CategoryIcon size={12} className="shrink-0" />
            <span>{meta.label}</span>
          </span>
          {clarification.round && (
            <span className="text-[11px] font-mono text-neutral-400 bg-white/5 px-2 py-0.5 rounded-md border border-white/10">
              Step {clarification.round} of ~{clarification.total_estimated_rounds || 2}
            </span>
          )}
        </div>

        {clarification.can_skip !== false && (
          <Button
            type="button"
            variant="ghost"
            size="xs"
            onClick={handleSkip}
            disabled={disabled || isSubmitting}
            className="h-7 px-2 text-[11px] text-neutral-400 hover:text-neutral-200 hover:bg-white/5 cursor-pointer gap-1.5"
            title="Skip and build with the top recommended design"
          >
            <FastForward size={12} className="group-hover:translate-x-0.5 transition-transform" />
            <span>Skip & Build</span>
          </Button>
        )}
      </div>

      {/* Question Title */}
      <h3 className="text-[15px] font-medium text-neutral-100 leading-snug mb-3.5">
        {clarification.question}
      </h3>

      {/* Suggestions Grid */}
      {clarification.suggestions && clarification.suggestions.length > 0 && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 mb-4">
          {clarification.suggestions.map((opt, idx) => {
            const isSelected = selectedOption === opt.title;
            return (
              <CommonCard
                key={idx}
                role="button"
                tabIndex={0}
                onClick={() => handleSelect(opt)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    handleSelect(opt);
                  }
                }}
                aria-disabled={disabled || isSubmitting}
                className={cn(
                  'group relative flex flex-col justify-between text-left p-3.5 rounded-xl border transition-all duration-150 cursor-pointer select-none',
                  'bg-gradient-to-b from-[#181E2C] to-[#10141E] hover:from-[#1E2638] hover:to-[#141A28]',
                  isSelected
                    ? 'border-cyan-400 bg-cyan-950/20 shadow-[0_0_16px_rgba(6,182,212,0.25)] ring-1 ring-cyan-400/50'
                    : 'border-white/[0.08] hover:border-cyan-500/40 hover:shadow-[0_4px_16px_rgba(0,0,0,0.3)]',
                  'active:scale-[0.99] disabled:pointer-events-none disabled:opacity-50'
                )}
                headerClassName="p-0 gap-1.5"
                title={
                  <div className="flex flex-col gap-1">
                    {typeof opt.payload?.preview === 'string' && opt.payload.preview ? (
                      <img
                        src={opt.payload.preview}
                        alt=""
                        className="mb-2 h-16 w-16 rounded-xl bg-black/40 object-contain"
                      />
                    ) : null}
                    {opt.payload?.selected_design_archetype && (
                      <div className="flex items-center gap-1.5">
                        <span className="px-1.5 py-0.5 rounded text-[10px] font-mono uppercase tracking-wider bg-white/10 text-neutral-300 border border-white/10">
                          {String(opt.payload.selected_design_archetype).replace('_', ' ')}
                        </span>
                        {opt.payload.selected_design_primary && (
                          <div className="flex items-center gap-1">
                            <span
                              className="w-2.5 h-2.5 rounded-full border border-white/20 shadow-xs"
                              style={{ backgroundColor: opt.payload.selected_design_primary }}
                              title={`Primary: ${opt.payload.selected_design_primary}`}
                            />
                            {opt.payload.selected_design_secondary && (
                              <span
                                className="w-2.5 h-2.5 rounded-full border border-white/20 shadow-xs"
                                style={{ backgroundColor: opt.payload.selected_design_secondary }}
                                title={`Secondary: ${opt.payload.selected_design_secondary}`}
                              />
                            )}
                          </div>
                        )}
                      </div>
                    )}
                    <div className="flex items-center gap-2">
                      <span>{opt.title}</span>
                      {idx === 0 && (
                        <span className="px-1.5 py-0.5 rounded text-[9px] font-medium uppercase tracking-wider bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                          Recommended
                        </span>
                      )}
                    </div>
                  </div>
                }
                titleClassName="text-xs font-semibold text-neutral-100 group-hover:text-cyan-300 transition-colors"
                description={opt.description}
                descriptionClassName="text-[11px] text-neutral-400 leading-relaxed group-hover:text-neutral-300 transition-colors line-clamp-2"
                action={
                  isSelected && isSubmitting ? (
                    <Loader2 size={13} className="animate-spin text-cyan-400 shrink-0" />
                  ) : (
                    <ArrowRight
                      size={12}
                      className="text-neutral-500 group-hover:text-cyan-400 opacity-0 group-hover:opacity-100 group-hover:translate-x-0.5 transition-all shrink-0"
                    />
                  )
                }
              />
            );
          })}
        </div>
      )}

      {/* Custom Write-In Input Field */}
      <form onSubmit={handleCustomSubmit} className="relative flex items-center gap-2">
        <div className="relative flex-1">
          <Input
            value={customInput}
            onChange={(e) => setCustomInput(e.target.value)}
            placeholder="Or describe your own requirements / preferences..."
            disabled={disabled || isSubmitting}
            className="h-9 text-xs bg-black/30 border-white/10 hover:border-white/20 focus:border-cyan-500/60 rounded-xl pr-8 text-neutral-100 placeholder:text-neutral-500 shadow-inner"
          />
        </div>
        <Button
          type="submit"
          size="sm"
          disabled={!customInput.trim() || disabled || isSubmitting}
          className="h-9 px-3 bg-gradient-to-r from-cyan-600 to-indigo-600 hover:from-cyan-500 hover:to-indigo-500 text-white rounded-xl text-xs font-medium cursor-pointer shadow-md disabled:opacity-40 transition-all shrink-0"
        >
          {isSubmitting && selectedOption === customInput.trim() ? (
            <Loader2 size={13} className="animate-spin" />
          ) : (
            <div className="flex items-center gap-1.5">
              <span>Submit</span>
              <CornerDownLeft size={12} />
            </div>
          )}
        </Button>
      </form>
    </Card>
  );
}
