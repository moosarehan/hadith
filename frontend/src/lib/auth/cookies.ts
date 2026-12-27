/** Cookie names and settings. In production the browser enforces the `__Host-` rules on them. */
const production = process.env.NODE_ENV === "production";
const prefix = production ? "__Host-" : "";

export const ACCESS_COOKIE = `${prefix}hl_access`;
export const REFRESH_COOKIE = `${prefix}hl_refresh`;

/** The backend keeps refresh tokens for 14 days. */
export const REFRESH_MAX_AGE = 14 * 24 * 60 * 60;

export const cookieOptions = (maxAge: number) =>
  ({ httpOnly: true, sameSite: "lax", path: "/", secure: production, maxAge }) as const;
