"use client";

import { Select } from "./select";
import { Tabs } from "./tabs";

/*
 * The toolbar shares its row with the sidebar, so its room is not the window's width. These two follow the header itself,
 * which is the container named `bar` in AppShell.
 */

/** Tabs for a screen's toolbar. They become one menu when the toolbar is too narrow to show them side by side. */
export function Views<T extends string>(props: { value: T; options: { id: T; label: string }[]; onChange: (id: T) => void; label: string }) {
  return (
    <>
      <div className="flex shrink-0 @max-[800px]/bar:hidden">
        <Tabs {...props} />
      </div>
      <div className="hidden shrink-0 @max-[800px]/bar:flex">
        <Select {...props} className="h-7 px-2" />
      </div>
    </>
  );
}

/** A toolbar button's words, down to the first when there is no room. Give the button the whole label for screen readers. */
export function ActionLabel({ verb, rest, more }: { verb: string; rest: string; more?: boolean }) {
  return (
    <span>
      {verb}
      <span className="hidden @min-[1030px]/bar:inline"> {rest}</span>
      {more && "…"}
    </span>
  );
}
