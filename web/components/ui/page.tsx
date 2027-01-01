"use client";

import Link from "next/link";
import { useContext, useEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { PanelRight, X } from "lucide-react";
import { ToolbarContext } from "@/components/shell/context";
import { useCommand } from "@/lib/commands";
import { cn } from "@/lib/format";
import { useLayout, useWide } from "@/lib/layout";
import { useMod } from "@/lib/shortcuts";
import { Divider } from "./divider";
import { popupClass, usePopup } from "./popup";

const INSPECTOR = { size: 300, min: 240, max: 520 };
const LOWER = { size: 264, min: 96, max: 900 };

/** What a screen is for, kept one click away instead of printed on it. */
function Help({ about, children }: { about: string; children: ReactNode }) {
  const { id, trigger, popup, open, onToggle } = usePopup();
  return (
    <>
      <button
        ref={trigger}
        type="button"
        popoverTarget={id}
        aria-expanded={open}
        aria-label={`About ${about}`}
        className="flex size-7 shrink-0 items-center justify-center rounded-md text-muted hover:bg-raised hover:text-ink"
      >
        ?
      </button>
      <div ref={popup} id={id} popover="auto" onToggle={onToggle} className={cn(popupClass, "w-80 p-4 text-soft")}>
        {children}
      </div>
    </>
  );
}

/**
 * One screen: its title and actions go in the toolbar, and its content into panes that touch and scroll on their own.
 * `lower` is the pane under the main one, `inspector` the one beside it.
 */
export function Page({
  title,
  back,
  help,
  views,
  actions,
  name = "",
  lower,
  lowerSize = LOWER.size,
  inspector,
  inspectorLabel = "Details",
  fill,
  bare,
  flush,
  children,
}: {
  title: string;
  back?: { href: string; label: string };
  help?: ReactNode;
  views?: ReactNode;
  actions?: ReactNode;
  /** Remembers the size of the lower pane under this name. */
  name?: string;
  lower?: ReactNode;
  /** Its height until the person drags it. */
  lowerSize?: number;
  inspector?: ReactNode;
  inspectorLabel?: string;
  /** Lay the main pane out as a column its content can fill. */
  fill?: boolean;
  /** No bar of its own: the screen brings its own tools. */
  bare?: boolean;
  /** No padding, for content that runs to the edges. */
  flush?: boolean;
  children: ReactNode;
}) {
  const toolbar = useContext(ToolbarContext);
  const mod = useMod();
  const roomy = useWide(1100);
  const [docked, setDocked] = useLayout<boolean>("inspector", true);
  const [drawer, setDrawer] = useState(false);
  const [side, setSide] = useLayout("inspector.width", INSPECTOR.size);
  const [low, setLow] = useLayout(`lower.${name}`, lowerSize);
  const shown = !!inspector && (roomy ? docked : drawer);
  const toggle = () => (roomy ? setDocked(!docked) : setDrawer(!drawer));
  useCommand("inspector", inspector ? toggle : null);
  // A narrow window has no room to dock it, so a click on a row brings it out.
  useCommand("show-inspector", inspector && !roomy ? () => setDrawer(true) : null);

  useEffect(() => {
    document.title = `${title} | Skaith`;
    try {
      localStorage.setItem("skaith.last", location.pathname + location.search);
    } catch {
      // Without storage the app opens on the desk.
    }
  }, [title]);

  return (
    <>
      {bare && <h1 className="sr-only">{title}</h1>}
      {toolbar &&
        !bare &&
        createPortal(
          <>
            {/* Clipped, so a title with no room left is cut short instead of running under the views. */}
            <div className="-m-1 flex min-w-0 items-center gap-1.5 overflow-hidden p-1">
              {back && (
                <>
                  <Link href={back.href} className="cursor-default rounded-md px-1 text-body text-muted hover:text-ink">
                    {back.label}
                  </Link>
                  <span aria-hidden className="text-muted">
                    /
                  </span>
                </>
              )}
              <h1 className="truncate text-body font-medium" title={title}>
                {title}
              </h1>
              {help && (
                <span className="@max-[700px]/bar:hidden">
                  <Help about={title}>{help}</Help>
                </span>
              )}
            </div>
            {views}
            <div className="ml-auto flex shrink-0 items-center gap-2">
              {actions}
              {inspector && (
                <button
                  type="button"
                  onClick={toggle}
                  aria-pressed={shown}
                  aria-label={`${shown ? "Hide" : "Show"} ${inspectorLabel.toLowerCase()}`}
                  title={`${shown ? "Hide" : "Show"} ${inspectorLabel.toLowerCase()}  ${mod}I`}
                  className={cn("flex size-7 items-center justify-center rounded-md hover:bg-raised hover:text-ink", shown ? "text-ink" : "text-muted")}
                >
                  <PanelRight className="size-4" aria-hidden />
                </button>
              )}
            </div>
          </>,
          toolbar,
        )}
      <h1 className="mb-4 hidden text-figure font-medium print:block">{title}</h1>
      <div className="relative flex h-full min-h-0 print:block print:h-auto">
        <div className="flex min-w-0 flex-1 flex-col print:block">
          <div className={cn("@container min-h-0 flex-1 overflow-y-auto print:overflow-visible", fill && "flex flex-col", !flush && "px-4 py-4")}>{children}</div>
          {lower && (
            <>
              <Divider label="Resize the lower pane" axis="y" size={low} min={LOWER.min} max={LOWER.max} onSize={setLow} onReset={() => setLow(lowerSize)} />
              <div className="flex shrink-0 flex-col overflow-hidden" style={{ height: `min(${low}px, calc(100% - 240px))` }}>
                {lower}
              </div>
            </>
          )}
        </div>
        {shown && roomy && (
          <Divider label={`Resize ${inspectorLabel.toLowerCase()}`} axis="x" size={side} min={INSPECTOR.min} max={INSPECTOR.max} onSize={setSide} onReset={() => setSide(INSPECTOR.size)} />
        )}
        {shown && (
          <aside
            aria-label={inspectorLabel}
            onKeyDown={(e) => {
              if (e.key === "Escape" && !roomy) setDrawer(false);
            }}
            style={{ width: roomy ? `min(${side}px, 45%)` : INSPECTOR.size }}
            className={cn(
              "shrink-0 overflow-y-auto print:hidden",
              !roomy && "absolute inset-y-0 right-0 z-30 border-l border-line-strong bg-panel shadow-[0_8px_24px_rgb(0_0_0/0.45)]",
            )}
          >
            {!roomy && (
              <div className="flex h-9 items-center justify-between border-b border-line pr-1 pl-4">
                <span className="font-medium">{inspectorLabel}</span>
                <button type="button" autoFocus aria-label="Close" onClick={() => setDrawer(false)} className="flex size-7 items-center justify-center rounded-md text-muted hover:text-ink">
                  <X className="size-4" aria-hidden />
                </button>
              </div>
            )}
            {inspector}
          </aside>
        )}
      </div>
    </>
  );
}

export function Section({
  title,
  note,
  actions,
  children,
  className,
}: {
  title: string;
  note?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={className ?? "mt-8 first:mt-0"}>
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-section font-medium">{title}</h2>
          {note && <p className="max-w-[70ch] text-body text-muted">{note}</p>}
        </div>
        {actions}
      </div>
      {children}
    </section>
  );
}

/** One titled part of the inspector, split from the next by a hairline. */
export function Block({ title, actions, children }: { title?: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <section className="border-b border-line px-4 py-3 last:border-0">
      {title && (
        <div className="mb-2 flex items-center justify-between gap-2">
          <h2 className="font-medium">{title}</h2>
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

/** Names on the left, values on the right. */
export function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="space-y-1">
      {rows.map(([label, value]) => (
        <div key={label} className="flex justify-between gap-4">
          <dt className="shrink-0 text-muted">{label}</dt>
          <dd className="min-w-0 text-right">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** The strip at the top of a pane, for its tabs or its title. */
export function PaneBar({ children }: { children: ReactNode }) {
  return <div className="flex min-h-9 shrink-0 items-center gap-3 border-b py-1 border-line bg-ground px-4 select-none">{children}</div>;
}
