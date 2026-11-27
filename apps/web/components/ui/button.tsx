import { Button as ButtonPrimitive } from "@base-ui/react/button"
import { cva, type VariantProps } from "class-variance-authority"
import { cn } from "cn"

const buttonVariants = cva(
  "group/button inline-flex shrink-0 items-center justify-center rounded-md border border-transparent bg-clip-padding text-sm font-medium whitespace-nowrap transition-all outline-none select-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 active:not-aria-[haspopup]:translate-y-px disabled:pointer-events-none disabled:opacity-50 aria-invalid:border-destructive aria-invalid:ring-[3px] aria-invalid:ring-destructive/20 dark:aria-invalid:border-destructive/50 dark:aria-invalid:ring-destructive/40 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  {
    variants: {
      variant: {
        default:
          "bg-theme-gradient text-white border border-white/20 shadow-[0_2px_8px_rgba(0,0,0,0.35)] hover:brightness-110 active:scale-[0.98] font-semibold disabled:bg-white/[0.08] disabled:text-neutral-500",
        gradient:
          "bg-theme-gradient text-white border border-white/20 shadow-[0_2px_8px_rgba(0,0,0,0.35)] hover:brightness-110 active:scale-[0.98] font-semibold disabled:bg-white/[0.08] disabled:text-neutral-500",
        electric:
          "bg-theme-gradient text-white border border-white/20 shadow-[0_2px_8px_rgba(0,0,0,0.35)] hover:brightness-110 active:scale-[0.98] font-semibold",
        outline:
          "border border-white/[0.1] bg-[#151A24] text-neutral-200 hover:bg-[#1D2330] hover:text-white hover:border-white/[0.18] shadow-[inset_0_1px_0_rgba(255,255,255,0.06)] aria-expanded:bg-white/[0.08] aria-expanded:text-white",
        secondary:
          "bg-[#151A24] text-neutral-100 hover:bg-[#1D2330] hover:text-white border border-white/[0.06] shadow-[inset_0_1px_0_rgba(255,255,255,0.06)] aria-expanded:bg-[#1D2330] aria-expanded:text-white",
        ghost:
          "text-neutral-300 hover:text-white hover:bg-white/[0.08] active:bg-white/[0.12] aria-expanded:bg-white/[0.08] aria-expanded:text-white",
        destructive:
          "bg-red-500/15 text-red-400 hover:bg-red-500/25 hover:text-red-300 focus-visible:border-red-500/40",
        link: "text-cyan-400 underline-offset-4 hover:underline hover:text-cyan-300",
      },
      size: {
        default:
          "h-9 gap-1.5 px-3.5 has-data-[icon=inline-end]:pr-2.5 has-data-[icon=inline-start]:pl-2.5",
        xs: "h-6 gap-1 px-2.5 text-xs has-data-[icon=inline-end]:pr-2 has-data-[icon=inline-start]:pl-2 [&_svg:not([class*='size-'])]:size-3",
        sm: "h-8 gap-1.5 px-3 has-data-[icon=inline-end]:pr-2 has-data-[icon=inline-start]:pl-2",
        lg: "h-10 gap-2 px-4.5 has-data-[icon=inline-end]:pr-3 has-data-[icon=inline-start]:pl-3",
        icon: "size-9",
        "icon-xs": "size-6 [&_svg:not([class*='size-'])]:size-3",
        "icon-sm": "size-8",
        "icon-lg": "size-10",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
)

function Button({
  className,
  variant = "default",
  size = "default",
  ...props
}: ButtonPrimitive.Props & VariantProps<typeof buttonVariants>) {
  return (
    <ButtonPrimitive
      data-slot="button"
      className={cn("cursor-pointer", buttonVariants({ variant, size, className }))}
      {...props}
    />
  )
}

export { Button, buttonVariants }
