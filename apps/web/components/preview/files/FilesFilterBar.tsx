'use client';

import * as React from 'react';
import { ArrowDown, ArrowUp, LayoutGrid, List } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Tooltip } from '@/components/ui/tooltip';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { cn } from 'cn';
import { FileCategoryFilter, FileViewMode } from '@/hooks/useProjectFiles';

interface FilesFilterBarProps {
  categoryFilter: FileCategoryFilter;
  onCategoryChange: (cat: FileCategoryFilter) => void;
  counts: { all: number; image: number; video: number; document: number };
  sortAsc: boolean;
  onToggleSort: () => void;
  viewMode: FileViewMode;
  onViewModeChange: (mode: FileViewMode) => void;
}

const CATEGORY_TABS: { id: FileCategoryFilter; label: string; countKey: keyof FilesFilterBarProps['counts'] }[] = [
  { id: 'all', label: 'All files', countKey: 'all' },
  { id: 'image', label: 'Images', countKey: 'image' },
  { id: 'video', label: 'Videos', countKey: 'video' },
  { id: 'document', label: 'Documents', countKey: 'document' },
];

export function FilesFilterBar({
  categoryFilter,
  onCategoryChange,
  counts,
  sortAsc,
  onToggleSort,
  viewMode,
  onViewModeChange,
}: FilesFilterBarProps) {
  return (
    <div className="flex items-center justify-between gap-4 pt-2">
      {/* Category Filter Pills using shadcn Tabs */}
      <Tabs
        value={categoryFilter}
        onValueChange={(val) => onCategoryChange(val as FileCategoryFilter)}
      >
        <TabsList className="bg-transparent gap-1.5 p-0 h-auto flex-wrap border-0">
          {CATEGORY_TABS.map((tab) => {
            const isActive = categoryFilter === tab.id;
            return (
              <TabsTrigger
                key={tab.id}
                value={tab.id}
                className={cn(
                  'px-3.5 py-1.5 rounded-full text-xs font-medium transition-all cursor-pointer flex items-center gap-1.5 h-auto border-0 select-none outline-none',
                  isActive
                    ? '!bg-white/[0.14] !text-white font-semibold shadow-xs hover:!bg-white/[0.18]'
                    : '!bg-transparent !text-neutral-400 hover:!text-neutral-200 hover:!bg-white/[0.06]'
                )}
              >
                <span>{tab.label}</span>
                <span
                  className={cn(
                    'text-[11px] font-mono px-1.5 py-0.2 rounded-full',
                    isActive ? 'bg-white/10 text-white font-semibold' : 'bg-white/[0.04] text-neutral-400'
                  )}
                >
                  {counts[tab.countKey]}
                </span>
              </TabsTrigger>
            );
          })}
        </TabsList>
      </Tabs>

      {/* View Mode & Sort Controls */}
      <div className="flex items-center gap-1 bg-[#1a1c20] p-0.5 rounded-xl border border-white/[0.08]">
        <Tooltip title={sortAsc ? 'Oldest first' : 'Newest first'} side="bottom">
          <Button
            type="button"
            variant="ghost"
            size="xs"
            onClick={onToggleSort}
            className="h-7 w-7 p-0 rounded-lg text-neutral-400 hover:text-white"
          >
            {sortAsc ? <ArrowUp size={14} /> : <ArrowDown size={14} />}
          </Button>
        </Tooltip>

        <div className="w-[1px] h-3.5 bg-white/[0.1] my-auto" />

        {/* Large Cards View (matching screenshot) */}
        <Tooltip title="Card view" side="bottom">
          <Button
            type="button"
            variant="ghost"
            size="xs"
            onClick={() => onViewModeChange('cards')}
            className={cn(
              'h-7 w-7 p-0 rounded-lg',
              viewMode === 'cards' ? 'bg-white/[0.12] text-white' : 'text-neutral-400 hover:text-neutral-200'
            )}
          >
            <div className="w-3.5 h-3.5 rounded border border-current flex items-center justify-center">
              <div className="w-1.5 h-1.5 rounded-xs bg-current" />
            </div>
          </Button>
        </Tooltip>

        {/* Grid 2x2 View */}
        <Tooltip title="Grid view" side="bottom">
          <Button
            type="button"
            variant="ghost"
            size="xs"
            onClick={() => onViewModeChange('grid')}
            className={cn(
              'h-7 w-7 p-0 rounded-lg',
              viewMode === 'grid' ? 'bg-white/[0.12] text-white' : 'text-neutral-400 hover:text-neutral-200'
            )}
          >
            <LayoutGrid size={14} />
          </Button>
        </Tooltip>

        {/* List View */}
        <Tooltip title="List view" side="bottom">
          <Button
            type="button"
            variant="ghost"
            size="xs"
            onClick={() => onViewModeChange('list')}
            className={cn(
              'h-7 w-7 p-0 rounded-lg',
              viewMode === 'list' ? 'bg-white/[0.12] text-white' : 'text-neutral-400 hover:text-neutral-200'
            )}
          >
            <List size={14} />
          </Button>
        </Tooltip>
      </div>
    </div>
  );
}

export default FilesFilterBar;
