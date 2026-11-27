'use client';

import * as React from 'react';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from '@/components/ui/dialog';
import { cn } from 'cn';

export interface CommonDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title?: React.ReactNode;
  description?: React.ReactNode;
  icon?: React.ReactNode;
  headerActions?: React.ReactNode;
  children: React.ReactNode;
  footer?: React.ReactNode;
  maxWidth?: 'sm' | 'md' | 'lg' | 'xl' | '2xl';
  className?: string;
  showCloseButton?: boolean;
}

const MAX_WIDTH_MAP = {
  sm: 'sm:max-w-sm',
  md: 'sm:max-w-md',
  lg: 'sm:max-w-lg',
  xl: 'sm:max-w-xl',
  '2xl': 'sm:max-w-2xl',
};

export function CommonDialog({
  open,
  onOpenChange,
  title,
  description,
  icon,
  headerActions,
  children,
  footer,
  maxWidth = 'md',
  className,
  showCloseButton = true,
}: CommonDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        showCloseButton={showCloseButton}
        className={cn(
          'bg-[#1a1c20] border-white/[0.12] text-white p-6 rounded-3xl gap-4',
          MAX_WIDTH_MAP[maxWidth] || 'sm:max-w-md',
          className
        )}
      >
        {(title || description || headerActions) && (
          <DialogHeader
            className={cn(
              'border-b border-white/[0.08] pb-3',
              headerActions && 'flex-row items-center justify-between gap-3 space-y-0'
            )}
          >
            <div className="flex flex-col gap-1 min-w-0 flex-1">
              {title && (
                <div className="flex items-center gap-2">
                  {icon && <span className="shrink-0 text-blue-400">{icon}</span>}
                  <DialogTitle className="text-base font-semibold text-white tracking-tight truncate">
                    {title}
                  </DialogTitle>
                </div>
              )}
              {description && (
                <DialogDescription className="text-xs text-neutral-400">
                  {description}
                </DialogDescription>
              )}
            </div>

            {headerActions && (
              <div className={cn('flex items-center gap-2 shrink-0', showCloseButton && 'pr-6')}>
                {headerActions}
              </div>
            )}
          </DialogHeader>
        )}

        <div className="min-w-0">{children}</div>

        {footer && (
          <DialogFooter className="border-t border-white/[0.08] pt-3 flex items-center justify-end gap-2">
            {footer}
          </DialogFooter>
        )}
      </DialogContent>
    </Dialog>
  );
}

export default CommonDialog;
