'use client';

import * as React from 'react';
import { Check, FileText, Film, Image as ImageIcon } from 'lucide-react';
import { ProjectFileDetail } from '@/lib/types';
import { cn } from 'cn';

interface FileRowProps {
  file: ProjectFileDetail;
  isSelected: boolean;
  onToggleSelect: (filename: string) => void;
}

export function FileRow({ file, isSelected, onToggleSelect }: FileRowProps) {
  return (
    <div
      onClick={() => onToggleSelect(file.name)}
      className={cn(
        'px-4 py-3 flex items-center justify-between cursor-pointer transition-colors select-none',
        isSelected ? 'bg-blue-600/15' : 'hover:bg-white/[0.03]'
      )}
    >
      <div className="flex items-center gap-3 min-w-0">
        {/* Checkbox indicator */}
        <div
          className={cn(
            'w-5 h-5 rounded-md border flex items-center justify-center transition-colors shrink-0',
            isSelected
              ? 'bg-blue-600 border-blue-500 text-white'
              : 'border-white/[0.2] bg-transparent'
          )}
        >
          {isSelected && <Check size={12} strokeWidth={3} />}
        </div>

        {/* Category Icon */}
        <div className="w-8 h-8 rounded-lg bg-white/[0.06] flex items-center justify-center shrink-0">
          {file.category === 'image' ? (
            <ImageIcon size={15} className="text-blue-400" />
          ) : file.category === 'video' ? (
            <Film size={15} className="text-purple-400" />
          ) : (
            <FileText size={15} className="text-amber-400" />
          )}
        </div>

        {/* Name and Meta */}
        <div className="min-w-0">
          <p className="text-xs font-medium text-neutral-200 truncate">{file.name}</p>
          <p className="text-[10px] text-neutral-500 uppercase font-mono">
            {file.extension} • {file.size ? `${Math.round(file.size / 1024)} KB` : 'Document'}
          </p>
        </div>
      </div>

      <div className="text-[11px] text-neutral-400 font-mono shrink-0">
        {file.created_at ? new Date(file.created_at).toLocaleDateString() : ''}
      </div>
    </div>
  );
}

export default FileRow;
