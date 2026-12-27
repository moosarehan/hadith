import { defineConfig } from "@playwright/test";

import type { TestOptions } from "./tests/e2e/setup.ts";

/**
 * The main journey against the real backend. Start the backend on port 8000 and the site with
 * `pnpm start` first. It asks real questions, which use the language model's quota.
 */
export default defineConfig<TestOptions>({
  testDir: "tests/e2e/real",
  // Two people at once stay within the language model's limit of calls per minute.
  workers: 2,
  fullyParallel: true,
  timeout: 20 * 60_000,
  expect: { timeout: 20_000 },
  reporter: [["list"]],
  use: { baseURL: "http://localhost:5173", channel: "chrome", viewport: { width: 1440, height: 900 }, trace: "retain-on-failure" },
});
