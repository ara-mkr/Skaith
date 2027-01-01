"use client";

import { Loader2 } from "lucide-react";
import { cn } from "@/lib/format";

type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  look?: "primary" | "plain" | "quiet" | "danger" | "destroy" | "seal";
  small?: boolean;
  busy?: boolean;
  /** Said on hover while the button is disabled, in place of its own title. */
  why?: string;
};

export function buttonClass(look: ButtonProps["look"] = "plain", small = false): string {
  return cn(
    // Hover arrives at once and leaves over 100ms.
    "inline-flex shrink-0 items-center justify-center gap-2 rounded-md text-body font-medium whitespace-nowrap transition-[background-color,color,filter] duration-100 hover:duration-0 disabled:opacity-45",
    small ? "h-7 px-2" : "h-8 px-4",
    look === "primary" && "bg-ink text-ground not-disabled:hover:bg-white not-disabled:active:bg-soft",
    look === "plain" && "border border-line-strong text-ink not-disabled:hover:bg-raised not-disabled:active:bg-panel",
    look === "quiet" && "text-soft not-disabled:hover:bg-raised not-disabled:hover:text-ink not-disabled:active:bg-panel",
    // "danger" is a destructive action at rest; "destroy" is the button that does it, inside a confirmation.
    look === "danger" && "border border-line-strong text-ink not-disabled:hover:border-down/60 not-disabled:hover:text-down not-disabled:active:bg-down/15",
    look === "destroy" && "bg-down text-ground not-disabled:hover:brightness-110 not-disabled:active:brightness-90",
    look === "seal" && "bg-seal text-ground not-disabled:hover:brightness-110",
  );
}

export function Button({ look, small, busy, why, className, children, disabled, title, ...rest }: ButtonProps) {
  return (
    <button type="button" disabled={disabled || busy} title={disabled && !busy ? (why ?? title) : title} className={cn(buttonClass(look, small), className)} {...rest}>
      {busy && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}
