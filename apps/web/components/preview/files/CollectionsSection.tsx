'use client';

import * as React from 'react';
import { Plus, Folder, Trash2, X, MessageSquarePlus } from 'lucide-react';
import { Card } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Tooltip } from '@/components/ui/tooltip';
import { ProjectCollection } from '@/lib/types';
import { cn } from 'cn';

const MAX_CHAT_FILES = 10;

interface CollectionsSectionProps {
  collections: ProjectCollection[];
  activeCollectionId: string | null;
  onSelectCollection: (id: string | null) => void;
  onDeleteCollection: (id: string) => void;
  onCreateClick: () => void;
  onOpenAddFiles: (collection: ProjectCollection) => void;
  onShareToChat?: (filenames: string[]) => void;
}

export function CollectionsSection({
  collections,
  activeCollectionId,
  onSelectCollection,
  onDeleteCollection,
  onCreateClick,
  onOpenAddFiles,
  onShareToChat,
}: CollectionsSectionProps) {
  const activeCol = collections.find((c) => c.id === activeCollectionId);

  return (
    <div className="space-y-3">
      {/* Section Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-semibold text-neutral-300">Collections</h2>
          {activeCol && (
            <span className="text-xs px-2.5 py-0.5 rounded-full bg-blue-500/15 text-blue-400 border border-blue-500/25 font-medium">
              {activeCol.name}
            </span>
          )}
        </div>

        {activeCol ? (
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="xs"
              onClick={() => onOpenAddFiles(activeCol)}
              className="text-xs text-neutral-200 hover:text-white border-white/[0.1] bg-white/[0.04] hover:bg-white/[0.08] h-7 px-2.5 rounded-full gap-1.5 cursor-pointer"
            >
              <Plus size={12} />
              <span>Add files</span>
            </Button>
            {activeCol.file_count > 0 && onShareToChat && (
              <Button
                type="button"
                variant="outline"
                size="xs"
                onClick={() => onShareToChat((activeCol.filenames || []).slice(0, MAX_CHAT_FILES))}
                className="text-xs text-blue-400 hover:text-white border-blue-500/30 bg-blue-500/10 hover:bg-blue-600/30 h-7 px-2.5 rounded-full gap-1.5 cursor-pointer"
              >
                <MessageSquarePlus size={12} />
                <span>Share to chat</span>
              </Button>
            )}
            <Button
              type="button"
              variant="ghost"
              size="xs"
              onClick={() => onSelectCollection(null)}
              className="text-xs text-neutral-400 hover:text-neutral-200 hover:bg-transparent h-auto p-0 gap-1 cursor-pointer ml-1"
            >
              <span>View all</span>
              <X size={12} />
            </Button>
          </div>
        ) : null}
      </div>

      {/* Collections Grid (auto-fill avoids column overlap regardless of split width) */}
      <div className="grid grid-cols-[repeat(auto-fill,minmax(170px,1fr))] gap-4">
        {/* Create Collection Card */}
        <Card
          onClick={onCreateClick}
          className="w-full h-48 rounded-2xl border border-dashed border-white/[0.15] hover:border-white/30 hover:bg-white/[0.02] bg-transparent flex flex-col items-center justify-center gap-2 cursor-pointer transition-all group text-left select-none ring-0"
        >
          <div className="w-8 h-8 rounded-full bg-white/[0.04] group-hover:bg-white/[0.08] flex items-center justify-center transition-colors">
            <Plus size={18} className="text-neutral-400 group-hover:text-white transition-colors" />
          </div>
          <span className="text-xs text-neutral-400 group-hover:text-neutral-200 font-medium transition-colors">
            Create collection
          </span>
        </Card>

        {/* Existing Collections */}
        {collections.map((col) => {
          const isActive = activeCollectionId === col.id;
          return (
            <Card
              key={col.id}
              onClick={() => onSelectCollection(isActive ? null : col.id)}
              className={cn(
                'w-full h-48 rounded-2xl p-3 flex flex-col justify-between cursor-pointer transition-all border group relative select-none ring-0',
                isActive
                  ? 'bg-blue-600/10 border-blue-500 shadow-md ring-1 ring-blue-500/30'
                  : 'bg-[#1a1c20] border-white/[0.08] hover:border-white/20 hover:bg-[#1f2125]'
              )}
            >
              {/* Card Top: Folder Icon & Action Buttons */}
              <div className="flex items-center justify-between">
                <div
                  className={cn(
                    'w-8 h-8 rounded-xl flex items-center justify-center',
                    isActive ? 'bg-blue-500/20 text-blue-400' : 'bg-white/[0.06] text-neutral-300'
                  )}
                >
                  <Folder size={16} />
                </div>

                <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity">
                  {/* Add / Upload files to collection button */}
                  <Tooltip title="Add files to collection" side="top">
                    <Button
                      type="button"
                      variant="ghost"
                      size="xs"
                      onClick={(e) => {
                        e.stopPropagation();
                        onOpenAddFiles(col);
                      }}
                      className="h-6 w-6 p-0 text-neutral-400 hover:text-blue-400 rounded-md hover:bg-white/[0.08] cursor-pointer"
                    >
                      <Plus size={13} />
                    </Button>
                  </Tooltip>

                  {/* Share collection files to chat */}
                  {onShareToChat && (
                    <Tooltip
                      title={col.file_count > 0 ? 'Share collection to chat' : 'Collection is empty'}
                      side="top"
                    >
                      <Button
                        type="button"
                        variant="ghost"
                        size="xs"
                        disabled={!col.file_count}
                        onClick={(e) => {
                          e.stopPropagation();
                          if (col.file_count > 0) {
                            onShareToChat((col.filenames || []).slice(0, MAX_CHAT_FILES));
                          }
                        }}
                        className="h-6 w-6 p-0 text-neutral-400 hover:text-blue-400 rounded-md hover:bg-white/[0.08] disabled:opacity-30 cursor-pointer"
                      >
                        <MessageSquarePlus size={13} />
                      </Button>
                    </Tooltip>
                  )}

                  {/* Delete collection button */}
                  <Tooltip title="Delete collection" side="top">
                    <Button
                      type="button"
                      variant="ghost"
                      size="xs"
                      onClick={(e) => {
                        e.stopPropagation();
                        onDeleteCollection(col.id);
                      }}
                      className="h-6 w-6 p-0 text-neutral-400 hover:text-red-400 rounded-md hover:bg-white/[0.08] cursor-pointer"
                    >
                      <Trash2 size={13} />
                    </Button>
                  </Tooltip>
                </div>
              </div>

              {/* Card Bottom: Name & Count */}
              <div>
                <p className="text-xs font-semibold text-neutral-200 truncate group-hover:text-white">
                  {col.name}
                </p>
                <p className="text-[11px] text-neutral-400 mt-0.5">
                  {col.file_count || 0} {col.file_count === 1 ? 'file' : 'files'}
                </p>
              </div>
            </Card>
          );
        })}
      </div>
    </div>
  );
}

export default CollectionsSection;

