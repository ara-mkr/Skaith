"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { Plus } from "lucide-react";
import { statusOf } from "@/components/ai-spaces/labels";
import { BrandMark } from "@/components/BrandMark";
import { STATUS } from "@/components/SpaceTable";
import { APP_NAME, Wordmark } from "@/components/Wordmark";
import type { Overview } from "@/lib/api";
import { run } from "@/lib/commands";
import { cn, pctChange, tone } from "@/lib/format";
import { clean, Glyph, isAt, MAIN, SETTINGS, SPACES, type Place } from "./places";
import { useMod } from "@/lib/shortcuts";

const row = "group flex h-7 items-center gap-2 rounded-md px-2";
const active = (on: boolean) => (on ? "bg-raised text-ink" : "text-soft hover:bg-panel hover:text-ink");

function NavItem({ place, small }: { place: Place; small: boolean }) {
  const on = isAt(usePathname(), place);
  const mod = useMod();
  return (
    <li>
      <Link
        href={place.href}
        title={small ? `${place.label}${place.key ? `  ${mod}${place.key}` : ""}` : undefined}
        aria-label={place.label}
        aria-current={on ? "page" : undefined}
        className={cn(row, "cursor-default font-medium", small && "justify-center", active(on))}
      >
        {small ? <Glyph of={place.href} /> : place.label}
        {!small && place.key && <kbd className="ml-auto hidden font-sans text-meta text-muted group-hover:inline">{mod}{place.key}</kbd>}
      </Link>
    </li>
  );
}

interface Item {
  id: string;
  href: string;
  name: string;
  status: { text: string; cls: string };
  day: number;
}

function initials(name: string): string {
  const words = name.split(/[\s:]+/).filter(Boolean);
  return (words.length > 1 ? words[0][0] + words[words.length - 1][0] : name.slice(0, 2)).toUpperCase();
}

/** Your live objects, each with a state and today's change. */
function SpaceItems({ data, small }: { data: Overview | null; small: boolean }) {
  const path = clean(usePathname());
  const id = useSearchParams().get("id");
  const items: Item[] = [
    ...(data?.ai_spaces ?? []).map((s) => ({ id: s.id, href: `/ai-space?id=${s.id}`, name: s.name, status: statusOf(s), day: s.day_return })),
    ...(data?.space_rows ?? []).map((s) => ({ id: s.id, href: `/space?id=${s.id}`, name: s.name, status: { text: STATUS[s.status].label, cls: STATUS[s.status].cls }, day: s.day_return })),
  ];
  return (
    <ul>
      {items.map((s) => {
        const on = s.id === id && (path === "/space" || path === "/ai-space");
        const change = pctChange(s.day, 2);
        return (
          <li key={s.id}>
            <Link
              href={s.href}
              title={`${s.name}. ${s.status.text}. ${change} today`}
              aria-current={on ? "page" : undefined}
              className={cn(row, "cursor-default", small && "justify-center px-0", active(on))}
            >
              {/* Only the dot's colour comes from the status; the words stay quiet. */}
              <span className={cn(s.status.cls, "-mr-1.5 flex")} aria-hidden />
              {small ? (
                <span className="text-meta">{initials(s.name)}</span>
              ) : (
                <>
                  <span className="min-w-0 flex-1 truncate">{s.name}</span>
                  <span className={cn("text-meta", tone(Number(s.day.toFixed(4))))}>{change}</span>
                </>
              )}
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export function Sidebar({ data, small, onBar }: { data: Overview | null; small: boolean; onBar: (e: React.MouseEvent) => void }) {
  const path = usePathname();
  return (
    <nav aria-label="Main" className={cn("flex shrink-0 flex-col border-r border-line bg-sidebar print:hidden", small ? "w-13" : "w-54")}>
      <div onMouseDown={onBar} className={cn("window-corner flex h-11 shrink-0 items-center", small ? "window-corner-small justify-center" : "px-4")}>
        <Link href="/" aria-label={`${APP_NAME}, go to the desk`} className="window-brand">
          {small ? <BrandMark className="size-6" /> : <Wordmark className="h-[22px]" />}
        </Link>
      </div>
      <ul className="px-2 pt-1">
        {MAIN.map((p) => (
          <NavItem key={p.href} place={p} small={small} />
        ))}
      </ul>
      {small && (
        <ul className="mt-2 border-t border-line px-2 pt-2">
          <NavItem place={SPACES} small />
        </ul>
      )}
      <div className={cn("flex h-7 shrink-0 items-center px-2", small ? "justify-center" : "mt-4")}>
        {!small && (
          <Link
            href={SPACES.href}
            aria-current={isAt(path, SPACES) ? "page" : undefined}
            className={cn("cursor-default rounded-md px-2 text-meta font-medium hover:text-ink", isAt(path, SPACES) ? "text-ink" : "text-muted")}
          >
            Spaces
          </Link>
        )}
        <button
          type="button"
          onClick={() => run("new-space")}
          aria-label="New AI space"
          title="New AI space…"
          className={cn("flex size-7 items-center justify-center rounded-md text-muted hover:bg-panel hover:text-ink", !small && "ml-auto")}
        >
          <Plus className="size-4" aria-hidden />
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-2">
        <Suspense>
          <SpaceItems data={data} small={small} />
        </Suspense>
      </div>
      <ul className="p-2">
        <NavItem place={SETTINGS} small={small} />
      </ul>
    </nav>
  );
}
