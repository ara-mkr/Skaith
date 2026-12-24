import assert from "node:assert/strict";
import { test } from "node:test";
import { whileAway } from "./away.ts";

const at = (s: string) => ({ filled_at: s }) as never;
const since = Date.parse("2026-12-24T10:00:00Z");
const change = (n: number) => `${n > 0 ? "+" : ""}${n}`;

test("a quiet night says nothing", () => {
  const same = { equity: 100, unread: 1, recent_fills: [at("2026-12-24T09:00:00Z")], halted: false };
  assert.deepEqual(whileAway(since, same, same, change), []);
});

test("trades, the change and new notices are counted from the moment of leaving", () => {
  const now = { equity: 104.5, unread: 3, recent_fills: [at("2026-12-24T11:00:00Z"), at("2026-12-24T09:00:00Z")], halted: true };
  assert.deepEqual(whileAway(since, { equity: 100, unread: 1 }, now, change), ["All trading is stopped", "1 trade", "your spaces moved by +4.5", "2 new notices"]);
});

test("when every trade the engine lists is new there may be more", () => {
  const now = { equity: 100, unread: 0, recent_fills: [at("2026-12-24T11:00:00Z"), at("2026-12-24T12:00:00Z")], halted: false };
  assert.deepEqual(whileAway(since, { equity: 100, unread: 0 }, now, change), ["2 or more trades"]);
});
