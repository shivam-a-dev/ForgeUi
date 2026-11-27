'use client';

import * as React from 'react';
import { ChevronDown, Check, Search, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
} from '@/components/ui/dropdown-menu';
import {
  Autocomplete,
  AutocompleteInputGroup,
  AutocompleteInput,
  AutocompleteClear,
} from '@/components/ui/autocomplete';
import { cn } from 'cn';

export interface DropdownOption<T = string> {
  value: T;
  label: React.ReactNode;
  description?: React.ReactNode;
  icon?: React.ReactNode;
  endIcon?: React.ReactNode;
  disabled?: boolean;
  onClick?: () => void;
  variant?: 'default' | 'destructive';
  /** If true, renders a separator before this option */
  separated?: boolean;
}

export interface CommonDropdownShortcut {
  label?: string;
  keys: string[];
}

export interface CommonDropdownProps<T = string> {
  /** Selected value */
  value?: T;
  /** Selection change callback */
  onChange?: (value: T) => void;

  /** List of dropdown options */
  options?: DropdownOption<T>[];

  /** Custom trigger element */
  trigger?: React.ReactElement;
  /** Override label for the default trigger button */
  triggerLabel?: React.ReactNode;
  /** Class name for default trigger button */
  triggerClassName?: string;
  /** Disable the dropdown trigger */
  disabled?: boolean;

  /** Controlled open state */
  open?: boolean;
  /** Callback when open state changes */
  onOpenChange?: (open: boolean) => void;

  /** Whether to show a search input at the top of the dropdown */
  searchable?: boolean;
  /** Controlled search query */
  searchQuery?: string;
  /** Search query change callback */
  onSearchChange?: (query: string) => void;
  /** Placeholder for search input */
  searchPlaceholder?: string;
  /** Callback when pressing Enter in search input */
  onSearchSubmit?: (query: string) => void;
  /** Custom filter function for options based on search query */
  filterOption?: (option: DropdownOption<T>, query: string) => boolean;
  /** Message displayed when no options match search query */
  emptyMessage?: React.ReactNode;
  /** Placement of checkmark for selected option: 'left' | 'right' | 'none' (default 'right') */
  checkPlacement?: 'left' | 'right' | 'none';

  /** Dropdown position side */
  side?: 'top' | 'bottom' | 'left' | 'right';
  /** Dropdown alignment */
  align?: 'start' | 'center' | 'end';
  /** Offset from the trigger */
  sideOffset?: number;
  /** Dropdown content popup class */
  contentClassName?: string;
  /** Individual option item class */
  itemClassName?: string;

  /** Optional keyboard shortcut hint banner (e.g. { label: 'Switch modes with', keys: ['⌥', 'P'] }) */
  shortcut?: CommonDropdownShortcut;
  /** Custom footer below options and shortcut */
  footer?: React.ReactNode;

  /** Custom children to render inside the dropdown menu */
  children?: React.ReactNode;
}

export function CommonDropdown<T = string>({
  value,
  onChange,
  options = [],
  trigger,
  triggerLabel,
  triggerClassName = 'gap-1 px-2 py-1 text-xs font-medium text-neutral-300 hover:text-white hover:bg-white/10 aria-expanded:bg-white/10 aria-expanded:text-white rounded-md transition-colors cursor-pointer outline-none select-none h-auto',
  disabled = false,
  open,
  onOpenChange,
  searchable = false,
  searchQuery,
  onSearchChange,
  searchPlaceholder = 'Search...',
  onSearchSubmit,
  filterOption,
  emptyMessage = 'No results found',
  checkPlacement = 'right',
  side = 'top',
  align = 'end',
  sideOffset = 10,
  contentClassName = 'w-[260px] p-1.5 bg-[#1e2022] border border-white/10 text-white rounded-2xl shadow-2xl backdrop-blur-md',
  itemClassName,
  shortcut,
  footer,
  children,
}: CommonDropdownProps<T>) {
  // Search state (supports controlled or uncontrolled)
  const [internalSearch, setInternalSearch] = React.useState('');
  const search = searchQuery !== undefined ? searchQuery : internalSearch;
  const searchInputRef = React.useRef<HTMLInputElement>(null);

  const handleSearchChange = (val: string) => {
    if (searchQuery === undefined) {
      setInternalSearch(val);
    }
    onSearchChange?.(val);
  };

  // Auto-focus and select text in search input when opened
  React.useEffect(() => {
    if (open && searchable) {
      const timer = setTimeout(() => {
        searchInputRef.current?.focus();
        searchInputRef.current?.select();
      }, 50);
      return () => clearTimeout(timer);
    }
  }, [open, searchable]);

  // Reset internal search when dropdown closes
  React.useEffect(() => {
    if (!open && searchQuery === undefined) {
      setInternalSearch('');
    }
  }, [open, searchQuery]);

  const handleInputKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    e.stopPropagation();
    if (e.key === 'Enter' && search.trim()) {
      onSearchSubmit?.(search.trim());
    }
  };

  // Filter options based on search query
  const filteredOptions = React.useMemo(() => {
    if (!searchable || !search.trim()) return options;
    const q = search.trim().toLowerCase();
    return options.filter((opt) => {
      if (filterOption) return filterOption(opt, q);
      const valStr = String(opt.value).toLowerCase();
      const labelStr = typeof opt.label === 'string' ? opt.label.toLowerCase() : '';
      return valStr.includes(q) || labelStr.includes(q);
    });
  }, [options, searchable, search, filterOption]);

  // Compute display label if not explicitly provided
  const selectedOption = options.find((opt) => opt.value === value);
  const displayLabel = triggerLabel ?? selectedOption?.label ?? (value !== undefined ? String(value) : '');

  const defaultTrigger = (
    <Button
      type="button"
      variant="ghost"
      size="xs"
      disabled={disabled}
      className={triggerClassName}
    />
  );

  return (
    <DropdownMenu open={open} onOpenChange={onOpenChange}>
      <DropdownMenuTrigger render={trigger ?? defaultTrigger}>
        {!trigger && (
          <>
            <span>{displayLabel}</span>
            <ChevronDown className="size-3.5 text-neutral-400" />
          </>
        )}
      </DropdownMenuTrigger>

      <DropdownMenuContent
        side={side}
        align={align}
        sideOffset={sideOffset}
        className={contentClassName}
      >
        {/* Search Bar with Autocomplete */}
        {searchable && (
          <Autocomplete
            items={filteredOptions.map((o) => String(o.value))}
            value={search}
            onValueChange={(val) => {
              if (val) handleSearchChange(val);
            }}
          >
            <AutocompleteInputGroup
              onClick={(e) => e.stopPropagation()}
              onKeyDown={(e) => e.stopPropagation()}
            >
              <Search size={13} className="text-neutral-400 shrink-0" />
              <AutocompleteInput
                ref={searchInputRef}
                value={search}
                onChange={(e) => handleSearchChange(e.target.value)}
                onKeyDown={handleInputKeyDown}
                placeholder={searchPlaceholder}
              />
              <AutocompleteClear onClick={() => handleSearchChange('')}>
                <X size={13} />
              </AutocompleteClear>
            </AutocompleteInputGroup>
          </Autocomplete>
        )}

        {/* Render structured options */}
        {searchable && filteredOptions.length === 0 && !children ? (
          <div className="px-3 py-2 text-xs text-neutral-500 text-center font-mono select-none">
            {emptyMessage}
          </div>
        ) : (
          filteredOptions.map((option, idx) => {
            const isSelected = option.value === value;
            return (
              <React.Fragment key={String(option.value) || idx}>
                {option.separated && idx > 0 && (
                  <DropdownMenuSeparator className="bg-white/10 my-1 -mx-1" />
                )}
                <DropdownMenuItem
                  variant={option.variant}
                  disabled={option.disabled}
                  onClick={() => {
                    if (!option.disabled) {
                      option.onClick?.();
                      onChange?.(option.value);
                    }
                  }}
                  className={cn(
                    "w-full cursor-pointer rounded-xl px-3 py-2.5 transition-colors select-none outline-none",
                    idx > 0 && !option.separated && "mt-1",
                    option.variant === 'destructive'
                      ? "text-red-400 hover:text-red-300 hover:bg-red-500/15 focus:bg-red-500/15 focus:text-red-300 data-[variant=destructive]:text-red-400"
                      : isSelected
                      ? "bg-[#2a2d30] text-white focus:bg-[#2a2d30]"
                      : "text-neutral-300 hover:bg-white/[0.05] focus:bg-white/[0.05] hover:text-white",
                    itemClassName
                  )}
                >
                  {checkPlacement === 'none' ? (
                    <div className="flex items-center gap-2 w-full">
                      {option.icon && (
                        <span
                          className={cn(
                            "shrink-0",
                            option.variant === 'destructive' ? 'text-red-400' : 'text-neutral-400'
                          )}
                        >
                          {option.icon}
                        </span>
                      )}
                      <span
                        className={cn(
                          "text-xs font-medium truncate flex-1",
                          option.variant === 'destructive' ? 'text-red-400' : 'text-neutral-200'
                        )}
                      >
                        {option.label}
                      </span>
                      {option.endIcon && (
                        <span className="ml-1.5 shrink-0 text-neutral-500 group-hover:text-neutral-300">
                          {option.endIcon}
                        </span>
                      )}
                    </div>
                  ) : checkPlacement === 'left' ? (
                    <div className="flex items-center w-full">
                      <div className="w-4 flex items-center justify-center shrink-0 mr-1.5">
                        {isSelected && <Check className="size-3.5 text-white" />}
                      </div>
                      <span className="truncate flex-1">{option.label}</span>
                      {option.endIcon && (
                        <span className="ml-1.5 shrink-0 text-neutral-500 group-hover:text-neutral-300">
                          {option.endIcon}
                        </span>
                      )}
                    </div>
                  ) : (
                    <div className="flex flex-col w-full gap-0.5">
                      <div className="flex items-center justify-between w-full">
                        <div className="flex items-center gap-2">
                          {option.icon && <span className="shrink-0">{option.icon}</span>}
                          <span className="text-sm font-medium text-white">{option.label}</span>
                        </div>
                        {isSelected && <Check className="size-4 text-white shrink-0" />}
                      </div>
                      {option.description && (
                        <span className="text-xs text-neutral-400 font-normal">
                          {option.description}
                        </span>
                      )}
                    </div>
                  )}
                </DropdownMenuItem>
              </React.Fragment>
            );
          })
        )}

        {/* Support custom children (e.g. custom items, custom sections) */}
        {children}

        {/* Keyboard shortcut hint banner */}
        {shortcut && (
          <>
            {(options.length > 0 || children) && (
              <DropdownMenuSeparator className="bg-white/10 my-1 -mx-1" />
            )}
            <div className="flex items-center gap-1.5 px-3 py-2 text-xs text-neutral-400 select-none">
              {shortcut.label && <span>{shortcut.label}</span>}
              {shortcut.keys.map((key, kIdx) => (
                <kbd
                  key={kIdx}
                  className="inline-flex items-center justify-center min-w-5 h-5 px-1 rounded bg-[#2a2d30] border border-white/10 text-[11px] font-sans font-medium text-neutral-300"
                >
                  {key}
                </kbd>
              ))}
            </div>
          </>
        )}

        {/* Custom footer section */}
        {footer && (
          <>
            {(options.length > 0 || children || shortcut) && (
              <DropdownMenuSeparator className="bg-white/10 my-1 -mx-1" />
            )}
            {footer}
          </>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export default CommonDropdown;
