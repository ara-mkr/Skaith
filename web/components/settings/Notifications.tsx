"use client";

import { useEffect, useState } from "react";
import { Section, SettingRow, Switch, inputBase } from "@/components/ui";
import type { AppSettings, NotifyPrefs } from "@/lib/api";
import { cn } from "@/lib/format";
import type { Save } from "./save";

export function Notifications({ data, save }: { data: AppSettings; save: Save }) {
  const prefs = data.notify;
  // The page is built ahead of time, so this is known only once it runs.
  const [mac, setMac] = useState(false);
  useEffect(() => setMac(/SkaithMac/.test(navigator.userAgent)), []);
  const [step, setStep] = useState(String(prefs.move_step * 100));
  const set = (p: Partial<NotifyPrefs>) => void save("/settings/notifications", { ...prefs, ...p }, "Notifications saved");
  return (
    <Section title="Notifications" note="You are always notified when a space stops at its limit.">
      <div className="border-t border-line">
        <SettingRow name="Gains and losses">
          <Switch label="Gains and losses" on={prefs.moves} onChange={(moves) => set({ moves })} />
        </SettingRow>
        {prefs.moves && (
          <SettingRow name="Each time a space moves by">
            <span className="flex items-center gap-2">
              <input
                type="number"
                aria-label="Percent move"
                min={0.5}
                max={50}
                step={0.5}
                className={cn(inputBase, "w-20 text-right")}
                value={step}
                onChange={(e) => setStep(e.target.value)}
                onBlur={() => {
                  const next = Math.min(50, Math.max(0.5, Number(step) || 2));
                  setStep(String(next));
                  if (next / 100 !== prefs.move_step) set({ move_step: next / 100 });
                }}
              />
              %
            </span>
          </SettingRow>
        )}
        <SettingRow name="A summary after the market closes">
          <Switch label="A summary after the market closes" on={prefs.daily} onChange={(daily) => set({ daily })} />
        </SettingRow>
        <SettingRow name="Every single trade">
          <Switch label="Every single trade" on={prefs.trades} onChange={(trades) => set({ trades })} />
        </SettingRow>
        <SettingRow name="Play a sound">
          <Switch label="Play a sound" on={prefs.sound} onChange={(sound) => set({ sound })} />
        </SettingRow>
        {mac && (
          <SettingRow name="Show in the menu bar" note="Today's change in percent, and a way to stop trading">
            <Switch label="Show in the menu bar" on={prefs.menu_bar} onChange={(menu_bar) => set({ menu_bar })} />
          </SettingRow>
        )}
      </div>
    </Section>
  );
}
