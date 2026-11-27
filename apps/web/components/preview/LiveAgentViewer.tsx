// components/preview/LiveAgentViewer.tsx
'use client';

import * as React from 'react';
import { Eye, MousePointer2, Sparkles, Terminal, Activity } from 'lucide-react';
import { cn } from 'cn';

interface LiveAgentViewerProps {
  frame: string | null;
  action?: string | null;
  isGenerating?: boolean;
  className?: string;
  compact?: boolean;
}

/**
 * Real-time Live Browser Agent Screencast Viewport.
 * Displays CDP frames streaming from Chromium with injected visual cursor,
 * click ripples, and action telemetry in real time.
 */
export function LiveAgentViewer({
  frame,
  action,
  isGenerating = false,
  className,
  compact = false,
}: LiveAgentViewerProps) {
  if (!frame && !isGenerating) return null;

  return (
    <div
      className={cn(
        'relative rounded-xl overflow-hidden border border-cyan-500/30 bg-[#080B12] shadow-[0_4px_24px_rgba(0,0,0,0.6),0_0_20px_rgba(6,182,212,0.15)] flex flex-col',
        compact ? 'max-h-[340px]' : 'w-full h-full min-h-[380px]',
        className
      )}
    >
      {/* Top Telemetry Header */}
      <div className="h-9 px-3 bg-gradient-to-r from-[#0C121E] via-[#090E18] to-[#0C121E] border-b border-cyan-500/20 flex items-center justify-between shrink-0 select-none text-xs">
        <div className="flex items-center gap-2">
          {/* Live pulsing beacon */}
          <div className="relative flex items-center justify-center size-2.5">
            <span className="animate-ping absolute inline-flex size-full rounded-full bg-cyan-400 opacity-75" />
            <span className="relative inline-flex size-2 rounded-full bg-cyan-500" />
          </div>
          <span className="font-mono text-[11px] font-semibold text-cyan-300 tracking-wider flex items-center gap-1.5">
            <Eye size={12} className="text-cyan-400" />
            LIVE AGENT VIEW
          </span>
        </div>

        {/* Dynamic Action Badge */}
        {action && (
          <div className="flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-cyan-950/70 border border-cyan-500/30 text-cyan-200 text-[10px] font-mono truncate max-w-[260px] shadow-[0_0_10px_rgba(6,182,212,0.2)]">
            <MousePointer2 size={10} className="text-cyan-400 shrink-0 animate-bounce" />
            <span className="truncate">{action}</span>
          </div>
        )}

        <div className="flex items-center gap-1.5 text-[10px] font-mono text-slate-400">
          <Activity size={11} className="text-emerald-400 animate-pulse" />
          <span>CDP 30 FPS</span>
        </div>
      </div>

      {/* Main Viewport Screen */}
      <div className="relative flex-1 bg-black flex items-center justify-center overflow-hidden">
        {frame ? (
          <img
            src={frame}
            alt="Live Agent Browser View"
            className="w-full h-full object-contain pointer-events-none select-none transition-opacity duration-75"
          />
        ) : (
          <div className="flex flex-col items-center justify-center gap-3 p-6 text-center text-slate-400">
            <div className="size-10 rounded-xl bg-cyan-500/10 border border-cyan-500/20 flex items-center justify-center">
              <Sparkles size={18} className="text-cyan-400 animate-spin" />
            </div>
            <div className="space-y-1">
              <p className="text-xs font-medium text-slate-200">Connecting to Live Browser Session...</p>
              <p className="text-[10px] font-mono text-slate-500">Injecting telemetry and visual cursor</p>
            </div>
          </div>
        )}

        {/* Scanline overlay for aesthetic polish */}
        <div className="absolute inset-0 pointer-events-none bg-gradient-to-b from-transparent via-cyan-500/[0.015] to-transparent bg-[length:100%_4px] opacity-70" />
      </div>
    </div>
  );
}
