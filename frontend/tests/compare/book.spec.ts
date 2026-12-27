import { test, type Page } from "@playwright/test";

import en from "../../messages/en.json" with { type: "json" };
import ur from "../../messages/ur.json" with { type: "json" };
import { compare } from "./pair.ts";
import { home, LOOKS, name, opening, openPrototype, openSite, prototypeAnswer, prototypeChecking, SECONDS, shelf, siteAnswer, siteChecking, STAGES, volume } from "./views.ts";

/** The prototype says itself that it is one. The site has nothing to say there. */
const NOTE = ["Prototype with one sample answer.", "نمونہ، صرف ایک مثالی جواب کے ساتھ۔"];
const note = (text: string) => NOTE.includes(text);
const REPLAY = [en.book.replay, ur.book.replay];
const moved = (text: string) => REPLAY.includes(text);
const words = { allowed: note, moved };
/** The example in the empty number field comes from the prototype's three hadiths. */
const example = (text: string) => ["1", "1302"].includes(text);

/**
 * The words a note rests on (`.key`) are not sent by the backend. Where a text has no quotation marks,
 * the prototype also takes them to tell the words of the Prophet from the chain before them.
 */
const KEYS = { why: "DESIGN.md 8.2", prototype: ".key, [data-keyed]", site: "[data-keyed]" };
const keyed = (page: Page) =>
  page.evaluate(() => {
    for (const text of document.querySelectorAll<HTMLElement>(".had .ar")) if (!/["«»]/.test(text.textContent)) text.dataset.keyed = "";
    return [...document.querySelectorAll<HTMLElement>("[data-keyed]")].map((text) => text.textContent.replace(/\s+/g, " ").trim());
  });

/** Without those words such a text may need another line. It gets the room it has in the prototype, so everything else can be compared. */
async function sameRoom(prototype: Page, site: Page) {
  const heights = await prototype.evaluate(() => [...document.querySelectorAll<HTMLElement>("p[data-keyed]")].map((text) => text.getBoundingClientRect().height));
  await site.evaluate((all) => document.querySelectorAll<HTMLElement>("p[data-keyed]").forEach((text, index) => Object.assign(text.style, { height: `${all[index]}px`, overflow: "clip" })), heights);
}

for (const look of LOOKS) {
  test.describe(name(look), () => {
    test("opening and home", async ({ browser }) => {
      const [prototype, site] = await Promise.all([openPrototype(browser, look), openSite(browser, look)]);
      for (const second of SECONDS) {
        await Promise.all([opening(prototype, second), opening(site, second)]);
        await compare(`opening ${second}`, look, { page: prototype }, { page: site }, words);
      }
      await Promise.all([home(prototype), home(site)]);
      await compare("home", look, { page: prototype }, { page: site }, words);
    });

    test("checking", async ({ browser }) => {
      for (const [index, { name: stage, pause }] of STAGES.entries()) {
        const [prototype, site] = await Promise.all([openPrototype(browser, look), openSite(browser, look)]);
        await Promise.all([prototypeChecking(prototype, look.language, pause), siteChecking(site, look.language, index)]);
        const listed = await prototype.locator("#found").evaluate((list) => (list as HTMLElement).innerText);
        const stages = await site.locator("#left .stages").evaluate((list) => (list as HTMLElement).innerText);
        await compare(`checking ${index + 1} ${stage}`, look, { page: prototype }, { page: site }, {
          // The list of found hadiths is not sent by the backend, so the three stages stand in its place.
          cover: { why: "DESIGN.md 8.1", prototype: "#found", site: "#left .stages" },
          allowed: (text) => note(text) || listed.includes(text) || stages.includes(text) || [".mark", ".stages li", "Skip", "Stop", "آگے بڑھیں", "روکیں"].includes(text),
        });
        await Promise.all([prototype.context().close(), site.context().close()]);
      }
    });

    test("answer", async ({ browser }) => {
      const [prototype, site] = await Promise.all([openPrototype(browser, look), openSite(browser, look)]);
      await Promise.all([prototypeAnswer(prototype, look.language), siteAnswer(site, look.language)]);
      const parts = [...(await keyed(prototype)), ...(await keyed(site))];
      await sameRoom(prototype, site);
      const rules = { cover: KEYS, allowed: (text: string) => text !== "" && !parts.includes(text) && parts.some((part) => part.includes(text)) };
      await compare("answer", look, { page: prototype }, { page: site }, rules);
      for (const page of [prototype, site]) await page.evaluate(() => document.querySelector("#read")?.scrollTo(0, 1e6));
      await Promise.all([prototype, site].map((page) => page.waitForTimeout(400)));
      await compare("answer, end", look, { page: prototype }, { page: site }, rules);
    });

    test("collections", async ({ browser }) => {
      const [prototype, site] = await Promise.all([openPrototype(browser, look), openSite(browser, look, "/collections")]);
      await Promise.all([shelf(prototype), shelf(site)]);
      await compare("collections", look, { page: prototype }, { page: site }, words);
      await Promise.all([volume(prototype, 0), volume(site, 0)]);
      await compare("one volume", look, { page: prototype }, { page: site }, { allowed: (text) => note(text) || example(text), moved });
    });
  });
}
