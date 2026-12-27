import { expect, it } from "vitest";

import en from "@messages/en.json";
import ur from "@messages/ur.json";

type Tree = { [key: string]: string | Tree };

const flatten = (tree: Tree, prefix = ""): [string, string][] =>
  Object.entries(tree).flatMap(([key, value]) =>
    typeof value === "string" ? [[prefix + key, value] as [string, string]] : flatten(value, `${prefix}${key}.`),
  );

const english = new Map(flatten(en));
const urdu = new Map(flatten(ur));
const placeholders = (text: string) => [...text.matchAll(/\{(\w+)[,}]/g)].map((match) => match[1]).sort();

it("has the same texts in English and Urdu", () => {
  expect([...urdu.keys()]).toEqual([...english.keys()]);
});

it("uses the same values in both languages", () => {
  for (const [key, text] of english) {
    expect([key, new Set(placeholders(urdu.get(key) ?? ""))]).toEqual([key, new Set(placeholders(text))]);
  }
});

it("is really written in Urdu, except for text that is the same in every language", () => {
  const same = [...english].filter(([key, text]) => urdu.get(key) === text).map(([key]) => key);
  expect(same).toEqual([
    "settings.english", "settings.urdu", "chat.exampleOne", "chat.exampleTwo", "chat.exampleThree", "chat.exampleFour", "hadith.gradeBy",
  ]);
});
