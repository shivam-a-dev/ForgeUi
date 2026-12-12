// components/preview/PreviewVersionMenu.tsx
'use client';

import * as React from 'react';
import { ChevronDown, History } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { CommonDropdown } from '@/components/ui/common-dropdown';
import { Tooltip } from '@/components/ui/tooltip';
import { ProjectVersion } from '@/lib/types';
import { cn } from 'cn';

export function PreviewVersionMenu({
  versions,
  activeTurnId,
  currentHeadVersion,
  activeVersion,
  isViewingOlderVersion,
  onSelectVersion,
}: {
  versions: ProjectVersion[];
  activeTurnId?: string | null;
  currentHeadVersion: ProjectVersion | null;
  activeVersion: ProjectVersion | null;
  isViewingOlderVersion: boolean;
  onSelectVersion?: (turnId: string | null) => void;
}) {
  const [open, setOpen] = React.useState(false);

  const options = React.useMemo(
    () => [
      {
        value: 'latest',
        label: `v${currentHeadVersion?.version ?? versions.length} (Active)`,
      },
      ...versions
        .slice()
        .reverse()
        .map((v) => {
          const prompt = v.user_prompt || 'Generation';
          const shortPrompt = prompt.length > 22 ? `${prompt.slice(0, 22)}…` : prompt;
          return { value: v.turn_id, label: `v${v.version}: ${shortPrompt}` };
        }),
    ],
    [versions, currentHeadVersion]
  );

  const displayedVersion = isViewingOlderVersion
    ? `v${activeVersion?.version}`
    : `v${currentHeadVersion?.version ?? versions.length}`;

  return (
    <div className="flex items-center gap-1 ml-1">
      <CommonDropdown
        open={open}
        onOpenChange={setOpen}
        value={activeTurnId || 'latest'}
        onChange={(val) => {
          onSelectVersion?.(val === 'latest' ? null : val);
          setOpen(false);
        }}
        options={options}
        side="bottom"
        align="start"
        sideOffset={6}
        contentClassName="w-60 p-1.5 bg-[#0E131F] border border-[#1A2338] rounded-2xl shadow-2xl backdrop-blur-md z-50 outline-none text-xs font-mono"
        itemClassName="px-2.5 py-1.5 rounded-xl text-xs text-neutral-300 hover:text-white hover:bg-[#151D2E] group cursor-pointer"
        trigger={
          <Button
            type="button"
            variant="outline"
            size="xs"
            title="Generation Version History"
            className={cn(
              'h-7.5 px-2.5 bg-gradient-to-b from-[#0A0D15] to-[#06080E] hover:from-[#0F1422] hover:to-[#090D16] text-neutral-200 text-xs gap-1.5 rounded-lg border border-white/[0.08] transition-all cursor-pointer',
              isViewingOlderVersion && 'border-amber-500/40 text-amber-300 ring-1 ring-amber-500/30'
            )}
          >
            <History size={13} className={isViewingOlderVersion ? 'text-amber-400' : 'text-neutral-400'} />
            <span className="font-mono text-xs font-medium">{displayedVersion}</span>
            {isViewingOlderVersion && (
              <span className="text-[10px] text-amber-400/90 font-sans hidden sm:inline">(History)</span>
            )}
            <ChevronDown size={11} className="text-neutral-400 shrink-0" />
          </Button>
        }
      />

      {isViewingOlderVersion && (
        <Tooltip title="Return to latest generation" side="bottom">
          <Button
            type="button"
            variant="ghost"
            size="xs"
            onClick={() => onSelectVersion?.(null)}
            className="h-7 px-2 text-[11px] bg-amber-500/10 hover:bg-amber-500/20 text-amber-300 border border-amber-500/30 rounded-lg cursor-pointer"
          >
            Latest
          </Button>
        </Tooltip>
      )}
    </div>
  );
}
