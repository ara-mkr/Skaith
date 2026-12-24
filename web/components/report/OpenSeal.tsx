"use client";

import { useState } from "react";
import { useToast } from "@/components/ToastProvider";
import { Button, Dialog, ErrorNote } from "@/components/ui";
import { post, type Report } from "@/lib/api";
import { day } from "@/lib/format";

export function OpenSeal({ report, onClose, onOpened }: { report: Report; onClose: () => void; onOpened: (r: Report) => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function open() {
    setBusy(true);
    setError("");
    try {
      const next = await post<Report>(`/research/runs/${report.id}/holdout`);
      onOpened(next);
      toast(next.holdout?.passed ? "good" : "bad", next.holdout?.passed ? "Passed on unseen data" : "Failed on unseen data", next.holdout?.summary);
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not open the sealed data");
      setBusy(false);
    }
  }
  return (
    <Dialog title="Open the sealed data?" onClose={onClose}>
      <p className="text-soft">
        Everything since {day(report.holdout_start)} has been kept out of this strategy&apos;s research. Opening it is the fairest
        test available, and it only works once. After that this exact strategy can never be tested on unseen data again.
      </p>
      <p className="mt-3 text-soft">
        {report.checks.every((c) => c.passed)
          ? "It passes every research check, so this is the right time."
          : `It still fails ${report.checks.filter((c) => !c.passed).length} research checks. Consider improving it first.`}
      </p>
      <div className="mt-3">
        <ErrorNote>{error}</ErrorNote>
      </div>
      <div className="mt-5 flex justify-end gap-2">
        <Button look="quiet" onClick={onClose}>
          Keep it sealed
        </Button>
        <Button look="seal" busy={busy} onClick={open}>
          Open sealed data
        </Button>
      </div>
    </Dialog>
  );
}
