import { globSync, readFileSync, writeFileSync } from "node:fs";

import type { Result } from "./pair.ts";

/** Puts the numbers of every pair into one table: `node tests/compare/table.ts`. */
const FOLDER = "design/comparison";
const SIZES = ["1536x730", "1440x900", "768x1024", "390x844"];
const ORDER = ["opening", "home", "checking", "answer", "collections", "one volume", "pages"];

const results = globSync(`${FOLDER}/*/*/*.json`).map((file) => ({ file, result: JSON.parse(readFileSync(file, "utf8")) as Result }));
const place = ({ view, size, theme, language }: Result) =>
  [String(ORDER.findIndex((start) => view.startsWith(start))), view, String(SIZES.indexOf(size)), language, theme].join("|");
results.sort((a, b) => place(a.result).localeCompare(place(b.result)));

const passed = ({ percent, problems }: Result) => percent < 1 && problems.length === 0;
const rows = results.map(({ file, result }) => {
  const { view, size, theme, language, raw, percent, allowed } = result;
  const picture = file.replaceAll("\\", "/").replace(`${FOLDER}/`, "").replace(/json$/, "jpg");
  return `| [${view}](${picture}) | ${size} | ${theme} | ${language} | ${raw.toFixed(3)} | ${percent.toFixed(3)} | ${allowed ?? ""} | ${passed(result) ? "pass" : "FAIL"} |`;
});
const failed = results.filter(({ result }) => !passed(result)).length;
writeFileSync(
  `${FOLDER}/results.md`,
  `# The site beside the prototype

${results.length} pairs, ${results.length - failed} passed, ${failed} failed. Every picture shows the prototype, the site and their difference (red).

"All pixels" counts everything. "Compared" leaves out only what the next column names.

| Screen | Size | Theme | Language | All pixels, % | Compared, % | Left out or compared otherwise | Result |
|---|---|---|---|---|---|---|---|
${rows.join("\n")}
`,
);
console.log(`${results.length} pairs, ${failed} failed`);
