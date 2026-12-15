import { defineConfig, devices } from "@playwright/test";

/**
 * E2E runs against a LOCAL backend only (docker compose up api mailpit). The Vite dev server
 * proxies /api to it. Never point this at the live demo: the journey registers and deletes users.
 */
const channel = process.env.PW_CHANNEL; // e.g. "msedge" locally; unset uses bundled Chromium

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  timeout: 90_000,
  use: {
    baseURL: "http://127.0.0.1:5173",
    trace: "off",
    screenshot: "only-on-failure",
    ...(channel ? { channel } : {}),
  },
  projects: [
    {
      name: "desktop",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } },
    },
  ],
  webServer: {
    command: "npm run dev -- --host 127.0.0.1",
    url: "http://127.0.0.1:5173",
    reuseExistingServer: true,
    timeout: 60_000,
  },
});
