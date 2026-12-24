"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { cn } from "@/lib/format";

type Kind = "good" | "bad" | "info";
interface Extra {
  /** One thing to do about it, such as undoing it. */
  action?: { label: string; run: () => void };
  /** Stays until it is dismissed. Errors do unless told otherwise. */
  stay?: boolean;
}
interface Toast extends Extra {
  id: number;
  kind: Kind;
  title: string;
  body?: string;
}
type Push = (kind: Kind, title: string, body?: string, extra?: Extra) => void;
const Context = createContext<Push>(() => {});
const SHOWN = 5000;

export const useToast = () => useContext(Context);

function Message({ t, onDrop }: { t: Toast; onDrop: (id: number) => void }) {
  const [held, setHeld] = useState(false);
  const left = useRef(SHOWN);
  // The time that is left stops while the pointer or the keyboard is on it.
  useEffect(() => {
    if (t.stay || held) return;
    const from = Date.now();
    const timer = setTimeout(() => onDrop(t.id), left.current);
    return () => {
      clearTimeout(timer);
      left.current = Math.max(1000, left.current - (Date.now() - from));
    };
  }, [held, t.stay, t.id, onDrop]);
  return (
    <div
      onPointerEnter={() => setHeld(true)}
      onPointerLeave={() => setHeld(false)}
      onFocus={() => setHeld(true)}
      onBlur={() => setHeld(false)}
      className={cn(
        "dialog-in pointer-events-auto flex items-start gap-3 rounded-lg border bg-overlay p-3 shadow-[0_8px_24px_rgb(0_0_0/0.45)]",
        t.kind === "good" ? "border-up/60" : t.kind === "bad" ? "border-down/60" : "border-line-strong",
      )}
    >
      <div className="min-w-0 flex-1">
        <p className="font-medium">{t.title}</p>
        {t.body && <p className="text-body text-soft">{t.body}</p>}
      </div>
      {t.action && (
        <button
          type="button"
          onClick={() => {
            onDrop(t.id);
            t.action?.run();
          }}
          className="font-semibold hover:underline"
        >
          {t.action.label}
        </button>
      )}
      <button type="button" aria-label="Dismiss" onClick={() => onDrop(t.id)} className="text-muted hover:text-ink">
        <X className="size-4" />
      </button>
    </div>
  );
}

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const next = useRef(1);
  const drop = useCallback((id: number) => setItems((all) => all.filter((t) => t.id !== id)), []);
  const push = useCallback<Push>((kind, title, body, extra) => {
    setItems((all) => [...all.slice(-3), { stay: kind === "bad", ...extra, id: next.current++, kind, title, body }]);
  }, []);
  return (
    <Context.Provider value={push}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed right-4 bottom-10 z-50 flex w-80 flex-col gap-2 print:hidden">
        {items.map((t) => (
          <Message key={t.id} t={t} onDrop={drop} />
        ))}
      </div>
    </Context.Provider>
  );
}
