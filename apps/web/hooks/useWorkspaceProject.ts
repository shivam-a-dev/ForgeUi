// hooks/useWorkspaceProject.ts
'use client';

import { useState, useEffect, useCallback } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useProjectStore } from '@/store/projectStore';
import { Project } from '@/lib/types';

interface UseWorkspaceProjectOptions {
  initialProjectId: string;
  initialProjectTitle: string;
}

export function useWorkspaceProject({
  initialProjectId,
  initialProjectTitle,
}: UseWorkspaceProjectOptions) {
  const queryClient = useQueryClient();
  const [projectId, setProjectId] = useState(initialProjectId);
  const [projectTitle, setProjectTitle] = useState(initialProjectTitle);

  useEffect(() => {
    setProjectId(initialProjectId);
    setProjectTitle(initialProjectTitle);
  }, [initialProjectId, initialProjectTitle]);

  // Live real-time title from Zustand project store
  const liveStoreTitle = useProjectStore(
    useCallback(
      (state) =>
        state.projects.find((p) => (p.project_id || p.id) === projectId)?.title,
      [projectId]
    )
  );

  // Sync real-time title events from streamService
  useEffect(() => {
    const handleTitleUpdated = (e: any) => {
      if (e.detail?.projectId === projectId && e.detail?.title) {
        setProjectTitle(e.detail.title);
        queryClient.setQueryData<Project[]>(['projects'], (old) => {
          if (!old) return old;
          return old.map((p) =>
            (p.project_id || p.id) === projectId ? { ...p, title: e.detail.title } : p
          );
        });
      }
    };
    window.addEventListener('forge:project_title_updated', handleTitleUpdated);
    return () => window.removeEventListener('forge:project_title_updated', handleTitleUpdated);
  }, [projectId, queryClient]);

  const displayTitle = liveStoreTitle || projectTitle || initialProjectTitle || 'Prompt Canvas';

  // Handle browser back/forward buttons seamlessly
  useEffect(() => {
    const handlePopState = () => {
      const match = window.location.pathname.match(/\/project\/([^/]+)/);
      if (match?.[1] && match[1] !== projectId) {
        const nextId = match[1];
        setProjectId(nextId);
        const storeProj = useProjectStore
          .getState()
          .projects.find((p) => (p.project_id || p.id) === nextId);
        const cachedProjects = queryClient.getQueryData<Project[]>(['projects']);
        const found = storeProj || cachedProjects?.find((p) => (p.project_id || p.id) === nextId);
        if (found?.title) setProjectTitle(found.title);
      }
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, [projectId, queryClient]);

  const handleSelectProject = (newId: string, newTitle?: string) => {
    if (newId === projectId) return;
    setProjectId(newId);
    if (newTitle) {
      setProjectTitle(newTitle);
    } else {
      const storeProj = useProjectStore
        .getState()
        .projects.find((p) => (p.project_id || p.id) === newId);
      const cachedProjects = queryClient.getQueryData<Project[]>(['projects']);
      const found = storeProj || cachedProjects?.find((p) => (p.project_id || p.id) === newId);
      if (found?.title) setProjectTitle(found.title);
    }
    window.history.pushState({}, '', `/project/${newId}`);
  };

  return {
    projectId,
    projectTitle,
    displayTitle,
    handleSelectProject,
  };
}
