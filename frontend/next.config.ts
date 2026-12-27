import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin("./src/lib/i18n/request.ts");

const config: NextConfig = {
  poweredByHeader: false,
  // The build that is compared with the prototype has extra switches, so it never replaces the real one.
  distDir: process.env.NEXT_PUBLIC_TEST_HOOKS === "1" ? ".next-compare" : ".next",
  // Development builds everything twice in strict mode. The comparison needs each volume built once.
  reactStrictMode: process.env.NEXT_PUBLIC_TEST_HOOKS !== "1",
  // Pages that only exist for the comparison end in `.compare.tsx`. A normal build does not know them.
  pageExtensions: process.env.NEXT_PUBLIC_TEST_HOOKS === "1" ? ["compare.tsx", "tsx", "ts"] : ["tsx", "ts"],
  // `pnpm typecheck` covers the files of the comparison, so its build does not check them again.
  typescript: { ignoreBuildErrors: process.env.NEXT_PUBLIC_TEST_HOOKS === "1" },
  agentRules: false,
  // The badge would cover buttons. Errors are still shown.
  devIndicators: false,
  experimental: { agentUpgrade: false },
  // The Content-Security-Policy needs a new nonce per request, so it is set in src/proxy.ts.
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
          { key: "X-Frame-Options", value: "DENY" },
        ],
      },
    ];
  },
};

export default withNextIntl(config);
