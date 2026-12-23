"use client";

import { useState } from "react";
import { useToast } from "@/components/ToastProvider";
import { Button, Dialog, ErrorNote } from "@/components/ui";
import { post } from "@/lib/api";

export function StopDialog({ halted, reason, onClose, onChange }: { halted: boolean; reason: string; onClose: () => void; onChange: () => void }) {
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
            <Button look="destroy" busy={busy === "halt"} onClick={() => run("halt")}>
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
