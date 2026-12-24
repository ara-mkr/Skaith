import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { CHANGES, noteFor } from "./changes.ts";

test("the version being built says what changed in it", () => {
  const { version } = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8")) as { version: string };
  assert.ok(CHANGES[version]?.length, `write a few lines for ${version} in lib/changes.ts`);
});

test("someone who updates sees the note once, even from a version that remembered nothing", () => {
  assert.equal(noteFor("1.2.0", "", true), "show");
  assert.equal(noteFor("1.2.0", "1.1.0", true), "show");
  assert.equal(noteFor("1.2.0", "1.2.0", true), "none");
});

test("someone new has nothing to compare with, and is not told later either", () => {
  assert.equal(noteFor("1.2.0", "", false), "remember");
  assert.equal(noteFor("1.2.0", "1.2.0", true), "none");
});

test("a version without lines shows nothing", () => {
  assert.equal(noteFor("9.9.9", "1.2.0", true), "none");
});
