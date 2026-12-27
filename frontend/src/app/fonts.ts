import localFont from "next/font/local";

// Every file is served from our own origin. `unicode-range` makes the browser download the
// Arabic, Urdu and Devanagari files only when a page really contains those letters.
// Next.js reads these settings while building, so every value has to be written out in place.

export const grotesk = localFont({
  src: "../styles/fonts/schibsted-grotesk-latin-wght-normal.woff2",
  weight: "400 900",
  variable: "--font-grotesk",
  display: "swap",
  preload: true,
  adjustFontFallback: "Arial",
});

export const groteskExt = localFont({
  src: "../styles/fonts/schibsted-grotesk-latin-ext-wght-normal.woff2",
  weight: "400 900",
  variable: "--font-grotesk-ext",
  display: "swap",
  preload: false,
  adjustFontFallback: false,
  declarations: [{ prop: "unicode-range", value: "U+100-130, U+132-148, U+14A-151, U+154-17F, U+18F, U+192, U+1CD-1DC, U+218-21B, U+259, U+2BC, U+2BE-2BF, U+2C7, U+304, U+323, U+1E0C-1E0F, U+1E20-1E25, U+1E2A-1E2B, U+1E36-1E37, U+1E40-1E47, U+1E5A-1E5B, U+1E60-1E63, U+1E6C-1E6F, U+1E80-1E85, U+1E8E-1E8F, U+1E92-1E97, U+1EF2-1EF9" }],
});

export const amiri = localFont({
  src: "../styles/fonts/amiri-arabic-400-normal.woff2",
  weight: "400",
  variable: "--font-amiri",
  display: "swap",
  preload: false,
  adjustFontFallback: false,
  declarations: [{ prop: "unicode-range", value: "U+600-6FF, U+750-77F, U+870-88E, U+890-891, U+897-8FF, U+200C-200F, U+FB50-FDFF, U+FE70-FEFC" }],
});

export const nastaliq = localFont({
  src: "../styles/fonts/noto-nastaliq-urdu-arabic-wght-normal.woff2",
  weight: "400 700",
  variable: "--font-nastaliq",
  display: "swap",
  preload: false,
  adjustFontFallback: false,
  declarations: [{ prop: "unicode-range", value: "U+600-6FF, U+750-77F, U+870-88E, U+890-891, U+897-8FF, U+200C-200F, U+FB50-FDFF, U+FE70-FEFC" }],
});

export const devanagari = localFont({
  src: "../styles/fonts/tiro-devanagari-hindi-devanagari-400-normal.woff2",
  weight: "400",
  variable: "--font-devanagari",
  display: "swap",
  preload: false,
  adjustFontFallback: false,
  declarations: [{ prop: "unicode-range", value: "U+900-97F, U+20B9, U+25CC, U+A830-A839, U+A8E0-A8FF" }],
});

export const fontVariables = [grotesk, groteskExt, amiri, nastaliq, devanagari]
  .map((font) => font.variable)
  .join(" ");
