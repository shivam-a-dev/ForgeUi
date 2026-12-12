'use client';

import * as React from 'react';
import { CheckCircle2, Code2, FileCode2, GitBranch, ScanEye, Sparkles, Zap } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import {
  ORBIT_FILE_ROWS,
  ORBIT_PLAN_OPTIONS,
  ORBIT_PLAN_ROUTES,
  ORBIT_QA_CHECKS,
} from '@/components/marketing/marketingData';
import { cn } from 'cn';

interface OrbitalStageCardProps {
  stageClass: string;
  hiddenInitially?: boolean;
  headerTone: string;
  headerLabel: string;
  icon: React.ComponentType<{ className?: string }>;
  rightSlot: React.ReactNode;
  children: React.ReactNode;
}

function OrbitalStageCard({
  stageClass,
  hiddenInitially = true,
  headerTone,
  headerLabel,
  icon: Icon,
  rightSlot,
  children,
}: OrbitalStageCardProps) {
  return (
    <div
      className={cn(
        stageClass,
        hiddenInitially && 'opacity-0',
        'absolute inset-0 rounded-3xl border border-white/[0.1] bg-[#090D18]/95 backdrop-blur-xl p-6 shadow-2xl flex flex-col justify-between'
      )}
    >
      <div className={cn('flex items-center justify-between text-xs font-mono', headerTone)}>
        <span className="inline-flex items-center gap-1.5">
          <Icon className="size-4" />
          {headerLabel}
        </span>
        {rightSlot}
      </div>
      {children}
    </div>
  );
}

/**
 * Right-hand rotating circular orbit + 4 crossfading live ForgeUI stage cards.
 * Preserves `.orbital-right-stage`, `.orbital-ring-carrier`, and `.orbital-visual-0..3`
 * GSAP ScrollTrigger targets verbatim.
 */
export function OrbitalShowcaseStage() {
  return (
    <div className="orbital-right-stage lg:col-span-6 relative min-h-[460px] lg:h-full bg-[#101524] overflow-hidden flex items-center justify-center p-6 sm:p-12 border-t lg:border-t-0 lg:border-l border-white/[0.06]">
      {/* Giant rotating Outcrowd circular orbit */}
      <div
        aria-hidden="true"
        className="orbital-ring-carrier pointer-events-none absolute -right-[55%] top-1/2 -translate-y-1/2 size-[980px] rounded-full border border-dashed border-cyan-400/20 flex items-center justify-center"
      >
        <div className="size-[760px] rounded-full border border-indigo-400/20 relative">
          <span className="absolute -top-2 left-1/2 -translate-x-1/2 size-4 rounded-full bg-cyan-400 shadow-[0_0_24px_rgba(34,211,238,0.9)]" />
          <span className="absolute top-1/2 -left-2 -translate-y-1/2 size-3 rounded-full bg-indigo-400 shadow-[0_0_20px_rgba(99,102,241,0.9)]" />
          <span className="absolute -bottom-2 left-1/2 -translate-x-1/2 size-3.5 rounded-full bg-violet-400 shadow-[0_0_20px_rgba(167,139,250,0.9)]" />
        </div>
      </div>

      {/* 4 Crossfading Live ForgeUI Stage Mockups */}
      <div className="relative z-10 w-full max-w-md h-[320px]">
        <OrbitalStageCard
          stageClass="orbital-visual-0"
          hiddenInitially={false}
          headerTone="text-cyan-300"
          headerLabel="01 · Plan Mode"
          icon={Sparkles}
          rightSlot={
            <Badge
              variant="outline"
              className="h-auto rounded-full bg-indigo-500/20 border-indigo-400/30 px-2.5 py-0.5 text-[10px] font-mono text-cyan-300"
            >
              Interactive
            </Badge>
          }
        >
          <div className="space-y-3">
            <p className="text-sm text-neutral-200 font-medium">
              Select your workspace navigation &amp; chart density:
            </p>
            <div className="flex flex-wrap gap-2">
              {ORBIT_PLAN_OPTIONS.map((opt, idx) => (
                <Badge
                  key={opt}
                  variant="outline"
                  className={cn(
                    'h-auto rounded-xl px-3 py-1.5 text-xs font-normal',
                    idx === 0
                      ? 'bg-gradient-to-r from-indigo-500/25 to-cyan-500/25 border-cyan-400/40 text-white'
                      : 'bg-white/[0.03] border-white/[0.08] text-neutral-400'
                  )}
                >
                  {opt}
                </Badge>
              ))}
            </div>
          </div>
          <div className="grid grid-cols-3 gap-2 font-mono text-[11px] text-neutral-300">
            {ORBIT_PLAN_ROUTES.map((route) => (
              <div
                key={route}
                className="rounded-xl bg-white/[0.03] border border-white/[0.07] px-2.5 py-2 flex items-center gap-1.5"
              >
                <GitBranch className="size-3 text-indigo-400 shrink-0" />
                <span className="truncate">{route}</span>
              </div>
            ))}
          </div>
        </OrbitalStageCard>

        <OrbitalStageCard
          stageClass="orbital-visual-1"
          headerTone="text-indigo-300"
          headerLabel="02 · ReAct Builder Agent"
          icon={Code2}
          rightSlot={<span className="text-emerald-400">tsc + Vite Verified</span>}
        >
          <div className="space-y-2 font-mono text-xs">
            {ORBIT_FILE_ROWS.map((row) => (
              <div
                key={row.file}
                className="flex items-center justify-between rounded-xl bg-white/[0.03] border border-white/[0.06] px-3 py-2"
              >
                <span className="flex items-center gap-2 text-neutral-200 truncate">
                  <FileCode2 className={cn('size-3.5 shrink-0', row.color)} />
                  <span className="truncate">{row.file}</span>
                </span>
                <span className="text-[10px] text-neutral-500">{row.note}</span>
              </div>
            ))}
          </div>
        </OrbitalStageCard>

        <OrbitalStageCard
          stageClass="orbital-visual-2"
          headerTone="text-cyan-300"
          headerLabel="03 · Vite Production Build"
          icon={Zap}
          rightSlot={<span className="text-emerald-400">482ms</span>}
        >
          <div className="space-y-4">
            <div className="rounded-2xl bg-white/[0.03] border border-white/[0.07] p-4 space-y-2.5">
              <div className="flex justify-between text-xs font-mono">
                <span className="text-neutral-400">dist/assets/index.js</span>
                <span className="text-cyan-300">Compiled ✓</span>
              </div>
              <div className="h-2 rounded-full bg-white/[0.06] overflow-hidden">
                <div className="h-full w-full bg-gradient-to-r from-[#6366F1] via-[#4F7CF6] to-[#22D3EE]" />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="rounded-2xl bg-white/[0.03] border border-white/[0.07] p-3">
                <p className="font-mono text-[10px] text-neutral-500">RESTORE</p>
                <p className="mt-1 font-semibold text-white">Instant · $0 Cost</p>
              </div>
              <div className="rounded-2xl bg-white/[0.03] border border-white/[0.07] p-3">
                <p className="font-mono text-[10px] text-neutral-500">PARITY</p>
                <p className="mt-1 font-semibold text-emerald-300">Zero CDN Drift</p>
              </div>
            </div>
          </div>
        </OrbitalStageCard>

        <OrbitalStageCard
          stageClass="orbital-visual-3"
          headerTone="text-emerald-300"
          headerLabel="04 · Playwright Visual QA"
          icon={ScanEye}
          rightSlot={
            <Badge
              variant="outline"
              className="h-auto rounded-full bg-emerald-500/15 border-emerald-400/30 px-2.5 py-0.5 text-[10px] font-mono text-emerald-300"
            >
              Verified
            </Badge>
          }
        >
          <div className="space-y-2.5 text-xs">
            {ORBIT_QA_CHECKS.map((check) => (
              <div
                key={check.label}
                className="flex items-center justify-between rounded-xl bg-white/[0.03] border border-white/[0.06] px-3.5 py-2.5"
              >
                <span className="flex items-center gap-2 text-neutral-200">
                  <CheckCircle2 className="size-3.5 text-emerald-400 shrink-0" />
                  <span>{check.label}</span>
                </span>
                <span className="font-mono text-[10px] text-cyan-300">{check.score}</span>
              </div>
            ))}
          </div>
        </OrbitalStageCard>
      </div>
    </div>
  );
}
