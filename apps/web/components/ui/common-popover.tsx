// components/ui/common-popover.tsx
'use client';

import * as React from 'react';
import {
  Popover,
  PopoverContent,
  PopoverDescription,
  PopoverHeader,
  PopoverTitle,
  PopoverTrigger,
} from '@/components/ui/popover';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Separator } from '@/components/ui/separator';
import { cn } from 'cn';

export interface CommonPopoverProps {
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  trigger: React.ReactElement;
  title?: React.ReactNode;
  description?: React.ReactNode;
  icon?: React.ReactNode;
  headerActions?: React.ReactNode;
  /** Optional sticky sub-header (e.g. tabs) rendered below the header and above the scrollable body */
  subHeader?: React.ReactNode;
  children: React.ReactNode;
  footer?: React.ReactNode;
  align?: 'start' | 'center' | 'end';
  side?: 'top' | 'bottom' | 'left' | 'right';
  sideOffset?: number;
  width?: 'sm' | 'md' | 'lg' | 'xl';
  scrollable?: boolean;
  maxHeightClassName?: string;
  contentClassName?: string;
  headerClassName?: string;
  bodyClassName?: string;
}

const WIDTH_MAP = {
  sm: 'w-72',
  md: 'w-[360px]',
  lg: 'w-[420px]',
  xl: 'w-[480px]',
};

export function CommonPopover({
  open: controlledOpen,
  onOpenChange,
  trigger,
  title,
  description,
  icon,
  headerActions,
  subHeader,
  children,
  footer,
  align = 'end',
  side = 'bottom',
  sideOffset = 8,
  width = 'lg',
  scrollable = true,
  maxHeightClassName = 'max-h-[68vh]',
  contentClassName,
  headerClassName,
  bodyClassName,
}: CommonPopoverProps) {
  const [internalOpen, setInternalOpen] = React.useState(false);
  const isOpen = controlledOpen ?? internalOpen;
  const setOpen = React.useCallback(
    (next: boolean) => {
      if (controlledOpen === undefined) setInternalOpen(next);
      onOpenChange?.(next);
    },
    [controlledOpen, onOpenChange]
  );

  // Close popover if user clicks or focuses inside an embedded preview <iframe>
  React.useEffect(() => {
    if (!isOpen) return;
    const handleWindowBlur = () => {
      window.setTimeout(() => {
        if (document.activeElement?.tagName === 'IFRAME') {
          setOpen(false);
        }
      }, 0);
    };
    window.addEventListener('blur', handleWindowBlur);
    return () => window.removeEventListener('blur', handleWindowBlur);
  }, [isOpen, setOpen]);

  const hasHeader = Boolean(title || description || icon || headerActions);

  return (
    <Popover open={isOpen} onOpenChange={setOpen}>
      <PopoverTrigger render={trigger} />

      <PopoverContent
        align={align}
        side={side}
        sideOffset={sideOffset}
        className={cn(
          'max-w-[calc(100vw-24px)] max-h-[calc(100vh-24px)] p-0 rounded-2xl bg-[#0C101A] border border-white/[0.1] text-white shadow-[0_24px_70px_rgba(0,0,0,0.75)] gap-0 overflow-hidden',
          WIDTH_MAP[width] || WIDTH_MAP.lg,
          contentClassName
        )}
      >
        {hasHeader && (
          <PopoverHeader
            className={cn(
              'px-4 pt-4 pb-3 bg-gradient-to-b from-white/[0.03] to-transparent',
              headerClassName
            )}
          >
            <div className="flex items-center justify-between gap-2.5 min-w-0">
              <div className="flex items-center gap-2.5 min-w-0 flex-1">
                {icon && (
                  <div className="size-8 rounded-xl bg-gradient-to-br from-indigo-500/20 to-cyan-500/20 border border-indigo-400/25 text-cyan-300 flex items-center justify-center shrink-0">
                    {icon}
                  </div>
                )}
                <div className="min-w-0 flex-1">
                  {title && (
                    <PopoverTitle className="text-sm font-semibold text-white tracking-tight truncate">
                      {title}
                    </PopoverTitle>
                  )}
                  {description && (
                    <PopoverDescription className="text-[11px] text-neutral-400 truncate">
                      {description}
                    </PopoverDescription>
                  )}
                </div>
              </div>
              {headerActions && <div className="shrink-0">{headerActions}</div>}
            </div>
          </PopoverHeader>
        )}

        {subHeader}

        {(hasHeader || subHeader) && <Separator className="bg-white/[0.07]" />}

        {scrollable ? (
          <ScrollArea className={cn('min-h-0', maxHeightClassName)}>
            <div className={cn('p-4 min-w-0', bodyClassName)}>{children}</div>
          </ScrollArea>
        ) : (
          <div className={cn('p-4 min-w-0', bodyClassName)}>{children}</div>
        )}

        {footer && (
          <>
            <Separator className="bg-white/[0.07]" />
            <div className="px-4 py-3 flex items-center justify-end gap-2">{footer}</div>
          </>
        )}
      </PopoverContent>
    </Popover>
  );
}

export default CommonPopover;
