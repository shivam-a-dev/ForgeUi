// components/chat/AgentTimeline.tsx
'use client';

import { useState, useEffect, useMemo, useRef } from 'react';
import { useQueries } from '@tanstack/react-query';
import { GraphUpdateEvent, ChatTurn } from '@/lib/types';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Button } from '@/components/ui/button';
import { Tooltip } from '@/components/ui/tooltip';
import { FileText, Loader2, AlertCircle, User, CheckCircle2, RotateCcw, Undo2, Redo2, History, Pencil } from 'lucide-react';
import { isImageFile } from '@/hooks/useImagePaste';
import { ImagePreviewModal } from '@/components/ui/image-preview-modal';
import { getFileUrl } from '@/lib/api';
import { ForgeLogo } from '@/components/ui/forge-logo';
import { ShimmerLoadingText } from '@/components/chat/ShimmerLoadingText';
import { AgentWorkflowStepper } from '@/components/chat/AgentWorkflowStepper';
import { GenerationFailureCard } from '@/components/chat/GenerationFailureCard';
import { SuggestedRefinements } from '@/components/chat/SuggestedRefinements';
import { ClarificationCard } from '@/components/chat/ClarificationCard';
import { CopyMessageButton } from '@/components/chat/CopyMessageButton';
import { LinkifiedText } from '@/components/chat/LinkifiedText';
import { MarkdownMessage } from '@/components/chat/MarkdownMessage';
import { useGenerationStore } from '@/store/generationStore';
import { cn } from 'cn';

function formatMessageTimestamp(iso?: string | null): string | null {
  if (!iso) return null;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  const datePart = new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
  }).format(date);
  const timePart = new Intl.DateTimeFormat('en-US', {
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
  }).format(date);
  return `${datePart} at ${timePart}`;
}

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
  onRestoreVersion?: (turnId?: string) => void;
  onEditTurn?: (turnId: string, editedPrompt: string, attachedFiles?: string[]) => Promise<void> | void;
  isRestoring?: boolean;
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
  onRestoreVersion,
  onEditTurn,
  isRestoring = false,
}: AgentTimelineProps) {
  // Real-time browser agent screencast frame & action
  const activeRun = useGenerationStore((state) => projectId ? state.runs[projectId] : null);
  const browserStreamFrame = activeRun?.browserStreamFrame || null;
  const browserStreamAction = activeRun?.browserStreamAction || null;

  // Track which turns have their stepper expanded (default: expanded for active/latest turn)
  const [expandedTurns, setExpandedTurns] = useState<Record<string, boolean>>({});
  const [expandedRevertedGroups, setExpandedRevertedGroups] = useState<Record<string, boolean>>({});
  const [editingTurnId, setEditingTurnId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState<string>('');
  const [isSubmittingEdit, setIsSubmittingEdit] = useState<boolean>(false);

  const [enlargedImage, setEnlargedImage] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Reset inline edit & collapsed reverted group state when switching projects
  useEffect(() => {
    setEditingTurnId(null);
    setEditDraft('');
    setIsSubmittingEdit(false);
    setExpandedRevertedGroups({});
  }, [projectId]);

  const toggleRevertedGroup = (groupId: string) => {
    setExpandedRevertedGroups((prev) => ({
      ...prev,
      [groupId]: !prev[groupId],
    }));
  };

  const handleStartEdit = (turn: ChatTurn) => {
    if (isGenerating || isRestoring || isSubmittingEdit) return;
    setEditingTurnId(turn.id);
    setEditDraft(turn.userPrompt || '');
  };

  const handleCancelEdit = () => {
    if (isSubmittingEdit) return;
    setEditingTurnId(null);
    setEditDraft('');
  };

  const handleConfirmEdit = async (turn: ChatTurn) => {
    const trimmed = editDraft.trim();
    if (!trimmed || !onEditTurn || isSubmittingEdit || isGenerating || isRestoring) return;
    setIsSubmittingEdit(true);
    try {
      await onEditTurn(turn.id, trimmed, turn.attachedFiles || []);
      setEditingTurnId(null);
      setEditDraft('');
    } finally {
      setIsSubmittingEdit(false);
    }
  };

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

  // Track ordered ACTIVE (non-reverted) versioned turns so Undo always targets the previous active version on the branch
  const versionedTurns = useMemo(
    () => effectiveTurns.filter((t) => typeof t.version === 'number' && !t.isReverted),
    [effectiveTurns]
  );
  const latestVersionTurn = versionedTurns.length > 0 ? versionedTurns[versionedTurns.length - 1] : null;
  const previousVersionTurn = versionedTurns.length > 1 ? versionedTurns[versionedTurns.length - 2] : null;

  // Group consecutive reverted turns into collapsible "Reverted messages" pills (matching reference UX)
  const timelineEntries = useMemo(() => {
    type Entry =
      | { kind: 'reverted_group'; id: string; turns: ChatTurn[] }
      | { kind: 'turn'; turn: ChatTurn; turnIndex: number };

    const out: Entry[] = [];
    let revertedBuf: ChatTurn[] = [];

    const flushReverted = () => {
      if (revertedBuf.length === 0) return;
      out.push({
        kind: 'reverted_group',
        id: `reverted-${revertedBuf[0].id}`,
        turns: revertedBuf,
      });
      revertedBuf = [];
    };

    effectiveTurns.forEach((turn, idx) => {
      // Restore checkpoints are surfaced inline inside the collapsible Reverted messages pill (no redundant separate banner)
      if (turn.isRestore) {
        return;
      }
      if (turn.isReverted) {
        revertedBuf.push(turn);
        return;
      }
      flushReverted();
      out.push({ kind: 'turn', turn, turnIndex: idx });
    });
    flushReverted();
    return out;
  }, [effectiveTurns]);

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

        {/* Conversational Chat Turns (with collapsible Reverted messages groups) */}
        {timelineEntries.map((entry) => {
          if (entry.kind === 'reverted_group') {
            const isGroupExpanded = Boolean(expandedRevertedGroups[entry.id]);
            const latestRevertedVersionTurn = [...entry.turns]
              .reverse()
              .find((t) => typeof t.version === 'number');
            return (
              <div
                key={entry.id}
                className="rounded-2xl bg-[#11141C] border border-white/[0.08] overflow-hidden transition-all"
              >
                <div className="px-4 py-2 flex items-center justify-between gap-2 text-xs text-neutral-400">
                  <button
                    type="button"
                    onClick={() => toggleRevertedGroup(entry.id)}
                    aria-expanded={isGroupExpanded}
                    className="flex-1 text-left py-0.5 font-medium text-neutral-400 hover:text-neutral-200 transition-colors cursor-pointer select-none"
                  >
                    Reverted messages{entry.turns.length > 1 ? ` (${entry.turns.length})` : ''}
                  </button>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {latestRevertedVersionTurn && onRestoreVersion && !isGenerating && (
                      <Tooltip title={`Restore v${latestRevertedVersionTurn.version}`} side="top">
                        <button
                          type="button"
                          disabled={isRestoring}
                          onClick={(e) => {
                            e.stopPropagation();
                            onRestoreVersion(latestRevertedVersionTurn.id);
                          }}
                          aria-label={`Restore v${latestRevertedVersionTurn.version}`}
                          className="size-7 rounded-full text-neutral-400 hover:text-cyan-300 hover:bg-white/[0.08] flex items-center justify-center transition-all cursor-pointer disabled:opacity-50"
                        >
                          {isRestoring ? (
                            <Loader2 size={13} className="animate-spin text-cyan-400" />
                          ) : (
                            <RotateCcw size={13} />
                          )}
                        </button>
                      </Tooltip>
                    )}
                    <button
                      type="button"
                      onClick={() => toggleRevertedGroup(entry.id)}
                      aria-expanded={isGroupExpanded}
                      className="px-2 py-1 rounded-lg font-medium text-neutral-400 hover:text-neutral-200 hover:bg-white/[0.05] transition-colors cursor-pointer select-none"
                    >
                      {isGroupExpanded ? 'Hide' : 'Show'}
                    </button>
                  </div>
                </div>

                {isGroupExpanded && (
                  <div className="border-t border-white/[0.06] px-4 py-4 space-y-5 bg-[#0A0C12]/80">
                    {entry.turns.map((rTurn) => {
                      const rUserTime = formatMessageTimestamp(rTurn.userCreatedAt || rTurn.created_at);
                      const rAsstTime = formatMessageTimestamp(rTurn.assistantCreatedAt || rTurn.created_at);
                      const rSteps = (rTurn.steps || []).filter(
                        (s) => s.node && !['guardrail', 'user', 'summary', 'status', 'blocked', 'clarify'].includes(s.node)
                      );
                      const rCleanAsst = (rTurn.assistantMessage || '').replace(/^request blocked:?\s*/i, '').trim();
                      const rStepsOpen = Boolean(expandedTurns[rTurn.id]);
                      const isPreviewingReverted = activeTurnId === rTurn.id;

                      return (
                        <div key={rTurn.id} className="space-y-3.5 opacity-85">
                          {/* Desaturated Reverted User Prompt Bubble */}
                          <div className="flex flex-col items-end">
                            {rUserTime && (
                              <span className="text-[10px] text-neutral-500 mb-1 mr-1">
                                {rUserTime}
                              </span>
                            )}
                            <div className="rounded-2xl rounded-tr-xs bg-white/[0.04] border border-white/[0.08] px-4 py-2.5 max-w-[88%] text-sm text-neutral-400 leading-relaxed whitespace-pre-wrap break-words">
                              <LinkifiedText text={rTurn.userPrompt || ''} variant="reverted" />
                            </div>
                          </div>

                          {/* Desaturated Reverted AI Version Card & Response */}
                          <div className="space-y-3">
                            <div className="rounded-2xl bg-white/[0.025] border border-white/[0.08] p-3.5 space-y-3">
                              <div className="flex items-center justify-between gap-2">
                                <div className="flex items-center gap-2 min-w-0">
                                  <span className="text-xs font-medium text-neutral-300 truncate">
                                    {rTurn.version ? `Version v${rTurn.version}` : 'Reverted response'}
                                  </span>
                                  <span className="text-[10px] px-1.5 py-0.5 rounded-md bg-white/[0.05] text-neutral-500 border border-white/[0.07] shrink-0">
                                    Reverted
                                  </span>
                                </div>
                                {rAsstTime && (
                                  <span className="text-[10px] text-neutral-500 shrink-0">
                                    {rAsstTime}
                                  </span>
                                )}
                              </div>

                              {(rSteps.length > 0 || rTurn.version) && (
                                <div className="flex items-center gap-2">
                                  {rSteps.length > 0 && (
                                    <button
                                      type="button"
                                      onClick={() => toggleStepper(rTurn.id, rStepsOpen)}
                                      className="flex-1 h-8 px-3 rounded-full text-xs font-medium text-neutral-300 hover:text-white bg-white/[0.03] hover:bg-white/[0.07] border border-white/[0.1] transition-colors cursor-pointer"
                                    >
                                      {rStepsOpen ? 'Hide details' : 'Details'}
                                    </button>
                                  )}
                                  {rTurn.version && (
                                    <button
                                      type="button"
                                      onClick={() => onSelectTurn?.(isPreviewingReverted ? null : rTurn.id)}
                                      className={cn(
                                        'flex-1 h-8 px-3 rounded-full text-xs font-medium border transition-colors cursor-pointer',
                                        isPreviewingReverted
                                          ? 'bg-amber-500/15 text-amber-200 border-amber-400/40'
                                          : 'text-neutral-300 hover:text-white bg-white/[0.03] hover:bg-white/[0.07] border-white/[0.1]'
                                      )}
                                    >
                                      {isPreviewingReverted ? 'Previewing' : 'Preview'}
                                    </button>
                                  )}
                                  {rTurn.version && onRestoreVersion && !isGenerating && (
                                    <button
                                      type="button"
                                      disabled={isRestoring}
                                      onClick={() => onRestoreVersion(rTurn.id)}
                                      className="h-8 px-3.5 rounded-full text-xs font-medium text-neutral-300 hover:text-white bg-white/[0.05] hover:bg-white/[0.1] border border-white/[0.12] transition-colors cursor-pointer flex items-center gap-1.5 shrink-0 disabled:opacity-50"
                                      title={`Reapply v${rTurn.version}`}
                                    >
                                      <RotateCcw size={11} />
                                      <span>Restore</span>
                                    </button>
                                  )}
                                </div>
                              )}

                              {rStepsOpen && rSteps.length > 0 && (
                                <AgentWorkflowStepper
                                  steps={rSteps}
                                  isGenerating={false}
                                  isExpanded={true}
                                  onToggle={() => toggleStepper(rTurn.id, true)}
                                />
                              )}
                            </div>

                            {rCleanAsst && (
                              <div className="px-1 space-y-1.5">
                                <div className="text-sm text-neutral-400/90 leading-relaxed whitespace-pre-wrap">
                                  {rCleanAsst}
                                </div>
                                <div className="flex items-center">
                                  <CopyMessageButton text={rCleanAsst} side="top" />
                                </div>
                              </div>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          }

          const { turn, turnIndex } = entry;
          const isLastOverallTurn = turnIndex === effectiveTurns.length - 1;
          const isLatestVersionTurn = Boolean(latestVersionTurn && turn.id === latestVersionTurn.id);

          // Compact Lovable-style Restore Checkpoint Card (no fake "You" bubble, no phantom v4 badge)
          if (turn.isRestore) {
            const isForwardRedo = Boolean(
              turn.previousVersion && turn.restoredFromVersion && turn.previousVersion > turn.restoredFromVersion
            );
            const restoreTime = formatMessageTimestamp(turn.assistantCreatedAt || turn.created_at);
            return (
              <div key={turn.id} className="flex items-center justify-between gap-2.5 px-3.5 py-2.5 rounded-xl bg-[#0D111C] border border-cyan-500/20 shadow-[0_2px_10px_rgba(0,0,0,0.3)] text-xs">
                <div className="flex items-center gap-2 min-w-0">
                  <div className="size-6 rounded-lg bg-cyan-500/10 border border-cyan-500/25 flex items-center justify-center shrink-0">
                    <History size={12} className="text-cyan-400" />
                  </div>
                  <span className="text-neutral-200 font-medium truncate">
                    Restored to v{turn.restoredFromVersion ?? '?'}
                  </span>
                  {restoreTime && (
                    <span className="text-[10px] text-neutral-500 font-normal shrink-0">
                      {restoreTime}
                    </span>
                  )}
                </div>

                {isLastOverallTurn && turn.previousTurnId && onRestoreVersion && !isGenerating && (
                  <button
                    type="button"
                    disabled={isRestoring}
                    onClick={() => onRestoreVersion(turn.previousTurnId)}
                    className="h-6.5 px-2.5 rounded-lg text-[11px] font-medium text-neutral-300 hover:text-white bg-white/[0.04] hover:bg-white/[0.09] border border-white/[0.08] hover:border-white/[0.16] flex items-center gap-1.5 transition-all cursor-pointer shrink-0 disabled:opacity-50"
                    title={isForwardRedo ? `Redo edit and return to v${turn.previousVersion}` : `Return to v${turn.previousVersion}`}
                  >
                    {isRestoring ? (
                      <Loader2 size={11} className="animate-spin text-cyan-400" />
                    ) : isForwardRedo ? (
                      <Redo2 size={11} className="text-cyan-400" />
                    ) : (
                      <Undo2 size={11} className="text-cyan-400" />
                    )}
                    <span>{isForwardRedo ? `Redo v${turn.previousVersion}` : `Back to v${turn.previousVersion}`}</span>
                  </button>
                )}
              </div>
            );
          }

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

          const userTimestamp = formatMessageTimestamp(turn.userCreatedAt || turn.created_at);
          const assistantTimestamp = !isTurnGenerating
            ? formatMessageTimestamp(turn.assistantCreatedAt || turn.created_at)
            : null;
          const isEditingThisTurn = editingTurnId === turn.id;

          return (
            <div key={turn.id} className="space-y-4">
              {/* 1. User Prompt Chat Bubble OR Inline "Revert and resend message?" Editor */}
              {isEditingThisTurn ? (
                <div className="w-full space-y-2">
                  {userTimestamp && (
                    <div className="text-center text-[11px] text-neutral-400 font-normal">
                      {userTimestamp}
                    </div>
                  )}
                  <div className="w-full rounded-2xl bg-[#151822] border border-white/[0.12] p-4 shadow-[0_12px_32px_rgba(0,0,0,0.55)]">
                    <div className="text-sm font-semibold text-white mb-3">
                      Revert and resend message?
                    </div>
                    <textarea
                      value={editDraft}
                      onChange={(e) => setEditDraft(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Escape') {
                          e.preventDefault();
                          handleCancelEdit();
                        } else if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
                          e.preventDefault();
                          handleConfirmEdit(turn);
                        }
                      }}
                      rows={Math.min(8, Math.max(3, editDraft.split('\n').length + 1))}
                      autoFocus
                      disabled={isSubmittingEdit}
                      className="w-full rounded-xl bg-[#10131C] border border-blue-400/80 ring-1 ring-blue-400/35 px-3.5 py-2.5 text-sm text-white leading-relaxed resize-y outline-none focus:border-blue-400 focus:ring-2 focus:ring-blue-400/45 placeholder:text-neutral-500 disabled:opacity-60"
                      placeholder="Update your prompt..."
                    />
                    <p className="mt-3 text-xs text-neutral-400 leading-relaxed">
                      Your message will be updated, and the conversation continues from here. Changes after this point stay in the chat and can be reapplied anytime.
                    </p>
                    <div className="mt-4 pt-3 border-t border-white/[0.06] flex items-center justify-end gap-2.5">
                      <button
                        type="button"
                        disabled={isSubmittingEdit}
                        onClick={handleCancelEdit}
                        className="px-3.5 py-1.5 rounded-full text-xs font-medium text-neutral-300 hover:text-white hover:bg-white/[0.06] transition-colors cursor-pointer disabled:opacity-50"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        disabled={!editDraft.trim() || isSubmittingEdit || isGenerating || isRestoring}
                        onClick={() => handleConfirmEdit(turn)}
                        className="px-4 py-1.5 rounded-full text-xs font-medium text-white bg-white/[0.08] hover:bg-white/[0.14] border border-white/[0.18] hover:border-white/[0.3] transition-all cursor-pointer flex items-center gap-1.5 disabled:opacity-45 disabled:cursor-not-allowed"
                      >
                        {isSubmittingEdit && <Loader2 size={12} className="animate-spin text-cyan-400" />}
                        <span>{isSubmittingEdit ? 'Reverting...' : 'Revert and resend'}</span>
                      </button>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="flex flex-col items-end">
                  <div className="flex items-center gap-2 text-[11px] text-cyan-300 font-medium mb-1 mr-1">
                    {userTimestamp && (
                      <span className="text-[10px] text-neutral-500 font-normal">
                        {userTimestamp}
                      </span>
                    )}
                    <span className="flex items-center gap-1.5">
                      <span>You</span>
                      <User size={12} className="text-cyan-400" />
                    </span>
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
                    <LinkifiedText text={turn.userPrompt || ''} variant="user" />
                  </div>
                  {turn.userPrompt && (
                    <div className="mt-1 mr-0.5 flex items-center justify-end gap-1">
                      <CopyMessageButton text={turn.userPrompt} side="top" />
                      {onEditTurn && !isGenerating && (
                        <Tooltip title="Edit message" side="top">
                          <button
                            type="button"
                            disabled={isRestoring || isSubmittingEdit}
                            onClick={() => handleStartEdit(turn)}
                            aria-label="Edit message"
                            className="size-7 rounded-full text-neutral-400 hover:text-neutral-100 hover:bg-white/[0.09] flex items-center justify-center transition-all cursor-pointer disabled:opacity-50"
                          >
                            <Pencil size={13} />
                          </button>
                        </Tooltip>
                      )}
                    </div>
                  )}
                </div>
              )}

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
                  <div className="flex items-center gap-2 text-xs font-semibold text-neutral-200 mb-1.5 pl-1 pr-0.5 w-full">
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

                    {assistantTimestamp && (
                      <span className="text-[10px] text-neutral-500 font-normal">
                        {assistantTimestamp}
                      </span>
                    )}

                    {/* 1-Click Restore when previewing an older version in the timeline */}
                    {!isLatestVersionTurn &&
                      turn.version &&
                      activeTurnId === turn.id &&
                      onRestoreVersion &&
                      !isGenerating && (
                        <button
                          type="button"
                          disabled={isRestoring}
                          onClick={() => onRestoreVersion(turn.id)}
                          className="ml-auto text-[11px] font-medium px-2.5 py-0.5 rounded-full bg-amber-500/15 hover:bg-amber-500/25 text-amber-200 border border-amber-400/35 transition-all cursor-pointer flex items-center gap-1 disabled:opacity-50"
                          title={`Restore v${turn.version} as the active version`}
                        >
                          {isRestoring ? (
                            <Loader2 size={10} className="animate-spin" />
                          ) : (
                            <RotateCcw size={10} />
                          )}
                          <span>{isRestoring ? 'Restoring...' : `Restore v${turn.version}`}</span>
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
                        <MarkdownMessage
                          text={turn.assistantMessage.replace(/^request blocked:?\s*/i, '')}
                        />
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

                  {/* Bottom-left icon-only message actions (Copy + Undo latest edit) */}
                  {(() => {
                    const cleanAssistantText = (turn.assistantMessage || '').replace(/^request blocked:?\s*/i, '').trim();
                    const canCopyResponse = Boolean(cleanAssistantText) && !isTurnGenerating && turn.status !== 'awaiting_input';
                    const canUndoLatest = Boolean(
                      isLatestVersionTurn &&
                      previousVersionTurn &&
                      onRestoreVersion &&
                      !isTurnGenerating &&
                      !isGenerating &&
                      turn.status !== 'awaiting_input'
                    );
                    if (!canCopyResponse && !canUndoLatest) return null;
                    return (
                      <div className="mt-1.5 ml-0.5 flex items-center gap-1">
                        {canCopyResponse && (
                          <CopyMessageButton text={cleanAssistantText} side="top" />
                        )}
                        {canUndoLatest && previousVersionTurn && onRestoreVersion && (
                          <Tooltip title="Undo latest edit" side="top">
                            <button
                              type="button"
                              disabled={isRestoring}
                              onClick={() => onRestoreVersion(previousVersionTurn.id)}
                              aria-label="Undo latest edit"
                              className="size-7 rounded-full text-neutral-400 hover:text-neutral-100 hover:bg-white/[0.09] flex items-center justify-center transition-all cursor-pointer disabled:opacity-50"
                            >
                              {isRestoring ? (
                                <Loader2 size={14} className="animate-spin text-cyan-400" />
                              ) : (
                                <Undo2 size={14} />
                              )}
                            </button>
                          </Tooltip>
                        )}
                      </div>
                    );
                  })()}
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