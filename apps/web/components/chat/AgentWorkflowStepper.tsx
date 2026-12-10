// components/chat/AgentWorkflowStepper.tsx
'use client';

import * as React from 'react';
import { GraphUpdateEvent } from '@/lib/types';
import { 
  Stepper, 
  Step, 
  StepIndicator, 
  StepSeparator, 
  StepContent, 
  StepTitle, 
  StepDescription,
  StepStatus 
} from '@/components/ui/stepper';
import { AlertTriangle, Check, CheckCircle2, ChevronDown, ChevronUp, Layers, Sparkles, Square } from 'lucide-react';
import { cn } from 'cn';
import { LiveAgentViewer } from '@/components/preview/LiveAgentViewer';

const nodeTitleMap: Record<string, string> = {
  url_reference: 'Design Reference URL',
  blueprint_setup: 'Architecture & Brand Identity',
  builder_agent: 'Autonomous UI Builder & Live Verifier',
  router: 'Scope & Intent Classification',
  patch: 'Surgical Patch Planning',
  evolve: 'Feature Architecture Planning',
  planner: 'Layout & Architecture Planning',
  worker: 'Design System & Component Specs',
  synthesize: 'Blueprint Synthesis',
  generate_logo: 'Bespoke Brand Logo Generation',
  generate_code: 'Production React Code Generation',
  render_ui: 'Live Canvas Preview Rendering',
  syntax_fixer: 'Syntax Fixer',
  visual_refiner: 'Visual Polish & Refinement',
  visual_critic: 'Visual Verification & Quality Audit',
  summary: 'Prototype Finalized',
};

interface AgentWorkflowStepperProps {
  steps: GraphUpdateEvent[];
  isGenerating?: boolean;
  isExpanded?: boolean;
  onToggle?: () => void;
  onStop?: () => void;
  browserFrame?: string | null;
  browserAction?: string | null;
  className?: string;
}

/**
 * Vertical Stepper wrapper for agent pipeline execution.
 * Completed steps display a crisp emerald checkmark circle.
 * In-flight / pending steps display an animated theme gradient circle.
 */
export function AgentWorkflowStepper({
  steps,
  isGenerating = false,
  isExpanded = true,
  onToggle,
  onStop,
  browserFrame,
  browserAction,
  className,
}: AgentWorkflowStepperProps) {

  if (!steps || steps.length === 0) return null;

  const totalSteps = steps.length;
  const completedCount = isGenerating ? Math.max(0, totalSteps - 1) : totalSteps;

  return (
    <div
      className={cn(
        'mt-3.5 bg-[#06080E] border border-white/[0.05] rounded-xl overflow-hidden shadow-[inset_0_3px_8px_rgba(0,0,0,0.9),inset_0_1px_2px_rgba(0,0,0,0.95),inset_0_-1px_0_rgba(255,255,255,0.03),0_1px_2px_rgba(0,0,0,0.5)] transition-all',
        className
      )}
    >
      {/* Stepper Header with Collapse Toggle */}
      <button
        type="button"
        onClick={onToggle}
        className="w-full flex items-center justify-between p-3.5 text-left hover:bg-white/[0.02] transition-colors cursor-pointer group select-none"
        aria-expanded={isExpanded}
      >
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="size-6 rounded-lg bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center shrink-0">
            {isGenerating ? (
              <Sparkles size={13} className="text-cyan-400 animate-pulse" />
            ) : (
              <CheckCircle2 size={13} className="text-emerald-400" />
            )}
          </div>
          <span className="font-heading font-semibold text-white text-xs tracking-tight truncate">
            Workflow Pipeline
          </span>
        </div>

        <div className="flex items-center gap-2.5 shrink-0 ml-2">
          {isGenerating ? (
            <div className="flex items-center gap-2">
              <span className="text-[10px] font-mono text-cyan-300 bg-cyan-500/10 border border-cyan-500/30 px-2.5 py-0.5 rounded-full font-medium flex items-center gap-1.5 shadow-[0_0_8px_rgba(6,182,212,0.2)]">
                <span className="size-1.5 rounded-full bg-cyan-400 animate-pulse" />
                <span>In Progress</span>
              </span>
              {onStop && (
                <span
                  role="button"
                  tabIndex={0}
                  onClick={(e) => {
                    e.stopPropagation();
                    onStop();
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.stopPropagation();
                      e.preventDefault();
                      onStop();
                    }
                  }}
                  className="text-[11px] font-mono font-medium text-red-400 hover:text-red-300 bg-red-500/10 hover:bg-red-500/20 border border-red-500/30 hover:border-red-500/50 px-2 py-0.5 rounded-md flex items-center gap-1.5 transition-all cursor-pointer shadow-[0_0_8px_rgba(239,68,68,0.2)] active:scale-95 select-none"
                  title="Stop generation (Esc)"
                >
                  <Square size={9} className="fill-red-400 text-red-400" />
                  <span>Stop</span>
                </span>
              )}
            </div>
          ) : (
            <span className="text-[10px] font-mono text-emerald-300 bg-gradient-to-b from-emerald-500/20 to-emerald-600/10 border border-emerald-500/30 px-2.5 py-0.5 rounded-full font-semibold shadow-[0_1px_3px_rgba(0,0,0,0.3),inset_0_1px_0_rgba(255,255,255,0.15)]">
              {completedCount}/{totalSteps} Completed
            </span>
          )}

          <span className="text-[11px] font-mono text-neutral-400 group-hover:text-white flex items-center gap-1 transition-colors">
            <span>{isExpanded ? 'Hide' : 'Show steps'}</span>
            {isExpanded ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
          </span>
        </div>
      </button>

      {/* Stepper Vertical Items */}
      {isExpanded && (
        <div className="px-4 pb-4 pt-2 border-t border-white/[0.04]">
          <Stepper orientation="vertical">
            {steps.map((step, index) => {
              const isLast = index === totalSteps - 1;
              const isActive = isGenerating && isLast;
              const isCompleted = !isGenerating || index < totalSteps - 1;

              const status: StepStatus = isActive
                ? 'active'
                : isCompleted
                ? 'completed'
                : 'upcoming';

              const title =
                nodeTitleMap[step.node] ||
                step.node
                  .replace(/_/g, ' ')
                  .replace(/\b\w/g, (char) => char.toUpperCase());

              const isWarning =
                step.status === 'warning' ||
                (typeof step.message === 'string' && step.message.startsWith('⚠️'));

              return (
                <Step key={index} status={status} isLast={isLast}>
                  {/* Vertical connector line to next step */}
                  {!isLast && <StepSeparator status={status} />}

                  {/* Indicator Icon / Circle */}
                  <StepIndicator status={status}>
                    {status === 'completed' && isWarning && (
                      <AlertTriangle size={11} className="text-amber-400" />
                    )}

                    {status === 'completed' && !isWarning && (
                      <Check size={11} className="stroke-[3] text-emerald-400" />
                    )}

                    {status === 'active' && (
                      <div className="relative size-full rounded-full flex items-center justify-center p-[1.5px] bg-theme-gradient shadow-[0_0_10px_rgba(96,85,246,0.6)]">
                        <div className="size-full rounded-full bg-[#0A0D15] flex items-center justify-center">
                          <div className="size-2 rounded-full bg-theme-gradient animate-pulse shadow-[0_0_8px_rgba(0,194,255,0.8)]" />
                        </div>
                      </div>
                    )}
                  </StepIndicator>

                  {/* Step Title & Message */}
                  <StepContent>
                    <div className="flex items-center justify-between gap-2">
                      <StepTitle status={status}>{title}</StepTitle>
                      {isActive && (
                        <span className="text-[10px] font-mono text-cyan-400 italic shrink-0">
                          running...
                        </span>
                      )}
                    </div>
                    {step.message && (
                      <StepDescription className={isWarning ? 'text-amber-300/90' : undefined}>
                        {step.message}
                      </StepDescription>
                    )}
                    {/* Live Browser Screencast Viewport during Render & Verification */}
                    {isActive && (step.node === 'render_ui' || step.node === 'visual_critic') && browserFrame && (
                      <LiveAgentViewer
                        frame={browserFrame}
                        action={browserAction}
                        isGenerating={isGenerating}
                        compact={true}
                        className="mt-2.5 max-w-[440px]"
                      />
                    )}
                  </StepContent>

                </Step>
              );
            })}
          </Stepper>
        </div>
      )}
    </div>
  );
}
