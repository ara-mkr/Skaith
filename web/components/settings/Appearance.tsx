"use client";

import { Section, SettingRow, Switch, Tabs } from "@/components/ui";
import { useLook } from "@/lib/look";

export function Appearance() {
  const look = useLook();
  return (
    <Section title="Appearance">
      <div className="border-t border-line">
        <SettingRow name="Table rows">
          <Tabs
            label="Table rows"
            value={look.density}
            options={[
              { id: "compact", label: "Compact" },
              { id: "default", label: "Default" },
              { id: "comfortable", label: "Comfortable" },
            ]}
            onChange={look.setDensity}
          />
        </SettingRow>
        <SettingRow
          name="Gains and losses"
          note={
            <>
              Looks like <span className="text-up">+1.2%</span> and <span className="text-down">−0.8%</span>
            </>
          }
        >
          <Tabs
            label="Gains and losses"
            value={look.colours}
            options={[
              { id: "green-red", label: "Green and red" },
              { id: "blue-orange", label: "Blue and orange" },
            ]}
            onChange={look.setColours}
          />
        </SettingRow>
        <SettingRow name="Hide balances" note="Shows dots in place of your money, for sharing the screen">
          <Switch label="Hide balances" on={look.hidden} onChange={look.setHidden} />
        </SettingRow>
        <SettingRow name="Reduce motion" note="Always on when your computer asks for it">
          <Switch label="Reduce motion" on={look.still} onChange={look.setStill} />
        </SettingRow>
      </div>
    </Section>
  );
}
