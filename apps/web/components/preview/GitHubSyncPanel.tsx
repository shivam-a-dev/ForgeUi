// components/preview/GitHubSyncPanel.tsx
'use client';

import * as React from 'react';
import { CommonLoader } from '@/components/ui/common-loader';
import { GitHubAccountSelector } from '@/components/preview/github/GitHubAccountSelector';
import { GitHubAuthPrompt } from '@/components/preview/github/GitHubAuthPrompt';
import { GitHubLogoIcon } from '@/components/preview/github/GitHubLogoIcon';
import {
  GitHubConnectLandingView,
  GitHubCreateRepoForm,
  GitHubLinkExistingView,
} from '@/components/preview/github/GitHubRepoSetupViews';
import { GitHubRepoSyncedView } from '@/components/preview/github/GitHubRepoSyncedView';
import { useGitHubSync } from '@/hooks/useGitHubSync';

export { GitHubLogoIcon };

export interface GitHubSyncPanelProps {
  projectId?: string;
  projectTitle?: string;
  activeTurnId?: string | null;
  open?: boolean;
  canEdit?: boolean;
  onNotice?: (text: string, type?: 'ok' | 'err') => void;
}

type SyncSubView = 'overview' | 'create_form' | 'link_existing';

function sanitizeRepoSlug(title?: string): string {
  return (
    (title || 'forgeui-app')
      .toLowerCase()
      .replace(/[^a-z0-9._-]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 48) || 'forgeui-app'
  );
}

export function GitHubSyncPanel({
  projectId,
  projectTitle = 'Untitled Prototype',
  activeTurnId = null,
  open = false,
  canEdit = true,
  onNotice,
}: GitHubSyncPanelProps) {
  const [subView, setSubView] = React.useState<SyncSubView>('overview');
  const {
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
  } = useGitHubSync({ projectId, activeTurnId, enabled: open, onNotice });

  React.useEffect(() => {
    if (!open) setSubView('overview');
  }, [open]);

  if (isLoading && !status) {
    return (
      <CommonLoader
        useLogo={false}
        centered={false}
        size="sm"
        label="Checking GitHub sync status..."
        className="py-10 justify-center w-full"
      />
    );
  }

  const connections = status?.connections || [];

  if (connections.length === 0) {
    return (
      <GitHubAuthPrompt
        oauthConfigured={status?.oauth_configured ?? true}
        busy={busyAction === 'oauth'}
        onSignIn={startOAuth}
      />
    );
  }

  if (subView === 'create_form') {
    return (
      <GitHubCreateRepoForm
        connections={connections}
        selectedConnectionId={selectedConnId}
        onSelectConnection={setSelectedConnId}
        onAddAccount={startOAuth}
        onDisconnect={disconnectAccount}
        defaultRepoName={sanitizeRepoSlug(projectTitle)}
        busy={busyAction === 'create_repo'}
        onBack={() => setSubView('overview')}
        onSubmit={async (form) => {
          const ok = await createRepo(form);
          if (ok) setSubView('overview');
        }}
      />
    );
  }

  if (subView === 'link_existing') {
    return (
      <GitHubLinkExistingView
        connectionId={selectedConnId || connections[0].id}
        busy={busyAction === 'link_repo'}
        onBack={() => setSubView('overview')}
        onLink={async (fullName) => {
          const ok = await linkRepo(fullName);
          if (ok) setSubView('overview');
        }}
      />
    );
  }

  if (!status?.sync) {
    return (
      <div className="space-y-4">
        <GitHubAccountSelector
          connections={connections}
          selectedId={selectedConnId}
          onSelect={setSelectedConnId}
          onAddAccount={startOAuth}
          onDisconnect={disconnectAccount}
          busy={busyAction !== null}
        />
        <GitHubConnectLandingView
          canEdit={canEdit}
          onStartCreate={() => setSubView('create_form')}
          onStartLinkExisting={() => setSubView('link_existing')}
        />
      </div>
    );
  }

  return (
    <GitHubRepoSyncedView
      status={status}
      connections={connections}
      selectedConnId={selectedConnId}
      onSelectConn={setSelectedConnId}
      onAddAccount={startOAuth}
      onDisconnect={disconnectAccount}
      onUnlink={unlinkRepo}
      onRefreshDiff={() => void refetch()}
      onPush={pushChanges}
      busyAction={busyAction}
      canEdit={canEdit}
    />
  );
}

export default GitHubSyncPanel;
