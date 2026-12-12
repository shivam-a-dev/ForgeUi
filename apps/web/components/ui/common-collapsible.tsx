// components/ui/common-collapsible.tsx
'use client';

import * as React from 'react';
import { ChevronRight } from 'lucide-react';
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from '@/components/ui/collapsible';
import { cn } from 'cn';

export interface CommonCollapsibleProps {
  title: React.ReactNode;
  summary?: React.ReactNode;
  open?: boolean;
  defaultOpen?: boolean;
  onOpenChange?: (open: boolean) => void;
  children: React.ReactNode;
  className?: string;
  triggerClassName?: string;
  contentClassName?: string;
}

export function CommonCollapsible({
  title,
  summary,
  open: controlledOpen,
  defaultOpen = false,
  onOpenChange,
  children,
  className,
  triggerClassName,
  contentClassName,
}: CommonCollapsibleProps) {
  const [internalOpen, setInternalOpen] = React.useState(defaultOpen);
  const isOpen = controlledOpen ?? internalOpen;

  const handleOpenChange = (next: boolean) => {
    if (controlledOpen === undefined) setInternalOpen(next);
    onOpenChange?.(next);
  };

  return (
    <Collapsible open={isOpen} onOpenChange={handleOpenChange} className={className}>
      <CollapsibleTrigger
        className={cn(
          'w-full flex items-center justify-between gap-2 py-2.5 text-xs font-medium text-neutral-200 hover:text-white transition-colors cursor-pointer',
          triggerClassName
        )}
      >
        <span className="truncate">{title}</span>
        <span className="inline-flex items-center gap-1.5 text-[11px] text-neutral-500 shrink-0 max-w-[210px]">
          {summary && <span className="truncate">{summary}</span>}
          <ChevronRight
            className={cn('size-3.5 shrink-0 transition-transform', isOpen && 'rotate-90')}
          />
        </span>
      </CollapsibleTrigger>
      <CollapsibleContent className={cn('pb-3', contentClassName)}>
        {children}
      </CollapsibleContent>
    </Collapsible>
  );
}

export default CommonCollapsible;
