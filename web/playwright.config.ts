// Playwright configuration for Phase 8 E2E dashboard checks.
// Run via: npx @playwright/test test (after installing Chromium).
const config = {
  testDir: "./tests",
  timeout: 30_000,
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL ?? "http://127.0.0.1:3000",
    headless: true,
  },
};

export default config;
