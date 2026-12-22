"use client";

import { type ReactNode } from "react";
import { cn } from "@/lib/format";

export function Page({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="mx-auto max-w-[1280px] px-6 pt-7 pb-16">
      <header className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h1 className="type-wide text-figure font-medium">{title}</h1>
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
          <h2 className="type-wide text-section font-semibold">{title}</h2>
          {note && <p className="max-w-[70ch] text-body text-muted">{note}</p>}
        </div>
        {actions}
      </div>
      {children}
    </section>
  );
}
