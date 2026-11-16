import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { stripTypeScriptTypes } from "node:module";
import test from "node:test";
import { glossary } from "../app/glossary.ts";

// Node's test runner needs an explicit URL for the bundler-style local import.
const source = await readFile(new URL("../app/glossary-entries.ts", import.meta.url), "utf8");
const executable = stripTypeScriptTypes(source).replace(
  'import { glossary } from "./glossary";',
  "const glossary = " + JSON.stringify(glossary) + ";",
);
const { entries, getEntry, entryHref } = await import("data:text/javascript;base64," + Buffer.from(executable).toString("base64"));

test("every in-place term resolves to one stable dictionary entry", () => {
  assert.equal(new Set(entries.map(entry => entry.id)).size, entries.length);
  for (const term of Object.keys(glossary)) {
    const entry = getEntry(term);
    assert.ok(entry, term);
    assert.equal(entryHref(term), "/glossary#" + entry.id);
    assert.equal(getEntry(" " + term.toUpperCase() + " "), entry, term);
  }
  assert.equal(getEntry("not-a-real-term"), undefined);
  assert.equal(entryHref("not-a-real-term"), undefined);
});

test("dictionary entries include unique aliases, worked explanations and source links", () => {
  const aliases = new Map();
  for (const entry of entries) {
    assert.match(entry.id, /^[a-z][a-z0-9-]+$/);
    for (const field of ["title", "category", "description", "example", "reading"]) {
      assert.ok(entry[field]?.trim(), entry.id + "." + field);
    }
    assert.ok(entry.sources.length, entry.id);
    for (const source of entry.sources) {
      assert.ok(source.title.trim());
      assert.equal(new URL(source.url).protocol, "https:");
    }
    for (const alias of [entry.title, ...entry.aliases]) {
      const key = alias.toLowerCase();
      assert.ok(!aliases.has(key) || aliases.get(key) === entry.id, alias);
      aliases.set(key, entry.id);
    }
  }
});
