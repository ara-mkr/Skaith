"use client";

import { useEffect, useRef } from "react";

/**
 * Things the app can do by name. Shortcuts, buttons and the native menu bar all go through here, so they cannot
 * drift apart. A screen registers a command while it is showing.
 */
const handlers = new Map<string, () => void>();
let waiting = "";

export function useCommand(name: string, handler: (() => void) | null | undefined | false) {
  const latest = useRef(handler);
  useEffect(() => {
    latest.current = handler;
  });
  const on = !!handler;
  useEffect(() => {
    if (!on) return;
    const call = () => {
      if (latest.current) latest.current();
    };
    handlers.set(name, call);
    if (waiting === name) {
      waiting = "";
      call();
    }
    return () => {
      if (handlers.get(name) === call) handlers.delete(name);
    };
  }, [name, on]);
}

/** Run a command. If no screen on show has it, `otherwise` goes to one that does, and it runs there on arrival. */
export function run(name: string, otherwise?: () => void) {
  const handler = handlers.get(name);
  if (handler) handler();
  else if (otherwise) {
    waiting = name;
    otherwise();
  }
}

/** Whether something on show answers to this name now. */
export const can = (name: string) => handlers.has(name);

/** The desktop window's menu bar sends the name of a command as this event. */
export const MENU_EVENT = "skaith:command";
export const REFRESH_EVENT = "skaith:refresh";
