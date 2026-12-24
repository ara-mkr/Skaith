"use client";

import { useRouter } from "next/navigation";
import { useToast } from "@/components/ToastProvider";
import { askRename } from "@/components/RenameSpace";
import { showMenu } from "@/components/ui";
import { post } from "@/lib/api";
import { REFRESH_EVENT } from "@/lib/commands";

export interface SpaceRef {
  id: string;
  href: string;
  name: string;
  ai: boolean;
  state: "running" | "paused" | "other";
  /** Trading the person's own money. It never resumes from a menu. */
  real: boolean;
  /** Has something to sell. */
  invested: boolean;
  value: number;
}

/** Pause or resume a space from anywhere, and tell every screen to look again. */
export function useSpaceAct() {
  const toast = useToast();
  const go = async (s: SpaceRef, act: "pause" | "resume", undone = false): Promise<void> => {
    try {
      await post(`/${s.ai ? "missions" : "spaces"}/${s.id}/${act}`);
      const back = act === "pause" ? "resume" : "pause";
      // Real money never starts trading again from a message.
      const undo = !undone && !(s.real && back === "resume") ? { action: { label: "Undo", run: () => void go(s, back, true) } } : undefined;
      toast("info", `${act === "pause" ? "Paused" : "Resumed"} ${s.name}`, undefined, undo);
      window.dispatchEvent(new Event(REFRESH_EVENT));
    } catch (e) {
      toast("bad", `Could not ${act} ${s.name}`, e instanceof Error ? e.message : undefined);
    }
  };
  return (s: SpaceRef, act: "pause" | "resume") => go(s, act);
}

/** What can be done to a space from its row. Anything that sells opens the space and asks there. */
export function useSpaceMenu() {
  const router = useRouter();
  const act = useSpaceAct();
  return (e: React.MouseEvent<HTMLElement>, s: SpaceRef) =>
    showMenu(e, s.name, [
      { label: "Open", onSelect: () => router.push(s.href) },
      s.state === "running" && { label: "Pause", onSelect: () => void act(s, "pause") },
      s.state === "paused" && !s.real && { label: "Resume", onSelect: () => void act(s, "resume") },
      { label: "Rename…", onSelect: () => askRename(s) },
      { label: "Copy value", onSelect: () => void navigator.clipboard.writeText(s.value.toFixed(2)) },
      (s.ai ? s.state !== "other" : s.invested) && { label: s.ai ? "Close space…" : "Sell everything…", destructive: true, onSelect: () => router.push(`${s.href}&ask=sell`) },
    ]);
}
