// components/chat/ChatIconButton.tsx
'use client';

import * as React from 'react';
import { Button } from '@/components/ui/button';
import { Tooltip } from '@/components/ui/tooltip';
import { Loader2 } from 'lucide-react';
import { cn } from 'cn';

export interface ChatIconButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  tooltip?: string;
  tooltipSide?: 'top' | 'bottom' | 'left' | 'right';
  icon: React.ReactNode;
  isLoading?: boolean;
  active?: boolean;
  variant?: 'default' | 'gradient';
}

export const ChatIconButton = React.forwardRef<HTMLButtonElement, ChatIconButtonProps>(
  (
    {
      tooltip,
      tooltipSide = 'top',
      icon,
      isLoading = false,
      active = false,
      variant = 'default',
      disabled,
      className,
      type = 'button',
      ...props
    },
    ref
  ) => {
    const activeClass =
      variant === 'gradient'
        ? 'text-white bg-theme-gradient hover:opacity-95 border-white/25 shadow-[0_2px_8px_rgba(0,0,0,0.35)]'
        : 'text-white bg-[#151D2C] hover:bg-[#1C2538] border-white/20 shadow-[0_2px_6px_rgba(0,0,0,0.4),inset_0_1px_0_rgba(255,255,255,0.15)]';

    const button = (
      <Button
        ref={ref}
        type={type}
        variant="ghost"
        size="icon-xs"
        disabled={disabled || isLoading}
        className={cn(
          'size-7.5 rounded-full flex items-center justify-center p-0 shrink-0 select-none cursor-pointer transition-all active:scale-95',
          'border border-white/[0.06] hover:border-white/[0.12] shadow-[0_2px_4px_rgba(0,0,0,0.3),inset_0_1px_0_rgba(255,255,255,0.08)]',
          active
            ? activeClass
            : 'text-neutral-400 hover:text-white bg-[#10141F] hover:bg-[#161C2A]',
          disabled && 'opacity-40 pointer-events-none shadow-none',
          className
        )}
        {...props}
      >
        {isLoading ? <Loader2 size={14} className="animate-spin text-neutral-300" /> : icon}
      </Button>
    );

    if (tooltip) {
      return (
        <Tooltip title={tooltip} side={tooltipSide}>
          {button}
        </Tooltip>
      );
    }

    return button;
  }
);

ChatIconButton.displayName = 'ChatIconButton';
