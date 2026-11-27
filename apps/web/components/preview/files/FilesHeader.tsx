'use client';

import * as React from 'react';
import { ChevronDown, UploadCloud, FolderPlus } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { CommonDropdown } from '@/components/ui/common-dropdown';
import { SearchInput } from '@/components/ui/search-input';

interface FilesHeaderProps {
  searchQuery: string;
  onSearchChange: (query: string) => void;
  suggestions?: string[];
  onUploadClick: () => void;
  onCreateCollectionClick: () => void;
}

export function FilesHeader({
  searchQuery,
  onSearchChange,
  suggestions = [],
  onUploadClick,
  onCreateCollectionClick,
}: FilesHeaderProps) {
  const handleSelectNewAction = (val: string) => {
    if (val === 'upload') {
      onUploadClick();
    } else if (val === 'collection') {
      onCreateCollectionClick();
    }
  };

  return (
    <div className="flex items-center justify-between gap-4">
      {/* Title */}
      <h1 className="text-2xl font-bold tracking-tight text-white">Files</h1>

      {/* Right Controls: SearchInput & CommonDropdown */}
      <div className="flex items-center gap-3">
        {/* Search using shared SearchInput with Autocomplete */}
        <SearchInput
          placeholder="Search"
          value={searchQuery}
          onChange={onSearchChange}
          suggestions={suggestions}
          containerClassName="w-64 md:w-80"
        />

        {/* "New ▾" using CommonDropdown wrapper */}
        <CommonDropdown
          onChange={handleSelectNewAction}
          align="end"
          side="bottom"
          sideOffset={6}
          contentClassName="w-48 bg-[#1e2024] border-white/[0.12] p-1.5 shadow-2xl"
          itemClassName="px-2.5 py-2 text-xs rounded-xl"
          options={[
            {
              value: 'upload',
              label: 'Upload files',
              icon: <UploadCloud size={14} className="text-neutral-400" />,
            },
            {
              value: 'collection',
              label: 'New collection',
              icon: <FolderPlus size={14} className="text-neutral-400" />,
            },
          ]}
          trigger={
            <Button
              variant="outline"
              size="sm"
              className="h-8 px-3.5 bg-white/[0.08] hover:bg-white/[0.14] text-neutral-200 hover:text-white rounded-full text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer border-white/[0.08]"
            >
              <span>New</span>
              <ChevronDown size={13} className="text-neutral-400" />
            </Button>
          }
        />
      </div>
    </div>
  );
}

export default FilesHeader;
