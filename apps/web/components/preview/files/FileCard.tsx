'use client';

import * as React from 'react';
import { Check, Film } from 'lucide-react';
import { Card } from '@/components/ui/card';
import { ProjectFileDetail } from '@/lib/types';
import { cn } from 'cn';

interface FileCardProps {
  file: ProjectFileDetail;
  isSelected: boolean;
  onToggleSelect: (filename: string) => void;
}

export function FileCard({ file, isSelected, onToggleSelect }: FileCardProps) {
  return (
    <Card
      onClick={() => onToggleSelect(file.name)}
      className={cn(
        'w-full rounded-2xl p-2.5 flex flex-col gap-0 cursor-pointer transition-all relative group select-none ring-0',
        isSelected
          ? 'bg-[#1a1c20] border-2 border-blue-500 shadow-[0_0_15px_rgba(59,130,246,0.3)]'
          : 'bg-[#1a1c20] border border-white/[0.08] hover:border-white/20 hover:bg-[#1f2125]'
      )}
    >
      {/* Thumbnail / Preview Area */}
      <div className="w-full aspect-[4/3] rounded-xl overflow-hidden bg-[#24272c] relative flex items-center justify-center">
        {/* Selected Checkmark Badge (matching reference UI) */}
        {isSelected && (
          <div className="absolute top-2 left-2 z-10 w-5 h-5 rounded-md bg-blue-600 text-white flex items-center justify-center shadow-md">
            <Check size={12} strokeWidth={3} />
          </div>
        )}

        {/* Preview Content */}
        {file.category === 'image' && file.url ? (
          <img
            src={file.url}
            alt={file.name}
            className="w-full h-full object-cover"
            loading="lazy"
          />
        ) : file.category === 'video' ? (
          <div className="flex flex-col items-center gap-1.5 text-purple-400">
            <Film size={24} />
            <span className="text-[9px] font-mono text-neutral-400">VIDEO</span>
          </div>
        ) : (
          /* Rich Document Preview Mock (Exact visual style from screenshot) */
          <div className="w-full h-full p-2 bg-[#f8fafc] text-slate-800 flex flex-col justify-between overflow-hidden select-none">
            {/* Top banner / header */}
            <div className="space-y-1">
              <div className="h-4 bg-indigo-600 rounded-xs flex items-center px-1">
                <span className="text-[7px] text-white font-bold tracking-tight uppercase truncate">
                  {file.name.slice(0, 16)}
                </span>
              </div>
              {/* Color bar blocks */}
              <div className="grid grid-cols-4 gap-0.5">
                <div className="h-2 bg-blue-600 rounded-2xs" />
                <div className="h-2 bg-indigo-500 rounded-2xs" />
                <div className="h-2 bg-cyan-500 rounded-2xs" />
                <div className="h-2 bg-teal-500 rounded-2xs" />
              </div>
            </div>

            {/* Content text lines simulation */}
            <div className="space-y-1 py-1">
              <div className="h-1 bg-slate-300 rounded w-full" />
              <div className="h-1 bg-slate-200 rounded w-4/5" />
              <div className="h-1 bg-slate-200 rounded w-3/5" />
            </div>

            {/* Bottom card footer */}
            <div className="pt-1 border-t border-slate-200 flex items-center justify-between text-[7px] text-slate-500 font-mono">
              <span>{file.extension.toUpperCase() || 'DOC'}</span>
              <span>DOCUMENT</span>
            </div>
          </div>
        )}
      </div>

      {/* Card Bottom Meta */}
      <div className="mt-2.5 px-0.5">
        <p
          className="text-xs font-semibold text-neutral-200 truncate group-hover:text-white"
          title={file.name}
        >
          {file.name.replace(/\.[^/.]+$/, '')}
        </p>
        <p className="text-[10px] text-neutral-400 uppercase font-mono font-medium mt-0.5">
          {file.extension || 'FILE'}
        </p>
      </div>
    </Card>
  );
}

export default FileCard;
