/**
 * The API does not say which language an answer is in, but Urdu needs Nastaliq and Arabic needs
 * Naskh. Letters used by Urdu and not by Arabic settle it.
 */
const URDU_ONLY = /[\u0679\u067E\u0686\u0688\u0691\u0698\u06A9\u06AF\u06BA\u06BE\u06C1\u06C3\u06CC\u06D2\u06D3]/;
const ARABIC_SCRIPT = /[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFC]/g;
const DEVANAGARI = /[\u0900-\u097F]/g;
const LATIN = /[A-Za-z\u00C0-\u024F\u1E00-\u1EFF]/g;

export type TextLanguage = "ar" | "ur" | "hi" | "en";

export function detectLanguage(text: string): TextLanguage {
  const count = (pattern: RegExp) => text.match(pattern)?.length ?? 0;
  const arabic = count(ARABIC_SCRIPT);
  const hindi = count(DEVANAGARI);
  const latin = count(LATIN);
  if (hindi > arabic && hindi > latin) return "hi";
  if (arabic === 0 || latin > arabic) return "en";
  return URDU_ONLY.test(text) ? "ur" : "ar";
}
