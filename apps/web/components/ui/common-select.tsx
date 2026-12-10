// components/ui/common-select.tsx
'use client';

import * as React from 'react';
import { ChevronDown } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { CommonDropdown, DropdownOption } from '@/components/ui/common-dropdown';
import { cn } from 'cn';

export interface CommonSelectProps<T extends string = string> {
  value: T;
  onChange: (value: T) => void;
  options: DropdownOption<T>[];
  size?: 'xs' | 'sm';
  align?: 'start' | 'center' | 'end';
  side?: 'top' | 'bottom' | 'left' | 'right';
  triggerClassName?: string;
  contentClassName?: string;
  disabled?: boolean;
}

export function CommonSelect<T extends string = string>({
  value,
  onChange,
  options,
  size = 'sm',
  align = 'end',
  side = 'bottom',
  triggerClassName,
  contentClassName,
  disabled = false,
}: CommonSelectProps<T>) {
  const activeOption = options.find((opt) => opt.value === value);

  return (
    <CommonDropdown<T>
      value={value}
      onChange={onChange}
      options={options}
      disabled={disabled}
      align={align}
      side={side}
      sideOffset={4}
      contentClassName={cn(
        'w-28 p-1 bg-[#0E131F] border border-white/[0.1] rounded-xl shadow-2xl z-[60]',
        contentClassName
      )}
      itemClassName="px-2.5 py-1.5 rounded-lg text-xs"
      trigger={
        <Button
          type="button"
          variant={size === 'xs' ? 'ghost' : 'outline'}
          size="xs"
          disabled={disabled}
          className={cn(
            'text-neutral-200 gap-1 shrink-0 cursor-pointer',
            size === 'xs'
              ? 'h-6.5 px-2 rounded-lg bg-[#0F1420] hover:bg-[#161E30] border border-white/[0.08] text-[11px]'
              : 'h-8.5 px-2.5 rounded-xl bg-[#070A12] hover:bg-[#111726] border-white/[0.09] text-xs',
            triggerClassName
          )}
        >
          <span className="capitalize">{activeOption?.label ?? value}</span>
          <ChevronDown className="size-3 text-neutral-400" />
        </Button>
      }
    />
  );
}

export default CommonSelect;
