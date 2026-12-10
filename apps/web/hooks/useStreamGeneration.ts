// hooks/useStreamGeneration.ts
import { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { GraphUpdateEvent, ChatTurn, RouteOption } from '../lib/types';
import { getProjectHistory, getGenerationStatus, restoreProjectVersion, prepareEditTurn } from '../lib/api';
import { broadcastProjectEvent } from './useProjectCollaboration';
import { useGenerationStore } from '../store/generationStore';
import { streamService } from '../services/streamService';

export function useStreamGeneration(projectId?: string, initialMessages?: any[]) {
  const queryClient = useQueryClient();
  const [localProjectFiles, setLocalProjectFiles] = useState<string[]>([]);
  const [localSuggestions, setLocalSuggestions] = useState<string[]>([]);
  const [activeTurnId, setActiveTurnId] = useState<string | null>(null);
  const [isRestoring, setIsRestoring] = useState<boolean>(false);

  // Reset local state on project switch
  useEffect(() => {
    setLocalProjectFiles([]);
    setLocalSuggestions([]);
    setActiveTurnId(null);
  }, [projectId]);

  // Subscribe to the global Zustand generation store for live/in-flight streaming
  const runState = useGenerationStore(
    useCallback((state) => (projectId ? state.runs[projectId] : undefined), [projectId])
  );

  // Scalable React Query cache for project history (Stale-While-Revalidate)
  const {
    data: rawProjectHistory,
    isLoading: isHistoryLoading,
  } = useQuery({
    queryKey: ['project-history', projectId],
    queryFn: () => getProjectHistory(projectId!),
    enabled: Boolean(projectId),
    staleTime: 5 * 60 * 1000, // 5 minutes fresh: instant navigation without refetching
    gcTime: 30 * 60 * 1000, // Retain in memory for 30 minutes
  });

  // Guard against any single-render stale project mismatch during client transitions
  const projectHistory =
    rawProjectHistory && (!rawProjectHistory.project_id || rawProjectHistory.project_id === projectId)
      ? rawProjectHistory
      : undefined;

  // Only show loading spinner on initial cold load, never when switching back to cached projects
  const isLoadingHistory = isHistoryLoading && !projectHistory;

  // Reconnect to in-progress stream if generation was running in background
  useEffect(() => {
    if (!projectId || !projectHistory) return;

    const checkAndAttach = async () => {
      try {
        const statusRes = await getGenerationStatus(projectId);
        if (statusRes.is_running && !streamService.isStreaming(projectId)) {
          console.log(`[useStreamGeneration] Reconnecting to in-progress stream for ${projectId}`);
          streamService.attachToStream(projectId);
        } else if (!statusRes.is_running) {
          // Backend is not actively running — ensure store is not stuck in generating state
          const currentRun = useGenerationStore.getState().runs[projectId];
          if (currentRun?.isGenerating) {
            useGenerationStore.getState().stopRun(projectId);
          }
        }
      } catch (err) {
        console.warn(`[useStreamGeneration] Generation status check failed for ${projectId}:`, err);
      }
    };

    checkAndAttach();
  }, [projectId, projectHistory]);

  // Active generation state
  const isGenerating = Boolean(runState?.isGenerating);

  // Parse historical chat turns
  const historyTurns = useMemo(() => {
    if (!projectHistory) return [];

    const sanitizeTurn = (turn: ChatTurn): ChatTurn => {
      const msg = turn.assistantMessage || '';
      const isFailed =
        turn.status === 'error' ||
        Boolean(turn.error) ||
        msg.toLowerCase().startsWith('generation failed') ||
        msg.toLowerCase().includes('consuming input failed') ||
        msg.toLowerCase().includes('server closed the connection') ||
        (!isGenerating && turn.status === 'working' && !turn.clarification);

      if (isFailed) {
        const msgLooksLikeError =
          msg.toLowerCase().startsWith('generation failed') ||
          msg.toLowerCase().includes('consuming input failed') ||
          msg.toLowerCase().includes('server closed the connection') ||
          msg.toLowerCase().includes('rate limit');
        return {
          ...turn,
          status: 'error',
          assistantMessage: undefined,
          suggestions: [],
          error: turn.error || (msgLooksLikeError ? msg : 'Generation was interrupted. Please retry.'),
        };
      }
      return turn;
    };

    if (projectHistory.chat_turns && projectHistory.chat_turns.length > 0) {
      return projectHistory.chat_turns.map(sanitizeTurn);
    }

    const rawEvents = projectHistory.events || [];
    const stepperSteps = rawEvents.filter(
      (evt: GraphUpdateEvent) => evt.node && !['guardrail', 'user', 'summary', 'status'].includes(evt.node)
    );

    const summaryEvt = rawEvents.find((e: GraphUpdateEvent) => e.node === 'summary');
    const summaryMsg =
      projectHistory.summary_message ||
      summaryEvt?.message ||
      (projectHistory.react_code ? 'I have generated the React component prototype with your requested design.' : null);

    if (projectHistory.user_request || summaryMsg || stepperSteps.length > 0) {
      const rawTurn: ChatTurn = {
        id: `turn-history-${projectId}`,
        userPrompt: projectHistory.user_request || 'Generate UI Prototype',
        attachedFiles: projectHistory.files || [],
        assistantMessage: summaryMsg || undefined,
        steps: stepperSteps,
        suggestions: projectHistory.suggestions || summaryEvt?.suggestions || [],
        status: (projectHistory.status === 'failed' ? 'error' : 'completed') as ChatTurn['status'],
        error: projectHistory.error,
      };
      return [sanitizeTurn(rawTurn)];
    }

    return [];
  }, [projectHistory, projectId, isGenerating]);

  // Combine historical chat turns with completed session turns and active in-flight live turn
  const chatTurns = useMemo(() => {
    const sessionCompleted = runState?.completedTurns || [];
    const turns: ChatTurn[] = [...historyTurns];
    const turnMap = new Map<string, ChatTurn>();
    for (const t of turns) {
      turnMap.set(t.id, t);
    }

    // Only add sessionCompleted turns if they aren't already represented in history
    for (const st of sessionCompleted) {
      if (turnMap.has(st.id)) continue;
      // Never render synthetic reattach/clarification placeholders as standalone duplicate turns
      const isSyntheticPlaceholder =
        st.id.startsWith('turn-reattach-') ||
        st.userPrompt === 'UI Generation Request' ||
        st.userPrompt === 'Clarification';
      if (isSyntheticPlaceholder && turns.length > 0) continue;
      // Prevent duplicate by prompt or identical error on the latest turn
      const isAlreadyInHistory = turns.some(
        (ht) =>
          ht.userPrompt.trim() === st.userPrompt.trim() ||
          (Boolean(st.error) && ht.error === st.error)
      );
      if (!isAlreadyInHistory) {
        turns.push(st);
        turnMap.set(st.id, st);
      }
    }

    if (runState?.liveTurn) {
      const live = runState.liveTurn;
      let matchIdx = turns.findIndex((t) => t.id === live.id);

      // If the live turn was created with a generic placeholder (e.g. from pauseForClarification or answerClarification),
      // merge it into the existing active turn rather than spawning a duplicate "Clarification" user bubble!
      if (matchIdx < 0 && (live.userPrompt === 'Clarification' || live.userPrompt === 'UI Generation Request') && turns.length > 0) {
        matchIdx = turns.length - 1;
      }

      if (matchIdx >= 0) {
        turns[matchIdx] = {
          ...turns[matchIdx],
          ...live,
          error: live.status === 'error' ? live.error : undefined,
          userPrompt: (live.userPrompt === 'Clarification' || live.userPrompt === 'UI Generation Request')
            ? turns[matchIdx].userPrompt
            : live.userPrompt,
          steps: (live.steps && live.steps.length > 0) ? live.steps : (turns[matchIdx].steps || []),
          clarification: live.clarification !== undefined ? live.clarification : turns[matchIdx].clarification,
          answeredClarification: live.answeredClarification || turns[matchIdx].answeredClarification,
        };
      } else {
        turns.push(live);
      }
    }

    // Collapse only the same turn recorded twice. A new follow-up keeps its own steps
    // even when the prompt text matches the previous run.
    const deduped: ChatTurn[] = [];
    for (const turn of turns) {
      if (deduped.length > 0) {
        const prev = deduped[deduped.length - 1];
        if (prev.id === turn.id) {
          deduped[deduped.length - 1] = {
            ...prev,
            ...turn,
            steps: (turn.steps && turn.steps.length > 0) ? turn.steps : (prev.steps || []),
            clarification: turn.clarification ?? prev.clarification,
            answeredClarification: turn.answeredClarification ?? prev.answeredClarification,
            status: (turn.status === 'completed' || prev.status === 'completed')
              ? 'completed'
              : (turn.status === 'error' || prev.status === 'error')
                ? 'error'
                : (isGenerating && (turn.status === 'working' || prev.status === 'working'))
                  ? 'working'
                  : (turn.status || prev.status),
            error: (turn.status === 'completed' || prev.status === 'completed') ? undefined : (turn.error || prev.error),
          };
          continue;
        }
      }
      deduped.push(turn);
    }

    return deduped;
  }, [historyTurns, runState?.completedTurns, runState?.liveTurn, isGenerating]);

  // Invalidate and refresh query cache when generation finishes
  const prevIsGenerating = useRef(isGenerating);
  useEffect(() => {
    if (prevIsGenerating.current && !isGenerating && projectId) {
      queryClient.invalidateQueries({ queryKey: ['project-history', projectId] });
      queryClient.invalidateQueries({ queryKey: ['projects'] });
      queryClient.invalidateQueries({ queryKey: ['auth-profile'] });
      void broadcastProjectEvent(projectId, 'generation_finished');
    }
    prevIsGenerating.current = isGenerating;
  }, [isGenerating, projectId, queryClient]);

  // Active steps/events
  const events = useMemo(() => {
    if (runState?.events && runState.events.length > 0) {
      return runState.events;
    }
    return projectHistory?.events || [];
  }, [runState?.events, projectHistory?.events]);

  // Project files
  const projectFiles = useMemo(() => {
    const fromHistory = projectHistory?.files || [];
    return Array.from(new Set([...fromHistory, ...localProjectFiles]));
  }, [projectHistory?.files, localProjectFiles]);

  // If a specific historical turn is selected, find its code artifacts
  const selectedTurn = useMemo(() => {
    if (!activeTurnId) return null;
    return historyTurns.find((t) => t.id === activeTurnId) || null;
  }, [activeTurnId, historyTurns]);

  // UI Artifacts: Code & Screenshot (active turn or latest runState/history)
  const reactCode = selectedTurn?.react_code || runState?.reactCode || projectHistory?.react_code || null;
  const screenshotUrl = selectedTurn?.screenshot_url || runState?.screenshotUrl || projectHistory?.screenshot_url || null;

  // Multi-file artifacts (with backward compat fallback)
  const generatedFiles = useMemo(() => {
    if (selectedTurn?.generated_files) return selectedTurn.generated_files;
    if (runState?.generatedFiles) return runState.generatedFiles;
    if (projectHistory?.generated_files) return projectHistory.generated_files;
    if (reactCode) return { 'src/App.tsx': reactCode };
    return null;
  }, [selectedTurn?.generated_files, runState?.generatedFiles, projectHistory?.generated_files, reactCode]);

  const generatedDependencies = useMemo(() => {
    if (selectedTurn?.generated_dependencies) return selectedTurn.generated_dependencies;
    if (runState?.generatedDependencies) return runState.generatedDependencies;
    if (projectHistory?.generated_dependencies) return projectHistory.generated_dependencies;
    return {};
  }, [selectedTurn?.generated_dependencies, runState?.generatedDependencies, projectHistory?.generated_dependencies]);

  // Suggestions
  const suggestions = useMemo(() => {
    if (localSuggestions.length > 0) return localSuggestions;
    if (runState?.suggestions && runState.suggestions.length > 0) return runState.suggestions;
    return projectHistory?.suggestions || [];
  }, [localSuggestions, runState?.suggestions, projectHistory?.suggestions]);

  // Dynamic application routes: comes from backend (turn, runState, or projectHistory)
  // or derived intelligently from generated UI files/views (never dummy mock routes)
  const routes: RouteOption[] = useMemo(() => {
    // 1. Check active/selected historical turn
    if (selectedTurn?.routes && selectedTurn.routes.length > 0) {
      return selectedTurn.routes;
    }
    // 2. Check live run state or project history
    if (runState?.routes && runState.routes.length > 0) {
      return runState.routes;
    }
    if (projectHistory?.routes && projectHistory.routes.length > 0) {
      return projectHistory.routes;
    }

    // 3. Fallback: Parse from generatedFiles structure or views
    if (generatedFiles && Object.keys(generatedFiles).length > 0) {
      const appCode = generatedFiles['src/App.tsx'] || generatedFiles['/src/App.tsx'] || '';

      // 3a. Parse real react-router-dom <Route path="/..." /> definitions from App.tsx
      if (appCode) {
        const routeMatches = Array.from(
          appCode.matchAll(/<Route\b[^>]*\bpath=["']([^"']+)["']/g)
        );
        if (routeMatches.length > 0) {
          const seenPaths = new Set<string>();
          const fromRouter: RouteOption[] = [];
          for (const m of routeMatches) {
            const rawPath = (m[1] || '').trim();
            if (!rawPath || rawPath === '*' || rawPath.includes(':') || rawPath.includes('*')) continue;
            const normPath = rawPath.startsWith('/') ? rawPath : `/${rawPath}`;
            if (seenPaths.has(normPath)) continue;
            seenPaths.add(normPath);
            const label =
              normPath === '/'
                ? 'Overview'
                : normPath
                    .replace(/^\//, '')
                    .split(/[-_/]+/)
                    .filter(Boolean)
                    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
                    .join(' ');
            fromRouter.push({
              path: normPath,
              label,
              ...(normPath === '/' ? { hasInspect: true } : {}),
            });
          }
          if (fromRouter.length > 0) {
            if (!fromRouter.some((r) => r.path === '/')) {
              fromRouter.unshift({ path: '/', label: 'Overview', hasInspect: true });
            }
            return fromRouter;
          }
        }
      }

      const derived: RouteOption[] = [];
      const fileKeys = Object.keys(generatedFiles);

      // Check for view/screen files (e.g. src/views/CoursesView.tsx, src/pages/Quiz.tsx)
      const viewFiles = fileKeys.filter(
        (k) => k.includes('/views/') || k.includes('/screens/') || k.includes('/pages/')
      );
      if (viewFiles.length > 0) {
        derived.push({ path: '/', label: 'Overview', hasInspect: true });
        for (const vf of viewFiles) {
          const basename = vf.split('/').pop()?.replace(/\.(tsx|jsx|ts|js)$/, '') || '';
          const cleanName = basename.replace(/(View|Screen|Page)$/, '');
          if (cleanName && cleanName.toLowerCase() !== 'app' && cleanName.toLowerCase() !== 'overview') {
            const path = `/${cleanName.toLowerCase()}`;
            if (!derived.some((r) => r.path === path)) {
              derived.push({
                path,
                label: cleanName.replace(/([A-Z])/g, ' $1').trim(),
              });
            }
          }
        }
        if (derived.length > 1) return derived;
      }

      // Check App.tsx for `currentScreen === '...'` or `activeTab === '...'`
      if (appCode) {
        const screenMatches = Array.from(
          appCode.matchAll(/(?:currentScreen|activeTab|screen|view)\s*===?\s*['"]([a-zA-Z0-9_-]+)['"]/g)
        );
        if (screenMatches.length > 0) {
          const seen = new Set<string>();
          const fromScreens: RouteOption[] = [{ path: '/', label: 'Overview', hasInspect: true }];
          seen.add('overview');
          seen.add('home');
          seen.add('');
          for (const m of screenMatches) {
            const sName = m[1].toLowerCase();
            if (!seen.has(sName)) {
              seen.add(sName);
              const label = sName.charAt(0).toUpperCase() + sName.slice(1);
              fromScreens.push({
                path: `/${sName}`,
                label,
              });
            }
          }
          if (fromScreens.length > 1) return fromScreens;
        }
      }
    }

    return [{ path: '/', label: 'Overview', hasInspect: true }];
  }, [selectedTurn?.routes, runState?.routes, projectHistory?.routes, generatedFiles]);

  // Error
  const error = runState?.error || null;

  // Trigger stream generation
  const streamGeneration = useCallback(
    async (
      userRequest: string,
      attachedFiles?: string[],
      mode: 'plan' | 'build' = 'plan',
      overrideProjectId?: string
    ) => {
      const targetProjectId = overrideProjectId || projectId;
      if (!targetProjectId) {
        console.error('[useStreamGeneration] Missing projectId');
        return;
      }

      const filesForTurn = attachedFiles && attachedFiles.length > 0 ? attachedFiles : [];
      if (filesForTurn.length > 0) {
        setLocalProjectFiles((prev) => Array.from(new Set([...prev, ...filesForTurn])));
      }
      setLocalSuggestions([]);
      setActiveTurnId(null); // Reset to view latest generation on new prompts

      // Start the decoupled background stream & notify live collaborators immediately
      const streamPromise = streamService.startGeneration(targetProjectId, userRequest, filesForTurn, mode);
      void broadcastProjectEvent(targetProjectId, 'generation_started', { prompt: userRequest });
      await streamPromise;
    },
    [projectId]
  );

  const retryGeneration = useCallback(
    async (
      turnId: string,
      userPrompt: string,
      mode: 'plan' | 'build' = 'plan',
      attachedFiles: string[] = []
    ) => {
      if (isGenerating || !projectId) return;
      // 1. Remove the failed turn from React Query history cache WITHOUT leaving stale top-level error fields
      //    (otherwise when chat_turns becomes [], the legacy fallback resurrects the failed error turn!)
      queryClient.setQueryData(['project-history', projectId], (old: any) => {
        if (!old) return old;
        const remainingTurns = (old.chat_turns || []).filter((t: any) => t.id !== turnId);
        return {
          ...old,
          chat_turns: remainingTurns,
          ...(remainingTurns.length === 0
            ? { status: 'working', error: null, user_request: null, events: [] }
            : { status: 'working', error: null }),
        };
      });
      // 2. Atomically replace the turn in Zustand and force-restart stream (zero empty-state flash to New Project)
      const streamPromise = streamService.startGeneration(projectId, userPrompt, attachedFiles, mode, turnId, true);
      void broadcastProjectEvent(projectId, 'generation_started', { prompt: userPrompt });
      await streamPromise;
    },
    [projectId, isGenerating, queryClient]
  );

  const stopGeneration = useCallback(async () => {
    if (!projectId) return;
    await streamService.stopGeneration(projectId);
  }, [projectId]);

  const addProjectFile = useCallback((filename: string) => {
    setLocalProjectFiles((prev) => Array.from(new Set([...prev, filename])));
  }, []);

  const resumeGeneration = useCallback(
    async (
      answer: string,
      action: 'answer' | 'skip' = 'answer',
      category?: string,
      payload?: Record<string, any>
    ) => {
      if (!projectId) return;
      const resumePromise = streamService.resumeGeneration(projectId, answer, action, category, payload);
      void broadcastProjectEvent(projectId, 'generation_started', { prompt: answer });
      await resumePromise;
    },
    [projectId]
  );

  const restoreVersion = useCallback(
    async (turnId?: string) => {
      if (!projectId || isGenerating || isRestoring) return;
      setIsRestoring(true);
      try {
        const restored = await restoreProjectVersion(projectId, turnId);
        // Immediately flip preview artifacts to the restored snapshot (hits warm Vite bundle cache)
        useGenerationStore.getState().setArtifacts(projectId, {
          reactCode: restored.react_code ?? undefined,
          generatedFiles: restored.generated_files,
          generatedDependencies: restored.generated_dependencies || {},
          routes: restored.routes || [],
          screenshotUrl: restored.screenshot_url ?? undefined,
          suggestions: [],
        });
        setLocalSuggestions([]);
        setActiveTurnId(null);
        // Refresh full history from server first so timeline never flickers, then align Zustand store
        await queryClient.refetchQueries({ queryKey: ['project-history', projectId] });
        useGenerationStore.getState().applyRestoredVersion(projectId, {
          reactCode: restored.react_code ?? null,
          generatedFiles: restored.generated_files,
          generatedDependencies: restored.generated_dependencies || {},
          routes: restored.routes || [],
          screenshotUrl: restored.screenshot_url ?? null,
        });
        void broadcastProjectEvent(projectId, 'version_restored', {
          react_code: restored.react_code ?? null,
          generated_files: restored.generated_files,
          generated_dependencies: restored.generated_dependencies || {},
          routes: restored.routes || [],
          screenshot_url: restored.screenshot_url ?? null,
        });
      } catch (err) {
        console.error(`[useStreamGeneration] Failed to restore version for ${projectId}:`, err);
      } finally {
        setIsRestoring(false);
      }
    },
    [projectId, isGenerating, isRestoring, queryClient]
  );

  const editAndResendTurn = useCallback(
    async (
      turnId: string,
      editedPrompt: string,
      attachedFiles: string[] = [],
      mode: 'plan' | 'build' = 'plan'
    ) => {
      const trimmed = editedPrompt.trim();
      if (!projectId || !trimmed || isGenerating || isRestoring) return;
      setIsRestoring(true);
      try {
        const prep = await prepareEditTurn(projectId, turnId);
        setLocalSuggestions([]);
        setActiveTurnId(null);

        if (prep.mode === 'restored_before' && prep.generated_files) {
          useGenerationStore.getState().setArtifacts(projectId, {
            reactCode: prep.react_code ?? undefined,
            generatedFiles: prep.generated_files,
            generatedDependencies: prep.generated_dependencies || {},
            routes: prep.routes || [],
            screenshotUrl: prep.screenshot_url ?? undefined,
            suggestions: [],
          });
          await queryClient.refetchQueries({ queryKey: ['project-history', projectId] });
          useGenerationStore.getState().applyRestoredVersion(projectId, {
            reactCode: prep.react_code ?? null,
            generatedFiles: prep.generated_files,
            generatedDependencies: prep.generated_dependencies || {},
            routes: prep.routes || [],
            screenshotUrl: prep.screenshot_url ?? null,
          });
        } else {
          await queryClient.refetchQueries({ queryKey: ['project-history', projectId] });
          useGenerationStore.getState().applyRestoredVersion(projectId, {
            reactCode: null,
            generatedFiles: null,
            generatedDependencies: {},
            routes: [],
            screenshotUrl: null,
          });
        }
      } catch (err) {
        console.error(`[useStreamGeneration] Failed to revert before editing turn ${turnId}:`, err);
        setIsRestoring(false);
        return;
      }
      setIsRestoring(false);
      // Immediately send the edited prompt on top of the reverted state & sync collaborators
      const streamPromise = streamService.startGeneration(projectId, trimmed, attachedFiles, mode);
      void broadcastProjectEvent(projectId, 'generation_started', { prompt: trimmed });
      await streamPromise;
    },
    [projectId, isGenerating, isRestoring, queryClient]
  );

  return {
    chatTurns,
    events,
    projectFiles,
    addProjectFile,
    isGenerating,
    isRestoring,
    isLoadingHistory,
    projectTitle: runState?.projectTitle || projectHistory?.title || null,
    error,
    suggestions,
    setSuggestions: setLocalSuggestions,
    streamGeneration,
    retryGeneration,
    stopGeneration,
    resumeGeneration,
    restoreVersion,
    editAndResendTurn,
    clarification: runState?.clarification || null,
    screenshotUrl,
    reactCode,
    generatedFiles,
    generatedDependencies,
    activeTurnId,
    setActiveTurnId,
    routes,
    versions: projectHistory?.versions || [],
    activeVersionNumber: projectHistory?.active_version ?? null,
    activeVersionTurnId: projectHistory?.active_version_turn_id ?? null,
  };
}