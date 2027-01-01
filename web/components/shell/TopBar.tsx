"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Bell, OctagonX, Search as SearchIcon } from "lucide-react";
import { Button, Switch } from "@/components/ui";
import { useToast } from "@/components/ToastProvider";
import { put } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { APP_NAME, Wordmark } from "@/components/Wordmark";
import type { Overview } from "@/lib/api";
import { REFRESH_EVENT, run } from "@/lib/commands";
import { cn, money, pctChange, toneOfPct } from "@/lib/format";
import { useMod } from "@/lib/shortcuts";
import { isAt, NAV, SETTINGS } from "./places";

const tool = "flex size-7 shrink-0 items-center justify-center rounded text-muted hover:bg-raised hover:text-ink";

/** Starts and stops the watcher from anywhere. */
function Watching() {
  const toast = useToast();
  const { data, reload } = useApi<{ on: boolean; value: number; against_spy: number }>("/watcher/brief", 30_000);
  if (!data) return null;
  const flip = async (on: boolean) => {
    try {
      await put("/watcher", { on });
      await reload();
      window.dispatchEvent(new Event(REFRESH_EVENT));
    } catch (e) {
      toast("bad", "Not changed", e instanceof Error ? e.message : undefined);
    }
  };
  return (
    <span className="flex shrink-0 items-center" title={data.on ? `Reading the news and trading ${money(data.value)} of simulated money` : "Reads the news and trades simulated money by itself"}>
      <Link href="/watcher" className={cn("cursor-default text-meta hover:text-ink", data.on ? "text-ink" : "text-muted")}>
        Watching
      </Link>
      <Switch label="Watching" on={data.on} onChange={(on) => void flip(on)} />
    </span>
  );
}

/** The one bar every screen shares: where to go on the left, the account and the way to stop it on the right. */
export function TopBar({ data, onBar }: { data: Overview | null; onBar: (e: React.MouseEvent) => void }) {
  const path = usePathname();
  const mod = useMod();
  const live = data?.space_rows.some((s) => s.venue === "broker_live");
  const before = data ? data.equity - data.day_pnl : 0;
  const day = data && before ? data.day_pnl / before : 0;
  const settings = isAt(path, SETTINGS);
  return (
    <header onMouseDown={onBar} className="window-bar @container/top flex h-11 shrink-0 items-center gap-1 border-b border-line bg-sidebar pr-3 pl-4 print:hidden">
      <Link href="/" aria-label={`${APP_NAME}, go to the desk`} className="mr-3 shrink-0 cursor-default">
        <Wordmark className="h-5" />
      </Link>
      <nav aria-label="Main" className="flex h-full min-w-0 flex-1 overflow-x-auto [scrollbar-width:none]">
        {NAV.map((p) => {
          const on = isAt(path, p);
          return (
            <Link
              key={p.href}
              href={p.href}
              title={p.key ? `${p.label}  ${mod}${p.key}` : undefined}
              aria-current={on ? "page" : undefined}
              className={cn("relative flex h-full shrink-0 cursor-default items-center px-2.5 font-medium", on ? "text-ink after:absolute after:inset-x-2.5 after:bottom-0 after:h-0.5 after:bg-ink" : "text-muted hover:text-ink")}
            >
              {p.label}
            </Link>
          );
        })}
      </nav>
      <div className="flex shrink-0 items-center gap-1.5 pl-3">
        {data && data.spaces > 0 && (
          <span className="mr-2 flex items-baseline gap-2 @max-[980px]/top:hidden">
            <span className="font-medium">{money(data.equity)}</span>
            <span className={cn("text-meta", toneOfPct(day))} title="Today">
              {pctChange(day, 2)}
            </span>
          </span>
        )}
        <span className={cn("mr-1 text-meta", live ? "font-medium text-warn" : "text-muted")}>{live ? "Real money" : "Paper"}</span>
        <Watching />
        <button type="button" onClick={() => run("palette")} aria-label="Search or ask" title={`Search or ask  ${mod}K`} className={tool}>
          <SearchIcon className="size-4" aria-hidden />
        </button>
        <button type="button" onClick={() => run("notices")} className={cn(tool, "relative")} aria-label={data?.unread ? `Notifications, ${data.unread} new` : "Notifications"} title="Notifications">
          <Bell className="size-4" aria-hidden />
          {!!data?.unread && <span className="absolute top-1 right-1 size-1.5 rounded-full bg-warn" />}
        </button>
        <Link href={SETTINGS.href} aria-label="Settings" title={`Settings  ${mod},`} aria-current={settings ? "page" : undefined} className={cn(tool, "cursor-default", settings && "bg-raised text-ink")}>
          <svg viewBox="0 0 16 16" className="size-4" fill="none" stroke="currentColor" strokeWidth={1.5} aria-hidden>
            <path d="M2 5h6M12 5h2M8 3h4v4H8zM2 11h2M8 11h6M4 9h4v4H4z" />
          </svg>
        </Link>
        <Button small look={data?.halted ? "destroy" : "danger"} onClick={() => run("stop")} title={`Stop all trading…  ⇧${mod}.`} className="ml-1">
          <OctagonX className={cn("size-4", !data?.halted && "text-down")} aria-hidden />
          {data?.halted ? "Stopped" : "Stop"}
        </Button>
      </div>
    </header>
  );
}
