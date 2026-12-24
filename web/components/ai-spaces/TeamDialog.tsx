"use client";

import { useState } from "react";
import { ModelPicker } from "@/components/TeamPicker";
import { Button, Dialog, ErrorNote, Loading } from "@/components/ui";
import { put, type AiSpace, type AppSettings, type ModelRef } from "@/lib/api";
import { useApi } from "@/lib/hooks";

export function TeamDialog({ space, onClose, onDone }: { space: AiSpace; onClose: () => void; onDone: () => void }) {
  const { data } = useApi<AppSettings>("/settings");
  const [lead, setLead] = useState<ModelRef | null>(space.team_choice.lead);
  const [partner, setPartner] = useState<ModelRef | null>(space.team_choice.partner);
  const [error, setError] = useState("");
  return (
    <Dialog title="Change models" onClose={onClose}>
      {!data ? (
        <Loading />
      ) : (
        <div className="space-y-4">
          <ModelPicker label="Lead model" ai={data.ai} value={lead} empty="Same as the app" onChange={setLead} />
          <ModelPicker label="Second model" ai={data.ai} value={partner} empty="None" onChange={setPartner} />
          <ErrorNote>{error}</ErrorNote>
          <div className="flex justify-end gap-2">
            <Button look="quiet" onClick={onClose}>
              Cancel
            </Button>
            <Button
              look="primary"
              onClick={() =>
                put(`/missions/${space.id}/team`, { lead, partner })
                  .then(() => {
                    onDone();
                    onClose();
                  })
                  .catch((e: Error) => setError(e.message))
              }
            >
              Use from the next round
            </Button>
          </div>
        </div>
      )}
    </Dialog>
  );
}

