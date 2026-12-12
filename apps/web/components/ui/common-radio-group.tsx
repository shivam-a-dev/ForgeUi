// components/ui/common-radio-group.tsx
'use client';

import * as React from 'react';
import { Label } from '@/components/ui/label';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { cn } from 'cn';

export interface RadioOption<T extends string = string> {
  value: T;
  label: string;
  description?: string;
  icon?: React.ReactNode;
  disabled?: boolean;
}

export interface CommonRadioGroupProps<T extends string = string> {
  value: T;
  onChange: (value: T) => void;
  options: RadioOption<T>[];
  disabled?: boolean;
  className?: string;
  itemClassName?: string;
}

export function CommonRadioGroup<T extends string = string>({
  value,
  onChange,
  options,
  disabled = false,
  className,
  itemClassName,
}: CommonRadioGroupProps<T>) {
  return (
    <RadioGroup
      value={value}
      disabled={disabled}
      onValueChange={(nextVal) => onChange(nextVal as T)}
      className={cn('grid gap-2', className)}
    >
      {options.map((opt) => {
        const isSelected = value === opt.value;
        const isDisabled = disabled || opt.disabled;
        const inputId = `radio-${opt.value}`;

        return (
          <Label
            key={opt.value}
            htmlFor={inputId}
            className={cn(
              'items-start gap-3 rounded-xl border px-3 py-2.5 font-normal transition-all',
              isDisabled ? 'cursor-not-allowed opacity-55' : 'cursor-pointer',
              isSelected
                ? 'bg-[#101626] border-cyan-400/35 ring-1 ring-cyan-500/20'
                : 'bg-[#080B13] border-white/[0.08] hover:border-white/[0.15]',
              itemClassName
            )}
          >
            <RadioGroupItem
              id={inputId}
              value={opt.value}
              disabled={isDisabled}
              className="mt-0.5 border-white/25 bg-[#070A12] data-checked:border-cyan-400 data-checked:bg-cyan-500"
            />
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-1.5">
                {opt.icon}
                <span className="text-xs font-medium text-white">{opt.label}</span>
              </div>
              {opt.description && (
                <p className="mt-1 text-[11px] font-normal text-neutral-400 leading-relaxed">
                  {opt.description}
                </p>
              )}
            </div>
          </Label>
        );
      })}
    </RadioGroup>
  );
}

export default CommonRadioGroup;
