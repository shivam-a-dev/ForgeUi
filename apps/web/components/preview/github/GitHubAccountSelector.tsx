// components/preview/github/GitHubAccountSelector.tsx
'use client';

import { ChevronDown, Plus, Trash2 } from 'lucide-react';
import { GitHubConnection } from '@/lib/api';
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar';
import { Button } from '@/components/ui/button';
import { CommonDropdown, DropdownOption } from '@/components/ui/common-dropdown';
import { Label } from '@/components/ui/label';

export function GitHubAccountSelector({
  connections,
  selectedId,
  onSelect,
  onAddAccount,
  onDisconnect,
  busy,
}: {
  connections: GitHubConnection[];
  selectedId: string;
  onSelect: (id: string) => void;
  onAddAccount: () => void;
  onDisconnect: (id: string) => void;
  busy: boolean;
}) {
  const active =
    connections.find((c) => c.id === selectedId) || connections[0] || null;
  if (!active) return null;

  const options: DropdownOption<string>[] = [
    ...connections.map((c) => ({
      value: c.id,
      label: c.github_login,
      description: c.github_name || 'Connected GitHub account',
      icon: (
        <Avatar size="sm" className="size-5">
          {c.avatar_url && <AvatarImage src={c.avatar_url} alt={c.github_login} />}
          <AvatarFallback className="text-[10px]">
            {c.github_login.slice(0, 2).toUpperCase()}
          </AvatarFallback>
        </Avatar>
      ),
    })),
    {
      value: '__add__',
      label: 'Connect another GitHub account',
      icon: <Plus className="size-3.5 text-cyan-300" />,
      separated: true,
      onClick: onAddAccount,
    },
    {
      value: '__disconnect__',
      label: `Disconnect @${active.github_login}`,
      icon: <Trash2 className="size-3.5" />,
      variant: 'destructive',
      onClick: () => onDisconnect(active.id),
    },
  ];

  return (
    <div className="space-y-1.5">
      <Label className="text-[11px] text-neutral-400">GitHub account</Label>
      <CommonDropdown<string>
        value={active.id}
        onChange={(val) => {
          if (val !== '__add__' && val !== '__disconnect__') onSelect(val);
        }}
        options={options}
        disabled={busy}
        align="start"
        contentClassName="w-64 p-1 bg-[#0E131F] border border-white/[0.1] rounded-xl shadow-2xl z-[60]"
        trigger={
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={busy}
            className="h-9 px-3 rounded-full bg-[#080B13] hover:bg-[#111726] border-white/[0.1] text-neutral-100 gap-2 cursor-pointer"
          >
            <Avatar size="sm" className="size-5">
              {active.avatar_url && (
                <AvatarImage src={active.avatar_url} alt={active.github_login} />
              )}
              <AvatarFallback className="text-[10px] bg-indigo-500/20 text-indigo-200">
                {active.github_login.slice(0, 2).toUpperCase()}
              </AvatarFallback>
            </Avatar>
            <span className="text-xs font-medium">{active.github_login}</span>
            <ChevronDown className="size-3.5 text-neutral-400 ml-0.5" />
          </Button>
        }
      />
    </div>
  );
}
