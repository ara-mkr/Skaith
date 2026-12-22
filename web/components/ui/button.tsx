"use client";

import { Loader2 } from "lucide-react";
import { cn } from "@/lib/format";

type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  look?: "primary" | "plain" | "quiet" | "danger" | "destroy" | "seal";
  small?: boolean;
  busy?: boolean;
};

export function buttonClass(look: ButtonProps["look"] = "plain", small = false): string {
  return cn(
    // Hover arrives at once and leaves over 100ms.
    "inline-flex shrink-0 items-center justify-center gap-2 rounded-md text-body font-medium whitespace-nowrap transition-[background-color,color,filter] duration-100 hover:duration-0 disabled:pointer-events-none disabled:opacity-45",
    small ? "h-7 px-2" : "h-8 px-4",
    look === "primary" && "bg-brand text-on-brand hover:brightness-110 active:brightness-90",
    look === "plain" && "border border-line-strong text-ink hover:bg-raised active:bg-panel",
    look === "quiet" && "text-soft hover:bg-raised hover:text-ink active:bg-panel",
    // "danger" is a destructive action at rest; "destroy" is the button that does it, inside a confirmation.
    look === "danger" && "border border-line-strong text-down hover:bg-down/10 active:bg-down/15",
    look === "destroy" && "bg-down text-ground hover:brightness-110 active:brightness-90",
    look === "seal" && "bg-seal text-ground hover:brightness-110",
  );
}

export function Button({ look, small, busy, className, children, disabled, ...rest }: ButtonProps) {
  return (
    <button type="button" disabled={disabled || busy} className={cn(buttonClass(look, small), className)} {...rest}>
      {busy && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}
