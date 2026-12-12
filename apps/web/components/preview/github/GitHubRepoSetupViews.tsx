// components/preview/github/GitHubRepoSetupViews.tsx
'use client';

import * as React from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, FolderGit2, Globe, Loader2, Lock, Plus, RefreshCw } from 'lucide-react';
import { GitHubConnection, GitHubRepoSummary, listGitHubRepos } from '@/lib/api';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { CommonLoader } from '@/components/ui/common-loader';
import { CommonRadioGroup, RadioOption } from '@/components/ui/common-radio-group';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { ScrollArea } from '@/components/ui/scroll-area';
import { SearchInput } from '@/components/ui/search-input';
import { Textarea } from '@/components/ui/textarea';
import { GitHubAccountSelector } from '@/components/preview/github/GitHubAccountSelector';
import { GitHubLogoIcon } from '@/components/preview/github/GitHubLogoIcon';

const VISIBILITY_OPTIONS: RadioOption<'private' | 'public'>[] = [
  {
    value: 'private',
    label: 'Private',
    description: 'Only you can access this repo on GitHub.com',
    icon: <Lock className="size-3.5 text-neutral-300" />,
  },
  {
    value: 'public',
    label: 'Public',
    description: 'This repo will be discoverable by everyone on GitHub.com',
    icon: <Globe className="size-3.5 text-cyan-300" />,
  },
];

export function GitHubConnectLandingView({
  canEdit,
  onStartCreate,
  onStartLinkExisting,
}: {
  canEdit: boolean;
  onStartCreate: () => void;
  onStartLinkExisting: () => void;
}) {
  return (
    <div className="flex flex-col items-center text-center pt-2 pb-3 px-2">
      <h4 className="text-base font-semibold text-white">Sync to GitHub</h4>

      <div className="relative my-5 flex items-center justify-center">
        <div
          aria-hidden="true"
          className="absolute -inset-3 rounded-full opacity-75 blur-lg"
          style={{
            background:
              'conic-gradient(from 90deg, rgba(99,102,241,0.45), rgba(34,211,238,0.45), rgba(16,185,129,0.38), rgba(99,102,241,0.45))',
          }}
        />
        <div className="relative size-20 rounded-full bg-[#101522] border border-white/[0.12] flex items-center justify-center shadow-2xl">
          <GitHubLogoIcon className="size-9" />
        </div>
      </div>

      <div className="w-full max-w-[290px] space-y-2.5 text-left text-xs text-neutral-300 mb-5">
        <div className="flex items-start gap-2.5">
          <Plus className="size-3.5 text-cyan-400 mt-0.5 shrink-0" />
          <span>A new GitHub repository will be created</span>
        </div>
        <div className="flex items-start gap-2.5">
          <RefreshCw className="size-3.5 text-indigo-400 mt-0.5 shrink-0" />
          <span>Changes from ForgeUI will be synced cleanly to GitHub</span>
        </div>
      </div>

      <Button
        type="button"
        variant="outline"
        size="sm"
        disabled={!canEdit}
        onClick={onStartCreate}
        className="w-full max-w-[290px] h-9 rounded-full bg-[#182032] hover:bg-[#212B42] border-white/[0.14] text-xs font-medium text-white cursor-pointer"
      >
        Create new repository
      </Button>

      {canEdit && (
        <Button
          type="button"
          variant="link"
          size="xs"
          onClick={onStartLinkExisting}
          className="mt-2 text-[11px] text-neutral-400 hover:text-cyan-300 cursor-pointer"
        >
          or connect an existing repository
        </Button>
      )}
    </div>
  );
}

export function GitHubCreateRepoForm({
  connections,
  selectedConnectionId,
  onSelectConnection,
  onAddAccount,
  onDisconnect,
  defaultRepoName,
  busy,
  onBack,
  onSubmit,
}: {
  connections: GitHubConnection[];
  selectedConnectionId: string;
  onSelectConnection: (id: string) => void;
  onAddAccount: () => void;
  onDisconnect: (id: string) => void;
  defaultRepoName: string;
  busy: boolean;
  onBack: () => void;
  onSubmit: (data: { name: string; description: string; isPrivate: boolean }) => void;
}) {
  const [repoName, setRepoName] = React.useState(defaultRepoName);
  const [description, setDescription] = React.useState('');
  const [visibility, setVisibility] = React.useState<'private' | 'public'>('private');

  const cleanSlug = repoName.trim().replace(/[^a-zA-Z0-9._-]+/g, '-');
  const canCreate = Boolean(cleanSlug) && !busy;

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (canCreate) onSubmit({ name: cleanSlug, description: description.trim(), isPrivate: visibility === 'private' });
      }}
      className="space-y-3.5"
    >
      <div className="flex items-center gap-2">
        <Button type="button" variant="ghost" size="icon-xs" onClick={onBack} disabled={busy} className="size-7 rounded-lg text-neutral-400 hover:text-white cursor-pointer">
          <ArrowLeft className="size-3.5" />
        </Button>
        <span className="text-xs font-semibold text-white">Create GitHub repository</span>
      </div>

      <GitHubAccountSelector
        connections={connections}
        selectedId={selectedConnectionId}
        onSelect={onSelectConnection}
        onAddAccount={onAddAccount}
        onDisconnect={onDisconnect}
        busy={busy}
      />

      <div className="space-y-1.5">
        <Label htmlFor="gh-repo-name" className="text-[11px] text-neutral-300">New repository name</Label>
        <Input
          id="gh-repo-name"
          value={repoName}
          onChange={(e) => setRepoName(e.target.value)}
          placeholder="my-forgeui-app"
          disabled={busy}
          className="h-9 rounded-xl bg-[#070A12] border-white/[0.1] text-xs font-mono text-white placeholder:text-neutral-500"
        />
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="gh-repo-desc" className="text-[11px] text-neutral-300">New repository description</Label>
        <Textarea
          id="gh-repo-desc"
          rows={2}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Built with ForgeUI (optional)"
          disabled={busy}
          className="min-h-14 rounded-xl bg-[#070A12] border-white/[0.1] px-3 py-2 text-xs text-white placeholder:text-neutral-500"
        />
      </div>

      <div className="space-y-1.5">
        <Label className="text-[11px] text-neutral-300">Visibility</Label>
        <CommonRadioGroup<'private' | 'public'> value={visibility} onChange={setVisibility} options={VISIBILITY_OPTIONS} disabled={busy} />
      </div>

      <Button type="submit" variant="gradient" size="sm" disabled={!canCreate} className="w-full h-9 rounded-xl text-xs font-medium text-white cursor-pointer gap-2 mt-1">
        {busy ? <Loader2 className="size-3.5 animate-spin" /> : <GitHubLogoIcon className="size-3.5" />}
        <span>{busy ? 'Creating & pushing repository...' : 'Create GitHub repository'}</span>
      </Button>
    </form>
  );
}

export function GitHubLinkExistingView({
  connectionId,
  busy,
  onBack,
  onLink,
}: {
  connectionId: string;
  busy: boolean;
  onBack: () => void;
  onLink: (fullName: string) => void;
}) {
  const { data: repos = [], isLoading, error } = useQuery<GitHubRepoSummary[]>({
    queryKey: ['github-repos', connectionId],
    queryFn: () => listGitHubRepos(connectionId),
    enabled: Boolean(connectionId),
    staleTime: 30 * 1000,
  });

  const [filter, setFilter] = React.useState('');
  const filtered = repos.filter((r) => r.full_name.toLowerCase().includes(filter.trim().toLowerCase()));

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <Button type="button" variant="ghost" size="icon-xs" onClick={onBack} disabled={busy} className="size-7 rounded-lg text-neutral-400 hover:text-white cursor-pointer">
          <ArrowLeft className="size-3.5" />
        </Button>
        <span className="text-xs font-semibold text-white">Connect existing repository</span>
      </div>

      <SearchInput value={filter} onChange={setFilter} placeholder="Filter repositories..." className="bg-[#070A12] border-white/[0.1]" />

      {isLoading ? (
        <CommonLoader useLogo={false} centered={false} size="sm" label="Loading your GitHub repositories..." className="py-5 justify-center w-full" />
      ) : error ? (
        <p className="text-xs text-rose-300 py-3">{error instanceof Error ? error.message : 'Unable to load repositories'}</p>
      ) : filtered.length === 0 ? (
        <p className="text-xs text-neutral-400 py-4 text-center">No matching repositories found.</p>
      ) : (
        <ScrollArea className="max-h-52 pr-2">
          <div className="space-y-1.5">
            {filtered.map((repo) => (
              <Button
                key={repo.id}
                type="button"
                variant="outline"
                disabled={busy}
                onClick={() => onLink(repo.full_name)}
                className="w-full h-auto justify-between gap-2.5 rounded-xl border-white/[0.08] bg-[#080B13] hover:bg-[#101626] hover:border-cyan-400/35 px-3 py-2 text-left cursor-pointer"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <FolderGit2 className="size-3.5 text-cyan-400 shrink-0" />
                    <span className="text-xs font-medium text-white truncate">{repo.full_name}</span>
                  </div>
                  {repo.description && <p className="text-[11px] text-neutral-500 truncate mt-0.5">{repo.description}</p>}
                </div>
                <Badge variant="outline" className="h-5 px-1.5 text-[10px] font-mono border-white/[0.08] bg-white/[0.03] text-neutral-400 shrink-0">
                  {repo.private ? 'Private' : 'Public'}
                </Badge>
              </Button>
            ))}
          </div>
        </ScrollArea>
      )}
    </div>
  );
}
