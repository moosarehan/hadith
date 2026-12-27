import "server-only";

import * as z from "zod";

const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]"]);

const httpUrl = z.string().refine((value) => /^https?:$/.test(URL.parse(value)?.protocol ?? ""), "must be an http or https address");

const schema = z.object({
  API_BASE_URL: httpUrl.transform((value) => value.replace(/\/+$/, "")),
  APP_ORIGIN: httpUrl
    .refine((value) => URL.parse(value)?.origin === value, "must be only the origin, such as http://localhost:5173, with no path or final slash"),
});

export type ServerEnv = z.infer<typeof schema>;

export function readEnv(source: Record<string, string | undefined>, production: boolean): ServerEnv {
  for (const name of ["API_BASE_URL", "APP_ORIGIN"]) {
    if (source[`NEXT_PUBLIC_${name}`] !== undefined) {
      throw new Error(`NEXT_PUBLIC_${name} would be sent to every browser. Use ${name} instead.`);
    }
  }
  const result = schema.safeParse(source);
  if (!result.success) {
    const problems = result.error.issues.map((issue) => `${issue.path.join(".")}: ${issue.message}`);
    throw new Error(`Check your environment settings. ${problems.join("; ")}`);
  }
  const origin = new URL(result.data.APP_ORIGIN);
  if (production && origin.protocol !== "https:" && !LOCAL_HOSTS.has(origin.hostname)) {
    throw new Error("APP_ORIGIN must use https in production, because the sign-in cookies are only sent over https.");
  }
  return result.data;
}

let cached: ServerEnv | undefined;
export const env = (): ServerEnv => (cached ??= readEnv(process.env, process.env.NODE_ENV === "production"));
