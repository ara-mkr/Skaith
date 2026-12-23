import assert from "node:assert/strict";
import { test } from "node:test";
import { FRAME, RATE } from "./detect.ts";
import { VoiceSession, type Parts } from "./session.ts";

const settle = () => new Promise((r) => setTimeout(r, 0));
const tone = (level: number) => Float32Array.from({ length: FRAME }, (_, i) => Math.sin((2 * Math.PI * 200 * i) / RATE) * level);

function setUp(words: { text: string; called?: boolean; rest?: string }[] = []) {
  const log: string[] = [];
  let mic: ((f: Float32Array) => void) | null = null;
  let finish: () => void = () => {};
  let reply: (text: string) => void = () => {};
  const parts: Parts = {
    open: async (on) => {
      log.push("open");
      mic = on;
    },
    close: () => {
      if (mic) log.push("close");
      mic = null;
    },
    hear: async () => {
      const w = words.shift() ?? { text: "" };
      return { called: false, rest: "", ...w };
    },
    ask: (text) => {
      log.push(`ask ${text}`);
      return new Promise((r) => (reply = r));
    },
    speak: (s) => {
      log.push(`speak ${s.join("|")}`);
      return new Promise((r) => (finish = r));
    },
    hush: () => {
      log.push("hush");
      finish();
    },
    beep: () => log.push("beep"),
  };
  const session = new VoiceSession(parts, () => {});
  const feed = async (level: number, seconds: number) => {
    for (let i = 0; i < seconds * 50; i++) mic?.(tone(level));
    await settle();
  };
  const talk = async () => {
    await feed(0.0005, 0.5);
    await feed(0.2, 1);
    await feed(0.0005, 1.2);
  };
  return { session, log, feed, talk, reply: async (t: string) => (reply(t), settle()), finish: async () => (finish(), settle()) };
}

test("the microphone stays closed until it is asked for, and closes after the answer", async () => {
  const v = setUp([{ text: "How am I doing?" }]);
  assert.deepEqual([v.session.view.live, v.log.length], [false, 0]);
  await v.session.press();
  assert.equal(v.session.view.mode, "listening");
  await v.talk();
  assert.equal(v.session.view.heard, "How am I doing?");
  assert.equal(v.session.view.mode, "thinking");
  await v.reply("Fine. Keep going.");
  assert.equal(v.session.view.mode, "speaking");
  await v.finish();
  assert.deepEqual([v.session.view.mode, v.session.view.live], ["off", false]);
  assert.deepEqual(v.log, ["open", "beep", "ask How am I doing?", "speak Fine.|Keep going.", "close"]);
});

test("the name wakes it, with or without a question", async () => {
  const v = setUp([{ text: "just talking" }, { text: "Hey Sol", called: true }, { text: "Draw it" }, { text: "Hey Sol, my risk?", called: true, rest: "my risk?" }]);
  await v.session.setAlways(true);
  assert.equal(v.session.view.mode, "waiting");
  await v.talk();
  assert.equal(v.session.view.mode, "waiting", "other talk is ignored");
  assert.ok(!v.log.some((l) => l.startsWith("ask")));
  await v.talk();
  assert.equal(v.session.view.mode, "listening");
  await v.talk();
  await v.reply("Done.");
  await v.finish();
  assert.equal(v.session.view.mode, "waiting", "and it goes back to waiting");
  await v.talk();
  assert.ok(v.log.includes("ask my risk?"));
});

test("speaking up stops it at once, and what was said is the next question", async () => {
  const v = setUp([{ text: "Tell me everything" }, { text: "Wait, only Bitcoin" }]);
  await v.session.press();
  await v.talk();
  await v.reply("This is a long answer. It goes on.");
  await v.feed(0.0005, 0.3);
  await v.feed(0.25, 0.4);
  assert.equal(v.session.view.mode, "listening");
  assert.equal(v.log.at(-1), "hush");
  await v.feed(0.25, 0.5);
  await v.feed(0.0005, 1.2);
  assert.equal(v.log.at(-1), "ask Wait, only Bitcoin");
});

test("its own voice in the microphone is not a question", async () => {
  const v = setUp([{ text: "Go" }, { text: "this is a long answer" }]);
  await v.session.press();
  await v.talk();
  await v.reply("This is a long answer.");
  await v.feed(0.25, 0.6);
  await v.feed(0.0005, 1.2);
  assert.equal(v.log.filter((l) => l.startsWith("ask")).length, 1);
  assert.equal(v.session.view.mode, "off");
});

test("escape and the off switch work at any moment", async () => {
  const v = setUp([{ text: "Hello" }]);
  await v.session.setAlways(true);
  await v.session.press();
  await v.talk();
  v.session.stop();
  await v.reply("Too late.");
  assert.equal(v.session.view.mode, "waiting");
  assert.ok(!v.log.some((l) => l.startsWith("speak")), "an abandoned answer is not read out");
  v.session.shutDown();
  assert.deepEqual([v.session.view.mode, v.session.view.live, v.session.view.always], ["off", false, false]);
  assert.equal(v.log.at(-1), "close");
});

test("a refused microphone, silence and errors leave typing untouched", async () => {
  const v = setUp();
  await v.session.press();
  await v.feed(0.0005, 8);
  assert.deepEqual([v.session.view.mode, v.session.view.problem], ["off", "I did not hear anything"]);
  const refused = new VoiceSession({ ...({} as Parts), open: () => Promise.reject(new Error("The microphone is blocked.")) }, () => {});
  await refused.setAlways(true);
  assert.deepEqual([refused.view.mode, refused.view.always, refused.view.problem], ["off", false, "The microphone is blocked."]);
});
