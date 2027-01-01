"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Appearance } from "@/components/settings/Appearance";
import { Broker } from "@/components/settings/Broker";
import { Coach } from "@/components/settings/Coach";
import { About, Data } from "@/components/settings/Data";
import { Limits } from "@/components/settings/Limits";
import { Models } from "@/components/settings/Models";
import { Notifications } from "@/components/settings/Notifications";
import { Phone } from "@/components/settings/Phone";
import { Security } from "@/components/settings/Security";
import { Sources } from "@/components/settings/Sources";
import type { Save } from "@/components/settings/save";
import { useToast } from "@/components/ToastProvider";
import { ErrorNote, Loading, Page } from "@/components/ui";
import { put, type AppSettings } from "@/lib/api";
import { cn } from "@/lib/format";
import { useApi } from "@/lib/hooks";

const PANES = [
  { id: "models", label: "Models" },
  { id: "coach", label: "Coach" },
  { id: "broker", label: "Broker" },
  { id: "sources", label: "News sources" },
  { id: "limits", label: "Limits" },
  { id: "notifications", label: "Notifications" },
  { id: "phone", label: "Phone" },
  { id: "appearance", label: "Appearance" },
  { id: "security", label: "Security" },
  { id: "data", label: "Data" },
  { id: "about", label: "About" },
] as const;

function Settings() {
  const toast = useToast();
  const asked = useSearchParams().get("pane");
  const pane = PANES.find((p) => p.id === asked)?.id ?? "models";
  const { data, error, reload } = useApi<AppSettings>("/settings");
  const [problem, setProblem] = useState({ pane: "", text: "" });

  const save: Save = async (path, body, done) => {
    setProblem({ pane: "", text: "" });
    try {
      await put(path, body);
      await reload();
      if (done) toast("good", done);
      return true;
    } catch (e) {
      const text = e instanceof Error ? e.message : "Could not save";
      setProblem({ pane, text });
      toast("bad", "Not saved", text);
      return false;
    }
  };

  return (
    <Page title="Settings" flush>
      <div className="flex h-full min-h-0">
        <nav aria-label="Settings" className="w-44 shrink-0 space-y-px overflow-y-auto border-r border-line p-2">
          {PANES.map((p) => (
            <Link
              key={p.id}
              href={`/settings?pane=${p.id}`}
              replace
              scroll={false}
              data-row
              aria-current={p.id === pane ? "page" : undefined}
              className={cn("flex h-7 cursor-default items-center rounded-md px-2", p.id === pane ? "bg-raised font-medium text-ink" : "text-soft hover:bg-raised hover:text-ink")}
            >
              {p.label}
            </Link>
          ))}
        </nav>
        <div className="min-w-0 flex-1 overflow-y-auto px-6 py-5">
          <div className="max-w-[640px]">
            {error && (
              <div className="mb-5">
                <ErrorNote retry={reload}>{error}</ErrorNote>
              </div>
            )}
            {problem.pane === pane && (
              <div className="mb-5">
                <ErrorNote>{problem.text}</ErrorNote>
              </div>
            )}
            {pane === "appearance" ? (
              <Appearance />
            ) : pane === "phone" ? (
              <Phone />
            ) : pane === "sources" ? (
              <Sources />
            ) : pane === "about" ? (
              <About />
            ) : !data ? (
              !error && <Loading />
            ) : pane === "models" ? (
              <Models data={data} save={save} />
            ) : pane === "coach" ? (
              <Coach data={data} save={save} />
            ) : pane === "broker" ? (
              <Broker data={data} save={save} reload={reload} />
            ) : pane === "limits" ? (
              <Limits data={data} save={save} />
            ) : pane === "notifications" ? (
              <Notifications data={data} save={save} />
            ) : pane === "security" ? (
              <Security data={data} save={save} />
            ) : (
              <Data data={data} />
            )}
          </div>
        </div>
      </div>
    </Page>
  );
}

export default function SettingsPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Settings />
    </Suspense>
  );
}
