// store/generationStore.ts
import { create } from 'zustand';
import { GraphUpdateEvent, ChatTurn, ClarificationData, RouteOption } from '../lib/types';

export interface GenerationRunState {
  isGenerating: boolean;
  projectTitle?: string | null;
  events: GraphUpdateEvent[];
  liveTurn: ChatTurn | null;
  completedTurns: ChatTurn[];
  reactCode: string | null;
  generatedFiles: Record<string, string> | null;
  generatedDependencies: Record<string, string> | null;
  routes: RouteOption[] | null;
  screenshotUrl: string | null;
  suggestions: string[];
  clarification: ClarificationData | null;
  error: string | null;
  browserStreamFrame: string | null;
  browserStreamAction: string | null;
}

interface GenerationStoreState {
  runs: Record<string, GenerationRunState>;
  getRun: (projectId: string) => GenerationRunState;
  startRun: (projectId: string, initialTurn: ChatTurn) => void;
  setProjectTitle: (projectId: string, title: string) => void;
  appendStepEvent: (projectId: string, event: GraphUpdateEvent) => void;
  setArtifacts: (projectId: string, artifacts: { reactCode?: string; generatedFiles?: Record<string, string>; generatedDependencies?: Record<string, string>; routes?: RouteOption[]; screenshotUrl?: string; suggestions?: string[] }) => void;
  setBrowserFrame: (projectId: string, frame: string | null, action: string | null) => void;
  pauseForClarification: (projectId: string, clarification: ClarificationData) => void;
  answerClarification: (projectId: string, answerText: string) => void;
  completeRun: (projectId: string, summaryMessage?: string, suggestions?: string[]) => void;
  failRun: (projectId: string, errorMessage: string) => void;
  stopRun: (projectId: string) => void;
  removeTurn: (projectId: string, turnId: string) => void;
  applyRestoredVersion: (projectId: string, artifacts: { reactCode?: string | null; generatedFiles?: Record<string, string> | null; generatedDependencies?: Record<string, string> | null; routes?: RouteOption[] | null; screenshotUrl?: string | null }) => void;
  clearRun: (projectId: string) => void;
}

const DEFAULT_RUN: GenerationRunState = {
  isGenerating: false,
  events: [],
  liveTurn: null,
  completedTurns: [],
  reactCode: null,
  generatedFiles: null,
  generatedDependencies: null,
  routes: null,
  screenshotUrl: null,
  suggestions: [],
  clarification: null,
  error: null,
  browserStreamFrame: null,
  browserStreamAction: null,
};


export const useGenerationStore = create<GenerationStoreState>((set, get) => ({
  runs: {},

  getRun: (projectId: string) => {
    return get().runs[projectId] || DEFAULT_RUN;
  },

  startRun: (projectId: string, initialTurn: ChatTurn) => set((state) => {
    const prevRun = state.runs[projectId];
    const prevLiveTurn = prevRun?.liveTurn;
    const existingCompleted = (prevRun?.completedTurns || []).filter((t) => t.id !== initialTurn.id);

    // Archive previous liveTurn ONLY when starting a distinct new turn (never re-archive a retried/failed turn)
    const shouldArchivePrev =
      prevLiveTurn &&
      prevLiveTurn.id !== initialTurn.id &&
      !prevLiveTurn.id.startsWith('turn-reattach-');
    const updatedCompleted = shouldArchivePrev
      ? [...existingCompleted.filter((t) => t.id !== prevLiveTurn.id), prevLiveTurn]
      : existingCompleted;

    return {
      runs: {
        ...state.runs,
        [projectId]: {
          isGenerating: true,
          events: [],
          liveTurn: { ...initialTurn, error: undefined },
          completedTurns: updatedCompleted,
          projectTitle: prevRun?.projectTitle || null,
          reactCode: prevRun?.reactCode || null,
          generatedFiles: prevRun?.generatedFiles || null,
          generatedDependencies: prevRun?.generatedDependencies || null,
          routes: prevRun?.routes || null,
          screenshotUrl: prevRun?.screenshotUrl || null,
          suggestions: [],
          clarification: null,
          error: null,
          browserStreamFrame: null,
          browserStreamAction: null,
        },

      },
    };
  }),

  setProjectTitle: (projectId: string, title: string) => set((state) => {
    const current = state.runs[projectId] || { ...DEFAULT_RUN };
    return {
      runs: {
        ...state.runs,
        [projectId]: {
          ...current,
          projectTitle: title,
        },
      },
    };
  }),

  appendStepEvent: (projectId: string, event: GraphUpdateEvent) => set((state) => {
    const current = state.runs[projectId] || { ...DEFAULT_RUN, isGenerating: true };
    const updatedEvents = [...current.events, event];
    const baseTurn: ChatTurn = current.liveTurn || {
      id: `turn-reattach-${projectId}`,
      userPrompt: 'UI Generation Request',
      steps: [],
      suggestions: [],
      status: 'working',
    };
    // Deduplicate replayed steps on reconnect, update in-flight 'working' step in-place, and replace with 'completed'
    const existingSteps = baseTurn.steps || [];
    const filteredSteps = existingSteps.filter(
      (s) =>
        !(s.node === event.node && s.message === event.message && s.status === event.status) &&
        !(
          s.node === event.node &&
          s.status === 'working' &&
          (event.status === 'working' || event.status === 'completed' || event.status === 'warning')
        )
    );
    const updatedTurn: ChatTurn = {
      ...baseTurn,
      status: 'working' as const,
      steps: [...filteredSteps, event],
    };

    return {
      runs: {
        ...state.runs,
        [projectId]: {
          ...current,
          isGenerating: true,
          events: updatedEvents,
          liveTurn: updatedTurn,
        },
      },
    };
  }),

  setArtifacts: (projectId: string, artifacts) => set((state) => {
    const current = state.runs[projectId] || DEFAULT_RUN;
    return {
      runs: {
        ...state.runs,
        [projectId]: {
          ...current,
          reactCode: artifacts.reactCode !== undefined ? artifacts.reactCode : current.reactCode,
          generatedFiles: artifacts.generatedFiles !== undefined ? artifacts.generatedFiles : current.generatedFiles,
          generatedDependencies: artifacts.generatedDependencies !== undefined ? artifacts.generatedDependencies : current.generatedDependencies,
          routes: artifacts.routes !== undefined ? artifacts.routes : current.routes,
          screenshotUrl: artifacts.screenshotUrl !== undefined ? artifacts.screenshotUrl : current.screenshotUrl,
          suggestions: artifacts.suggestions !== undefined ? artifacts.suggestions : current.suggestions,
        },
      },
    };
  }),

  setBrowserFrame: (projectId: string, frame: string | null, action: string | null) => set((state) => {
    const current = state.runs[projectId];
    if (!current) return state;
    return {
      runs: {
        ...state.runs,
        [projectId]: {
          ...current,
          browserStreamFrame: frame,
          browserStreamAction: action,
        },
      },
    };
  }),

  pauseForClarification: (projectId: string, clarification: ClarificationData) => set((state) => {
    const current = state.runs[projectId] || { ...DEFAULT_RUN };
    // If the live turn has already answered clarification, ignore replayed SSE event
    if (current.liveTurn?.answeredClarification) {
      return state;
    }

    const updatedTurn: ChatTurn | null = current.liveTurn ? {
      ...current.liveTurn,
      status: 'awaiting_input',
      clarification,
      assistantMessage: clarification.question,
    } : {
      id: `turn-clarify-${Date.now()}`,
      userPrompt: 'Clarification',
      steps: [],
      suggestions: [],
      status: 'awaiting_input',
      clarification,
      assistantMessage: clarification.question,
    };

    return {
      runs: {
        ...state.runs,
        [projectId]: {
          ...current,
          isGenerating: false,
          clarification,
          liveTurn: updatedTurn,
        },
      },
    };
  }),

  answerClarification: (projectId: string, answerText: string) => set((state) => {
    const current = state.runs[projectId];
    const existingTurn = current?.liveTurn;
    const answeredTurn: ChatTurn = existingTurn ? {
      ...existingTurn,
      status: 'working',
      answeredClarification: answerText,
      clarification: null,
    } : {
      id: `turn-clarify-ans-${Date.now()}`,
      userPrompt: 'UI Generation Request',
      steps: [],
      suggestions: [],
      status: 'working',
      answeredClarification: answerText,
      clarification: null,
    };

    return {
      runs: {
        ...state.runs,
        [projectId]: {
          ...(current || DEFAULT_RUN),
          isGenerating: true,
          clarification: null,
          liveTurn: answeredTurn,
        },
      },
    };
  }),

  completeRun: (projectId: string, summaryMessage?: string, suggestions?: string[]) => set((state) => {
    const current = state.runs[projectId];
    if (!current) return state;

    const nowIso = new Date().toISOString();
    const completedTurn: ChatTurn | null = current.liveTurn ? {
      ...current.liveTurn,
      status: 'completed',
      assistantMessage: summaryMessage || current.liveTurn.assistantMessage || "UI prototype generated successfully.",
      suggestions: suggestions && suggestions.length > 0 ? suggestions : current.liveTurn.suggestions,
      assistantCreatedAt: nowIso,
      created_at: nowIso,
    } : null;

    const isSyntheticReattach = Boolean(current.liveTurn?.id.startsWith('turn-reattach-'));
    const existingCompleted = current.completedTurns || [];
    const updatedCompleted =
      completedTurn && !isSyntheticReattach
        ? [...existingCompleted.filter((t) => t.id !== completedTurn.id), completedTurn]
        : existingCompleted;

    return {
      runs: {
        ...state.runs,
        [projectId]: {
          ...current,
          isGenerating: false,
          clarification: null,
          liveTurn: completedTurn,
          completedTurns: updatedCompleted,
          suggestions: suggestions || current.suggestions,
        },
      },
    };
  }),

  failRun: (projectId: string, errorMessage: string) => set((state) => {
    const current = state.runs[projectId];
    if (!current) return state;

    // Never downgrade a run that already completed cleanly (e.g. chunked SSE socket close after `summary`/`done`)
    if (!current.isGenerating && (current.liveTurn?.status === 'completed' || current.liveTurn?.status === 'stopped')) {
      return state;
    }

    const failedTurn: ChatTurn | null = current.liveTurn ? {
      ...current.liveTurn,
      status: 'error',
      error: errorMessage,
      assistantMessage: undefined,
      suggestions: [],
      steps: [...current.liveTurn.steps, { node: 'error', status: 'error', message: errorMessage }],
    } : null;

    const isSyntheticReattach = Boolean(current.liveTurn?.id.startsWith('turn-reattach-'));
    const existingCompleted = current.completedTurns || [];
    const updatedCompleted =
      failedTurn && !isSyntheticReattach
        ? [...existingCompleted.filter((t) => t.id !== failedTurn.id), failedTurn]
        : existingCompleted;

    return {
      runs: {
        ...state.runs,
        [projectId]: {
          ...current,
          isGenerating: false,
          error: errorMessage,
          liveTurn: failedTurn,
          completedTurns: updatedCompleted,
          suggestions: [],
        },
      },
    };
  }),

  stopRun: (projectId: string) => set((state) => {
    const current = state.runs[projectId];
    if (!current) return state;

    const stoppedTurn: ChatTurn | null = current.liveTurn ? {
      ...current.liveTurn,
      status: 'stopped',
      assistantMessage: current.liveTurn.assistantMessage || (current.liveTurn.steps.length > 0 ? "Generation stopped by user." : "Generation stopped."),
    } : null;

    const existingCompleted = current.completedTurns || [];
    const updatedCompleted = stoppedTurn
      ? [...existingCompleted.filter((t) => t.id !== stoppedTurn.id), stoppedTurn]
      : existingCompleted;

    return {
      runs: {
        ...state.runs,
        [projectId]: {
          ...current,
          isGenerating: false,
          liveTurn: stoppedTurn,
          completedTurns: updatedCompleted,
        },
      },
    };
  }),

  removeTurn: (projectId: string, turnId: string) => set((state) => {
    const current = state.runs[projectId];
    if (!current) return state;

    return {
      runs: {
        ...state.runs,
        [projectId]: {
          ...current,
          completedTurns: (current.completedTurns || []).filter((t) => t.id !== turnId),
          liveTurn: current.liveTurn?.id === turnId ? null : current.liveTurn,
        },
      },
    };
  }),

  applyRestoredVersion: (projectId: string, artifacts) => set((state) => {
    const current = state.runs[projectId] || { ...DEFAULT_RUN };
    return {
      runs: {
        ...state.runs,
        [projectId]: {
          ...current,
          isGenerating: false,
          liveTurn: null,
          completedTurns: [],
          reactCode: artifacts.reactCode ?? null,
          generatedFiles: artifacts.generatedFiles ?? null,
          generatedDependencies: artifacts.generatedDependencies ?? {},
          routes: artifacts.routes ?? null,
          screenshotUrl: artifacts.screenshotUrl ?? null,
          suggestions: [],
          clarification: null,
          error: null,
        },
      },
    };
  }),

  clearRun: (projectId: string) => set((state) => {
    const newRuns = { ...state.runs };
    delete newRuns[projectId];
    return { runs: newRuns };
  }),
}));
