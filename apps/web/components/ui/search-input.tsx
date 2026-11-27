'use client';

import * as React from 'react';
import { Search, X } from 'lucide-react';
import {
  Autocomplete,
  AutocompleteInputGroup,
  AutocompleteInput,
  AutocompleteClear,
  AutocompleteList,
  AutocompleteItem,
} from '@/components/ui/autocomplete';
import { cn } from 'cn';

export interface SearchInputProps {
  value: string;
  onChange: (value: string) => void;
  onClear?: () => void;
  suggestions?: string[];
  onSelectSuggestion?: (suggestion: string) => void;
  placeholder?: string;
  className?: string;
  containerClassName?: string;
  disabled?: boolean;
}

export function SearchInput({
  value,
  onChange,
  onClear,
  suggestions = [],
  onSelectSuggestion,
  placeholder = 'Search...',
  className,
  containerClassName,
  disabled,
}: SearchInputProps) {
  const [isOpen, setIsOpen] = React.useState(false);

  const filteredSuggestions = React.useMemo(() => {
    if (!value || suggestions.length === 0) return [];
    const q = value.toLowerCase();
    return suggestions.filter((s) => s.toLowerCase().includes(q) && s.toLowerCase() !== q);
  }, [value, suggestions]);

  const handleClear = () => {
    onChange('');
    onClear?.();
    setIsOpen(false);
  };

  const handleSelect = (item: string) => {
    onChange(item);
    onSelectSuggestion?.(item);
    setIsOpen(false);
  };

  return (
    <div className={cn('relative w-full', containerClassName)}>
      <Autocomplete
        items={suggestions}
        value={value}
        onValueChange={(val) => {
          if (val) handleSelect(String(val));
        }}
      >
        <AutocompleteInputGroup
          className={cn(
            'h-8 px-3 py-0 mb-0 bg-[#1e2024] border-white/[0.08] hover:border-white/[0.15] focus-within:border-blue-500 rounded-full transition-all shadow-inner',
            className
          )}
        >
          <Search
            size={14}
            className="text-neutral-400 shrink-0 pointer-events-none"
          />
          <AutocompleteInput
            placeholder={placeholder}
            value={value}
            disabled={disabled}
            onChange={(e) => {
              onChange(e.target.value);
              setIsOpen(true);
            }}
            onFocus={() => setIsOpen(true)}
            className="text-xs text-neutral-200 placeholder:text-neutral-500 font-sans"
          />
          {value && (
            <AutocompleteClear
              onClick={handleClear}
              className="text-neutral-400 hover:text-white"
            >
              <X size={12} />
            </AutocompleteClear>
          )}
        </AutocompleteInputGroup>

        {isOpen && filteredSuggestions.length > 0 && (
          <AutocompleteList className="absolute left-0 top-9.5 w-full bg-[#1e2024] border border-white/[0.12] rounded-xl shadow-2xl p-1 z-50 text-xs">
            {filteredSuggestions.slice(0, 5).map((item) => (
              <AutocompleteItem
                key={item}
                value={item}
                onClick={() => handleSelect(item)}
                className="rounded-lg text-neutral-200 hover:text-white hover:bg-white/[0.08]"
              >
                {item}
              </AutocompleteItem>
            ))}
          </AutocompleteList>
        )}
      </Autocomplete>
    </div>
  );
}

export default SearchInput;

