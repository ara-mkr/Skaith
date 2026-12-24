import assert from "node:assert/strict";
import { test } from "node:test";
import { arrange, readColumns } from "./columns.ts";

const ids = (names: string) => names.split("").map((id) => ({ id }));
const order = (columns: { id: string }[]) => columns.map((c) => c.id).join("");

test("without a choice the columns keep their usual order", () => {
  assert.equal(order(arrange(ids("abcd"), [])), "abcd");
});

test("a chosen order holds, but the first column names the row and stays first", () => {
  assert.equal(order(arrange(ids("abcd"), ["d", "a", "b", "c"])), "adbc");
});

test("a column from an update appears near its usual place, and a removed one is forgotten", () => {
  assert.equal(order(arrange(ids("abcd"), ["d", "gone", "b"])), "adcb");
});

test("damaged or impossible choices count as none", () => {
  const none = { order: [], hidden: [], width: {} };
  assert.deepEqual(readColumns(""), none);
  assert.deepEqual(readColumns("{"), none);
  assert.deepEqual(readColumns('{"order":3,"hidden":[1],"width":{"a":"wide","b":2}}'), none);
  assert.deepEqual(readColumns('{"width":{"a":120}}').width, { a: 120 });
});
