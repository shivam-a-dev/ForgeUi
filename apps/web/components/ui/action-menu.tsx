'use client';

import * as React from 'react';
import { MoreHorizontal, type LucideIcon } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { CommonDropdown, type DropdownOption } from '@/components/ui/common-dropdown';
import { cn } from 'cn';

export interface ActionMenuAction {
  label: React.ReactNode;
  icon?: LucideIcon | React.ComponentType<{ size?: number; className?: string }>;
  onClick: () => void;
  variant?: 'default' | 'destructive';
  disabled?: boolean;
  /** If true, a separator is rendered BEFORE this action */
  separated?: boolean;
}

export interface ActionMenuProps {
  actions: ActionMenuAction[];
  /** Custom trigger element override */
  trigger?: React.ReactElement;
  /** Lucide icon for the trigger button (default: MoreHorizontal) */
  triggerIcon?: LucideIcon | React.ComponentType<{ size?: number; className?: string }>;
  triggerSize?: number;
  triggerClassName?: string;
  contentClassName?: string;
  itemClassName?: string;
  /** Accessible label */
  label?: string;
  align?: 'start' | 'center' | 'end';
  side?: 'top' | 'bottom' | 'left' | 'right';
  sideOffset?: number;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
}

export function ActionMenu({
  actions,
  trigger,
  triggerIcon: TriggerIcon = MoreHorizontal,
  triggerSize = 14,
  triggerClassName,
  contentClassName,
  itemClassName,
  label = 'Actions',
  align = 'end',
  side = 'bottom',
  sideOffset = 4,
  open,
  onOpenChange,
}: ActionMenuProps) {
  const options: DropdownOption<string>[] = actions.map((action, idx) => {
    const Icon = action.icon;
    return {
      value: String(idx),
      label: action.label,
      icon: Icon ? (
        <Icon
          size={13}
          className={action.variant === 'destructive' ? 'text-red-400' : 'text-neutral-400'}
        />
      ) : undefined,
      onClick: action.onClick,
      variant: action.variant,
      separated: action.separated,
      disabled: action.disabled,
    };
  });

  return (
    <CommonDropdown
      open={open}
      onOpenChange={onOpenChange}
      align={align}
      side={side}
      sideOffset={sideOffset}
      checkPlacement="none"
      contentClassName={cn(
        "min-w-36 w-auto rounded-xl bg-[#141824] border border-white/[0.12] p-1 text-neutral-200 shadow-2xl",
        contentClassName
      )}
      itemClassName={cn("px-2.5 py-1.5 text-xs rounded-lg", itemClassName)}
      trigger={
        trigger ?? (
          <Button
            type="button"
            variant="ghost"
            size="icon-xs"
            onClick={(e) => e.stopPropagation()}
            className={triggerClassName}
          >
            <TriggerIcon size={triggerSize} />
            <span className="sr-only">{label}</span>
          </Button>
        )
      }
      options={options}
    />
  );
}
