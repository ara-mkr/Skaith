"use client";

import { Loader2 } from "lucide-react";
import { cn } from "@/lib/format";

type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  look?: "primary" | "plain" | "quiet" | "danger" | "seal";
  small?: boolean;
  busy?: boolean;
};

export function buttonClass(look: ButtonProps["look"] = "plain", small = false): string {
  return cn(
    "inline-flex shrink-0 items-center justify-center gap-2 rounded-md font-medium whitespace-nowrap transition-colors disabled:opacity-45",
    small ? "h-7 px-2.5 text-[13px]" : "h-9 px-4 text-sm",
    look === "primary" && "bg-ink text-ground hover:bg-white",
    look === "plain" && "border border-line-strong text-ink hover:bg-raised",
    look === "quiet" && "text-soft hover:bg-raised hover:text-ink",
    look === "danger" && "border border-down/50 text-down hover:bg-down/10",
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
