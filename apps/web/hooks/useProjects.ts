// hooks/useProjects.ts
'use client';

import * as React from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { getProjects, createProject, renameProject, deleteProject } from '@/lib/api';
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
    if (data && data.length > 0) {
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
      queryClient.invalidateQueries({ queryKey: projectKeys.all });
    },
  });
}

/**
 * Mutation hook to rename a project
 * Handles API call, store update, and automatic query cache invalidation (no manual mapping)
 */
export function useRenameProjectMutation() {
  const queryClient = useQueryClient();
  const updateProjectTitle = useProjectStore((state) => state.updateProjectTitle);

  return useMutation({
    mutationFn: ({ projectId, title }: { projectId: string; title: string }) =>
      renameProject(projectId, title),
    onSuccess: (_, { projectId, title }) => {
      updateProjectTitle(projectId, title);
      queryClient.invalidateQueries({ queryKey: projectKeys.all });
    },
  });
}

/**
 * Mutation hook to delete a project
 * Handles API call, store update, query cache invalidation, and history cache removal
 */
export function useDeleteProjectMutation() {
  const queryClient = useQueryClient();
  const removeProject = useProjectStore((state) => state.removeProject);

  return useMutation({
    mutationFn: (projectId: string) => deleteProject(projectId),
    onSuccess: (_, projectId) => {
      removeProject(projectId);
      queryClient.invalidateQueries({ queryKey: projectKeys.all });
      queryClient.removeQueries({ queryKey: ['project-history', projectId] });
    },
  });
}
