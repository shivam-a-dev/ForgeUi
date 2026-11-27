'use client';

import * as React from 'react';
import { Skeleton } from '@/components/ui/skeleton';
import { FileViewMode } from '@/hooks/useProjectFiles';

interface FilesSkeletonProps {
  viewMode?: FileViewMode;
  count?: number;
}

export function FilesSkeleton({ viewMode = 'cards', count = 6 }: FilesSkeletonProps) {
  if (viewMode === 'list') {
    return (
      <div className="border border-white/[0.08] rounded-2xl overflow-hidden divide-y divide-white/[0.06] bg-[#1a1c20]">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="px-4 py-3 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <Skeleton className="w-5 h-5 rounded-md bg-white/[0.06]" />
              <Skeleton className="w-8 h-8 rounded-lg bg-white/[0.06]" />
              <div className="space-y-1.5">
                <Skeleton className="w-36 h-3.5 rounded bg-white/[0.06]" />
                <Skeleton className="w-20 h-2.5 rounded bg-white/[0.04]" />
              </div>
            </div>
            <Skeleton className="w-16 h-3 rounded bg-white/[0.04]" />
          </div>
        ))}
      </div>
    );
  }

  return (
    <div className="grid grid-cols-[repeat(auto-fill,minmax(170px,1fr))] gap-4">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="w-full rounded-2xl p-2.5 bg-[#1a1c20] border border-white/[0.08] flex flex-col gap-2.5">
          <Skeleton className="w-full aspect-[4/3] rounded-xl bg-white/[0.06]" />
          <div className="space-y-1.5 px-0.5">
            <Skeleton className="w-4/5 h-3.5 rounded bg-white/[0.06]" />
            <Skeleton className="w-12 h-2.5 rounded bg-white/[0.04]" />
          </div>
        </div>
      ))}
    </div>
  );
}

export default FilesSkeleton;
