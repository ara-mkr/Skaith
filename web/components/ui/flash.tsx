"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

/** Lights up once behind a figure when it changes: the colour of a gain when it rises, of a loss when it falls. */
export function Flash({ value, children }: { value: number; children: ReactNode }) {
  const before = useRef(value);
  const [change, setChange] = useState({ n: 0, up: true });
  useEffect(() => {
    if (value === before.current) return;
    const up = value > before.current;
    before.current = value;
    setChange((c) => ({ n: c.n + 1, up }));
  }, [value]);
  return (
    <span key={change.n} className={change.n ? (change.up ? "flash-up" : "flash-down") : undefined}>
      {children}
    </span>
  );
}
