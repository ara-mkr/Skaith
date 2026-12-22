"use client";

import { type ReactNode } from "react";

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
      <span className="mb-1 block text-body font-medium text-soft">{label}</span>
      {children}
      {error ? (
        <span className="mt-1 block text-body text-down">{error}</span>
      ) : (
        hint && <span className="mt-1 block text-body text-muted">{hint}</span>
      )}
    </label>
  );
}

/** Without a width, for inputs that set their own. */
export const inputBase =
  "h-8 rounded-md border border-line-strong bg-raised px-3 text-body text-ink placeholder:text-muted focus:border-ink focus:outline-none";

export const inputClass = `${inputBase} w-full`;
