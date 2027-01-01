"use client";

import { ArrowUp, Square } from "lucide-react";
import type { ReactNode, RefObject } from "react";

/** Where a message is written. Enter sends, Shift Enter adds a line, Escape stops the answer, and Up edits the last question. */
export function Composer({
  box,
  text,
  onText,
  onSend,
  onStop,
  onEdit,
  working,
  models,
}: {
  box: RefObject<HTMLTextAreaElement | null>;
  text: string;
  onText: (text: string) => void;
  onSend: () => void;
  onStop: () => void;
  onEdit?: () => void;
  working: boolean;
  /** The model choices, under the message. */
  models?: ReactNode;
}) {
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (working) onStop();
        else onSend();
      }}
      className="rounded-lg border border-line-strong bg-panel p-1.5 focus-within:border-muted"
    >
      <textarea
        ref={box}
        value={text}
        rows={Math.min(8, Math.max(2, text.split("\n").length))}
        onChange={(e) => onText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            if (!working) onSend();
          } else if (e.key === "Escape" && working) {
            e.preventDefault();
            onStop();
          } else if (e.key === "ArrowUp" && !text && onEdit && !working) {
            e.preventDefault();
            onEdit();
          }
        }}
        placeholder="Describe a strategy, or ask about one"
        aria-label="Message"
        // The box around it shows the focus.
        style={{ outline: "none" }}
        className="block min-h-8 w-full resize-none bg-transparent px-2 py-1 placeholder:text-muted"
      />
      <div className="flex items-end gap-2">
        <div className="min-w-0 flex-1">{models}</div>
      <button
        type="submit"
        aria-label={working ? "Stop" : "Send"}
        disabled={!working && !text.trim()}
        title={working ? "Stop  esc" : text.trim() ? "Send  ↩" : "Type a question first"}
        className="flex size-7 shrink-0 items-center justify-center rounded-md bg-ink text-ground hover:bg-white disabled:bg-line-strong disabled:text-muted"
      >
        {working ? <Square className="size-3 fill-current" aria-hidden /> : <ArrowUp className="size-4" aria-hidden />}
      </button>
      </div>
    </form>
  );
}
