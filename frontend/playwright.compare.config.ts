import { defineConfig } from "@playwright/test";

/**
 * Compares the site with design/prototype, picture by picture. It needs a build with the switches for
 * tests: `NEXT_PUBLIC_TEST_HOOKS=1 pnpm build`, which goes to `.next-compare`. Both sides draw 3D, so
 * only one test runs at a time.
 */
const origin = "http://localhost:5184";

export default defineConfig({
  testDir: "tests/compare",
  workers: 1,
  timeout: 480_000,
  reporter: [["list"]],
  outputDir: "test-results/compare",
  // Chrome smooths letters with or without coloured edges, depending on the layer they are drawn in.
  // Without coloured edges, both sides are always drawn the same way.
  use: { channel: "chrome", launchOptions: { args: ["--enable-gpu", "--ignore-gpu-blocklist", "--disable-lcd-text"] } },
  webServer: [
    { command: "npx --yes serve design/prototype -l 4321", url: "http://localhost:4321", reuseExistingServer: true, timeout: 60_000 },
    {
      command: "node node_modules/next/dist/bin/next start -p 5184",
      // The pages answer their own requests, so this backend is never called.
      env: { NEXT_PUBLIC_TEST_HOOKS: "1", API_BASE_URL: "http://127.0.0.1:8099/api/v1", APP_ORIGIN: origin },
      url: `${origin}/icon.svg`,
      reuseExistingServer: true,
      timeout: 60_000,
    },
  ],
});
