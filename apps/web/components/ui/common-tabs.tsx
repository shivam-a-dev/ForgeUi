'use client';

import * as React from 'react';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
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
  /** 'pill' = compact icon-collapsing toolbar tabs (default); 'segmented' = full-label segmented control */
  variant?: 'pill' | 'segmented';
  /** Optional tab panel contents (`TabsContent` children) rendered inside the same Tabs root */
  children?: React.ReactNode;
  className?: string;
  listClassName?: string;
  triggerClassName?: string;
}

export function CommonTabs<T extends string = string>({
  value,
  onChange,
  options,
  variant = 'pill',
  children,
  className,
  listClassName,
  triggerClassName,
}: CommonTabsProps<T>) {
  const isSegmented = variant === 'segmented';

  return (
    <Tabs
      value={value}
      onValueChange={(val) => onChange(val as T)}
      className={cn(isSegmented ? 'w-full gap-0' : 'inline-flex', className)}
    >
      <TabsList
        className={cn(
          isSegmented
            ? 'w-full flex items-center gap-1 h-9 p-1 rounded-xl bg-[#070A12] border border-white/[0.07]'
            : 'flex items-center gap-1 bg-gradient-to-b from-[#070A11] to-[#04060A] border border-white/[0.07] p-1 rounded-full shadow-[inset_0_2px_5px_rgba(0,0,0,0.85),inset_0_-1px_1px_rgba(255,255,255,0.04),0_1px_2px_rgba(0,0,0,0.5)] h-auto',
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
                isSegmented
                  ? 'flex-1 h-7 rounded-lg text-xs font-medium text-neutral-400 hover:text-neutral-200 data-active:bg-[#161E30] data-active:text-white data-active:border-white/[0.1] cursor-pointer select-none gap-1.5'
                  : cn(
                      'h-7 rounded-full text-xs font-medium transition-all cursor-pointer p-0 select-none border',
                      opt.label && isActive ? 'px-2.5 gap-1.5' : 'w-7 justify-center',
                      isActive
                        ? 'bg-theme-gradient text-white border border-white/20 shadow-[0_2px_8px_rgba(0,0,0,0.35)] font-semibold hover:brightness-110 active:scale-95'
                        : 'border-transparent text-neutral-400 hover:text-neutral-100 hover:bg-white/[0.05]'
                    ),
                triggerClassName
              )}
            >
              {opt.icon}
              {opt.label && (isSegmented || isActive) && <span>{opt.label}</span>}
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

      {children}
    </Tabs>
  );
}

export { TabsContent as CommonTabContent };
export default CommonTabs;
