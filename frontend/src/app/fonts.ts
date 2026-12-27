import { Amiri, Anek_Devanagari, Anek_Latin, Gentium_Book_Plus, Gulzar, Noto_Nastaliq_Urdu, Tiro_Devanagari_Hindi } from "next/font/google";

// Next.js downloads these files while building and serves them from our own address. The browser
// loads the Arabic, Urdu and Hindi files only when a page contains those letters.
// `adjustFontFallback` stays off: its stand-in would come before Amiri and draw the sign ﷺ, which
// Gentium and Anek do not have. The stacks are in design.css.

const gentium = Gentium_Book_Plus({ weight: ["400", "700"], subsets: ["latin", "latin-ext"], variable: "--font-gentium", display: "swap", adjustFontFallback: false });
const anek = Anek_Latin({ subsets: ["latin", "latin-ext"], variable: "--font-anek", display: "swap", adjustFontFallback: false });
const amiri = Amiri({ weight: "400", subsets: ["arabic"], variable: "--font-amiri", display: "swap", preload: false, adjustFontFallback: false });
const gulzar = Gulzar({ weight: "400", subsets: ["arabic"], variable: "--font-gulzar", display: "swap", preload: false, adjustFontFallback: false });
const nastaliq = Noto_Nastaliq_Urdu({ subsets: ["arabic"], variable: "--font-nastaliq", display: "swap", preload: false, adjustFontFallback: false });
const tiro = Tiro_Devanagari_Hindi({ weight: "400", subsets: ["devanagari"], variable: "--font-tiro", display: "swap", preload: false, adjustFontFallback: false });
const anekHindi = Anek_Devanagari({ subsets: ["devanagari"], variable: "--font-anek-hindi", display: "swap", preload: false, adjustFontFallback: false });

export const fontVariables = [gentium, anek, amiri, gulzar, nastaliq, tiro, anekHindi].map((font) => font.variable).join(" ");
