import assert from "node:assert/strict";
import { test } from "node:test";
import { ClapDetector, FRAME, RATE, SpeechGate, isEcho, sentences, toPcm } from "./detect.ts";

let seed = 7;
const random = () => {
  seed = (seed * 1103515245 + 12345) & 0x7fffffff;
  return (seed / 0x7fffffff) * 2 - 1;
};
const quiet = (seconds: number, level = 0.001) => Float32Array.from({ length: Math.round(seconds * RATE) }, () => random() * level);
const clap = (level = 0.6) => Float32Array.from({ length: 0.08 * RATE }, (_, i) => random() * level * Math.exp(-i / (0.007 * RATE)));
/** Something like a voice: a buzzing tone that swells and fades about four times a second. */
const voice = (seconds: number, level = 0.2) =>
  Float32Array.from({ length: Math.round(seconds * RATE) }, (_, i) => {
    const t = i / RATE;
    let v = 0;
    for (let h = 1; h < 12; h++) v += Math.sin(2 * Math.PI * 130 * h * t) / h;
    return v * level * (0.35 + 0.65 * Math.abs(Math.sin(2 * Math.PI * 2 * t))) + random() * 0.003;
  });
const thud = (level = 0.6) => Float32Array.from({ length: 0.12 * RATE }, (_, i) => Math.sin((2 * Math.PI * 90 * i) / RATE) * level * Math.exp(-i / (0.03 * RATE)));

function* pieces(...sounds: Float32Array[]) {
  const all = sounds.flatMap((s) => Array.from(s));
  for (let i = 0; i + FRAME <= all.length; i += FRAME) yield Float32Array.from(all.slice(i, i + FRAME));
}
function claps(...sounds: Float32Array[]): number {
  const d = new ClapDetector();
  let n = 0;
  for (const p of pieces(...sounds)) if (d.push(p)) n += 1;
  return n;
}

test("two claps are heard once, at different speeds and volumes", () => {
  for (const gap of [0.1, 0.2, 0.35, 0.6])
    for (const level of [0.15, 0.4, 0.9]) assert.equal(claps(quiet(1), clap(level), quiet(gap), clap(level * 0.8), quiet(1)), 1, `gap ${gap}, level ${level}`);
  assert.equal(claps(quiet(1, 0.02), clap(0.8), quiet(0.3, 0.02), clap(0.8), quiet(1, 0.02)), 1, "in a noisy room");
  assert.equal(claps(quiet(1), clap(), quiet(0.3), clap(), quiet(2), clap(), quiet(0.3), clap(), quiet(1)), 2, "twice in a row");
});

test("nothing else counts as two claps", () => {
  assert.equal(claps(quiet(4)), 0);
  assert.equal(claps(quiet(1), clap(), quiet(2)), 0, "one clap");
  assert.equal(claps(quiet(1), clap(), quiet(1.5), clap(), quiet(1)), 0, "too far apart");
  assert.equal(claps(quiet(1), ...Array.from({ length: 10 }, () => [clap(), quiet(0.12)]).flat(), quiet(1)), 0, "applause");
  assert.equal(claps(quiet(1), voice(4), quiet(1)), 0, "talking");
  assert.equal(claps(quiet(1), thud(), quiet(0.25), thud(), quiet(1)), 0, "knocks on the desk");
});

function speech(options: ConstructorParameters<typeof SpeechGate>[0], ...sounds: Float32Array[]) {
  const gate = new SpeechGate(options);
  const kinds: string[] = [];
  const found: Float32Array[] = [];
  for (const p of pieces(...sounds)) {
    const got = gate.push(p);
    if (got.kind !== kinds[kinds.length - 1]) kinds.push(got.kind);
    if (got.kind === "ended") found.push(got.sound);
  }
  return { kinds, found };
}

test("speech is cut out whole, with a little before the first word", () => {
  const { found } = speech({}, quiet(2), voice(1.5), quiet(1.5));
  assert.equal(found.length, 1);
  const seconds = found[0].length / RATE;
  assert.ok(seconds > 2 && seconds < 3.2, `${seconds}`);
});

test("a pause for thought does not end the question, a longer one does", () => {
  assert.equal(speech({ pause: 1000 }, quiet(1), voice(1), quiet(0.6), voice(1), quiet(1.5)).found.length, 1);
  assert.equal(speech({ pause: 700 }, quiet(1), voice(1), quiet(1.2), voice(1), quiet(1.5)).found.length, 2);
});

test("noise and claps are not speech, and nobody can talk for ever", () => {
  assert.equal(speech({}, quiet(5, 0.004)).found.length, 0);
  assert.equal(speech({}, quiet(1), clap(), quiet(0.3), clap(), quiet(2)).found.length, 0);
  const long = speech({ longest: 3000 }, quiet(1), voice(5), quiet(1)).found;
  assert.ok(long.length >= 1 && long[0].length / RATE <= 3.1);
});

test("while the app talks, only a clearly louder voice interrupts", () => {
  assert.ok(!speech({ strict: true }, quiet(1), voice(2, 0.015), quiet(1)).kinds.includes("started"), "its own leak");
  assert.ok(speech({ strict: true }, quiet(1), voice(1, 0.3)).kinds.includes("started"), "a person");
});

test("answers are cut into sentences that keep their figures", () => {
  assert.deepEqual(sentences("You lost $45.20 today. Mind your stop!\nOk?"), ["You lost $45.20 today.", "Mind your stop!", "Ok?"]);
  assert.deepEqual(sentences(" ... "), []);
  assert.ok(sentences("word ".repeat(300)).every((s) => s.length <= 500));
});

test("the app does not answer its own voice", () => {
  const saying = "Your stop is at ninety five dollars, which is close.";
  assert.equal(isEcho("stop is at ninety five", saying), true);
  assert.equal(isEcho("Wait, what about Bitcoin?", saying), false);
  assert.equal(isEcho("Stop.", saying), false);
});

test("samples are kept inside 16 bits", () => {
  assert.deepEqual(Array.from(toPcm(Float32Array.from([0, 1, -1, 2]))), [0, 32767, -32767, 32767]);
});
