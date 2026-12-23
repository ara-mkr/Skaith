"use client";

import { useEffect } from "react";
import { hideMoney } from "@/lib/format";
import { useLayout } from "@/lib/layout";

/** How the app looks, chosen in Settings and kept on this computer. `globals.css` holds what each choice does. */
export type Density = "compact" | "default" | "comfortable";
export type Colours = "green-red" | "blue-orange";

export function useLook() {
  const [density, setDensity] = useLayout<string>("look.density", "default");
  const [colours, setColours] = useLayout<string>("look.colours", "green-red");
  const [still, setStill] = useLayout<boolean>("look.still", false);
  const [hidden, setHidden] = useLayout<boolean>("look.hidden", false);
  return { hidden, setHidden, density: density as Density, setDensity, colours: colours as Colours, setColours, still, setStill };
}

/** Puts the choices on the page. Used once, by the frame, which draws everything again when balances are hidden or shown. */
export function useApplyLook() {
  const { density, colours, still, hidden } = useLook();
  hideMoney(hidden);
  useEffect(() => {
    const root = document.documentElement.dataset;
    root.density = density;
    root.colours = colours;
    root.motion = still ? "none" : "";
  }, [density, colours, still]);
  return hidden;
}
