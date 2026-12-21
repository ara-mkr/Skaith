"use client";

import { useEffect, useState } from "react";
import { Download } from "lucide-react";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

export function InstallAppButton() {
  const [deferred, setDeferred] = useState<BeforeInstallPromptEvent | null>(null);
  const [installed, setInstalled] = useState(false);

  useEffect(() => {
    const onPrompt = (e: Event) => {
      e.preventDefault();
      setDeferred(e as BeforeInstallPromptEvent);
    };
    const onInstalled = () => {
      setInstalled(true);
      setDeferred(null);
    };
    window.addEventListener("beforeinstallprompt", onPrompt);
    window.addEventListener("appinstalled", onInstalled);
    return () => {
      window.removeEventListener("beforeinstallprompt", onPrompt);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);

  async function handleInstall() {
    if (!deferred) return;
    await deferred.prompt();
    const choice = await deferred.userChoice;
    if (choice.outcome === "accepted") {
      setInstalled(true);
      setDeferred(null);
    }
  }

  if (installed) {
    return (
      <span className="font-mono text-[11px] text-[#089981]">
        App installed on this device.
      </span>
    );
  }

  if (deferred) {
    return (
      <button
        type="button"
        onClick={() => void handleInstall()}
        className="hx-btn inline-flex h-8 items-center gap-1.5 rounded bg-[#2962FF] px-3 text-[12px] font-medium text-white hover:bg-[#1E53E5]"
      >
        <Download className="h-3.5 w-3.5" aria-hidden="true" />
        <span>Install Desktop App</span>
      </button>
    );
  }

  return (
    <span className="text-[11px] text-[#787B86]">
      In Chrome/Edge click the install icon in the address bar, or run{" "}
      <code className="font-mono text-[#D1D4DC]">desktop/launch-macos.command</code> /{" "}
      <code className="font-mono text-[#D1D4DC]">launch-windows.bat</code>.
    </span>
  );
}
