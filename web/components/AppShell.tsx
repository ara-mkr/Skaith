"use client";

import { usePathname, useRouter } from "next/navigation";
import { Fragment, useCallback, useEffect, useState } from "react";
import { Bell, OctagonX, PanelLeft, Search as SearchIcon } from "lucide-react";
import { NewAiSpace } from "@/components/ai-spaces";
import { ToolbarContext } from "@/components/shell/context";
import { RenameSpace } from "@/components/RenameSpace";
import { Changes } from "@/components/shell/Changes";
import { useAway } from "@/components/shell/useAway";
import { Notices, useLiveNotices } from "@/components/shell/Notices";
import { Palette } from "@/components/shell/Palette";
import { clean, PLACES } from "@/components/shell/places";
import { Sidebar } from "@/components/shell/Sidebar";
import { StatusBar } from "@/components/shell/StatusBar";
import { ShortcutSheet } from "@/components/shell/ShortcutSheet";
import { StopDialog } from "@/components/shell/StopDialog";
import { ToastProvider } from "@/components/ToastProvider";
import { Button } from "@/components/ui";
import { ContextMenu } from "@/components/ui/context-menu";
import { type Overview } from "@/lib/api";
import { can, MENU_EVENT, REFRESH_EVENT, run, useCommand } from "@/lib/commands";
import { cn, moment, money } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useLayout, useWide } from "@/lib/layout";
import { useApplyLook } from "@/lib/look";
import { PRINTS, moveRow, shortcut, typing, useMod } from "@/lib/shortcuts";

type Open = "" | "shortcuts" | "palette" | "stop" | "notices" | "new-space";

/** In the Mac app the toolbar is also the title bar: pressing an empty part of it moves the window. */
function onBar(e: React.MouseEvent) {
  const native = (window as { webkit?: { messageHandlers?: { skaith?: { postMessage: (m: string) => void } } } }).webkit?.messageHandlers?.skaith;
  if (!native || e.button || (e.target as HTMLElement).closest("a, button, input, [popover], [role=group]")) return;
  native.postMessage(e.detail === 2 ? "double-click" : "drag");
}

const tool = "flex size-7 shrink-0 items-center justify-center rounded-md text-muted hover:bg-raised hover:text-ink";

function Frame({ children }: { children: React.ReactNode }) {
  const path = clean(usePathname());
  const router = useRouter();
  const mod = useMod();
  const { data, error, reload } = useApi<Overview>("/overview", 15_000);
  const [open, setOpen] = useState<Open>("");
  const [toolbar, setToolbar] = useState<HTMLElement | null>(null);
  const close = useCallback(() => setOpen(""), []);
  useLiveNotices(data?.unread);
  const veiled = useApplyLook();
  useAway(data);

  // A narrow window starts with the rail. Opening the sidebar there is for now, not for next time.
  const roomy = useWide(1000);
  const [hidden, setHidden] = useLayout<boolean>("sidebar.small", false);
  const [peek, setPeek] = useState(false);
  const small = roomy ? hidden : !peek;

  useCommand("sidebar", () => (roomy ? setHidden(!hidden) : setPeek(!peek)));
  useCommand("palette", () => setOpen(open === "palette" ? "" : "palette"));
  useCommand("stop", () => setOpen("stop"));
  useCommand("shortcuts", () => setOpen("shortcuts"));
  useCommand("notices", () => {
    if (typeof Notification !== "undefined" && Notification.permission === "default") void Notification.requestPermission();
    setOpen("notices");
  });
  useCommand("new-space", () => setOpen("new-space"));
  useCommand("print", PRINTS && (() => window.print()));
  useCommand("back", () => router.back());
  useCommand("forward", () => router.forward());
  useCommand("refresh", () => window.dispatchEvent(new Event(REFRESH_EVENT)));
  useCommand("new", () => {
    if (/^\/(research|report|search)$/.test(path)) run("new-strategy", () => router.push("/research"));
    else if (path === "/copilot") run("new-conversation");
    else setOpen("new-space");
  });

  useEffect(() => {
    const perform = (name: string) => {
      const place = PLACES.find((p) => `go:${p.href}` === name);
      if (place) router.push(place.href);
      else if (name === "new-strategy") run(name, () => router.push("/research"));
      else if (name === "new-conversation") run(name, () => router.push("/copilot"));
      else run(name);
    };
    const onKey = (e: KeyboardEvent) => {
      const name = shortcut(e);
      // A dialog keeps the keyboard, except that the palette's own shortcut also closes it.
      const blocked = !!document.querySelector("dialog[open]");
      // A screen without anything to filter leaves the find shortcut to the browser.
      if ((name === "find" || name === "print") && !can(name)) return;
      if (name && (!blocked || name === "palette")) {
        e.preventDefault();
        perform(name);
      } else if (!blocked && e.key === "?" && !typing(e.target)) {
        e.preventDefault();
        run("shortcuts");
      } else if (!blocked && moveRow(e)) e.preventDefault();
    };
    const onMenu = (e: Event) => {
      const name = String((e as CustomEvent<string>).detail);
      if (!document.querySelector("dialog[open]") || name === "palette") perform(name);
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener(MENU_EVENT, onMenu);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(MENU_EVENT, onMenu);
    };
  }, [router]);

  const live = data?.space_rows.some((s) => s.venue === "broker_live");
  return (
    <ToolbarContext.Provider value={toolbar}>
      <div className="flex h-dvh flex-col print:block print:h-auto">
        <div className="flex min-h-0 flex-1 print:block">
          <Sidebar key={`side ${veiled}`} data={data} small={small} onBar={onBar} />
          <div className="flex min-w-0 flex-1 flex-col print:block">
            <header onMouseDown={onBar} className={cn("@container/bar flex h-11 shrink-0 items-center gap-3 border-b border-line bg-panel pr-3 pl-2 print:hidden", small && "window-toolbar")}>
              <button type="button" onClick={() => run("sidebar")} aria-label={small ? "Show the sidebar" : "Hide the sidebar"} title={`${small ? "Show" : "Hide"} the sidebar  ${mod}\\`} className={tool}>
                <PanelLeft className="size-4" aria-hidden />
              </button>
              <div ref={setToolbar} className="flex min-w-0 flex-1 items-center gap-4 @max-[860px]/bar:gap-3" />
              <div className="flex shrink-0 items-center gap-2 border-l border-line pl-3">
                {data && data.spaces > 0 && path !== "/" && <span className="hidden font-semibold @min-[1120px]/bar:inline">{money(data.equity)}</span>}
                <span className={cn("rounded-full px-2 text-meta leading-5 font-medium", live ? "bg-warn/15 text-warn" : "bg-raised text-soft")}>{live ? "Real money" : "Paper"}</span>
                <button
                  type="button"
                  onClick={() => run("palette")}
                  aria-label="Search or ask"
                  title={`Search or ask  ${mod}K`}
                  className="flex h-7 shrink-0 items-center gap-1.5 rounded-md px-2 text-muted hover:bg-raised hover:text-ink"
                >
                  <SearchIcon className="size-4" aria-hidden />
                  <kbd className="font-sans text-meta @max-[860px]/bar:hidden">{mod}K</kbd>
                </button>
                <button type="button" onClick={() => run("notices")} className={cn(tool, "relative")} aria-label={data?.unread ? `Notifications, ${data.unread} new` : "Notifications"} title="Notifications">
                  <Bell className="size-4" aria-hidden />
                  {!!data?.unread && <span className="absolute top-1 right-1 size-1.5 rounded-full bg-warn" />}
                </button>
                <Button small look={data?.halted ? "destroy" : "danger"} onClick={() => run("stop")} title={`Stop all trading…  ⇧${mod}.`}>
                  <OctagonX className="size-4" aria-hidden />
                  {data?.halted ? "Stopped" : "Stop"}
                  {!data?.halted && <span className="-ml-1 hidden @min-[1120px]/bar:inline">trading</span>}
                </Button>
              </div>
            </header>
            {/* The last good figures stay on show, marked as old. */}
            {error && data && (
              <div role="alert" className="flex min-h-9 shrink-0 items-center gap-4 border-b border-down/40 bg-down/8 px-6 py-1">
                <span className="flex-1">
                  {error} These figures are from {data.desk.last_update ? moment(data.desk.last_update) : "earlier"}.
                </span>
                <Button small onClick={() => void reload()}>
                  Try again
                </Button>
              </div>
            )}
            <main id="main" tabIndex={-1} className="min-h-0 flex-1 overflow-hidden outline-none print:overflow-visible">
              {/* Every figure is written again when balances are hidden or shown. */}
              <Fragment key={String(veiled)}>{children}</Fragment>
            </main>
          </div>
        </div>
        <StatusBar data={data} error={error} />
      </div>
      <ContextMenu />
      <RenameSpace />
      <Changes version={data?.version} />
      {open === "shortcuts" && <ShortcutSheet onClose={close} />}
      {open === "palette" && <Palette onClose={close} />}
      {open === "new-space" && <NewAiSpace onClose={close} />}
      {open === "notices" && (
        <Notices
          onClose={() => {
            close();
            void reload();
          }}
        />
      )}
      {open === "stop" && <StopDialog halted={!!data?.halted} reason={data?.halt_reason ?? ""} onClose={close} onChange={reload} />}
    </ToolbarContext.Provider>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <ToastProvider>
      <Frame>{children}</Frame>
    </ToastProvider>
  );
}
