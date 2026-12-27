import coreWebVitals from "eslint-config-next/core-web-vitals";
import typescript from "eslint-config-next/typescript";

const config = [
  ...coreWebVitals,
  ...typescript,
  { ignores: [".next/**", ".next-compare/**", "design/**", "src/lib/api/generated/**", "playwright-report/**", "test-results/**", "next-env.d.ts"] },
  {
    rules: {
      "react/no-danger": "error",
      "no-console": ["error", { allow: ["error"] }],
      "@typescript-eslint/no-unused-vars": ["error", { argsIgnorePattern: "^_" }],
    },
  },
  {
    // Three.js objects are meant to be changed in place, once per frame, without React.
    files: ["src/scene/**"],
    rules: { "react-hooks/immutability": "off" },
  },
  {
    // Playwright calls its own function `use`, and the test against the real backend reports times.
    files: ["tests/e2e/**", "tests/compare/**"],
    rules: { "react-hooks/rules-of-hooks": "off", "no-console": "off" },
  },
];
export default config;
