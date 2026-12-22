"use client";

import { type ReactNode } from "react";
import type { Job } from "@/lib/api";
import { Button } from "./button";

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
