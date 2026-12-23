"use client";

import { type ReactNode } from "react";
import type { Job } from "@/lib/api";
import { Button } from "./button";
import { cn } from "@/lib/format";

export function ErrorNote({ children, retry }: { children: ReactNode; retry?: () => void }) {
  if (!children) return null;
  return (
    <div role="alert" className="flex items-center justify-between gap-4 rounded-md border border-down/40 bg-down/8 px-4 py-2.5 text-body">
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
    <div className="py-6">
      <p className="type-wide text-section font-semibold">{title}</p>
      <p className="mt-1 max-w-[60ch] text-soft">{children}</p>
      {action && <div className="mt-4 flex gap-2">{action}</div>}
    </div>
  );
}

const Bone = ({ className }: { className: string }) => <span className={cn("block rounded bg-raised", className)} />;

const Rows = ({ count }: { count: number }) => (
  <span className="block">
    {Array.from({ length: count }, (_, i) => (
      <span key={i} className="flex h-8 items-center gap-6 border-b border-line">
        <Bone className="h-3 w-24" />
        <Bone className="h-3 flex-1" />
        <Bone className="h-3 w-16" />
      </span>
    ))}
  </span>
);

/** A grey outline of what is coming: a table, a page led by a figure and a chart, or a report. */
export function Loading({ label = "Loading", shape = "table" }: { label?: string; shape?: "table" | "figure" | "report" }) {
  return (
    <div className="skeleton-in space-y-4 py-4" role="status">
      <span className="sr-only">{label}</span>
      {shape === "figure" && (
        <>
          <Bone className="h-10 w-56" />
          <Bone className="h-3 w-80 max-w-full" />
          <Bone className="h-64 w-full" />
        </>
      )}
      {shape === "report" && (
        <>
          <Bone className="h-7 w-2/3" />
          <span className="flex flex-wrap gap-8">
            {[0, 1, 2, 3].map((i) => (
              <Bone key={i} className="h-7 w-24" />
            ))}
          </span>
          <Bone className="h-72 w-full" />
        </>
      )}
      <Rows count={shape === "table" ? 6 : 3} />
    </div>
  );
}

export function JobBar({ job, onCancel }: { job: Job; onCancel?: () => void }) {
  if (job.status === "failed") return <ErrorNote>{job.error}</ErrorNote>;
  if (job.status !== "running" && job.status !== "queued") return null;
  return (
    <div role="status" className="rounded-md border border-line bg-panel px-4 py-3">
      <div className="flex items-center justify-between gap-4">
        <span className="truncate">
          <span className="font-semibold">{job.title}</span>
          <span className="ml-3 text-soft">{job.message}</span>
        </span>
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
