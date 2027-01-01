"use client";

import { useState } from "react";
import { Button, ErrorNote, Loading, Section, SettingRow, Switch } from "@/components/ui";
import { useToast } from "@/components/ToastProvider";
import { post, put, type PhonePage } from "@/lib/api";
import { useApi } from "@/lib/hooks";

/** The page a phone can open. It only shows figures, so there is nothing here about what it may do. */
export function Phone() {
  const toast = useToast();
  const { data, error, reload } = useApi<PhonePage>("/settings/phone");
  const [busy, setBusy] = useState(false);
  const change = async (call: Promise<PhonePage>, done: string) => {
    setBusy(true);
    try {
      const now = await call;
      if (now.problem) toast("bad", "The phone page did not start", now.problem);
      else toast("good", done);
    } catch (e) {
      toast("bad", "Not changed", e instanceof Error ? e.message : undefined);
    }
    await reload();
    setBusy(false);
  };
  if (!data) return error ? <ErrorNote retry={reload}>{error}</ErrorNote> : <Loading />;
  return (
    <>
      <Section title="Phone" note="See your spaces on your phone. The page can only look: it cannot trade, stop or change anything.">
        <div className="border-t border-line">
          <SettingRow name="Phone page" note="Open to phones on the same Wi-Fi that have your link">
            <Switch label="Phone page" on={data.on} onChange={(on) => void change(put<PhonePage>("/settings/phone", { on }), on ? "Phone page is on" : "Phone page is off")} />
          </SettingRow>
        </div>
      </Section>
      {data.problem && (
        <div className="mt-5">
          <ErrorNote>{data.problem}</ErrorNote>
        </div>
      )}
      {data.link && (
        <Section title="Connect">
          <div className="flex flex-wrap items-start gap-6">
            {/* Drawn by this computer's own engine from the link below. */}
            <div role="img" aria-label="QR code of the link" className="overflow-hidden rounded-md bg-white [&_svg]:block [&_svg]:size-48" dangerouslySetInnerHTML={{ __html: data.qr.replace(/<svg /, `<svg viewBox="0 0 ${size(data.qr)}" `) }} />
            <div className="min-w-60 flex-1">
              <ol className="list-decimal space-y-2 pl-4 text-soft marker:text-muted">
                <li>Scan the code with the phone&apos;s camera.</li>
                <li>In the browser&apos;s share menu, choose Add to Home Screen.</li>
              </ol>
              <p className="mt-4 text-muted">
                Anyone with the code can see your figures. On Wi-Fi you share, others could read them in transit too. Away from home, put both devices on a private
                network such as Tailscale and use this computer&apos;s name there.
              </p>
              <p className="mt-4 flex flex-wrap gap-2">
                <Button small onClick={() => void navigator.clipboard.writeText(data.link).then(() => toast("good", "Link copied"))}>
                  Copy link
                </Button>
                {data.by_address && (
                  <Button small look="quiet" title="Use this if the phone cannot find the computer by name" onClick={() => void navigator.clipboard.writeText(data.by_address).then(() => toast("good", "Link copied"))}>
                    Copy link by number
                  </Button>
                )}
                <Button small look="quiet" busy={busy} title="Phones with the old link stop working" onClick={() => void change(post<PhonePage>("/settings/phone/renew"), "New link made")}>
                  Make a new link
                </Button>
              </p>
            </div>
          </div>
        </Section>
      )}
    </>
  );
}

/** The drawing's own size, so it can be scaled. */
const size = (svg: string) => /width="(\d+)" height="(\d+)"/.exec(svg)?.slice(1).join(" ") ?? "200 200";
