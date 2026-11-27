// components/chat/ChatAttachments.tsx
'use client';

import * as React from 'react';
import { X, FileText, ImageIcon, Loader2 } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { isImageFile } from '@/hooks/useImagePaste';

interface ChatAttachmentsProps {
  files: string[];
  previewUrls: Record<string, string>;
  isUploadingImage?: boolean;
  onRemove: (filename: string) => void;
  onEnlargeImage: (url: string) => void;
}

export function ChatAttachments({
  files,
  previewUrls,
  isUploadingImage,
  onRemove,
  onEnlargeImage,
}: ChatAttachmentsProps) {
  if (files.length === 0 && !isUploadingImage) return null;

  const images = files.filter(isImageFile);
  const docs = files.filter((f) => !isImageFile(f));

  const imageSizeClass =
    images.length <= 1
      ? 'size-20'
      : images.length === 2
      ? 'size-16'
      : images.length === 3
      ? 'size-14'
      : 'size-12';

  return (
    <div className="flex flex-wrap items-center gap-2 mb-2.5 pb-2.5 border-b border-white/10">
      {/* Square Image Previews */}
      {images.map((name) => {
        const src = previewUrls[name];
        return (
          <div
            key={name}
            onClick={() => src && onEnlargeImage(src)}
            className={`relative group ${imageSizeClass} aspect-square rounded-xl overflow-hidden border border-white/15 bg-white/5 hover:border-white/35 cursor-pointer shadow-md transition-all shrink-0`}
            title="Click to enlarge preview"
          >
            {src ? (
              <img
                src={src}
                alt="Pasted preview"
                className="w-full h-full object-cover transition-transform duration-200 group-hover:scale-105"
              />
            ) : (
              <div className="w-full h-full flex items-center justify-center bg-white/5">
                <ImageIcon size={18} className="text-blue-400" />
              </div>
            )}

            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onRemove(name);
              }}
              className="absolute top-1 right-1 size-4 rounded-full bg-black/75 hover:bg-black text-white/90 hover:text-white flex items-center justify-center transition-all shadow-md opacity-80 group-hover:opacity-100 cursor-pointer"
              aria-label="Remove image"
            >
              <X size={10} />
            </button>
          </div>
        );
      })}

      {/* Non-image Documents */}
      {docs.map((name) => (
        <div key={name} className="flex items-center gap-2">
          <Badge
            variant="secondary"
            className="bg-gradient-to-b from-[#141926] to-[#0E121B] text-neutral-200 border border-white/[0.09] hover:from-[#182030] hover:to-[#121724] gap-1.5 py-1 px-2.5 rounded-lg text-xs font-normal shadow-[0_2px_5px_rgba(0,0,0,0.35),inset_0_1px_0_rgba(255,255,255,0.1)]"
          >
            <FileText size={12} className="text-neutral-400 shrink-0" />
            <span className="truncate max-w-[180px] font-mono">{name}</span>
            <Button
              type="button"
              variant="ghost"
              size="icon-xs"
              onClick={() => onRemove(name)}
              className="size-3.5 p-0 hover:bg-transparent text-neutral-400 hover:text-white"
            >
              <X size={12} />
            </Button>
          </Badge>
          <span className="text-[11px] font-mono text-emerald-400/90 font-medium">Ready to iterate</span>
        </div>
      ))}

      {/* Uploading Image Skeleton/Pulse */}
      {isUploadingImage && (
        <div
          className={`${imageSizeClass} aspect-square rounded-xl border border-dashed border-blue-400/40 bg-blue-500/10 flex flex-col items-center justify-center gap-1 shrink-0 animate-pulse text-blue-300`}
        >
          <Loader2 size={16} className="animate-spin text-blue-400" />
        </div>
      )}
    </div>
  );
}
