"use client";

import { createContext } from "react";

/** The part of the toolbar that belongs to the screen on show. `Page` draws its title and actions into it. */
export const ToolbarContext = createContext<HTMLElement | null>(null);
