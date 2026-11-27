'use client';

import * as React from 'react';
import { Search, ChevronsUpDown, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Tooltip } from '@/components/ui/tooltip';
import { ButtonGroup } from '@/components/ui/button-group';
import {
  InputGroup,
  InputGroupAddon,
  InputGroupInput,
  InputGroupButton,
} from '@/components/ui/input-group';
import { cn } from 'cn';

export interface FileExplorerSearchProps {
  value: string;
  onChange: (value: string) => void;
  onClear: () => void;
  isAllExpanded: boolean;
  onToggleExpandAll: () => void;
  placeholder?: string;
  className?: string;
}

export function FileExplorerSearch({
  value,
  onChange,
  onClear,
  isAllExpanded,
  onToggleExpandAll,
  placeholder = 'Search code',
  className,
}: FileExplorerSearchProps) {
  return (
    <ButtonGroup className={cn('w-full flex items-center gap-1', className)}>
      <InputGroup className="flex-1 h-7 rounded-lg bg-[#1b1d20] border-white/[0.08] focus-within:border-white/20">
        <InputGroupAddon align="inline-start" className="pl-2 pr-0 text-neutral-500 py-0">
          <Search size={13} />
        </InputGroupAddon>
        <InputGroupInput
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          className="text-xs text-neutral-200 placeholder:text-neutral-500 font-mono h-full py-0 px-2"
        />
        {value && (
          <InputGroupAddon align="inline-end" className="pr-1 py-0">
            <InputGroupButton
              size="icon-xs"
              onClick={onClear}
              className="size-5 rounded-md text-neutral-500 hover:text-neutral-300 hover:bg-white/[0.06] cursor-pointer"
            >
              <X size={12} />
            </InputGroupButton>
          </InputGroupAddon>
        )}
      </InputGroup>

      <Tooltip title={isAllExpanded ? 'Collapse all' : 'Expand all'}>
        <Button
          type="button"
          variant="ghost"
          size="xs"
          onClick={onToggleExpandAll}
          className="h-7 w-7 p-0 rounded-lg text-neutral-400 hover:text-neutral-200 hover:bg-white/[0.06] shrink-0 cursor-pointer"
        >
          <ChevronsUpDown size={13} />
        </Button>
      </Tooltip>
    </ButtonGroup>
  );
}

export default FileExplorerSearch;
