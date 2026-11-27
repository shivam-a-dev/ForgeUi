'use client';

import * as React from 'react';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Tooltip } from '@/components/ui/tooltip';
import { cn } from 'cn';

export interface TabOption<T extends string = string> {
  value: T;
  label?: string;
  icon?: React.ReactNode;
  tooltip?: string;
  disabled?: boolean;
}

export interface CommonTabsProps<T extends string = string> {
  value: T;
  onChange: (value: T) => void;
  options: TabOption<T>[];
  className?: string;
  listClassName?: string;
  triggerClassName?: string;
}

export function CommonTabs<T extends string = string>({
  value,
  onChange,
  options,
  className,
  listClassName,
  triggerClassName,
}: CommonTabsProps<T>) {
  return (
    <Tabs
      value={value}
      onValueChange={(val) => onChange(val as T)}
      className={cn('inline-flex', className)}
    >
      <TabsList
        className={cn(
          'flex items-center gap-1 bg-gradient-to-b from-[#070A11] to-[#04060A] border border-white/[0.07] p-1 rounded-full shadow-[inset_0_2px_5px_rgba(0,0,0,0.85),inset_0_-1px_1px_rgba(255,255,255,0.04),0_1px_2px_rgba(0,0,0,0.5)] h-auto',
          listClassName
        )}
      >
        {options.map((opt) => {
          const isActive = value === opt.value;
          const trigger = (
            <TabsTrigger
              key={opt.value}
              value={opt.value}
              disabled={opt.disabled}
              className={cn(
                'h-7 rounded-full text-xs font-medium transition-all cursor-pointer p-0 select-none border',
                opt.label && isActive ? 'px-2.5 gap-1.5' : 'w-7 justify-center',
                isActive
                  ? 'bg-theme-gradient text-white border border-white/20 shadow-[0_2px_8px_rgba(0,0,0,0.35)] font-semibold hover:brightness-110 active:scale-95'
                  : 'border-transparent text-neutral-400 hover:text-neutral-100 hover:bg-white/[0.05]',
                triggerClassName
              )}
            >
              {opt.icon}
              {opt.label && isActive && <span>{opt.label}</span>}
            </TabsTrigger>
          );

          if (opt.tooltip) {
            return (
              <Tooltip key={opt.value} title={opt.tooltip} side="bottom">
                {trigger}
              </Tooltip>
            );
          }

          return trigger;
        })}
      </TabsList>
    </Tabs>
  );
}

export default CommonTabs;
