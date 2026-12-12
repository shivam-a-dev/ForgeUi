// hooks/useGitHubSync.ts
'use client';

import * as React from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  createAndPushGitHubRepo,
  disconnectGitHubAccount,
  getProjectGitHubStatus,
  GitHubProjectStatus,
  linkExistingGitHubRepo,
  pushProjectToGitHub,
  startGitHubOAuthPopup,
  unlinkGitHubRepo,
} from '@/lib/api';

export type GitHubBusyAction =
  | 'oauth'
  | 'disconnect'
  | 'create_repo'
  | 'link_repo'
  | 'unlink'
  | 'push'
  | null;

export function useGitHubSync({
  projectId,
  activeTurnId = null,
  enabled = false,
  onNotice,
}: {
  projectId?: string;
  activeTurnId?: string | null;
  enabled?: boolean;
  onNotice?: (text: string, type?: 'ok' | 'err') => void;
}) {
  const queryClient = useQueryClient();
  const [selectedConnId, setSelectedConnId] = React.useState('');
  const [busyAction, setBusyAction] = React.useState<GitHubBusyAction>(null);

  const { data: status, isLoading, refetch } = useQuery<GitHubProjectStatus>({
    queryKey: ['project-github', projectId, activeTurnId || 'head'],
    queryFn: () =>
      getProjectGitHubStatus(projectId!, {
        turnId: activeTurnId,
        connectionId: selectedConnId || undefined,
      }),
    enabled: Boolean(projectId) && enabled,
    staleTime: 10 * 1000,
  });

  React.useEffect(() => {
    if (!status?.connections?.length) return;
    if (!selectedConnId || !status.connections.some((c) => c.id === selectedConnId)) {
      const preferred =
        status.sync?.connection_id &&
        status.connections.some((c) => c.id === status.sync?.connection_id)
          ? status.sync.connection_id
          : status.connections[0].id;
      setSelectedConnId(preferred);
    }
  }, [status, selectedConnId]);

  React.useEffect(() => {
    const handleMessage = (event: MessageEvent) => {
      if (!event.data || event.data.type !== 'forge-github-connected') return;
      setBusyAction(null);
      if (event.data.ok) {
        if (event.data.connection?.id) {
          setSelectedConnId(String(event.data.connection.id));
        }
        onNotice?.(event.data.message || 'GitHub account connected.');
        void queryClient.invalidateQueries({ queryKey: ['project-github', projectId] });
      } else {
        onNotice?.(event.data.message || 'GitHub sign-in failed.', 'err');
      }
    };
    window.addEventListener('message', handleMessage);
    return () => window.removeEventListener('message', handleMessage);
  }, [projectId, queryClient, onNotice]);

  const startOAuth = async () => {
    setBusyAction('oauth');
    try {
      const { authorize_url } = await startGitHubOAuthPopup(projectId);
      const width = 560;
      const height = 700;
      const left = Math.max(0, window.screenX + (window.outerWidth - width) / 2);
      const top = Math.max(0, window.screenY + (window.outerHeight - height) / 2);
      const popup = window.open(
        authorize_url,
        'forgeui-github-oauth',
        `width=${width},height=${height},left=${left},top=${top},noopener=false`
      );
      if (!popup) {
        setBusyAction(null);
        onNotice?.('Popup blocked. Allow popups for ForgeUI and retry.', 'err');
        return;
      }
      const timer = window.setInterval(() => {
        if (popup.closed) {
          window.clearInterval(timer);
          setBusyAction((curr) => (curr === 'oauth' ? null : curr));
          void refetch();
        }
      }, 600);
    } catch (err) {
      setBusyAction(null);
      onNotice?.(err instanceof Error ? err.message : 'Unable to start GitHub OAuth.', 'err');
    }
  };

  const disconnectAccount = async (connectionId: string) => {
    setBusyAction('disconnect');
    try {
      await disconnectGitHubAccount(connectionId);
      setSelectedConnId('');
      onNotice?.('GitHub account disconnected.');
      await queryClient.invalidateQueries({ queryKey: ['project-github', projectId] });
    } catch (err) {
      onNotice?.(err instanceof Error ? err.message : 'Could not disconnect GitHub.', 'err');
    } finally {
      setBusyAction(null);
    }
  };

  const createRepo = async (form: {
    name: string;
    description: string;
    isPrivate: boolean;
  }): Promise<boolean> => {
    if (!projectId) return false;
    setBusyAction('create_repo');
    try {
      const res = await createAndPushGitHubRepo(projectId, {
        connection_id: selectedConnId || undefined,
        name: form.name,
        description: form.description,
        private: form.isPrivate,
        commit_message: 'Initial commit from ForgeUI',
        turn_id: activeTurnId,
      });
      onNotice?.(`Created & pushed ${res.sync.repo_full_name}`);
      await queryClient.invalidateQueries({ queryKey: ['project-github', projectId] });
      return true;
    } catch (err) {
      onNotice?.(err instanceof Error ? err.message : 'Failed to create repository.', 'err');
      return false;
    } finally {
      setBusyAction(null);
    }
  };

  const linkRepo = async (repoFullName: string): Promise<boolean> => {
    if (!projectId || !selectedConnId) return false;
    setBusyAction('link_repo');
    try {
      await linkExistingGitHubRepo(projectId, {
        connection_id: selectedConnId,
        repo_full_name: repoFullName,
      });
      onNotice?.(`Linked ${repoFullName}`);
      await queryClient.invalidateQueries({ queryKey: ['project-github', projectId] });
      return true;
    } catch (err) {
      onNotice?.(err instanceof Error ? err.message : 'Failed to link repository.', 'err');
      return false;
    } finally {
      setBusyAction(null);
    }
  };

  const unlinkRepo = async () => {
    if (!projectId) return;
    setBusyAction('unlink');
    try {
      await unlinkGitHubRepo(projectId);
      onNotice?.('Repository unlinked from this project.');
      await queryClient.invalidateQueries({ queryKey: ['project-github', projectId] });
    } catch (err) {
      onNotice?.(err instanceof Error ? err.message : 'Failed to unlink repository.', 'err');
    } finally {
      setBusyAction(null);
    }
  };

  const pushChanges = async (commitMessage: string): Promise<boolean> => {
    if (!projectId) return false;
    setBusyAction('push');
    try {
      const res = await pushProjectToGitHub(projectId, {
        connection_id: selectedConnId || undefined,
        commit_message: commitMessage.trim() || 'Update UI from ForgeUI',
        turn_id: activeTurnId,
      });
      onNotice?.(
        res.pushed
          ? `Pushed ${res.files_uploaded} file${res.files_uploaded === 1 ? '' : 's'} to GitHub`
          : 'Repository is already up to date.'
      );
      await queryClient.invalidateQueries({ queryKey: ['project-github', projectId] });
      return true;
    } catch (err) {
      onNotice?.(err instanceof Error ? err.message : 'Failed to push changes.', 'err');
      return false;
    } finally {
      setBusyAction(null);
    }
  };

  return {
    status,
    isLoading,
    refetch,
    selectedConnId,
    setSelectedConnId,
    busyAction,
    startOAuth,
    disconnectAccount,
    createRepo,
    linkRepo,
    unlinkRepo,
    pushChanges,
  };
}
