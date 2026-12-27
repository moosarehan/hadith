import { defineConfig, devices } from "@playwright/test";

import type { TestOptions } from "./tests/e2e/setup.ts";

/**
 * Tests the production build (`pnpm build` first) in the installed Chrome, against the stand-in
 * backend. The ports differ from the usual ones, so a running development server is not in the way.
 */
const SITE = 5183;
const BACKEND = 8098;
const origin = `http://localhost:${SITE}`;
const everywhere = /(journey|pages)\.spec\.ts/;
const scene = /scene\.spec\.ts/;
const desktop = { viewport: { width: 1440, height: 900 } };
const phone = { ...devices["Pixel 7"], defaultBrowserType: undefined };

export default defineConfig<TestOptions>({
  testDir: "tests/e2e",
  testIgnore: "**/real/**",
  fullyParallel: true,
  workers: 2,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [["list"]],
  use: {
    baseURL: origin,
    channel: "chrome",
    trace: "retain-on-failure",
    launchOptions: { args: ["--enable-gpu", "--ignore-gpu-blocklist"] },
  },
  projects: [
    { name: "desktop-en", use: { ...desktop, language: "en" }, testIgnore: [scene, "**/real/**"] },
    { name: "desktop-ur", use: { ...desktop, language: "ur" }, testMatch: everywhere },
    { name: "mobile-en", use: { ...phone, language: "en" }, testMatch: everywhere },
    { name: "mobile-ur", use: { ...phone, language: "ur" }, testMatch: everywhere },
    // The 3D tests count drawn frames, so nothing else may run beside them.
    { name: "scene-desktop", use: { ...desktop, language: "en" }, testMatch: scene, dependencies: ["desktop-en", "desktop-ur", "mobile-en", "mobile-ur"] },
    { name: "scene-mobile", use: { ...phone, language: "en" }, testMatch: scene, dependencies: ["scene-desktop"] },
  ],
  webServer: [
    {
      command: "node tests/fixtures/serve.ts",
      env: { MOCK_PORT: String(BACKEND), MOCK_STEP_MS: "60" },
      url: `http://127.0.0.1:${BACKEND}/ready`,
      reuseExistingServer: true,
    },
    {
      command: `node node_modules/next/dist/bin/next start -p ${SITE}`,
      env: { API_BASE_URL: `http://127.0.0.1:${BACKEND}/api/v1`, APP_ORIGIN: origin },
      url: `${origin}/icon.svg`,
      reuseExistingServer: true,
      timeout: 60_000,
    },
  ],
});
