'use client';

import * as React from 'react';
import { Check, MessageSquarePlus, Folder, Trash2, X, Plus } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Separator } from '@/components/ui/separator';
import { Tooltip } from '@/components/ui/tooltip';
import { CommonDropdown } from '@/components/ui/common-dropdown';
import { ProjectCollection } from '@/lib/types';

interface FilesFloatingBarProps {
  selectedCount: number;
  collections: ProjectCollection[];
  onAddToChat: () => void;
  onAddToCollection: (collectionId: string) => void;
  onCreateCollectionAndAdd: () => void;
  onDeleteSelected: () => void;
  onClearSelection: () => void;
}

export function FilesFloatingBar({
  selectedCount,
  collections,
  onAddToChat,
  onAddToCollection,
  onCreateCollectionAndAdd,
  onDeleteSelected,
  onClearSelection,
}: FilesFloatingBarProps) {
  if (selectedCount === 0) return null;

  const collectionOptions = collections.length > 0
    ? collections.map((c) => ({
        value: c.id,
        label: c.name,
        endIcon: <span className="text-[10px] text-neutral-400 font-mono">{c.file_count}</span>,
      }))
    : [
        {
          value: '__empty__',
          label: 'No collections yet',
          disabled: true,
        },
      ];

  return (
    <div className="absolute bottom-6 left-1/2 -translate-x-1/2 z-40 select-none">
      <div className="bg-[#1e2025]/95 border border-white/[0.15] backdrop-blur-md px-4 py-2 rounded-full shadow-2xl flex items-center gap-3.5 text-xs font-medium text-neutral-200 animate-in fade-in slide-in-from-bottom-3 duration-200">
        {/* Selection Badge & Count */}
        <Badge className="bg-blue-600 hover:bg-blue-600 text-white rounded-md px-1.5 py-0.5 text-xs font-semibold gap-1.5 h-5 border-0">
          <Check size={11} strokeWidth={3} />
          <span>{selectedCount} selected</span>
        </Badge>

        <Separator orientation="vertical" className="h-3.5 bg-white/[0.15]" />

        {/* Add to Chat Button */}
        <Button
          type="button"
          variant="ghost"
          size="xs"
          onClick={onAddToChat}
          className="h-auto p-0 gap-1.5 text-neutral-200 hover:text-white hover:bg-transparent font-medium cursor-pointer"
        >
          <MessageSquarePlus size={14} className="text-neutral-400" />
          <span>Add to chat</span>
        </Button>

        {/* Manage Collections Dropdown via CommonDropdown wrapper */}
        <CommonDropdown
          side="top"
          align="center"
          sideOffset={12}
          contentClassName="w-52 bg-[#1e2024] border-white/[0.12] p-1.5 shadow-2xl"
          itemClassName="px-2.5 py-1.5 text-xs rounded-xl"
          options={collectionOptions}
          onChange={(val) => {
            if (val && val !== '__empty__') {
              onAddToCollection(val);
            }
          }}
          footer={
            <Button
              type="button"
              variant="ghost"
              size="xs"
              onClick={onCreateCollectionAndAdd}
              className="w-full justify-start text-xs text-blue-400 hover:text-blue-300 hover:bg-white/[0.06] rounded-xl px-2.5 py-1.5 gap-2 h-auto font-medium cursor-pointer"
            >
              <Plus size={13} />
              <span>Create new collection</span>
            </Button>
          }
          trigger={
            <Button
              type="button"
              variant="ghost"
              size="xs"
              className="h-auto p-0 gap-1.5 text-neutral-200 hover:text-white hover:bg-transparent font-medium cursor-pointer"
            >
              <Folder size={14} className="text-neutral-400" />
              <span>Manage collections</span>
            </Button>
          }
        />

        {/* Delete Button */}
        <Button
          type="button"
          variant="ghost"
          size="xs"
          onClick={onDeleteSelected}
          className="h-auto p-0 gap-1.5 text-red-400 hover:text-red-300 hover:bg-transparent font-medium cursor-pointer"
        >
          <Trash2 size={14} />
          <span>Delete</span>
        </Button>

        {/* Clear Selection Button */}
        <Tooltip title="Clear selection" side="top">
          <Button
            type="button"
            variant="ghost"
            size="xs"
            onClick={onClearSelection}
            className="h-5 w-5 p-0 text-neutral-400 hover:text-white hover:bg-white/[0.1] rounded-full transition-colors cursor-pointer ml-1"
          >
            <X size={13} />
          </Button>
        </Tooltip>
      </div>
    </div>
  );
}

export default FilesFloatingBar;

