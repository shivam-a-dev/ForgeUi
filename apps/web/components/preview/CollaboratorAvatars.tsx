'use client';

import * as React from 'react';
import { Users } from 'lucide-react';
import {
  Avatar,
  AvatarFallback,
  AvatarGroup,
  AvatarGroupCount,
  AvatarImage,
} from '@/components/ui/avatar';
import { Badge } from '@/components/ui/badge';
import { CommonCard } from '@/components/ui/common-card';
import { CommonPopover } from '@/components/ui/common-popover';
import { Tooltip } from '@/components/ui/tooltip';
import { ProjectMemberView } from '@/hooks/useProjectCollaboration';
import { cn } from 'cn';

export interface MemberAvatarProps {
  member: Pick<
    ProjectMemberView,
    'name' | 'email' | 'avatar_url' | 'role' | 'isOnline' | 'pending' | 'activity'
  >;
  size?: 'sm' | 'default' | 'lg';
  className?: string;
}

export function getMemberInitials(label: string): string {
  const parts = label.split(/[\s@._-]+/).filter(Boolean);
  return (parts.length >= 2 ? parts[0][0] + parts[1][0] : label.slice(0, 2) || 'U').toUpperCase();
}

export function MemberAvatar({
  member,
  size = 'sm',
  className,
}: MemberAvatarProps) {
  const isOffline = !member.isOnline;
  const fallbackBg = isOffline
    ? 'bg-[#262B36] text-neutral-400'
    : member.role === 'owner'
      ? 'bg-gradient-to-br from-indigo-500 to-cyan-500 text-white'
      : 'bg-gradient-to-br from-violet-500/85 to-indigo-500/85 text-white';

  return (
    <Avatar
      size={size}
      className={cn(
        'isolate ring-2 ring-[#0A0D15] bg-[#161B26] transition-all after:pointer-events-none after:z-10',
        size === 'sm' && 'size-7',
        isOffline
          ? 'grayscale after:border-white/[0.12]'
          : member.activity === 'generating'
            ? 'after:border-2 after:border-cyan-400 after:mix-blend-normal!'
            : 'after:border-2 after:border-emerald-500 after:mix-blend-normal!',
        className
      )}
    >
      {member.avatar_url && (
        <AvatarImage
          src={member.avatar_url}
          alt={member.name}
          className={cn(isOffline && 'brightness-75 contrast-90')}
        />
      )}
      <AvatarFallback className={cn('text-[10px] font-semibold', fallbackBg)}>
        {getMemberInitials(member.name)}
      </AvatarFallback>
    </Avatar>
  );
}

export interface CollaboratorAvatarsProps {
  members: ProjectMemberView[];
  maxVisible?: number;
  className?: string;
}

export function CollaboratorAvatars({
  members,
  maxVisible = 3,
  className,
}: CollaboratorAvatarsProps) {
  const [overflowOpen, setOverflowOpen] = React.useState(false);

  if (!members || members.length === 0) return null;

  // Sort online members first so active users stay prominent at the front
  const sorted = [...members].sort((a, b) => {
    if (a.isOnline !== b.isOnline) return a.isOnline ? -1 : 1;
    if (a.role === 'owner' && b.role !== 'owner') return -1;
    if (b.role === 'owner' && a.role !== 'owner') return 1;
    return 0;
  });

  const visible = sorted.slice(0, maxVisible);
  const overflow = sorted.slice(maxVisible);

  return (
    <AvatarGroup
      className={cn(
        'items-center -space-x-2 *:data-[slot=avatar]:ring-[#0A0D15]',
        className
      )}
    >
      {visible.map((member, idx) => {
        const statusText = member.isOnline
          ? member.activity === 'generating'
            ? 'Generating now'
            : 'Online'
          : member.pending
            ? 'Invite pending'
            : 'Offline';

        return (
          <Tooltip
            key={member.id}
            side="bottom"
            title={
              <div className="flex items-center gap-2 py-0.5">
                <span
                  className={cn(
                    'size-1.5 rounded-full shrink-0',
                    member.isOnline ? 'bg-emerald-400' : 'bg-neutral-400'
                  )}
                />
                <span className="font-medium">{member.name}</span>
                <span className="text-[10px] opacity-70 capitalize">
                  {member.role} · {statusText}
                </span>
              </div>
            }
          >
            <div
              style={{ zIndex: idx + 1 }}
              className="relative cursor-default transition-transform hover:z-30! hover:-translate-y-0.5"
            >
              <MemberAvatar member={member} size="sm" />
            </div>
          </Tooltip>
        );
      })}

      {overflow.length > 0 && (
        <CommonPopover
          open={overflowOpen}
          onOpenChange={setOverflowOpen}
          width="md"
          align="end"
          side="bottom"
          sideOffset={8}
          icon={<Users className="size-4" />}
          title="More Collaborators"
          description={`${overflow.length} additional member${overflow.length === 1 ? '' : 's'} on this project`}
          bodyClassName="p-3"
          trigger={
            <button
              type="button"
              aria-label={`Show ${overflow.length} more collaborators`}
              className="relative z-10 inline-flex items-center justify-center rounded-full focus:outline-none cursor-pointer"
            >
              <Tooltip
                side="bottom"
                title={`View ${overflow.length} more collaborator${overflow.length === 1 ? '' : 's'}`}
              >
                <AvatarGroupCount className="size-7 text-[10px] font-mono font-semibold bg-[#1E2330] hover:bg-[#272E3F] text-neutral-200 ring-2 ring-[#0A0D15] transition-colors">
                  +{overflow.length}
                </AvatarGroupCount>
              </Tooltip>
            </button>
          }
        >
          <CommonCard
            size="sm"
            className="rounded-xl bg-[#080B13] ring-1 ring-white/[0.07] py-0 gap-0"
            contentClassName="p-0 divide-y divide-white/[0.05]"
          >
            {overflow.map((member) => (
              <div
                key={member.id}
                className="flex items-center justify-between gap-2.5 px-3 py-2.5"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <MemberAvatar member={member} size="default" />
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <p className="text-xs font-medium text-neutral-100 truncate">
                        {member.name}
                      </p>
                      <span
                        className={cn(
                          'text-[10px] font-mono',
                          member.isOnline ? 'text-emerald-400' : 'text-neutral-500'
                        )}
                      >
                        {member.isOnline ? '● Online' : member.pending ? 'Pending' : 'Offline'}
                      </span>
                    </div>
                    <p className="text-[11px] text-neutral-500 truncate">{member.email}</p>
                  </div>
                </div>
                <Badge
                  variant="outline"
                  className="h-5 px-2 text-[10px] capitalize border-white/[0.08] bg-white/[0.04] text-neutral-300 shrink-0"
                >
                  {member.role}
                </Badge>
              </div>
            ))}
          </CommonCard>
        </CommonPopover>
      )}
    </AvatarGroup>
  );
}

export default CollaboratorAvatars;
