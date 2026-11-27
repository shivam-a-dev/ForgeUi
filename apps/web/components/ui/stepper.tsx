// components/ui/stepper.tsx
'use client';

import * as React from 'react';
import { cn } from 'cn';

export type StepStatus = 'completed' | 'active' | 'upcoming' | 'error';

interface StepperContextValue {
  orientation: 'vertical' | 'horizontal';
}

const StepperContext = React.createContext<StepperContextValue>({
  orientation: 'vertical',
});

export interface StepperProps extends React.HTMLAttributes<HTMLDivElement> {
  orientation?: 'vertical' | 'horizontal';
}

export function Stepper({
  orientation = 'vertical',
  className,
  children,
  ...props
}: StepperProps) {
  return (
    <StepperContext.Provider value={{ orientation }}>
      <div
        className={cn(
          'w-full',
          orientation === 'vertical' ? 'flex flex-col' : 'flex items-center justify-between',
          className
        )}
        {...props}
      >
        {children}
      </div>
    </StepperContext.Provider>
  );
}

export interface StepProps extends React.HTMLAttributes<HTMLDivElement> {
  status?: StepStatus;
  isLast?: boolean;
}

export function Step({
  status = 'upcoming',
  isLast = false,
  className,
  children,
  ...props
}: StepProps) {
  const { orientation } = React.useContext(StepperContext);

  return (
    <div
      data-status={status}
      className={cn(
        'relative group',
        orientation === 'vertical' && 'flex items-start gap-3',
        orientation === 'vertical' && !isLast && 'pb-4',
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export interface StepIndicatorProps extends React.HTMLAttributes<HTMLDivElement> {
  status?: StepStatus;
}

export function StepIndicator({
  status = 'upcoming',
  className,
  children,
  ...props
}: StepIndicatorProps) {
  return (
    <div
      className={cn(
        'size-5 rounded-full flex items-center justify-center shrink-0 z-10 transition-all select-none',
        status === 'completed' &&
          'bg-emerald-500/15 border border-emerald-500/40 text-emerald-400 text-[10px] font-bold shadow-[0_0_8px_rgba(16,185,129,0.25)]',
        status === 'active' &&
          'relative p-[1.5px] bg-theme-gradient shadow-[0_0_12px_rgba(96,85,246,0.45)]',
        status === 'upcoming' &&
          'border border-white/10 bg-[#090D15] text-neutral-500 text-[10px]',
        status === 'error' &&
          'border border-rose-500/40 bg-rose-500/15 text-rose-400 text-[10px]',
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export interface StepSeparatorProps extends React.HTMLAttributes<HTMLDivElement> {
  status?: StepStatus;
}

export function StepSeparator({
  status = 'upcoming',
  className,
  ...props
}: StepSeparatorProps) {
  return (
    <div
      className={cn(
        'absolute left-[9.5px] top-5 -bottom-1 w-[1.5px] z-0 transition-colors',
        status === 'completed' ? 'bg-emerald-500/30' : 'bg-white/[0.08]',
        className
      )}
      {...props}
    />
  );
}

export interface StepContentProps extends React.HTMLAttributes<HTMLDivElement> {}

export function StepContent({ className, children, ...props }: StepContentProps) {
  return (
    <div className={cn('flex flex-col min-w-0 flex-1 pt-0.5', className)} {...props}>
      {children}
    </div>
  );
}

export interface StepTitleProps extends React.HTMLAttributes<HTMLHeadingElement> {
  status?: StepStatus;
}

export function StepTitle({ status = 'upcoming', className, children, ...props }: StepTitleProps) {
  return (
    <h5
      className={cn(
        'text-xs font-semibold tracking-tight transition-colors leading-tight',
        status === 'completed' && 'text-neutral-200',
        status === 'active' && 'text-white font-semibold',
        status === 'upcoming' && 'text-neutral-500',
        status === 'error' && 'text-rose-400',
        className
      )}
      {...props}
    >
      {children}
    </h5>
  );
}

export interface StepDescriptionProps extends React.HTMLAttributes<HTMLParagraphElement> {}

export function StepDescription({ className, children, ...props }: StepDescriptionProps) {
  return (
    <p
      className={cn(
        'text-[11px] text-neutral-400 leading-normal break-words mt-0.5 font-mono',
        className
      )}
      {...props}
    >
      {children}
    </p>
  );
}
