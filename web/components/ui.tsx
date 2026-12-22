"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { AlertTriangle, Check, Loader2, X } from "lucide-react";
import type { Grade, Job } from "@/lib/api";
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

export function Page({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="mx-auto max-w-[1280px] px-6 pt-7 pb-16">
      <header className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h1 className="type-wide text-2xl font-semibold">{title}</h1>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </header>
      {children}
    </div>
  );
}

export function Section({
  title,
  note,
  actions,
  children,
  className,
}: {
  title: string;
  note?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("mt-10", className)}>
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="type-wide text-base font-semibold">{title}</h2>
          {note && <p className="max-w-[70ch] text-[13px] text-muted">{note}</p>}
        </div>
        {actions}
      </div>
      {children}
    </section>
  );
}

const GRADES: Record<Grade, { label: string; bars: number; cls: string }> = {
  fail: { label: "Does not hold up", bars: 1, cls: "text-down" },
  weak: { label: "Weak", bars: 2, cls: "text-warn" },
  promising: { label: "Promising", bars: 3, cls: "text-strategy" },
  strong: { label: "Strong", bars: 4, cls: "text-up" },
};

/** Evidence grade as a four-step meter plus words, so it never relies on colour. */
export function GradeMark({ grade, className }: { grade: Grade | ""; className?: string }) {
  if (!grade) return <span className={cn("text-muted", className)}>Not tested</span>;
  const g = GRADES[grade];
  return (
    <span className={cn("inline-flex items-center gap-2 whitespace-nowrap", g.cls, className)}>
      <span aria-hidden className="flex items-end gap-[2px]">
        {[1, 2, 3, 4].map((n) => (
          <span
            key={n}
            className={cn("w-[3px] rounded-[1px]", n <= g.bars ? "bg-current" : "bg-line-strong")}
            style={{ height: 4 + n * 2 }}
          />
        ))}
      </span>
      {g.label}
    </span>
  );
}

export function PassMark({ passed, critical = false }: { passed: boolean; critical?: boolean }) {
  const Icon = passed ? Check : critical ? X : AlertTriangle;
  return (
    <Icon
      className={cn("size-4 shrink-0", passed ? "text-up" : critical ? "text-down" : "text-warn")}
      aria-label={passed ? "Passed" : "Failed"}
      strokeWidth={2.5}
    />
  );
}

export function Field({
  label,
  hint,
  error,
  children,
}: {
  label: string;
  hint?: ReactNode;
  error?: string;
  children: ReactNode;
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-[13px] font-medium text-soft">{label}</span>
      {children}
      {error ? (
        <span className="mt-1 block text-[13px] text-down">{error}</span>
      ) : (
        hint && <span className="mt-1 block text-[13px] text-muted">{hint}</span>
      )}
    </label>
  );
}

/** Without a width, for inputs that set their own. */
export const inputBase =
  "h-9 rounded-md border border-line-strong bg-ground px-3 text-sm text-ink placeholder:text-muted focus:border-ink focus:outline-none";
export const inputClass = `${inputBase} w-full`;

export function Dialog({
  title,
  onClose,
  children,
  wide,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement | null>(null);
  useEffect(() => {
    const el = ref.current;
    if (el && !el.open) el.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onClose={onClose}
      onMouseDown={(e) => {
        if (e.target === ref.current) onClose();
      }}
      className={cn(
        "dialog-in m-auto max-h-[88dvh] w-[calc(100%-2rem)] overflow-y-auto rounded-lg border border-line-strong bg-panel p-0 text-ink backdrop:bg-black/60",
        wide ? "max-w-3xl" : "max-w-lg",
      )}
    >
      <div className="p-6">
        <div className="mb-4 flex items-start justify-between gap-4">
          <h2 className="type-wide text-lg font-semibold">{title}</h2>
          <button type="button" onClick={onClose} aria-label="Close" className="-m-1 rounded p-1 text-muted hover:text-ink">
            <X className="size-5" />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}

export function ErrorNote({ children, retry }: { children: ReactNode; retry?: () => void }) {
  if (!children) return null;
  return (
    <div role="alert" className="flex items-center justify-between gap-4 rounded-md border border-down/40 bg-down/8 px-4 py-2.5 text-sm">
      <span>{children}</span>
      {retry && (
        <Button small onClick={retry}>
          Try again
        </Button>
      )}
    </div>
  );
}

export function Empty({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return (
    <div className="rounded-lg border border-line px-6 py-10">
      <p className="type-wide text-base font-semibold">{title}</p>
      <p className="mt-1 max-w-[60ch] text-soft">{children}</p>
      {action && <div className="mt-4 flex gap-2">{action}</div>}
    </div>
  );
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <p className="working py-10 text-muted" role="status">
      {label}
    </p>
  );
}

export function JobBar({ job, onCancel }: { job: Job; onCancel?: () => void }) {
  if (job.status === "failed") return <ErrorNote>{job.error}</ErrorNote>;
  if (job.status !== "running" && job.status !== "queued") return null;
  return (
    <div role="status" className="rounded-md border border-line bg-panel px-4 py-3">
      <div className="flex items-center justify-between gap-4">
        <span className="truncate">{job.message}</span>
        <span className="flex items-center gap-3 text-muted">
          {Math.round(job.progress * 100)}%
          {onCancel && (
            <Button small look="quiet" onClick={onCancel}>
              Stop
            </Button>
          )}
        </span>
      </div>
      <div className="mt-2 h-1 overflow-hidden rounded-full bg-line">
        <div
          className="h-full bg-brand transition-[width] duration-300"
          style={{ width: `${Math.max(2, job.progress * 100)}%` }}
        />
      </div>
    </div>
  );
}

export function Tabs<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: { id: T; label: string }[];
  onChange: (id: T) => void;
  label: string;
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex flex-wrap rounded-md border border-line-strong p-0.5">
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          aria-pressed={o.id === value}
          onClick={() => onChange(o.id)}
          className={cn(
            "rounded-[5px] px-2.5 py-1 text-[13px] font-medium transition-colors",
            o.id === value ? "bg-raised text-ink" : "text-muted hover:text-ink",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Table styles shared by every dense list. */
export const table = {
  wrap: "overflow-x-auto rounded-lg border border-line",
  root: "type-narrow w-full text-left text-[13.5px]",
  head: "border-b border-line text-muted [&_th]:px-4 [&_th]:py-2 [&_th]:font-medium [&_th]:whitespace-nowrap",
  row: "border-b border-line last:border-0 [&>td]:px-4 [&>td]:py-2.5",
};
