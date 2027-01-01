"use client";

import { usePathname, useRouter } from "next/navigation";
import { Fragment, useCallback, useEffect, useState } from "react";
import { BotSidebar } from "@/components/copilot/BotSidebar";
import { NewAiSpace } from "@/components/ai-spaces";
import { ToolbarContext } from "@/components/shell/context";
import { RenameSpace } from "@/components/RenameSpace";
import { Changes } from "@/components/shell/Changes";
import { useAway } from "@/components/shell/useAway";
import { Notices, useLiveNotices } from "@/components/shell/Notices";
import { Palette } from "@/components/shell/Palette";
import { clean, PLACES } from "@/components/shell/places";
import { StatusBar } from "@/components/shell/StatusBar";
import { ShortcutSheet } from "@/components/shell/ShortcutSheet";
import { StopDialog } from "@/components/shell/StopDialog";
import { TopBar } from "@/components/shell/TopBar";
import { ToastProvider } from "@/components/ToastProvider";
import { Button } from "@/components/ui";
import { ContextMenu } from "@/components/ui/context-menu";
import { type Overview } from "@/lib/api";
import { can, MENU_EVENT, REFRESH_EVENT, run, useCommand } from "@/lib/commands";
import { moment } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import { useLayout, useWide } from "@/lib/layout";
import { useApplyLook } from "@/lib/look";
import { PRINTS, moveRow, shortcut, typing } from "@/lib/shortcuts";

type Open = "" | "shortcuts" | "palette" | "stop" | "notices" | "new-space";

/** In the Mac app the top bar is also the title bar: pressing an empty part of it moves the window. */
function onBar(e: React.MouseEvent) {
  const native = (window as { webkit?: { messageHandlers?: { skaith?: { postMessage: (m: string) => void } } } }).webkit?.messageHandlers?.skaith;
  if (!native || e.button || (e.target as HTMLElement).closest("a, button, input, [popover], [role=group]")) return;
  native.postMessage(e.detail === 2 ? "double-click" : "drag");
}

function Frame({ children }: { children: React.ReactNode }) {
  const path = clean(usePathname());
  const router = useRouter();
  const { data, error, reload } = useApi<Overview>("/overview", 15_000);
  const [open, setOpen] = useState<Open>("");
  const [toolbar, setToolbar] = useState<HTMLElement | null>(null);
  const close = useCallback(() => setOpen(""), []);
  useLiveNotices(data?.unread);
  const veiled = useApplyLook();
  useAway(data);

  // Open from the start where there is room. Its own page is the same conversation, so it steps aside there.
  const roomy = useWide(1280);
  const [botChoice, setBotChoice] = useLayout<string>("bot.open", "");
  const bot = path !== "/copilot" && (botChoice ? botChoice === "yes" : roomy);
  useCommand("bot", () => (path === "/copilot" ? router.push("/") : setBotChoice(bot ? "no" : "yes")));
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

  return (
    <ToolbarContext.Provider value={toolbar}>
      <div className="flex h-dvh flex-col print:block print:h-auto">
        <TopBar key={`bar ${veiled}`} data={data} bot={bot} onBar={onBar} />
        {/* A screen's own title and actions. The desk has none, and then there is no second bar. */}
        <div className="@container/bar shrink-0 print:hidden">
          <div ref={setToolbar} className="flex h-10 items-center gap-4 border-b border-line bg-ground px-4 empty:hidden @max-[860px]/bar:gap-3" />
        </div>
        {data?.halted && (
          <p role="alert" className="flex min-h-8 shrink-0 items-center border-b border-down/40 bg-down/10 px-4 py-1">
            All trading is stopped. {data.halt_reason}
          </p>
        )}
        {/* The last good figures stay on show, marked as old. */}
        {error && data && (
          <div role="alert" className="flex min-h-9 shrink-0 items-center gap-4 border-b border-down/40 bg-down/8 px-4 py-1">
            <span className="flex-1">
              {error} These figures are from {data.desk.last_update ? moment(data.desk.last_update) : "earlier"}.
            </span>
            <Button small onClick={() => void reload()}>
              Try again
            </Button>
          </div>
        )}
        <div className="relative flex min-h-0 flex-1 print:block">
        <main id="main" tabIndex={-1} className="min-w-0 flex-1 overflow-hidden outline-none print:overflow-visible">
          {/* Every figure is written again when balances are hidden or shown. */}
          <Fragment key={String(veiled)}>{children}</Fragment>
        </main>
        {bot && <BotSidebar overview={data} onClose={() => setBotChoice("no")} />}
        </div>
        <StatusBar data={data} error={error} />
      </div>
      <ContextMenu />
      <RenameSpace />
      <Changes data={data} />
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
