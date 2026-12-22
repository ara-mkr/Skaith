import { cn } from "@/lib/format";

export const APP_NAME = "quAIntitative";

/** The name, with the AI in it picked out. */
export function Wordmark({ className }: { className?: string }) {
  return (
    <span className={cn("type-wide font-semibold", className)} aria-label={APP_NAME}>
      <span aria-hidden>
        qu<span className="font-bold text-strategy">AI</span>ntitative
      </span>
    </span>
  );
}
