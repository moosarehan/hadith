import { describe, expect, it } from "vitest";

import { allowedPath } from "@/lib/api/routes";
import { safeReturnPath } from "@/lib/auth/returnPath";
import { cleanQuestion, countCharacters, titleFrom } from "@/lib/chat/question";
import { turnsFrom } from "@/lib/chat/turns";
import { hadithPath, parseHadithNumber } from "@/lib/collections";
import { readEnv } from "@/lib/env";
import { detectLanguage } from "@/lib/i18n/script";
import { contentSecurityPolicy } from "@/lib/security/csp";
import { createStarTargets, OPEN_PLACE, starTargets } from "@/scene/starMotion";
import { stageFor } from "@/scene/starStates";
import { answerFor } from "@tests/fixtures/backend";

describe("return path after signing in", () => {
  it.each(["/chat", "/chat/3f0c?x=1", "/hadith/muslim/8a", "/collections#lookup"])("accepts %s", (path) => {
    expect(safeReturnPath(path)).toBe(path);
  });
  it.each([
    "https://evil.example/", "//evil.example", "/\\evil.example", "\\\\evil.example", "/.//evil.example", "/%0a/evil".replace("%0a", "\n"),
    "javascript:alert(1)", "chat", "", null, undefined, "/login", "/login?next=/login", "/register", "/api/auth/logout", "/\t/evil.example",
  ])("refuses %j", (path) => {
    expect(safeReturnPath(path)).toBe("/chat");
  });
});

describe("paths that may reach the backend", () => {
  const id = "0f8fad5b-d9cb-469f-a165-70867728950e";
  const none = new URLSearchParams();
  it("allows exactly the listed ones", () => {
    expect(allowedPath("GET", ["conversations"], new URLSearchParams("limit=30&offset=0&evil=1"))).toEqual({ path: "/conversations?limit=30&offset=0", stream: false });
    expect(allowedPath("POST", ["conversations", id, "messages", "stream"], none)).toEqual({ path: `/conversations/${id}/messages/stream`, stream: true });
    expect(allowedPath("DELETE", ["conversations", id], none)?.path).toBe(`/conversations/${id}`);
    expect(allowedPath("GET", ["hadiths", "tirmidhi", "815.2"], none)?.path).toBe("/hadiths/tirmidhi/815.2");
  });
  it.each([
    ["GET", "health/ready"], ["GET", "docs"], ["GET", "auth/me"], ["PUT", `conversations/${id}`], ["DELETE", "conversations"],
    ["POST", `conversations/${id}/messages`], ["GET", "conversations/../auth/me"], ["GET", "conversations/%2e%2e"], ["GET", "hadiths/bukhari/1/../../x"],
    ["GET", "hadiths/bukhari/1?x"], ["GET", "http://evil.example"], ["GET", ""],
  ])("refuses %s %s", (method, path) => {
    expect(allowedPath(method, path.split("/"), none)).toBeNull();
  });
});

describe("questions", () => {
  it("counts characters as the backend does", () => {
    expect(countCharacters("a😀ﷺ")).toBe(3);
  });
  it("removes invisible control characters and keeps line breaks", () => {
    expect(cleanQuestion(" a\u0000\u0007b\n\tc ")).toBe("ab\n\tc");
  });
  it("names a conversation after its question in one short line", () => {
    expect(titleFrom("  Hadith\nabout   patience ")).toBe("Hadith about patience");
    const long = titleFrom("word ".repeat(60)) ?? "";
    expect([...long].length).toBeLessThanOrEqual(80);
    expect(long).toMatch(/word…$/);
    expect(titleFrom("\u0000")).toBeUndefined();
  });
  it("pairs questions with answers and shows a repeated question once", () => {
    const answer = answerFor("patience");
    const ask = (text: string) => ({ role: "user" as const, text, answer: null });
    expect(turnsFrom([ask("a"), ask("a"), { role: "assistant", text: null, answer }, ask("b")])).toEqual([
      { question: "a", answer },
      { question: "b", answer: null },
    ]);
  });
});

describe("hadith numbers", () => {
  it.each([["1", "1"], [" 8A ", "8a"], ["815.2", "815.2"], ["۱۲۳", "123"], ["٤٥", "45"]])("reads %j", (typed, number) => {
    expect(parseHadithNumber(typed)).toBe(number);
  });
  it.each(["", "abc", "1/2", "-1", "8ab", "1..2", "../1"])("refuses %j", (typed) => expect(parseHadithNumber(typed)).toBeNull());
  it("finds the page of a citation, if it has one", () => {
    expect(hadithPath("Sahih Muslim 8a")).toBe("/hadith/muslim/8a");
    expect(hadithPath("Sahih Muslim, citation number unavailable (dataset no. 12)")).toBeNull();
  });
});

describe("language of a text", () => {
  it.each([
    ["Hadith about patience", "en"], ["Walidain ke huqooq", "en"], ["نماز کی فضیلت", "ur"], ["نص عربي للاختبار", "ar"], ["परीक्षण पाठ", "hi"], ["", "en"], ["Prophet ﷺ", "en"],
  ])("%s is %s", (text, language) => expect(detectLanguage(text)).toBe(language));
});

describe("settings of the server", () => {
  const good = { API_BASE_URL: "http://localhost:8000/api/v1/", APP_ORIGIN: "http://localhost:5173" };
  it("accepts the example settings and removes the last slash", () => {
    expect(readEnv(good, true)).toEqual({ API_BASE_URL: "http://localhost:8000/api/v1", APP_ORIGIN: "http://localhost:5173" });
  });
  it.each([
    [{ ...good, API_BASE_URL: undefined }, /API_BASE_URL/], [{ ...good, APP_ORIGIN: "http://localhost:5173/" }, /APP_ORIGIN/],
    [{ ...good, APP_ORIGIN: "ftp://x" }, /APP_ORIGIN/], [{ ...good, NEXT_PUBLIC_API_BASE_URL: "x" }, /NEXT_PUBLIC/], [{ ...good, APP_ORIGIN: "http://hadith.example" }, /https/],
  ])("stops with a clear message (%#)", (source, message) => expect(() => readEnv(source, true)).toThrow(message));
});

describe("content security policy", () => {
  it("has no unsafe-eval in production and allows no foreign host", () => {
    const policy = contentSecurityPolicy("abc", false);
    expect(policy).toContain("script-src 'self' 'nonce-abc' 'strict-dynamic';");
    expect(policy).not.toMatch(/unsafe-eval|https?:|\*/);
    for (const rule of ["frame-ancestors 'none'", "object-src 'none'", "base-uri 'none'"]) expect(policy).toContain(rule);
  });
});

describe("working star", () => {
  it.each([
    ["searching", "searching", "searching"], ["searching again", "searching", "searching"], ["checking hadiths", "checking", "checking"],
    ["verifying", "verifying", "verifying"], ["understanding", "rest", "reading"], ["writing", "checking", "writing"],
    ["a new stage", "rest", "unknown"], ["toString", "rest", "unknown"], [null, "rest", "unknown"],
  ])("shows %s as %s", (status, star, text) => expect(stageFor(status)).toEqual({ star, text }));

  const at = (state: Parameters<typeof starTargets>[1], seconds: number) => {
    const { lift, spread, centreTurn, light } = starTargets(createStarTargets(), state, seconds);
    return { lift: [...lift], spread: [...spread], centreTurn, light };
  };
  it("lifts and spreads the eight outer pieces while searching, for as long as it takes", () => {
    const pose = at("searching", 0);
    expect(pose.spread.slice(0, 8).every((value) => value > 0)).toBe(true);
    expect(pose.spread[8]).toBe(0);
    expect(at("searching", 300)).toEqual(pose);
  });
  it("brings them back one by one while checking, and then waits", () => {
    const away = [0, 0.5, 1, 5].map((seconds) => at("checking", seconds).lift.filter((value) => value > 0).length);
    expect(away[0]).toBe(8);
    expect(away[3]).toBe(0);
    expect(away).toEqual([...away].sort((a, b) => b - a));
    expect(at("checking", 5)).toEqual(at("checking", 300));
  });
  it("turns the centre by 45 degrees while verifying", () => expect(at("verifying", 1).centreTurn).toBeCloseTo(Math.PI / 4));
  it("lets the light pass once when done", () => {
    expect(at("done", 0.4).light).toBeGreaterThan(0);
    expect(at("done", 2).light).toBe(-1);
  });
  it("leaves exactly one place open when nothing was found", () => {
    expect(at("notFound", 1).spread.flatMap((value, index) => (value > 0 ? [index] : []))).toEqual([OPEN_PLACE]);
  });
});
