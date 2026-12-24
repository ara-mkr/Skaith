"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";
import { useToast } from "@/components/ToastProvider";
import { Ago, Dialog, ErrorNote } from "@/components/ui";
import { post, type Notice, type NotifyPrefs } from "@/lib/api";
import { cn, veiled } from "@/lib/format";
import { useApi } from "@/lib/hooks";

export function Notices({ onClose }: { onClose: () => void }) {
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
                    {veiled(n.title)}
                  </Link>
                ) : (
                  veiled(n.title)
                )}
              </span>
              <Ago at={n.at} className="shrink-0 text-body text-muted" />
            </div>
            {n.body && <p className="text-body text-soft">{veiled(n.body)}</p>}
          </li>
        ))}
      </ul>
    </Dialog>
  );
}

/** Pops up notices that arrive while the app is open, here and as system notifications. */
export function useLiveNotices(unread: number | undefined) {
  const toast = useToast();
  const seen = useRef<Set<string> | null>(null);
  const { data } = useApi<{ notices: Notice[]; preferences: NotifyPrefs }>("/notifications", 15_000);
  const sound = useRef(false);
  useEffect(() => {
    if (!data) return;
    sound.current = data.preferences.sound;
    if (seen.current === null) {
      seen.current = new Set(data.notices.map((n) => n.id));
      return;
    }
    for (const n of [...data.notices].reverse()) {
      if (seen.current.has(n.id)) continue;
      seen.current.add(n.id);
      toast(n.kind === "gain" ? "good" : n.kind === "loss" || n.kind === "halt" ? "bad" : "info", veiled(n.title), veiled(n.body), { stay: n.kind === "halt" });
      if (typeof Notification !== "undefined" && Notification.permission === "granted" && document.hidden)
        new Notification(veiled(n.title), { body: veiled(n.body), silent: !sound.current });
    }
  }, [data, unread, toast]);
}
