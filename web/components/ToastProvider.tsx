"use client";

import { createContext, useCallback, useContext, useState } from "react";
import { X } from "lucide-react";
import { cn } from "@/lib/format";

type ToastKind = "info" | "success" | "error";

interface ToastItem {
  id: number;
  message: string;
  kind: ToastKind;
}

interface ToastContextValue {
  push: (message: string, kind?: ToastKind) => void;
}

const ToastContext = createContext<ToastContextValue>({ push: () => {} });

export function useToast() {
  return useContext(ToastContext);
}

let nextId = 1;

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: number) => {
    setItems((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const push = useCallback(
    (message: string, kind: ToastKind = "info") => {
      const id = nextId++;
      setItems((prev) => [...prev.slice(-3), { id, message, kind }]);
      window.setTimeout(() => {
        dismiss(id);
      }, 3200);
    },
    [dismiss]
  );

  return (
    <ToastContext.Provider value={{ push }}>
      {children}
      <div
        aria-live="polite"
        aria-label="Notifications"
        className="pointer-events-none fixed bottom-10 right-3 z-50 flex w-72 flex-col gap-1.5"
      >
        {items.map((item) => (
          <div
            key={item.id}
            className="hx-dialog-in pointer-events-auto flex items-start justify-between gap-2 overflow-hidden rounded border border-[#363A45] bg-[#1E222D] text-[12px] text-[#F0F3FA]"
          >
            <div className="flex min-w-0 flex-1 items-start gap-2.5 py-2 pl-0 pr-1">
              <span
                aria-hidden="true"
                className={cn(
                  "mt-[-8px] mb-[-8px] w-[3px] shrink-0 self-stretch",
                  item.kind === "success"
                    ? "bg-[#089981]"
                    : item.kind === "error"
                      ? "bg-[#F23645]"
                      : "bg-[#2962FF]"
                )}
              />
              <span className="break-words py-0.5 leading-snug">{item.message}</span>
            </div>
            <button
              type="button"
              onClick={() => dismiss(item.id)}
              aria-label="Dismiss notification"
              className="m-1.5 shrink-0 rounded p-0.5 text-[#787B86] hover:bg-[#2A2E39] hover:text-[#F0F3FA]"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
