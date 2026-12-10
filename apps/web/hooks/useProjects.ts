// hooks/useProjects.ts
'use client';

import * as React from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { getProjects, createProject, renameProject, deleteProject } from '@/lib/api';
import { broadcastProjectEvent } from '@/hooks/useProjectCollaboration';
import { useProjectStore } from '@/store/projectStore';
import { Project } from '@/lib/types';

export const projectKeys = {
  all: ['projects'] as const,
};

/**
 * Hook to fetch and sync project list with TanStack Query and Zustand store
 */
export function useProjects(initialProjects?: Project[] | null) {
  const setStoreProjects = useProjectStore((state) => state.setProjects);

  const query = useQuery<Project[]>({
    queryKey: projectKeys.all,
    queryFn: getProjects,
    initialData: initialProjects && initialProjects.length > 0 ? initialProjects : undefined,
    staleTime: 60 * 1000,
  });

  const { data } = query;
  React.useEffect(() => {
    if (data) {
      setStoreProjects(data);
    }
  }, [data, setStoreProjects]);

  return query;
}

/**
 * Mutation hook to create a new project
 */
export function useCreateProjectMutation() {
  const queryClient = useQueryClient();
  const addProject = useProjectStore((state) => state.addProject);

  return useMutation({
    mutationFn: createProject,
    onSuccess: (newProject) => {
      addProject(newProject);
      queryClient.setQueryData<Project[]>(projectKeys.all, (old) => {
        if (!old) return [newProject];
        const newId = newProject.project_id || newProject.id;
        if (old.some((p) => (p.project_id || p.id) === newId)) return old;
        return [newProject, ...old];
      });
      queryClient.invalidateQueries({ queryKey: projectKeys.all });
    },
  });
}

/**
 * Mutation hook to rename a project
 * Handles API call, store update, and immediate + background query cache sync
 */
export function useRenameProjectMutation() {
  const queryClient = useQueryClient();
  const updateProjectTitle = useProjectStore((state) => state.updateProjectTitle);

  return useMutation({
    mutationFn: ({ projectId, title }: { projectId: string; title: string }) =>
      renameProject(projectId, title),
    onSuccess: (_, { projectId, title }) => {
      updateProjectTitle(projectId, title);
      queryClient.setQueryData<Project[]>(projectKeys.all, (old) =>
        old
          ? old.map((p) => ((p.project_id || p.id) === projectId ? { ...p, title } : p))
          : old
      );
      queryClient.invalidateQueries({ queryKey: projectKeys.all });
      void broadcastProjectEvent(projectId, 'project_renamed', { title });
    },
  });
}

/**
 * Mutation hook to delete a project
 * Handles API call, store update, immediate cache pruning (preventing delete flicker), and history removal
 */
export function useDeleteProjectMutation() {
  const queryClient = useQueryClient();
  const removeProject = useProjectStore((state) => state.removeProject);

  return useMutation({
    mutationFn: (projectId: string) => deleteProject(projectId),
    onSuccess: (_, projectId) => {
      removeProject(projectId);
      queryClient.setQueryData<Project[]>(projectKeys.all, (old) =>
        old ? old.filter((p) => (p.project_id || p.id) !== projectId) : old
      );
      queryClient.invalidateQueries({ queryKey: projectKeys.all });
      queryClient.removeQueries({ queryKey: ['project-history', projectId] });
    },
  });
}
