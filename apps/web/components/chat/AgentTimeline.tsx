// components/chat/AgentTimeline.tsx
'use client';

import { useState, useEffect, useMemo, useRef } from 'react';
import { useQueries } from '@tanstack/react-query';
import { GraphUpdateEvent, ChatTurn } from '@/lib/types';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Button } from '@/components/ui/button';
import { FileText, Loader2, AlertCircle, User, CheckCircle2, RotateCcw } from 'lucide-react';
import { isImageFile } from '@/hooks/useImagePaste';
import { ImagePreviewModal } from '@/components/ui/image-preview-modal';
import { getFileUrl } from '@/lib/api';
import { ForgeLogo } from '@/components/ui/forge-logo';
import { ShimmerLoadingText } from '@/components/chat/ShimmerLoadingText';
import { AgentWorkflowStepper } from '@/components/chat/AgentWorkflowStepper';
import { GenerationFailureCard } from '@/components/chat/GenerationFailureCard';
import { SuggestedRefinements } from '@/components/chat/SuggestedRefinements';
import { ClarificationCard } from '@/components/chat/ClarificationCard';
import { useGenerationStore } from '@/store/generationStore';
import { cn } from 'cn';

interface AgentTimelineProps {
  projectId?: string;
  chatTurns?: ChatTurn[];
  events?: GraphUpdateEvent[];
  projectFiles?: string[];
  isGenerating: boolean;
  isLoading?: boolean;
  error?: string | null;
  onSelectSuggestion?: (prompt: string) => void;
  onRetryTurn?: (turnId: string, prompt: string, attachedFiles?: string[]) => void;
  onAnswerClarification?: (answer: string, action?: 'answer' | 'skip', category?: string, payload?: Record<string, any>) => Promise<void> | void;
  onStop?: () => void;
  activeTurnId?: string | null;
  onSelectTurn?: (turnId: string | null) => void;
}

export default function AgentTimeline({
  projectId,
  chatTurns = [],
  events = [],
  projectFiles = [],
  isGenerating,
  isLoading,
  error,
  onSelectSuggestion,
  onRetryTurn,
  onAnswerClarification,
  onStop,
  activeTurnId,
  onSelectTurn,
}: AgentTimelineProps) {
  // Real-time browser agent screencast frame & action
  const activeRun = useGenerationStore((state) => projectId ? state.runs[projectId] : null);
  const browserStreamFrame = activeRun?.browserStreamFrame || null;
  const browserStreamAction = activeRun?.browserStreamAction || null;

  // Track which turns have their stepper expanded (default: expanded for active/latest turn)
  const [expandedTurns, setExpandedTurns] = useState<Record<string, boolean>>({});

  const [enlargedImage, setEnlargedImage] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Auto-expand any active/generating turn; completed turns collapse by default to save space
  useEffect(() => {
    if (chatTurns.length > 0) {
      const latestTurn = chatTurns[chatTurns.length - 1];
      if (latestTurn.status === 'working') {
        setExpandedTurns(prev => ({
          ...prev,
          [latestTurn.id]: true
        }));
      }
    }
  }, [chatTurns]);

  // Auto-scroll to bottom on updates
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [chatTurns, events, isGenerating]);

  const toggleStepper = (turnId: string, currentExpanded: boolean) => {
    setExpandedTurns(prev => ({
      ...prev,
      [turnId]: !currentExpanded
    }));
  };

  // Fallback: If chatTurns is empty but raw events exist
  const effectiveTurns: ChatTurn[] = chatTurns.length > 0 ? chatTurns : (events.length > 0 ? [{
    id: 'turn-legacy',
    userPrompt: events.find(e => e.node === 'user')?.message || 'UI Generation Request',
    attachedFiles: projectFiles,
    assistantMessage: events.find(e => e.node === 'summary')?.message || null,
    steps: events.filter(e => e.node && !['guardrail', 'user', 'summary', 'status'].includes(e.node)),
    suggestions: events.find(e => e.node === 'summary')?.suggestions || [],
    status: isGenerating ? 'working' : 'completed',
    error: error
  }] : []);

  // Extract unique image file names across turns
  const imageFileNames = useMemo(() => {
    const names: string[] = [];
    effectiveTurns.forEach((turn) => {
      turn.attachedFiles?.forEach((fname) => {
        if (isImageFile(fname) && !names.includes(fname)) {
          names.push(fname);
        }
      });
    });
    return names;
  }, [effectiveTurns]);

  // Fetch signed download URLs for all attached images across turns with TanStack useQueries
  const imageUrlQueries = useQueries({
    queries: imageFileNames.map((fname) => ({
      queryKey: ['file-url', projectId, fname],
      queryFn: () => getFileUrl(projectId!, fname),
      enabled: Boolean(projectId),
      staleTime: 10 * 60 * 1000,
    })),
  });

  const imageUrls = useMemo(() => {
    const map: Record<string, string> = {};
    imageFileNames.forEach((fname, i) => {
      const url = imageUrlQueries[i]?.data;
      if (url) map[fname] = url;
    });
    return map;
  }, [imageFileNames, imageUrlQueries]);

  return (
    <ScrollArea className="flex-1 h-full">
      <div className="p-4 space-y-6">

        {/* Loading state */}
        {isLoading && effectiveTurns.length === 0 && (
          <div className="flex flex-col items-center justify-center gap-3 text-slate-400 text-sm mt-16 py-8">
            <Loader2 size={24} className="animate-spin text-indigo-400" />
            <span className="font-medium text-slate-300">Loading conversation history...</span>
          </div>
        )}

        {/* Empty state */}
        {!isLoading && effectiveTurns.length === 0 && !isGenerating && (
          <div className="flex flex-col items-center justify-center text-center mt-6 py-6 px-4">
            <div className="mb-3">
              <ForgeLogo size={52} glow={true} animated={false} />
            </div>
            <h1 className="text-3xl text-white  leading-relaxed mb-4 font-sans">
              What's on your mind ?
            </h1>
            <div className="flex flex-col gap-2.5 w-full max-w-[340px]">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => onSelectSuggestion && onSelectSuggestion("Create a modern SaaS analytics dashboard with interactive metric cards, revenue trends, and filterable data tables.")}
                className="text-xs justify-between h-auto py-3 px-3.5 bg-gradient-to-b from-[#141926] to-[#0D111A] hover:from-[#192030] hover:to-[#101521] border border-white/[0.08] hover:border-cyan-500/40 text-neutral-200 rounded-xl w-full group cursor-pointer text-left shadow-[0_3px_10px_rgba(0,0,0,0.35),inset_0_1px_0_rgba(255,255,255,0.1),inset_0_-1px_0_rgba(0,0,0,0.3)] transition-all active:scale-[0.99]"
              >
                <div className="flex items-center gap-2 truncate">
                  <span className="text-sm">📊</span>
                  <span className="truncate font-medium">SaaS Analytics Dashboard</span>
                </div>
                <span className="text-cyan-400 text-[11px] font-mono opacity-0 group-hover:opacity-100 transition-opacity shrink-0">Try ↗</span>
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => onSelectSuggestion && onSelectSuggestion("Build a modern Learning Management System (LMS) with interactive course modules, video progress tracking, and student quiz dashboard.")}
                className="text-xs justify-between h-auto py-3 px-3.5 bg-gradient-to-b from-[#141926] to-[#0D111A] hover:from-[#192030] hover:to-[#101521] border border-white/[0.08] hover:border-cyan-500/40 text-neutral-200 rounded-xl w-full group cursor-pointer text-left shadow-[0_3px_10px_rgba(0,0,0,0.35),inset_0_1px_0_rgba(255,255,255,0.1),inset_0_-1px_0_rgba(0,0,0,0.3)] transition-all active:scale-[0.99]"
              >
                <div className="flex items-center gap-2 truncate">
                  <span className="text-sm">🎓</span>
                  <span className="truncate font-medium">LMS Learning Platform</span>
                </div>
                <span className="text-cyan-400 text-[11px] font-mono opacity-0 group-hover:opacity-100 transition-opacity shrink-0">Try ↗</span>
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => onSelectSuggestion && onSelectSuggestion("Design a collaborative Kanban project management board with drag-and-drop task cards, sprint filters, and team activity timeline.")}
                className="text-xs justify-between h-auto py-3 px-3.5 bg-gradient-to-b from-[#141926] to-[#0D111A] hover:from-[#192030] hover:to-[#101521] border border-white/[0.08] hover:border-cyan-500/40 text-neutral-200 rounded-xl w-full group cursor-pointer text-left shadow-[0_3px_10px_rgba(0,0,0,0.35),inset_0_1px_0_rgba(255,255,255,0.1),inset_0_-1px_0_rgba(0,0,0,0.3)] transition-all active:scale-[0.99]"
              >
                <div className="flex items-center gap-2 truncate">
                  <span className="text-sm">📋</span>
                  <span className="truncate font-medium">Kanban Project Workspace</span>
                </div>
                <span className="text-cyan-400 text-[11px] font-mono opacity-0 group-hover:opacity-100 transition-opacity shrink-0">Try ↗</span>
              </Button>
            </div>
          </div>
        )}

        {/* Conversational Chat Turns */}
        {effectiveTurns.map((turn) => {
          const msgLower = (turn.assistantMessage || '').toLowerCase();
          const isTurnGenerating = turn.status === 'working' || (Boolean(isGenerating) && turn.id === effectiveTurns[effectiveTurns.length - 1]?.id);
          const isTurnFailed =
            !isTurnGenerating &&
            (turn.status === 'error' ||
              Boolean(turn.error) ||
              msgLower.startsWith('generation failed') ||
              msgLower.includes('consuming input failed') ||
              msgLower.includes('server closed the connection'));
          const msgLooksLikeError =
            msgLower.startsWith('generation failed') ||
            msgLower.includes('consuming input failed') ||
            msgLower.includes('server closed the connection') ||
            msgLower.includes('rate limit');
          const rawErrorText =
            turn.error ||
            (isTurnFailed && msgLooksLikeError && turn.assistantMessage
              ? turn.assistantMessage
              : 'Generation was interrupted. Please retry.');

          // Filter out guardrail, user, summary, status, blocked, clarify from stepper steps
          const steps = (turn.steps || []).filter(
            s => s.node && !['guardrail', 'user', 'summary', 'status', 'blocked', 'clarify'].includes(s.node)
          );
          // Only show workflow stepper if actual pipeline work occurred (not a blocked message)
          const hasRealPipelineWork = steps.some(s => s.node !== 'error');
          const visibleSteps = hasRealPipelineWork ? steps : [];
          const isExpanded = expandedTurns[turn.id] !== undefined
            ? expandedTurns[turn.id]
            : isTurnGenerating;

          return (
            <div key={turn.id} className="space-y-4">
              {/* 1. User Prompt Chat Bubble (Right-aligned, chat pill with theme gradient and tactile neumorphic rim) */}
              <div className="flex flex-col items-end">
                <div className="flex items-center gap-1.5 text-[11px] text-cyan-300 font-medium mb-1 mr-1">
                  <span>You</span>
                  <User size={12} className="text-cyan-400" />
                </div>
                <div className="bg-theme-gradient text-white rounded-2xl rounded-tr-xs px-5 py-2 border-white/20 shadow-[0_4px_14px_rgba(0,0,0,0.35)] max-w-[88%] text-sm leading-relaxed whitespace-pre-wrap break-words">
                  {/* Attached files and square images in user prompt bubble */}
                  {turn.attachedFiles && turn.attachedFiles.length > 0 && (() => {
                    const turnImages = turn.attachedFiles.filter(isImageFile);
                    const turnDocs = turn.attachedFiles.filter((f) => !isImageFile(f));

                    return (
                      <div className="flex flex-wrap items-center gap-2 mb-2 pb-2 border-b border-white/20">
                        {/* Square Image Previews */}
                        {turnImages.map((fname, idx) => {
                          const src = imageUrls[fname];
                          return (
                            <div
                              key={idx}
                              onClick={() => src && setEnlargedImage(src)}
                              className="size-16 aspect-square rounded-xl overflow-hidden border border-white/25 bg-black/20 hover:border-white/50 cursor-pointer shadow-md transition-all hover:scale-105 shrink-0"
                              title="Click to enlarge image preview"
                            >
                              {src ? (
                                <img
                                  src={src}
                                  alt="Attached preview"
                                  className="w-full h-full object-cover"
                                />
                              ) : (
                                <div className="w-full h-full flex items-center justify-center">
                                  <Loader2 size={16} className="animate-spin text-indigo-300" />
                                </div>
                              )}
                            </div>
                          );
                        })}

                        {/* Non-image Document pills with filename */}
                        {turnDocs.map((fname, fIdx) => (
                          <span
                            key={fIdx}
                            className="text-[11px] font-mono bg-indigo-900/80 text-indigo-200 px-2 py-0.5 rounded-md border-indigo-400/40 flex items-center gap-1 shadow-sm"
                          >
                            <FileText size={11} className="text-indigo-300" />
                            <span>{fname}</span>
                          </span>
                        ))}
                      </div>
                    );
                  })()}
                  {turn.userPrompt}
                </div>
              </div>

              {/* 2. AI Assistant Response OR Failure Card */}
              {isTurnFailed ? (
                <GenerationFailureCard
                  userPrompt={turn.userPrompt}
                  errorText={rawErrorText}
                  onRetry={(prompt) => (onRetryTurn ? onRetryTurn(turn.id, prompt, turn.attachedFiles) : onSelectSuggestion?.(prompt))}
                  isGenerating={isGenerating}
                />
              ) : (
                <div className="flex flex-col items-start w-full">
                  {/* Assistant header */}
                  <div className="flex items-center gap-2 text-xs font-semibold text-neutral-200 mb-1.5 ml-1">
                    <ForgeLogo size={18} glow={false} />
                    <span>Forge Agent</span>

                    {turn.status === 'awaiting_input' && (
                      <span className="flex items-center gap-1.5 text-[10px] text-cyan-300 font-medium bg-cyan-500/10 px-2 py-0.5 rounded-full border border-cyan-500/25">
                        <span className="w-1.5 h-1.5 bg-cyan-400 rounded-full animate-pulse" />
                        Clarification Needed
                      </span>
                    )}

                    {turn.version && (
                      <button
                        type="button"
                        onClick={() => onSelectTurn?.(turn.id === activeTurnId ? null : turn.id)}
                        className={cn(
                          "text-[10px] font-mono px-2 py-0.5 rounded-full border transition-all cursor-pointer flex items-center gap-1",
                          activeTurnId === turn.id
                            ? "bg-amber-500/20 text-amber-300 border-amber-500/40 shadow-sm"
                            : "bg-cyan-500/10 text-cyan-400 border-cyan-500/25 hover:bg-cyan-500/20"
                        )}
                        title={activeTurnId === turn.id ? "Currently viewing this version. Click to view latest." : `Preview version ${turn.version}`}
                      >
                        <span>v{turn.version}</span>
                        {activeTurnId === turn.id && <span className="text-[9px] text-amber-400 font-sans font-normal">(Viewing)</span>}
                      </button>
                    )}

                    {turn.status === 'stopped' && (
                      <span className="flex items-center gap-1.5 text-[11px] text-neutral-400 font-normal bg-white/5 px-2 py-0.5 rounded-full border border-white/10 ml-auto">
                        <span className="w-1.5 h-1.5 bg-neutral-400 rounded-full" />
                        Stopped
                      </span>
                    )}
                  </div>

                  {/* If actively awaiting clarification, show the interactive ClarificationCard */}
                  {turn.status === 'awaiting_input' && turn.clarification ? (
                    <div className="w-full">
                      <ClarificationCard
                        projectId={projectId || ''}
                        clarification={turn.clarification}
                        onAnswer={(ans, act, cat, payload) => onAnswerClarification?.(ans, act, cat, payload)}
                        disabled={isGenerating}
                      />
                    </div>
                  ) : (
                    /* Bubble Container: Elevated tactile neumorphic surface */
                    <div className="bg-gradient-to-b from-[#121622] to-[#0A0D15] border-t border-white/[0.12] border-x border-white/[0.06] border-b border-black/60 rounded-2xl rounded-tl-xs p-5 shadow-[0_10px_28px_rgba(0,0,0,0.55),0_2px_6px_rgba(0,0,0,0.4),inset_0_1px_0_rgba(255,255,255,0.1),inset_0_-1px_0_rgba(0,0,0,0.5)] w-full text-neutral-200">
                      {/* Part A: AI Response Message */}
                      {turn.assistantMessage ? (
                        <div className="text-sm text-slate-200 leading-relaxed font-normal whitespace-pre-wrap">
                          {turn.assistantMessage.replace(/^request blocked:?\s*/i, '')}
                        </div>
                      ) : isTurnGenerating ? (
                        <ShimmerLoadingText />
                      ) : null}

                      {/* Display previously answered clarification choice if present */}
                      {turn.answeredClarification && (
                        <div className="mt-2.5 flex items-center gap-2 px-3 py-1.5 rounded-lg bg-cyan-500/10 border border-cyan-500/20 text-xs text-cyan-300">
                          <CheckCircle2 size={13} className="text-cyan-400 shrink-0" />
                          <span className="text-neutral-400">Selected:</span>
                          <span className="font-medium text-white">{turn.answeredClarification}</span>
                        </div>
                      )}

                      {/* Part B: Vertical Stepper Workflow Pipeline */}
                      {visibleSteps.length > 0 && (
                        <AgentWorkflowStepper
                          steps={visibleSteps}
                          isGenerating={isTurnGenerating}
                          isExpanded={isExpanded}
                          onToggle={() => toggleStepper(turn.id, isExpanded)}
                          onStop={onStop}
                          browserFrame={isTurnGenerating ? browserStreamFrame : null}
                          browserAction={isTurnGenerating ? browserStreamAction : null}
                        />
                      )}


                      {/* Retry button for stopped runs */}
                      {turn.status === 'stopped' && !isTurnGenerating && (
                        <div className="mt-3.5 pt-3 border-t border-white/[0.06] flex items-center justify-between gap-3">
                          <span className="text-xs text-neutral-400">
                            Want to continue building this prompt?
                          </span>
                          <Button
                            type="button"
                            size="sm"
                            disabled={isGenerating}
                            onClick={() => {
                              const retryPrompt = turn.answeredClarification
                                ? `${turn.userPrompt}\n\nSelected direction: ${turn.answeredClarification}`
                                : turn.userPrompt;
                              if (onRetryTurn) {
                                onRetryTurn(turn.id, retryPrompt, turn.attachedFiles);
                              } else {
                                onSelectSuggestion?.(retryPrompt);
                              }
                            }}
                            className="h-7.5 px-3 rounded-lg text-xs font-medium bg-theme-gradient text-white border border-white/15 shadow-sm hover:opacity-95 transition-all cursor-pointer gap-1.5 shrink-0"
                          >
                            <RotateCcw size={13} />
                            <span>Retry</span>
                          </Button>
                        </div>
                      )}

                      {/* Part C: Suggested Refinements (ONLY shown if NOT failed and suggestions exist) */}
                      <SuggestedRefinements
                        suggestions={turn.suggestions}
                        onSelectSuggestion={onSelectSuggestion}
                        disabled={isGenerating}
                      />
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}

        {/* Global error banner if exists outside turns */}
        {error && !effectiveTurns.some(t => t.error === error) && (
          <div className="mt-4 p-3 bg-red-950/40 border border-red-800/60 rounded-lg text-red-300 text-xs flex items-start gap-2">
            <AlertCircle size={14} className="text-red-400 shrink-0 mt-0.5" />
            <div className="flex-1">
              <span className="font-semibold block mb-0.5">Generation Error</span>
              <span className="text-slate-300 break-words">{error}</span>
            </div>
          </div>
        )}

        {/* Scroll anchor */}
        <div ref={messagesEndRef} />
      </div>

      {/* Enlarged image preview modal */}
      <ImagePreviewModal
        isOpen={!!enlargedImage}
        imageUrl={enlargedImage}
        onClose={() => setEnlargedImage(null)}
      />
    </ScrollArea>
  );
}