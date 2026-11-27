"use client"

import * as React from "react"
import { Autocomplete as AutocompletePrimitive } from "@base-ui/react/autocomplete"
import { cn } from "cn"

function Autocomplete<T = any>({ ...props }: AutocompletePrimitive.Root.Props<T>) {
  return <AutocompletePrimitive.Root data-slot="autocomplete" {...(props as any)} />
}

function AutocompleteInputGroup({
  className,
  ...props
}: AutocompletePrimitive.InputGroup.Props) {
  return (
    <AutocompletePrimitive.InputGroup
      data-slot="autocomplete-input-group"
      className={cn(
        "flex items-center gap-1.5 bg-[#121315] border border-white/[0.08] rounded-xl px-2.5 py-1.5 mb-1.5 focus-within:ring-1 focus-within:ring-white/20 transition-all",
        className
      )}
      {...props}
    />
  )
}

function AutocompleteInput({
  className,
  ...props
}: AutocompletePrimitive.Input.Props) {
  return (
    <AutocompletePrimitive.Input
      data-slot="autocomplete-input"
      className={cn(
        "w-full bg-transparent text-xs text-white placeholder:text-neutral-500 font-mono outline-none disabled:cursor-not-allowed disabled:opacity-50",
        className
      )}
      {...props}
    />
  )
}

function AutocompleteClear({
  className,
  ...props
}: AutocompletePrimitive.Clear.Props) {
  return (
    <AutocompletePrimitive.Clear
      data-slot="autocomplete-clear"
      className={cn(
        "h-4 w-4 p-0 text-neutral-400 hover:text-white hover:bg-transparent shrink-0 inline-flex items-center justify-center cursor-pointer transition-colors outline-none",
        className
      )}
      {...props}
    />
  )
}

function AutocompleteList({
  className,
  ...props
}: AutocompletePrimitive.List.Props) {
  return (
    <AutocompletePrimitive.List
      data-slot="autocomplete-list"
      className={cn("max-h-52 overflow-y-auto space-y-0.5 custom-scrollbar outline-none", className)}
      {...props}
    />
  )
}

function AutocompleteItem({
  className,
  ...props
}: AutocompletePrimitive.Item.Props) {
  return (
    <AutocompletePrimitive.Item
      data-slot="autocomplete-item"
      className={cn(
        "w-full flex items-center px-2.5 py-1.5 rounded-xl text-xs font-mono transition-colors text-left cursor-pointer select-none outline-none text-neutral-300 hover:bg-white/[0.05] hover:text-white data-[highlighted]:bg-white/[0.08] data-[highlighted]:text-white",
        className
      )}
      {...props}
    />
  )
}

function AutocompleteEmpty({
  className,
  ...props
}: AutocompletePrimitive.Empty.Props) {
  return (
    <AutocompletePrimitive.Empty
      data-slot="autocomplete-empty"
      className={cn("px-3 py-2 text-xs text-neutral-500 text-center font-mono select-none", className)}
      {...props}
    />
  )
}

export {
  Autocomplete,
  AutocompleteInputGroup,
  AutocompleteInput,
  AutocompleteClear,
  AutocompleteList,
  AutocompleteItem,
  AutocompleteEmpty,
}
