// components/preview/github/GitHubRepoSyncedView.tsx
'use client';

import * as React from 'react';
import {
  ArrowUpFromLine,
  ArrowUpRight,
  Check,
  GitBranch,
  Info,
  Link2Off,
  Loader2,
  RefreshCw,
} from 'lucide-react';
import { GitHubConnection, GitHubProjectStatus, GitHubRepoDiffItem } from '@/lib/api';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { CommonCard } from '@/components/ui/common-card';
import { CommonCollapsible } from '@/components/ui/common-collapsible';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Separator } from '@/components/ui/separator';
import { Tooltip } from '@/components/ui/tooltip';
import { GitHubAccountSelector } from '@/components/preview/github/GitHubAccountSelector';
import { cn } from 'cn';

function formatSyncedTimestamp(iso?: string | null): string {
  if (!iso) return 'Not synced yet';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return 'Recently synced';
  return date.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
}

function diffStatusPill(status: GitHubRepoDiffItem['status']) {
  if (status === 'added') return { letter: 'A', cls: 'text-emerald-300 border-emerald-400/25 bg-emerald-500/10' };
  if (status === 'deleted') return { letter: 'D', cls: 'text-rose-300 border-rose-400/25 bg-rose-500/10' };
  return { letter: 'M', cls: 'text-amber-300 border-amber-400/25 bg-amber-500/10' };
}

export function GitHubRepoSyncedView({
  status,
  connections,
  selectedConnId,
  onSelectConn,
  onAddAccount,
  onDisconnect,
  onUnlink,
  onRefreshDiff,
  onPush,
  busyAction,
  canEdit,
}: {
  status: GitHubProjectStatus;
  connections: GitHubConnection[];
  selectedConnId: string;
  onSelectConn: (id: string) => void;
  onAddAccount: () => void;
  onDisconnect: (id: string) => void;
  onUnlink: () => void;
  onRefreshDiff: () => void;
  onPush: (commitMessage: string) => Promise<boolean>;
  busyAction: string | null;
  canEdit: boolean;
}) {
  const sync = status.sync!;
  const diff = status.diff;
  const changedCount = diff?.changed_count ?? 0;
  const changedFiles = diff?.changed_files || [];
  const isUpToDate = diff?.status === 'in_sync' || changedCount === 0;

  const [commitMessage, setCommitMessage] = React.useState('Update UI from ForgeUI');
  const [commitExpanded, setCommitExpanded] = React.useState(false);
  const [filesExpanded, setFilesExpanded] = React.useState(false);

  const handlePushClick = async () => {
    const ok = await onPush(commitMessage);
    if (ok) {
      setCommitExpanded(false);
      setFilesExpanded(false);
    }
  };

  return (
    <div className="space-y-4">
      <GitHubAccountSelector
        connections={connections}
        selectedId={selectedConnId}
        onSelect={onSelectConn}
        onAddAccount={onAddAccount}
        onDisconnect={onDisconnect}
        busy={busyAction !== null}
      />

      <div className="space-y-1.5">
        <Label className="text-[11px] text-neutral-400">Repository</Label>
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <span className="text-xs font-semibold text-white truncate">{sync.repo_full_name}</span>
            <Badge variant="outline" className="h-5.5 px-2 text-[10px] font-mono border-white/[0.1] bg-white/[0.04] text-neutral-200 gap-1 shrink-0">
              <GitBranch className="size-2.5 text-cyan-400" />
              {sync.branch}
            </Badge>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            {canEdit && (
              <Tooltip title="Unlink repository" side="top">
                <Button type="button" variant="outline" size="icon-xs" disabled={busyAction !== null} onClick={onUnlink} className="size-8 rounded-full bg-[#141A29] border-white/[0.1] text-neutral-300 hover:text-rose-300 hover:bg-[#1B2336] cursor-pointer">
                  <Link2Off className="size-3.5" />
                </Button>
              </Tooltip>
            )}
            <Tooltip title="Open repository on GitHub" side="top">
              <Button type="button" variant="outline" size="icon-xs" onClick={() => window.open(sync.repo_url, '_blank', 'noopener,noreferrer')} className="size-8 rounded-full bg-[#141A29] border-white/[0.1] text-neutral-300 hover:text-white hover:bg-[#1B2336] cursor-pointer">
                <ArrowUpRight className="size-3.5" />
              </Button>
            </Tooltip>
          </div>
        </div>
      </div>

      <div className="space-y-1.5">
        <div className="flex items-center justify-between text-[11px]">
          <Label className="text-[11px] text-neutral-400">Sync status</Label>
          <span className="text-neutral-500">Last synced {formatSyncedTimestamp(sync.last_synced_at)}</span>
        </div>

        <CommonCard
          size="sm"
          className={cn(
            'rounded-xl py-0 gap-0 ring-1',
            status.error ? 'bg-rose-500/10 ring-rose-400/25' : isUpToDate ? 'bg-emerald-500/[0.07] ring-emerald-400/25' : 'bg-[#080B13] ring-white/[0.12]'
          )}
          contentClassName="px-3.5 py-2.5 flex items-center justify-between gap-2"
        >
          <span className="text-xs text-neutral-200 flex items-center gap-2 min-w-0">
            {isUpToDate && !status.error && <Check className="size-3.5 text-emerald-400 shrink-0" />}
            <span className="truncate">
              {status.error ? status.error : isUpToDate ? 'All changes are synced with GitHub' : 'Changes in ForgeUI are ready to be pushed'}
            </span>
          </span>
          <div className="flex items-center gap-1 shrink-0">
            <Tooltip title="Refresh diff against GitHub" side="top">
              <Button type="button" variant="ghost" size="icon-xs" onClick={onRefreshDiff} className="size-6 rounded-md text-neutral-400 hover:text-white cursor-pointer">
                <RefreshCw className="size-3" />
              </Button>
            </Tooltip>
            <Tooltip title="Compares local Vite + React build files directly against remote Git SHA-1 blobs" side="top">
              <span className="text-neutral-500 hover:text-neutral-300 inline-flex"><Info className="size-3.5" /></span>
            </Tooltip>
          </div>
        </CommonCard>
      </div>

      <div>
        <Separator className="bg-white/[0.06]" />
        <CommonCollapsible title="Commit message" summary={commitMessage} open={commitExpanded} onOpenChange={setCommitExpanded}>
          <Input
            value={commitMessage}
            onChange={(e) => setCommitMessage(e.target.value)}
            placeholder="Update UI from ForgeUI"
            disabled={!canEdit || busyAction === 'push'}
            className="h-8.5 rounded-xl bg-[#070A12] border-white/[0.1] text-xs text-white"
          />
        </CommonCollapsible>
        <Separator className="bg-white/[0.06]" />
        <CommonCollapsible title={`${changedCount} changed file${changedCount === 1 ? '' : 's'}`} open={filesExpanded} onOpenChange={setFilesExpanded}>
          {changedFiles.length === 0 ? (
            <p className="text-[11px] text-neutral-500">No modified files detected.</p>
          ) : (
            <ScrollArea className="max-h-36 pr-2">
              <div className="space-y-1">
                {changedFiles.map((item) => {
                  const pill = diffStatusPill(item.status);
                  return (
                    <div key={item.path} className="flex items-center justify-between gap-2 rounded-lg bg-[#080B13] border border-white/[0.06] px-2.5 py-1.5 text-[11px] font-mono">
                      <span className="text-neutral-300 truncate">{item.path}</span>
                      <Badge variant="outline" className={cn('h-4.5 px-1.5 text-[10px]', pill.cls)}>{pill.letter}</Badge>
                    </div>
                  );
                })}
              </div>
            </ScrollArea>
          )}
        </CommonCollapsible>
        <Separator className="bg-white/[0.06]" />
      </div>

      <Button
        type="button"
        variant={isUpToDate ? 'outline' : 'gradient'}
        size="sm"
        disabled={!canEdit || isUpToDate || busyAction === 'push'}
        onClick={handlePushClick}
        className={cn('w-full h-9 rounded-full text-xs font-medium cursor-pointer gap-2', isUpToDate && 'bg-[#141A29] border-white/[0.1] text-neutral-400')}
      >
        {busyAction === 'push' ? <Loader2 className="size-3.5 animate-spin" /> : <ArrowUpFromLine className="size-3.5" />}
        <span>{busyAction === 'push' ? 'Pushing changes...' : isUpToDate ? 'Up to date with GitHub' : 'Push changes to GitHub'}</span>
      </Button>
    </div>
  );
}
