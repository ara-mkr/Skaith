"use client";

import { useEffect, useRef, useState } from "react";
import { MenuRows, type MenuItem } from "./menu";
import { moveFocus, popupClass } from "./popup";
import { cn } from "@/lib/format";

interface Asked {
  x: number;
  y: number;
  label: string;
  items: MenuItem[];
  from: HTMLElement | null;
}
let open: ((asked: Asked) => void) | null = null;

/** Opens a menu where a row was pressed with the second button, or beside it from the keyboard's menu key. */
export function showMenu(e: React.MouseEvent<HTMLElement>, label: string, items: (MenuItem | false | null | undefined)[]) {
  const shown = items.filter((i): i is MenuItem => !!i);
  if (!open || !shown.length) return;
  e.preventDefault();
  e.stopPropagation();
  const row = e.currentTarget.getBoundingClientRect();
  const byKey = !e.clientX && !e.clientY;
  open({ x: byKey ? row.left + 24 : e.clientX, y: byKey ? row.bottom : e.clientY, label, items: shown, from: document.activeElement as HTMLElement | null });
}

/** The one context menu of the app. Mounted once, by the frame. */
export function ContextMenu() {
  const [asked, setAsked] = useState<Asked | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const typed = useRef({ text: "", at: 0 });
  useEffect(() => {
    open = setAsked;
    return () => {
      open = null;
    };
  }, []);
  useEffect(() => {
    const el = box.current;
    if (!asked || !el) return;
    if (!el.matches(":popover-open")) el.showPopover();
    el.style.left = `${Math.max(8, Math.min(asked.x, window.innerWidth - el.offsetWidth - 8))}px`;
    el.style.top = `${Math.max(8, asked.y + el.offsetHeight > window.innerHeight - 8 ? asked.y - el.offsetHeight : asked.y)}px`;
    el.style.opacity = "1";
    el.querySelector<HTMLElement>("[data-item]")?.focus({ preventScroll: true });
    const hide = (e: Event) => e.target !== el && el.hidePopover();
    document.addEventListener("scroll", hide, true);
    window.addEventListener("resize", hide);
    return () => {
      document.removeEventListener("scroll", hide, true);
      window.removeEventListener("resize", hide);
    };
  }, [asked]);
  const close = () => {
    box.current?.hidePopover();
    asked?.from?.focus({ preventScroll: true });
  };
  return (
    <div
      ref={box}
      popover="auto"
      role="menu"
      aria-label={asked?.label}
      onToggle={(e) => e.newState === "closed" && setAsked(null)}
      onContextMenu={(e) => e.preventDefault()}
      onKeyDown={(e) => {
        if (moveFocus(e, typed.current)) return;
        if (e.key === "Escape") {
          e.preventDefault();
          e.stopPropagation();
          close();
        } else if (e.key === "Tab") close();
      }}
      className={cn(popupClass, "min-w-48")}
    >
      {asked && <MenuRows items={asked.items} close={close} />}
    </div>
  );
}
