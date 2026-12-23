"use client";

import { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";
import { X } from "lucide-react";
import { cn } from "@/lib/format";

type Kind = "good" | "bad" | "info";
interface Toast {
  id: number;
  kind: Kind;
  title: string;
  body?: string;
}
type Push = (kind: Kind, title: string, body?: string) => void;
const Context = createContext<Push>(() => {});

export const useToast = () => useContext(Context);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const next = useRef(1);
  const drop = useCallback((id: number) => setItems((all) => all.filter((t) => t.id !== id)), []);
  const push = useCallback<Push>(
    (kind, title, body) => {
      const id = next.current++;
      setItems((all) => [...all.slice(-3), { id, kind, title, body }]);
      setTimeout(() => drop(id), kind === "bad" ? 9000 : 6000);
    },
    [drop],
  );
  const view = useMemo(
    () => (
      <div aria-live="polite" className="pointer-events-none fixed right-4 bottom-10 z-50 flex w-80 flex-col gap-2">
        {items.map((t) => (
          <div
            key={t.id}
            className={cn(
              "dialog-in pointer-events-auto flex gap-3 rounded-lg border bg-overlay p-3 shadow-[0_8px_24px_rgb(0_0_0/0.45)]",
              t.kind === "good" ? "border-up/60" : t.kind === "bad" ? "border-down/60" : "border-line-strong",
            )}
          >
            <div className="min-w-0 flex-1">
              <p className="font-medium">{t.title}</p>
              {t.body && <p className="text-body text-soft">{t.body}</p>}
            </div>
            <button type="button" aria-label="Dismiss" onClick={() => drop(t.id)} className="self-start text-muted hover:text-ink">
              <X className="size-4" />
            </button>
          </div>
        ))}
      </div>
    ),
    [items, drop],
  );
  return (
    <Context.Provider value={push}>
      {children}
      {view}
    </Context.Provider>
  );
}
