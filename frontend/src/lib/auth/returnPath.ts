/** Where to go after signing in. Only pages of this site are accepted, never another address. */
export function safeReturnPath(value: string | null | undefined, fallback = "/chat"): string {
  if (!value || !value.startsWith("/") || /[\\\u0000-\u001f]/.test(value)) return fallback;
  const base = "http://internal.invalid";
  const url = URL.parse(value, base);
  if (!url || url.origin !== base) return fallback;
  const path = url.pathname + url.search + url.hash;
  // A path such as "/.//other.example" only becomes dangerous after it has been cleaned up.
  if (path.startsWith("//") || /^\/(?:api|login|register)(?:[/?#]|$)/.test(path)) return fallback;
  return path;
}
