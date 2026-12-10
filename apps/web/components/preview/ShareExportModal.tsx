'use client';

import * as React from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertCircle,
  Check,
  Copy,
  Download,
  ExternalLink,
  Eye,
  FileCode2,
  FolderArchive,
  GitBranch,
  Globe,
  Link2,
  Loader2,
  Lock,
  Mail,
  RefreshCw,
  Share2,
  Trash2,
  UserPlus,
  Users,
} from 'lucide-react';
import githubIconAsset from '../../../../docs/assets/github.svg';
import {
  CollaboratorRole,
  getProjectShareSettings,
  inviteProjectCollaborator,
  ProjectShareSettings,
  removeProjectCollaborator,
  updateProjectCollaboratorRole,
  updatePublicShareSettings,
} from '@/lib/api';
import {
  broadcastProjectEvent,
  ProjectMemberView,
} from '@/hooks/useProjectCollaboration';
import { MemberAvatar } from '@/components/preview/CollaboratorAvatars';
import { CommonPopover } from '@/components/ui/common-popover';
import { CommonTabs, TabOption } from '@/components/ui/common-tabs';
import { CommonCard } from '@/components/ui/common-card';
import { CommonSelect } from '@/components/ui/common-select';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { InputGroup, InputGroupAddon, InputGroupInput } from '@/components/ui/input-group';
import { Switch } from '@/components/ui/switch';
import { Separator } from '@/components/ui/separator';
import { Tooltip } from '@/components/ui/tooltip';
import { cn } from 'cn';

export type SharePopupTab = 'share' | 'export';

export interface ShareExportPopupProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  trigger: React.ReactElement;
  projectId?: string;
  projectTitle?: string;
  initialTab?: SharePopupTab;
  collaborators?: ProjectMemberView[];
}

const POPUP_TABS: TabOption<SharePopupTab>[] = [
  { value: 'share', label: 'Share', icon: <Users className="size-3.5" /> },
  { value: 'export', label: 'Export', icon: <Download className="size-3.5" /> },
];

const ROLE_OPTIONS: { value: CollaboratorRole; label: string }[] = [
  { value: 'editor', label: 'Editor' },
  { value: 'viewer', label: 'Viewer' },
];

const VISIBILITY_OPTIONS: { value: 'private' | 'public'; label: string }[] = [
  { value: 'private', label: 'Private' },
  { value: 'public', label: 'Public' },
];

const GITHUB_ICON_SRC =
  typeof githubIconAsset === 'string' ? githubIconAsset : githubIconAsset.src;

function GitHubSvgIcon({ className }: { className?: string }) {
  return <img src={GITHUB_ICON_SRC} alt="GitHub" className={className} />;
}

const EXPORT_ITEMS = [
  {
    id: 'zip' as const,
    title: 'Download ZIP',
    badge: '.zip',
    actionLabel: 'ZIP',
    description: 'Full React + TypeScript + Tailwind + Vite project archive.',
    icon: FolderArchive,
    actionIcon: Download,
    accent: 'bg-indigo-500/15 border-indigo-400/25 text-indigo-300',
    textAccent: 'text-indigo-300',
  },
  {
    id: 'html' as const,
    title: 'Standalone HTML',
    badge: '.html',
    actionLabel: 'HTML',
    description: 'Self-contained single-file bundle ready to open in any browser.',
    icon: FileCode2,
    actionIcon: Download,
    accent: 'bg-cyan-500/15 border-cyan-400/25 text-cyan-300',
    textAccent: 'text-cyan-300',
  },
  {
    id: 'github' as const,
    title: 'GitHub',
    badge: 'Repo',
    actionLabel: 'GitHub',
    description: 'Create a repository and push this codebase to GitHub.',
    icon: GitHubSvgIcon,
    actionIcon: GitHubSvgIcon,
    accent: 'bg-white/[0.07] border-white/[0.12] text-white',
    textAccent: 'text-neutral-300',
  },
];

const slugify = (s?: string) =>
  (s || 'forgeui-prototype').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 42) || 'forgeui-prototype';

export function ShareExportPopup({
  open,
  onOpenChange,
  trigger,
  projectId,
  projectTitle = 'Untitled Prototype',
  initialTab = 'share',
  collaborators: liveMembers,
}: ShareExportPopupProps) {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = React.useState<SharePopupTab>(initialTab);
  const [busyAction, setBusyAction] = React.useState<string | null>(null);
  const [inviteEmail, setInviteEmail] = React.useState('');
  const [inviteRole, setInviteRole] = React.useState<CollaboratorRole>('editor');
  const [copied, setCopied] = React.useState(false);
  const [githubOpen, setGithubOpen] = React.useState(false);
  const [repoName, setRepoName] = React.useState(() => slugify(projectTitle));
  const [repoVisibility, setRepoVisibility] = React.useState<'private' | 'public'>('private');
  const [notice, setNotice] = React.useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const flashNotice = React.useCallback((text: string, type: 'ok' | 'err' = 'ok') => {
    setNotice({ type, text });
    window.setTimeout(() => setNotice((c) => (c?.text === text ? null : c)), 3200);
  }, []);

  const { data: settings, isLoading: loading } = useQuery<ProjectShareSettings>({
    queryKey: ['project-share', projectId],
    queryFn: () => getProjectShareSettings(projectId!),
    enabled: Boolean(projectId) && open,
    staleTime: 30 * 1000,
  });

  React.useEffect(() => {
    if (!open) return;
    setActiveTab(initialTab);
    setRepoName(slugify(projectTitle));
    setNotice(null);
  }, [open, initialTab, projectTitle]);

  const isOwner = (settings?.access_role ?? 'owner') === 'owner';
  const publicEnabled = Boolean(settings?.public_share_enabled);
  const shareUrl = settings?.public_share_token
    ? `${typeof window !== 'undefined' ? window.location.origin : 'https://forgeui.app'}/share/${settings.public_share_token}`
    : '';

  const presenceMap = React.useMemo(() => {
    const map = new Map<string, ProjectMemberView>();
    for (const m of liveMembers || []) {
      map.set(m.id, m);
      if (m.email) map.set(m.email.toLowerCase(), m);
    }
    return map;
  }, [liveMembers]);

  const members: ProjectMemberView[] = React.useMemo(() => {
    if (liveMembers && liveMembers.length > 0 && !settings) return liveMembers;
    const ownerLive = presenceMap.get('owner');
    const ownerRow: ProjectMemberView = {
      id: 'owner',
      user_id: settings?.owner.id,
      name: settings?.owner.name || 'You',
      email: settings?.owner.email || 'Workspace Owner',
      avatar_url: settings?.owner.avatar_url || ownerLive?.avatar_url || null,
      role: 'owner',
      pending: false,
      isOnline: ownerLive?.isOnline ?? true,
      activity: ownerLive?.activity || 'viewing',
    };
    const collabs: ProjectMemberView[] = (settings?.collaborators || []).map((c) => {
      const live = presenceMap.get(c.id) || presenceMap.get(c.email.toLowerCase());
      return {
        id: c.id,
        user_id: c.user_id,
        name: c.name,
        email: c.email,
        avatar_url: c.avatar_url || live?.avatar_url || null,
        role: c.role,
        pending: c.pending,
        isOnline: live?.isOnline ?? false,
        activity: live?.activity || 'viewing',
      };
    });
    return [ownerRow, ...collabs];
  }, [settings, liveMembers, presenceMap]);

  const syncShareCache = React.useCallback(
    (updater: (prev: ProjectShareSettings) => ProjectShareSettings) => {
      if (!projectId) return;
      queryClient.setQueryData<ProjectShareSettings>(['project-share', projectId], (prev) =>
        prev ? updater(prev) : prev
      );
      void broadcastProjectEvent(projectId, 'collaborators_updated');
    },
    [projectId, queryClient]
  );

  const handleInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    const email = inviteEmail.trim().toLowerCase();
    if (!projectId || !email.includes('@')) return;
    setBusyAction('invite');
    try {
      const added = await inviteProjectCollaborator(projectId, email, inviteRole);
      syncShareCache((prev) => {
        const exists = prev.collaborators.some((c) => c.id === added.id);
        return {
          ...prev,
          collaborators: exists
            ? prev.collaborators.map((c) => (c.id === added.id ? added : c))
            : [...prev.collaborators, added],
        };
      });
      setInviteEmail('');
      if (added.email_sent) {
        flashNotice(`Invite email sent to ${added.email}`);
      } else {
        flashNotice(added.email_error || `Added ${added.email} (email delivery unavailable)`, 'err');
      }
    } catch (err) {
      flashNotice(err instanceof Error ? err.message : 'Could not invite collaborator', 'err');
    } finally {
      setBusyAction(null);
    }
  };

  const handleRoleChange = async (id: string, role: CollaboratorRole) => {
    if (!projectId) return;
    setBusyAction(`role-${id}`);
    try {
      await updateProjectCollaboratorRole(projectId, id, role);
      syncShareCache((prev) => ({
        ...prev,
        collaborators: prev.collaborators.map((c) => (c.id === id ? { ...c, role } : c)),
      }));
      flashNotice(`Updated role to ${role}`);
    } catch (err) {
      flashNotice(err instanceof Error ? err.message : 'Failed to update role', 'err');
    } finally {
      setBusyAction(null);
    }
  };

  const handleRemove = async (id: string) => {
    if (!projectId) return;
    setBusyAction(`rm-${id}`);
    try {
      await removeProjectCollaborator(projectId, id);
      syncShareCache((prev) => ({
        ...prev,
        collaborators: prev.collaborators.filter((c) => c.id !== id),
      }));
      flashNotice('Removed collaborator');
    } catch (err) {
      flashNotice(err instanceof Error ? err.message : 'Failed to remove collaborator', 'err');
    } finally {
      setBusyAction(null);
    }
  };

  const handleTogglePublic = async (enabled: boolean, regenerate = false) => {
    if (!projectId) return;
    setBusyAction('public');
    try {
      const updated = await updatePublicShareSettings(projectId, enabled, regenerate);
      queryClient.setQueryData(['project-share', projectId], updated);
      void broadcastProjectEvent(projectId, 'collaborators_updated');
      flashNotice(regenerate ? 'Generated new public viewer link' : enabled ? 'Public viewer link enabled' : 'Public viewer link disabled');
    } catch (err) {
      flashNotice(err instanceof Error ? err.message : 'Failed to update public link', 'err');
    } finally {
      setBusyAction(null);
    }
  };

  const handleCopy = async () => {
    if (!shareUrl) return;
    try { await navigator.clipboard?.writeText(shareUrl); } catch {}
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  };

  return (
    <CommonPopover
      open={open}
      onOpenChange={onOpenChange}
      trigger={trigger}
      title="Share & Export"
      description={settings?.title || projectTitle}
      icon={<Share2 className="size-4" />}
      width="lg"
      bodyClassName="space-y-4"
      subHeader={
        <div className="px-4 pb-3">
          <CommonTabs variant="segmented" value={activeTab} onChange={setActiveTab} options={POPUP_TABS} />
        </div>
      }
    >
      {activeTab === 'share' ? (
        <div className="space-y-4">
          {/* Collaborators */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.08em] text-neutral-300">
                <UserPlus className="size-3.5 text-indigo-400" /> Collaborators
              </span>
              <Badge variant="outline" className="h-5 px-2 text-[10px] font-mono border-white/[0.08] bg-white/[0.03] text-neutral-400">
                {loading ? <Loader2 className="size-3 animate-spin" /> : `${members.length} member${members.length === 1 ? '' : 's'}`}
              </Badge>
            </div>

            {isOwner && (
              <form onSubmit={handleInvite} className="flex items-center gap-1.5">
                <InputGroup className="flex-1 h-8.5 rounded-xl bg-[#070A12] border-white/[0.09] focus-within:border-cyan-500/50">
                  <InputGroupAddon align="inline-start" className="pl-2.5">
                    <Mail className="size-3.5 text-neutral-500" />
                  </InputGroupAddon>
                  <InputGroupInput
                    type="email"
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                    placeholder="Invite by email..."
                    className="text-xs text-white placeholder:text-neutral-500 h-8"
                  />
                </InputGroup>
                <CommonSelect value={inviteRole} onChange={setInviteRole} options={ROLE_OPTIONS} disabled={busyAction === 'invite'} />
                <Button type="submit" variant="gradient" size="xs" disabled={!inviteEmail.trim() || !projectId || busyAction === 'invite'} className="h-8.5 px-3 rounded-xl text-xs text-white disabled:text-white/75 cursor-pointer">
                  {busyAction === 'invite' ? <Loader2 className="size-3.5 animate-spin" /> : 'Invite'}
                </Button>
              </form>
            )}

            <CommonCard size="sm" className="rounded-xl bg-[#080B13] ring-1 ring-white/[0.07] py-0 gap-0" contentClassName="p-0 divide-y divide-white/[0.05]">
              {members.map((m) => (
                <div key={m.id} className="flex items-center justify-between gap-2.5 px-3 py-2.5">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <MemberAvatar member={m} size="default" />
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <p className="text-xs font-medium text-neutral-100 truncate">{m.name}</p>
                        {m.pending ? (
                          <Badge variant="outline" className="h-4 px-1.5 text-[9px] font-mono border-amber-400/25 bg-amber-500/15 text-amber-300">Pending</Badge>
                        ) : (
                          <span className={cn('text-[10px] font-mono', m.isOnline ? 'text-emerald-400' : 'text-neutral-500')}>
                            {m.isOnline ? '● Online' : 'Offline'}
                          </span>
                        )}
                      </div>
                      <p className="text-[11px] text-neutral-500 truncate">{m.email}</p>
                    </div>
                  </div>
                  {m.role === 'owner' || !isOwner ? (
                    <Badge variant="outline" className="h-6 px-2 text-[10px] capitalize border-white/[0.08] bg-white/[0.04] text-neutral-300">{m.role}</Badge>
                  ) : (
                    <div className="flex items-center gap-1 shrink-0">
                      <CommonSelect size="xs" value={m.role} onChange={(r) => handleRoleChange(m.id, r)} options={ROLE_OPTIONS} disabled={busyAction === `role-${m.id}`} />
                      <Tooltip title="Remove collaborator" side="top">
                        <Button type="button" variant="ghost" size="icon-xs" disabled={busyAction === `rm-${m.id}`} onClick={() => handleRemove(m.id)} className="size-6.5 rounded-lg text-neutral-500 hover:text-rose-400 hover:bg-rose-500/10 cursor-pointer">
                          <Trash2 className="size-3.5" />
                        </Button>
                      </Tooltip>
                    </div>
                  )}
                </div>
              ))}
            </CommonCard>
          </div>

          {/* Public View-Only Link (No Login Required) */}
          <CommonCard size="sm" className="rounded-xl bg-gradient-to-b from-[#111726] to-[#0B0F1A] ring-1 ring-white/[0.08] py-0 gap-0" contentClassName="p-3.5 space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-start gap-2.5 min-w-0">
                <div className={cn('size-8 rounded-lg flex items-center justify-center border shrink-0', publicEnabled ? 'bg-emerald-500/15 border-emerald-400/25 text-emerald-300' : 'bg-white/[0.04] border-white/[0.08] text-neutral-400')}>
                  {publicEnabled ? <Globe className="size-4" /> : <Lock className="size-4" />}
                </div>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="text-xs font-semibold text-white">Public Viewer Link</span>
                    <Badge variant="outline" className={cn('h-4.5 px-1.5 text-[10px] font-mono', publicEnabled ? 'border-emerald-400/25 bg-emerald-500/10 text-emerald-300' : 'border-white/[0.08] bg-white/[0.04] text-neutral-400')}>
                      <Eye className="size-2.5" /> {publicEnabled ? 'No login' : 'Private'}
                    </Badge>
                  </div>
                  <p className="mt-1 text-[11px] text-neutral-400 leading-relaxed">
                    {publicEnabled ? 'Anyone with this link can view the live UI without logging in (read-only).' : 'Enable to generate a read-only UI preview link that requires no sign-in.'}
                  </p>
                </div>
              </div>
              <Switch
                checked={publicEnabled}
                disabled={!isOwner || !projectId || loading || busyAction === 'public'}
                onCheckedChange={(checked) => handleTogglePublic(checked)}
                aria-label="Enable public viewer link"
                className="mt-0.5 cursor-pointer data-checked:bg-emerald-500 data-unchecked:bg-white/[0.12]"
              />
            </div>

            {publicEnabled && shareUrl && (
              <div className="flex items-center gap-1.5">
                <InputGroup className="flex-1 h-8.5 rounded-xl bg-[#070A12] border-white/[0.08]">
                  <InputGroupAddon align="inline-start" className="pl-2.5">
                    <Link2 className="size-3.5 text-cyan-400" />
                  </InputGroupAddon>
                  <InputGroupInput type="text" readOnly value={shareUrl} onFocus={(e) => e.currentTarget.select()} className="text-[11px] font-mono text-neutral-200 h-8" />
                </InputGroup>
                <Button type="button" variant="outline" size="xs" onClick={handleCopy} className={cn('h-8.5 px-2.5 rounded-xl text-xs font-medium border shrink-0 cursor-pointer gap-1', copied ? 'bg-emerald-500/15 border-emerald-400/35 text-emerald-300' : 'bg-[#141A29] border-white/[0.1] text-neutral-100 hover:bg-[#1A2235]')}>
                  {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
                  <span>{copied ? 'Copied' : 'Copy'}</span>
                </Button>
                <Tooltip title="Open public viewer" side="top">
                  <Button type="button" variant="outline" size="icon-xs" onClick={() => window.open(shareUrl, '_blank', 'noopener,noreferrer')} className="size-8.5 rounded-xl bg-[#141A29] border-white/[0.1] text-neutral-300 hover:text-white hover:bg-[#1A2235] shrink-0 cursor-pointer">
                    <ExternalLink className="size-3.5" />
                  </Button>
                </Tooltip>
                {isOwner && (
                  <Tooltip title="Reset link (revokes old URL)" side="top">
                    <Button type="button" variant="outline" size="icon-xs" disabled={busyAction === 'public'} onClick={() => handleTogglePublic(true, true)} className="size-8.5 rounded-xl bg-[#141A29] border-white/[0.1] text-neutral-300 hover:text-white hover:bg-[#1A2235] shrink-0 cursor-pointer">
                      <RefreshCw className={cn('size-3.5', busyAction === 'public' && 'animate-spin')} />
                    </Button>
                  </Tooltip>
                )}
              </div>
            )}
          </CommonCard>
        </div>
      ) : (
        /* Export Options (ZIP, Standalone HTML, GitHub) */
        <div className="space-y-2.5">
          {EXPORT_ITEMS.map(({ id, title, badge, actionLabel, description, icon: Icon, actionIcon: ActionIcon, accent, textAccent }) => (
            <CommonCard key={id} size="sm" className="rounded-xl bg-[#0B0F1A] ring-1 ring-white/[0.08] hover:ring-white/[0.14] py-0 gap-0 transition-all" contentClassName="p-3.5 space-y-3">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-start gap-3 min-w-0">
                  <div className={cn('size-9 rounded-xl border flex items-center justify-center shrink-0', accent)}>
                    <Icon className="size-4" />
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span className="text-xs font-semibold text-white">{title}</span>
                      <Badge variant="outline" className={cn('h-4.5 px-1.5 text-[10px] font-mono border-white/[0.08] bg-white/[0.04]', textAccent)}>
                        {badge}
                      </Badge>
                    </div>
                    <p className="mt-0.5 text-[11px] text-neutral-400 leading-relaxed">{description}</p>
                  </div>
                </div>
                <Button
                  type="button"
                  variant={id === 'github' ? (githubOpen ? 'ghost' : 'gradient') : 'outline'}
                  size="xs"
                  onClick={() => (id === 'github' ? setGithubOpen((v) => !v) : flashNotice(`${title} UI ready`))}
                  className={cn('h-8 px-3 rounded-xl text-xs font-medium shrink-0 cursor-pointer gap-1.5', id !== 'github' && 'bg-[#141A29] hover:bg-[#1B2336] border-white/[0.1] text-white')}
                >
                  <ActionIcon className={cn('size-3.5', id !== 'github' && textAccent)} />
                  <span>{id === 'github' && githubOpen ? 'Hide' : actionLabel}</span>
                </Button>
              </div>

              {id === 'github' && githubOpen && (
                <>
                  <Separator className="bg-white/[0.07]" />
                  <div className="space-y-2.5">
                    <div className="flex items-center gap-2">
                      <Input value={repoName} onChange={(e) => setRepoName(e.target.value)} placeholder="my-forgeui-app" className="flex-1 h-8.5 rounded-xl bg-[#070A12] border-white/[0.09] text-xs font-mono text-white" />
                      <CommonSelect value={repoVisibility} onChange={setRepoVisibility} options={VISIBILITY_OPTIONS} />
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <Badge variant="outline" className="h-6 px-2 text-[10px] font-mono border-white/[0.08] bg-white/[0.03] text-neutral-400 gap-1">
                        <GitBranch className="size-3 text-cyan-400" /> main
                      </Badge>
                      <Button type="button" variant="gradient" size="xs" onClick={() => flashNotice(`GitHub push UI ready (${repoVisibility} "${repoName || 'forgeui-app'}")`)} className="h-8 px-3.5 rounded-xl text-xs cursor-pointer gap-1.5">
                        <GitHubSvgIcon className="size-3.5" /> Push to GitHub
                      </Button>
                    </div>
                  </div>
                </>
              )}
            </CommonCard>
          ))}
        </div>
      )}

      {notice && (
        <div className={cn('flex items-center gap-2 px-3 py-2 rounded-xl border text-xs', notice.type === 'err' ? 'bg-rose-500/10 border-rose-400/25 text-rose-200' : 'bg-cyan-500/10 border-cyan-400/25 text-cyan-200')}>
          {notice.type === 'err' ? <AlertCircle className="size-3.5 text-rose-300 shrink-0" /> : <Check className="size-3.5 text-cyan-300 shrink-0" />}
          <span className="truncate">{notice.text}</span>
        </div>
      )}
    </CommonPopover>
  );
}

export const ShareExportModal = ShareExportPopup;
export default ShareExportPopup;
