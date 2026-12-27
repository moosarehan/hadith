import react from "@vitejs/plugin-react";
import path from "node:path";
import { defineConfig } from "vitest/config";

const alias = {
  "@": path.resolve(import.meta.dirname, "src"),
  "@tests": path.resolve(import.meta.dirname, "tests"),
  "@messages": path.resolve(import.meta.dirname, "messages"),
  // Next.js marks server files with this package. Tests run them directly.
  "server-only": path.resolve(import.meta.dirname, "tests/fixtures/empty.ts"),
};

const shared = { globals: true, restoreMocks: true };

export default defineConfig({
  plugins: [react()],
  resolve: { alias },
  test: {
    maxWorkers: 3,
    projects: [
      {
        extends: true,
        test: { ...shared, name: "page", testTimeout: 20_000, environment: "jsdom", setupFiles: ["./tests/setup.ts"], include: ["tests/unit/**/*.test.tsx"] },
      },
      // Plain logic and the server layer. No page is needed, so these start much faster.
      { extends: true, test: { ...shared, name: "logic", environment: "node", include: ["tests/unit/**/*.test.ts"] } },
    ],
  },
});
