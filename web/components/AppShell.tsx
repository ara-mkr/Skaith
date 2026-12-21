"use client";

import { useCallback, useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { Sidebar } from "@/components/Sidebar";
import { TopBar } from "@/components/TopBar";
import { CommandPalette } from "@/components/CommandPalette";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [paletteOpen, setPaletteOpen] = useState(false);

  const openPalette = useCallback(() => setPaletteOpen(true), []);
  const closePalette = useCallback(() => setPaletteOpen(false), []);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((prev) => !prev);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const isFullBleed = pathname.startsWith("/chart");

  return (
    <div className="flex h-[100dvh] w-full flex-col overflow-hidden bg-[#131722] text-[#D1D4DC]">
      <TopBar onOpenPalette={openPalette} />
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <Sidebar />
        <main
          id="main-content"
          className={
            isFullBleed
              ? "min-w-0 flex-1 overflow-hidden bg-[#131722]"
              : "min-w-0 flex-1 overflow-y-auto overflow-x-hidden bg-[#131722]"
          }
        >
          {children}
        </main>
      </div>
      {paletteOpen && <CommandPalette onClose={closePalette} />}
    </div>
  );
}
