// store/projectStore.ts
import { create } from 'zustand';
import { Project } from '../lib/types';

interface ProjectState {
  projects: Project[];
  setProjects: (projects: Project[]) => void;
  addProject: (project: Project) => void;
  updateProjectTitle: (projectId: string, title: string) => void;
  removeProject: (projectId: string) => void;
}

export const useProjectStore = create<ProjectState>((set) => ({
  projects: [],

  // Hydrate from server
  setProjects: (projects) => set({ projects }),

  // Optimistic UI update when new project created (avoiding duplicates)
  addProject: (project) => set((state) => {
    const newId = project.project_id || project.id;
    if (state.projects.some(p => (p.project_id || p.id) === newId)) {
      return state;
    }
    return { projects: [project, ...state.projects] };
  }),

  // Optimistic UI update when LLM auto-titles the project
  updateProjectTitle: (projectId, title) => set((state) => {
    const exists = state.projects.some(p => (p.project_id || p.id) === projectId);
    if (exists) {
      return {
        projects: state.projects.map((p) => 
          (p.project_id === projectId || p.id === projectId) ? { ...p, title } : p
        )
      };
    } else {
      const newProj: Project = {
        project_id: projectId,
        id: projectId,
        title,
        created_at: new Date().toISOString(),
      };
      return { projects: [newProj, ...state.projects] };
    }
  }),

  // Remove project optimistically from store
  removeProject: (projectId) => set((state) => ({
    projects: state.projects.filter(p => (p.project_id || p.id) !== projectId),
  })),
}));