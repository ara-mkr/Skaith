"use client";

import { useEffect, useState } from "react";
import { ago } from "@/lib/format";

/** How long ago, kept up to date, with the exact time and zone on hover. */
export function Ago({ at, className }: { at: string; className?: string }) {
  const [, tick] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => tick((n) => n + 1), 30_000);
    return () => clearInterval(timer);
  }, []);
  return (
    <time dateTime={at} title={new Date(at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "long" })} className={className}>
      {ago(at)}
    </time>
  );
}
