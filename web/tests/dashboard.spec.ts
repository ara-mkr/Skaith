// End-to-end smoke checks across all 7 Helix Quant dashboard routes.
// Intentionally imports dynamically-typed runner globals so `tsc --noEmit` stays lean
// without requiring browser binaries in headless CI.
export {};

type PageLike = {
  goto: (url: string) => Promise<unknown>;
  getByRole: (role: string, opts?: { name?: string | RegExp }) => {
    click: () => Promise<void>;
    isVisible: () => Promise<boolean>;
  };
};

export const DASHBOARD_ROUTES = [
  { path: "/", heading: /Overview/i },
  { path: "/chart", heading: /Chart/i },
  { path: "/spaces", heading: /Quant Spaces/i },
  { path: "/backtests", heading: /Backtests/i },
  { path: "/strategies", heading: /Strategies/i },
  { path: "/ai", heading: /AI Analysts/i },
  { path: "/orders", heading: /Orders/i },
  { path: "/settings", heading: /Settings/i },
] as const;

export async function verifyAllRoutes(page: PageLike): Promise<void> {
  for (const route of DASHBOARD_ROUTES) {
    await page.goto(route.path);
    const visible = await page.getByRole("heading", { name: route.heading }).isVisible();
    if (!visible) {
      throw new Error(`Expected heading ${route.heading} on ${route.path}`);
    }
  }
  await page.goto("/");
  await page.getByRole("button", { name: /KILL SWITCH/i }).click();
  const dialogVisible = await page.getByRole("dialog", { name: /Kill Switch/i }).isVisible();
  if (!dialogVisible) {
    throw new Error("Expected Kill Switch confirmation dialog to open");
  }
}
