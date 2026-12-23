"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import {
  Bell,
  ArrowLeftRight,
  CandlestickChart,
  FlaskConical,
  Layers,
  LayoutDashboard,
  MessageSquareText,
  OctagonX,
  ScrollText,
  Search as SearchIcon,
  Settings,
} from "lucide-react";
import { BrandMark } from "@/components/BrandMark";
import { APP_NAME, Wordmark } from "@/components/Wordmark";
import { ToastProvider, useToast } from "@/components/ToastProvider";
import { Button, Dialog, ErrorNote } from "@/components/ui";
import { post, type Notice, type Overview } from "@/lib/api";
import { ago, cn, money, moneyChange, tone } from "@/lib/format";
import { useApi } from "@/lib/hooks";

const NAV = [
  { href: "/", label: "Desk", icon: LayoutDashboard },
  { href: "/trade", label: "Trade", icon: ArrowLeftRight },
  { href: "/copilot", label: "Copilot", icon: MessageSquareText },
  { href: "/research", label: "Research", icon: FlaskConical },
  { href: "/spaces", label: "Spaces", icon: Layers },
  { href: "/chart", label: "Chart", icon: CandlestickChart },
  { href: "/activity", label: "Activity", icon: ScrollText },
  { href: "/settings", label: "Settings", icon: Settings },
];

function isActive(path: string, href: string): boolean {
  const clean = path.replace(/\/$/, "") || "/";
  if (href === "/") return clean === "/";
  if (href === "/research" && /^\/(report|search)$/.test(clean)) return true;
  if (href === "/spaces" && /^\/(space|ai-space)$/.test(clean)) return true;
  return clean === href;
}

function Palette({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [at, setAt] = useState(0);
  const { data } = useApi<Overview>("/overview");
  const options = useMemo(() => {
    const q = query.trim().toLowerCase();
    const all = [
      ...NAV.map((n) => ({ label: n.label, note: "Go to", href: n.href })),
      ...(data?.ai_spaces ?? []).map((s) => ({ label: s.name, note: "AI space", href: `/ai-space?id=${s.id}` })),
      ...(data?.space_rows ?? []).map((s) => ({ label: s.name, note: "Space", href: `/space?id=${s.id}` })),
      ...(data?.recent_runs ?? []).map((r) => ({ label: r.name, note: "Report", href: `/report?id=${r.id}` })),
    ].filter((o) => o.label.toLowerCase().includes(q));
    if (q) {
      if (/^[a-z.]{1,6}(\/usd)?$/i.test(q)) {
        const sym = q.toUpperCase();
        all.push({ label: `${sym} chart`, note: "Chart", href: `/chart?symbol=${encodeURIComponent(sym)}` });
      }
      all.push({ label: `Ask: ${query.trim()}`, note: "Copilot", href: `/copilot?ask=${encodeURIComponent(query.trim())}` });
    }
    return all.slice(0, 9);
  }, [query, data]);
  const go = (href: string) => {
    onClose();
    router.push(href);
  };
  return (
    <Dialog title="Go anywhere, or ask" onClose={onClose}>
      <input
        autoFocus
        value={query}
        onChange={(e) => {
          setQuery(e.target.value);
          setAt(0);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") setAt((i) => Math.min(i + 1, options.length - 1));
          else if (e.key === "ArrowUp") setAt((i) => Math.max(i - 1, 0));
          else if (e.key === "Enter" && options[at]) go(options[at].href);
          else return;
          e.preventDefault();
        }}
        placeholder="A page, a ticker, or a question"
        aria-label="Search"
        className="h-11 w-full rounded-md border border-line-strong bg-ground px-3 text-base placeholder:text-muted focus:outline-none"
      />
      <ul className="mt-2">
        {options.map((o, i) => (
          <li key={o.href + o.label}>
            <button
              type="button"
              onMouseEnter={() => setAt(i)}
              onClick={() => go(o.href)}
              className={cn("flex w-full items-center justify-between rounded-md px-3 py-2 text-left", i === at && "bg-raised")}
            >
              <span className="truncate">{o.label}</span>
              <span className="text-[13px] text-muted">{o.note}</span>
            </button>
          </li>
        ))}
      </ul>
    </Dialog>
  );
}

function StopDialog({ halted, reason, onClose, onChange }: { halted: boolean; reason: string; onClose: () => void; onChange: () => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  async function run(kind: "halt" | "flatten" | "resume") {
    setBusy(kind);
    setError("");
    try {
      if (kind === "resume") await post("/risk/reset", { confirmation: "RESET" });
      else await post("/risk/kill", { reason: "Stopped by you", flatten: kind === "flatten" });
      toast("info", kind === "resume" ? "Trading allowed again" : "All trading stopped");
      onChange();
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "That did not work");
      setBusy("");
    }
  }
  return (
    <Dialog title={halted ? "Trading is stopped" : "Stop all trading?"} onClose={onClose}>
      {halted ? (
        <>
          <p className="text-soft">Reason: {reason || "stopped by you"}. No space can buy anything until you allow trading again.</p>
          <div className="mt-5 flex justify-end gap-2">
            <Button look="quiet" onClick={onClose}>
              Keep stopped
            </Button>
            <Button look="primary" busy={busy === "resume"} onClick={() => run("resume")}>
              Allow trading
            </Button>
          </div>
        </>
      ) : (
        <>
          <p className="text-soft">
            This blocks every new order in every space at once and cancels the ones still waiting. Choose what happens to what
            you already hold.
          </p>
          <div className="mt-5 flex flex-wrap justify-end gap-2">
            <Button look="danger" busy={busy === "flatten"} onClick={() => run("flatten")}>
              Stop and sell everything
            </Button>
            <Button look="primary" busy={busy === "halt"} onClick={() => run("halt")}>
              Stop, keep holdings
            </Button>
          </div>
        </>
      )}
      <div className="mt-3">
        <ErrorNote>{error}</ErrorNote>
      </div>
    </Dialog>
  );
}

function Notices({ onClose }: { onClose: () => void }) {
  const { data, error } = useApi<{ notices: Notice[] }>("/notifications");
  useEffect(() => {
    void post("/notifications/read").catch(() => {});
  }, []);
  return (
    <Dialog title="Notifications" onClose={onClose}>
      <ErrorNote>{error}</ErrorNote>
      {data && data.notices.length === 0 && (
        <p className="text-soft">Nothing yet. You will hear when a space gains, loses or stops itself.</p>
      )}
      <ul className="divide-y divide-line">
        {data?.notices.map((n) => (
          <li key={n.id} className="py-3">
            <div className="flex items-baseline justify-between gap-3">
              <span className={cn("font-medium", n.kind === "gain" ? "text-up" : n.kind === "loss" || n.kind === "halt" ? "text-down" : "")}>
                {n.space_id ? (
                  <Link href={`/space?id=${n.space_id}`} onClick={onClose} className="hover:underline">
                    {n.title}
                  </Link>
                ) : (
                  n.title
                )}
              </span>
              <span className="shrink-0 text-[13px] text-muted">{ago(n.at)}</span>
            </div>
            {n.body && <p className="text-[13.5px] text-soft">{n.body}</p>}
          </li>
        ))}
      </ul>
    </Dialog>
  );
}

/** Pops up notices that arrive while the app is open, here and as system notifications. */
function useLiveNotices(unread: number | undefined) {
  const toast = useToast();
  const seen = useRef<Set<string> | null>(null);
  const { data } = useApi<{ notices: Notice[] }>("/notifications", 15_000);
  useEffect(() => {
    if (!data) return;
    if (seen.current === null) {
      seen.current = new Set(data.notices.map((n) => n.id));
      return;
    }
    for (const n of [...data.notices].reverse()) {
      if (seen.current.has(n.id)) continue;
      seen.current.add(n.id);
      toast(n.kind === "gain" ? "good" : n.kind === "loss" || n.kind === "halt" ? "bad" : "info", n.title, n.body);
      if (typeof Notification !== "undefined" && Notification.permission === "granted" && document.hidden)
        new Notification(n.title, { body: n.body });
    }
  }, [data, unread, toast]);
}

const never = () => () => {};
const shortcutName = () => (/Mac|iPhone|iPad/.test(navigator.userAgent) ? "⌘K" : "Ctrl K");

function Frame({ children }: { children: React.ReactNode }) {
  const shortcut = useSyncExternalStore(never, shortcutName, () => "");
  const path = usePathname();
  const { data, error, reload } = useApi<Overview>("/overview", 15_000);
  const [open, setOpen] = useState<"" | "palette" | "stop" | "notices">("");
  const close = useCallback(() => setOpen(""), []);
  useLiveNotices(data?.unread);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((o) => (o === "palette" ? "" : "palette"));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const hasLive = data?.space_rows.some((s) => s.venue === "broker_live");
  return (
    <div className="flex h-dvh">
      <nav aria-label="Main" className="flex w-14 shrink-0 flex-col border-r border-line bg-panel py-4 lg:w-52">
        <Link href="/" className="mb-4 flex items-center justify-center gap-2 lg:justify-start lg:px-4" aria-label={`${APP_NAME}, go to the desk`}>
          <BrandMark className="size-8 shrink-0 lg:hidden" />
          <Wordmark className="hidden h-[30px] lg:block" />
        </Link>
        <ul className="flex-1 space-y-0.5 px-2">
          {NAV.map(({ href, label, icon: Icon }) => (
            <li key={href}>
              <Link
                href={href}
                title={label}
                aria-current={isActive(path, href) ? "page" : undefined}
                className={cn(
                  "flex h-9 items-center gap-3 rounded-md px-3 font-medium transition-colors",
                  isActive(path, href) ? "bg-raised text-ink [&_svg]:text-brand" : "text-muted hover:text-ink",
                )}
              >
                <Icon className="size-[18px] shrink-0" strokeWidth={1.8} aria-hidden />
                <span className="hidden lg:inline">{label}</span>
              </Link>
            </li>
          ))}
        </ul>
        <div className="hidden px-5 text-[13px] lg:block">
          {error ? (
            <p className="text-down">{error}</p>
          ) : data ? (
            <p className={data.desk.problem ? "text-warn" : "text-muted"}>
              {data.desk.problem ||
                (!data.desk.primary
                  ? "Another window is doing the trading."
                  : data.desk.last_update
                    ? `Prices checked ${ago(data.desk.last_update)}`
                    : "Starting up")}
            </p>
          ) : null}
        </div>
      </nav>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-13 shrink-0 items-center gap-3 border-b border-line px-3 sm:px-5">
          <button
            type="button"
            onClick={() => setOpen("palette")}
            aria-label="Search or ask"
            className="flex h-8 max-w-sm items-center gap-2 rounded-md border border-line px-2 text-[13.5px] sm:w-full sm:px-3 text-muted hover:border-line-strong hover:text-soft"
          >
            <SearchIcon className="size-4" aria-hidden />
            <span className="hidden sm:inline">Search or ask</span>
            <kbd className="ml-auto hidden font-sans text-[12px] sm:inline">{shortcut}</kbd>
          </button>
          <div className="ml-auto flex shrink-0 items-center gap-2 sm:gap-3">
            {data && data.spaces > 0 && (
              <span className="hidden text-[13.5px] sm:inline">
                {money(data.equity)} <span className={tone(data.day_pnl)}>{moneyChange(data.day_pnl)} today</span>
              </span>
            )}
            <span className={cn("rounded px-2 py-0.5 text-[13px] font-medium", hasLive ? "bg-down/15 text-down" : "bg-raised text-soft")}>
              {hasLive ? "Real money" : "Paper"}
            </span>
            <button
              type="button"
              onClick={() => {
                if (typeof Notification !== "undefined" && Notification.permission === "default") void Notification.requestPermission();
                setOpen("notices");
              }}
              className="relative rounded-md p-1.5 text-muted hover:bg-raised hover:text-ink"
              aria-label={data?.unread ? `Notifications, ${data.unread} new` : "Notifications"}
            >
              <Bell className="size-[18px]" />
              {!!data?.unread && <span className="absolute top-1 right-1 size-2 rounded-full bg-warn" />}
            </button>
            <Button small look="danger" onClick={() => setOpen("stop")} className={data?.halted ? "bg-down text-ground hover:bg-down" : ""}>
              <OctagonX className="size-4" aria-hidden />
              {data?.halted ? "Stopped" : "Stop"}
              {!data?.halted && <span className="-ml-1 hidden sm:inline">trading</span>}
            </Button>
          </div>
        </header>
        <main id="main" className={cn("min-h-0 flex-1", /^\/(chart|copilot|trade)/.test(path) ? "overflow-hidden" : "overflow-y-auto")}>
          {children}
        </main>
      </div>
      {open === "palette" && <Palette onClose={close} />}
      {open === "notices" && (
        <Notices
          onClose={() => {
            close();
            void reload();
          }}
        />
      )}
      {open === "stop" && <StopDialog halted={!!data?.halted} reason={data?.halt_reason ?? ""} onClose={close} onChange={reload} />}
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <ToastProvider>
      <Frame>{children}</Frame>
    </ToastProvider>
  );
}
