'use client';

import * as React from 'react';
import {
  ResizablePanelGroup,
  ResizablePanel,
  ResizableHandle,
} from '@/components/ui/resizable';
import { cn } from 'cn';
import { usePanelRef } from 'react-resizable-panels';

export interface ResizablePanelConfig {
  id?: string;
  defaultSize?: number | string;
  minSize?: number | string;
  maxSize?: number | string;
  collapsible?: boolean;
  collapsedSize?: number | string;
  panelRef?: React.Ref<any>;
  onResize?: (panelSize: { asPercentage: number; inPixels: number }, id?: string | number, prevPanelSize?: { asPercentage: number; inPixels: number }) => void;
  className?: string;
  children: React.ReactNode;
}

export interface CommonResizableProps {
  /** Layout direction/orientation */
  direction?: 'horizontal' | 'vertical';
  orientation?: 'horizontal' | 'vertical';
  /** Array of panel configurations */
  panels: ResizablePanelConfig[];
  /** Container className */
  className?: string;
  /** Identifier for the group / localStorage persistence */
  autoSaveId?: string;
  id?: string;
  /** Whether to show grab handle indicator on separators */
  withHandle?: boolean;
  /** Custom className for the separator handles */
  handleClassName?: string;
  /** Layout change callback */
  onLayoutChange?: (layout: any) => void;
}

/**
 * Converts numbers <= 100 to percentage strings ("18%"),
 * because react-resizable-panels 4.x interprets pure numbers as pixels.
 */
function normalizePanelSize(val: number | string | undefined): number | string | undefined {
  if (val === undefined) return undefined;
  if (typeof val === 'number') {
    return val <= 100 ? `${val}%` : `${val}px`;
  }
  return val;
}

/**
 * Common reusable wrapper for shadcn Resizable panels.
 * Provides a clean, declarative API to configure panels and handles,
 * with built-in dark theme styling, hover feedback, iframe pointer-protection,
 * size normalization, and complete collapsibility support.
 */
export function CommonResizable({
  direction,
  orientation = 'horizontal',
  panels,
  className,
  autoSaveId,
  id,
  withHandle = true,
  handleClassName,
  onLayoutChange,
}: CommonResizableProps) {
  const activeOrientation = direction || orientation || 'horizontal';
  const [isDragging, setIsDragging] = React.useState(false);

  // When dragging a separator, disable pointer events on embedded iframes (e.g. SandpackPreview)
  // so the iframe doesn't steal mouse events, which would freeze or cancel the drag.
  React.useEffect(() => {
    const handlePointerDown = (e: PointerEvent) => {
      const target = e.target as HTMLElement | null;
      if (target?.closest('[data-slot="resizable-handle"]') || target?.closest('[role="separator"]')) {
        setIsDragging(true);
      }
    };

    const handlePointerUp = () => {
      setIsDragging(false);
    };

    window.addEventListener('pointerdown', handlePointerDown);
    window.addEventListener('pointerup', handlePointerUp);
    window.addEventListener('pointercancel', handlePointerUp);
    return () => {
      window.removeEventListener('pointerdown', handlePointerDown);
      window.removeEventListener('pointerup', handlePointerUp);
      window.removeEventListener('pointercancel', handlePointerUp);
    };
  }, []);

  return (
    <ResizablePanelGroup
      orientation={activeOrientation}
      id={autoSaveId || id}
      className={cn(
        'h-full w-full overflow-hidden',
        isDragging && 'select-none [&_iframe]:pointer-events-none',
        className
      )}
      onLayoutChange={onLayoutChange}
    >
      {panels.map((panel, index) => (
        <React.Fragment key={panel.id || `panel-${index}`}>
          <ResizablePanel
            id={panel.id}
            defaultSize={normalizePanelSize(panel.defaultSize)}
            minSize={normalizePanelSize(panel.minSize)}
            maxSize={normalizePanelSize(panel.maxSize)}
            collapsible={panel.collapsible ?? true}
            collapsedSize={normalizePanelSize(panel.collapsedSize ?? 0)}
            panelRef={panel.panelRef}
            onResize={panel.onResize}
            className={cn('overflow-hidden flex flex-col', panel.className)}
          >
            {panel.children}
          </ResizablePanel>
          {index < panels.length - 1 && (
            <ResizableHandle
              withHandle={withHandle}
              className={handleClassName}
            />
          )}
        </React.Fragment>
      ))}
    </ResizablePanelGroup>
  );
}

// Re-export primitive components and hooks for direct JSX composition when needed
export {
  ResizablePanelGroup as CommonResizableGroup,
  ResizablePanel as CommonResizablePanel,
  ResizableHandle as CommonResizableHandle,
  usePanelRef,
};
