import { LOGOS } from "@/lib/logos";
import { cn } from "@/lib/format";

/** The mark of whoever makes a model. Nothing at all when it is not known, never a stand-in. */
export function ModelLogo({ of, className }: { of: string; className?: string }) {
  const logo = LOGOS[of];
  if (!logo) return null;
  return (
    <svg viewBox="0 0 24 24" aria-hidden className={cn("size-3.5 shrink-0", className)} fill="currentColor" fillRule="evenodd">
      <path d={logo.d} />
    </svg>
  );
}
