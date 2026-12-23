"use client";

import { useEffect, useId, useRef, useState, type ToggleEvent } from "react";

/**
 * The floating layer behind menus and listboxes. It uses the browser's popover, which sits above dialogs,
 * closes on an outside click, and needs no portal.
 */
export function usePopup(align: "start" | "end" = "start") {
  const id = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const popup = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);

  function close() {
    popup.current?.hidePopover();
    trigger.current?.focus({ preventScroll: true });
  }

  function onToggle(e: ToggleEvent<HTMLDivElement>) {
    const el = popup.current;
    const at = trigger.current;
    if (!el || !at) return;
    const showing = e.newState === "open";
    setOpen(showing);
    if (!showing) {
      el.style.opacity = "";
      return;
    }
    const r = at.getBoundingClientRect();
    el.style.minWidth = `${r.width}px`;
    const below = window.innerHeight - r.bottom - 12;
    const up = el.offsetHeight > below && r.top > below;
    el.style.maxHeight = `${Math.min(320, up ? r.top - 12 : below)}px`;
    el.style.top = up ? `${r.top - 4 - el.offsetHeight}px` : `${r.bottom + 4}px`;
    const left = align === "end" ? r.right - el.offsetWidth : r.left;
    el.style.left = `${Math.max(8, Math.min(left, window.innerWidth - el.offsetWidth - 8))}px`;
    el.style.opacity = "1";
    const first = el.querySelector<HTMLElement>('[data-item][aria-selected="true"]') ?? el.querySelector<HTMLElement>("[data-item]");
    first?.focus({ preventScroll: true });
    if (first) el.scrollTop = first.offsetTop - el.clientHeight / 2;
  }

  // The layer is placed once, so it must not outlive a scroll or a resize.
  useEffect(() => {
    if (!open) return;
    const hide = (e: Event) => {
      if (e.target !== popup.current) popup.current?.hidePopover();
    };
    window.addEventListener("resize", hide);
    document.addEventListener("scroll", hide, true);
    return () => {
      window.removeEventListener("resize", hide);
      document.removeEventListener("scroll", hide, true);
    };
  }, [open]);

  return { id, trigger, popup, open, close, onToggle };
}

/** Arrow keys, Home, End, Escape, Tab and type-to-jump, shared by menus and listboxes. */
export function moveFocus(e: React.KeyboardEvent<HTMLElement>, typed: { text: string; at: number }) {
  const items = [...e.currentTarget.querySelectorAll<HTMLElement>('[data-item]:not([aria-disabled="true"])')];
  const now = items.indexOf(document.activeElement as HTMLElement);
  let next: HTMLElement | undefined;
  if (e.key === "ArrowDown") next = items[Math.min(now + 1, items.length - 1)];
  else if (e.key === "ArrowUp") next = items[Math.max(now - 1, 0)];
  else if (e.key === "Home") next = items[0];
  else if (e.key === "End") next = items[items.length - 1];
  else if (e.key.length === 1 && e.key !== " " && !e.metaKey && !e.ctrlKey) {
    const fresh = e.timeStamp - typed.at > 600;
    typed.text = (fresh ? "" : typed.text) + e.key.toLowerCase();
    typed.at = e.timeStamp;
    next = items.find((el) => el.textContent?.trim().toLowerCase().startsWith(typed.text));
  } else return false;
  e.preventDefault();
  next?.focus();
  return true;
}

export const popupClass =
  "fixed inset-auto m-0 overflow-y-auto rounded-lg border border-line-strong bg-overlay p-1 text-body text-ink opacity-0 shadow-[0_8px_24px_rgb(0_0_0/0.45)]";
