// lib/projectUtils.ts
import { Project, ProjectHistory } from './types';

export const getProjectId = (p: Project): string => p.project_id || p.id || '';

export const createEmptyHistory = (projectId: string): ProjectHistory => ({
  project_id: projectId,
  events: [],
  files: [],
  chat_turns: [],
  status: 'idle',
  react_code: null,
  generated_files: null,
  generated_dependencies: null,
  screenshot_url: null,
  summary_message: null,
  suggestions: [],
});

/**
 * Merges canonical server `queryProjects` with optimistic real-time updates in `storeProjects`:
 * - Prefers live `storeProjects` title updates (renames & SSE `title_update`) over stale cached titles.
 * - Prepends newly created optimistic projects not yet present in `queryProjects`.
 */
export function mergeProjectLists(
  queryProjects: Project[] | undefined | null,
  storeProjects: Project[]
): Project[] {
  if (!queryProjects || queryProjects.length === 0) return storeProjects;
  if (storeProjects.length === 0) return queryProjects;

  const storeById = new Map<string, Project>();
  for (const sp of storeProjects) {
    const id = getProjectId(sp);
    if (id) storeById.set(id, sp);
  }

  const merged = queryProjects.map((qp) => {
    const id = getProjectId(qp);
    const sp = id ? storeById.get(id) : undefined;
    if (sp?.title && sp.title !== 'New Project' && sp.title !== qp.title) {
      return { ...qp, title: sp.title };
    }
    return qp;
  });

  const queryIds = new Set(queryProjects.map(getProjectId));
  const optimisticOnly = storeProjects.filter((sp) => {
    const id = getProjectId(sp);
    return Boolean(id && !queryIds.has(id));
  });

  return [...optimisticOnly, ...merged];
}

/**
 * Determines whether an active run or latest chat turn is currently paused awaiting clarification.
 */
export function getActiveClarificationCategory(
  currentRun: any,
  chatTurns: any[]
): { isAwaiting: boolean; category?: string } {
  const latestTurn = chatTurns[chatTurns.length - 1];
  const isAwaiting =
    currentRun?.liveTurn?.status === 'awaiting_input' ||
    Boolean(currentRun?.clarification) ||
    latestTurn?.status === 'awaiting_input' ||
    Boolean(latestTurn?.clarification);

  const category =
    currentRun?.clarification?.category || latestTurn?.clarification?.category;

  return { isAwaiting, category };
}
