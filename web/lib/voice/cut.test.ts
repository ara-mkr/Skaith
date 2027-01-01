import assert from "node:assert/strict";
import { test } from "node:test";
import { Cutter } from "./cut.ts";
import { FRAME, RATE } from "./detect.ts";

const frame = (level: number) => new Float32Array(FRAME).fill(level);

function play(parts: [level: number, seconds: number][]) {
  const cutter = new Cutter();
  const out: number[] = [];
  for (const [level, length] of parts)
    for (let i = 0; i < (length * RATE) / FRAME; i++) {
      const sound = cutter.push(frame(level));
      if (sound) out.push(sound.length / RATE);
    }
  return { out, rest: cutter.flush() };
}

test("talk without a pause is cut before it is too long to hear", () => {
  const { out, rest } = play([[0.2, 60]]);
  assert.deepEqual(out, [25, 25]);
  assert.equal(rest!.length / RATE, 10);
});

test("a pause after a while is where it is cut", () => {
  const { out } = play([
    [0.2, 5],
    [0, 0.5],
    [0.2, 9],
    [0, 0.5],
    [0.2, 3],
  ]);
  assert.equal(out.length, 1);
  assert.ok(out[0] > 14.5 && out[0] < 14.8);
});

test("a scrap at the end is left out", () => {
  assert.equal(play([[0.2, 3]]).rest, null);
  assert.ok(play([[0.2, 5]]).rest);
});

test("silence is not sent", () => {
  const { out, rest } = play([[0, 60]]);
  assert.deepEqual(out, []);
  assert.equal(rest, null);
});
