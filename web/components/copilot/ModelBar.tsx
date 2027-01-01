"use client";

import { useRouter } from "next/navigation";
import { Plus, X } from "lucide-react";
import { useToast } from "@/components/ToastProvider";
import { ModelLogo } from "@/components/ModelLogo";
import { Menu, type MenuItem } from "@/components/ui/menu";
import { put, type AIStatus, type ModelRef } from "@/lib/api";
import { REFRESH_EVENT } from "@/lib/commands";
import { logoOf, modelName, modelOptions, same } from "@/lib/models";

/** Which model answers, and the second one it can be combined with. The choice holds for the whole app. */
export function ModelBar({ ai, onChange }: { ai: AIStatus; onChange: () => void }) {
  const toast = useToast();
  const router = useRouter();
  const options = modelOptions(ai);
  const { provider, model, partner } = ai.preference;
  const auto = provider === "auto";
  const lead: ModelRef | null = auto ? null : { provider, model };

  async function save(next: ModelRef | null, second: ModelRef | null) {
    try {
      await put("/settings/ai", { provider: next?.provider ?? "auto", model: next?.model ?? "", partner: second });
      onChange();
      window.dispatchEvent(new Event(REFRESH_EVENT));
    } catch (e) {
      toast("bad", "The model was not changed", e instanceof Error ? e.message : undefined);
    }
  }

  const connect: MenuItem = { label: "Connect more models…", group: " ", onSelect: () => router.push("/settings?pane=models") };
  // "Best one connected" says which one that is right now.
  const now = ai.active.provider === "builtin" ? "Built-in rules" : ai.active.model.split(" + ")[0];
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-1">
      <Menu
        label="Model that answers"
        icon={<ModelLogo of={lead ? logoOf(lead.provider, lead.model) : logoOf(ai.active.provider, now)} />}
        text={lead ? modelName(lead, options) : `Auto: ${now}`}
        items={[
          { label: "Auto, the best one connected", checked: auto, onSelect: () => void save(null, partner) },
          ...options.map((o) => ({ label: o.name, icon: <ModelLogo of={logoOf(o.ref.provider, o.ref.model)} />, group: o.group, checked: same(lead, o.ref), onSelect: () => void save(o.ref, same(partner, o.ref) ? null : partner) })),
          connect,
        ]}
      />
      {partner ? (
        <span className="flex items-center rounded-md bg-raised pl-2">
          <Plus className="size-3 text-muted" aria-hidden />
          <span className="flex items-center gap-1.5 px-1.5 font-medium">
            <ModelLogo of={logoOf(partner.provider, partner.model)} />
            {modelName(partner, options)}</span>
          <button type="button" aria-label={`Stop combining with ${modelName(partner, options)}`} title="Use one model" onClick={() => void save(lead, null)} className="flex size-7 items-center justify-center rounded-md text-muted hover:text-ink">
            <X className="size-3.5" aria-hidden />
          </button>
        </span>
      ) : (
        <Menu
          label="Combine with a second model"
          text="Combine"
          items={[...options.filter((o) => !same(o.ref, lead)).map((o) => ({ label: o.name, icon: <ModelLogo of={logoOf(o.ref.provider, o.ref.model)} />, group: o.group, onSelect: () => void save(lead, o.ref) })), connect]}
        />
      )}
    </div>
  );
}
