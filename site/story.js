import { Dust, loadDays, makeLayouts } from "./dust.js";
import { $, $$, calm, clamp, mix, ease, pct, usd, css, fill, fillIn, segment, road, touch, weak } from "./lib.js";
import { ideas, RESULTS, author } from "./round.js";

/* The story. Real market days gather into 118 ideas, compete, and then rearrange any way the visitor likes. */
const story = $(".story");
const stage = $(".stage");
const scenes = $$(".scene");
const marks = $(".marks");
const said = $(".said");
const LAST = scenes.length - 1;

const VIEWS = {
  map: { say: "Each ball is one strategy, green if AI wrote it. Up is more growth a year. Left is a smaller worst fall, the biggest drop from a high.", make: (l, box) => l.map(box) },
  rank: { say: "Every strategy from first to last. Green ones were written by AI.", sorts: true, make: (l, box, by) => l.rank(box, by) },
  market: { say: "What each strategy trades. Green ones were written by AI.", make: (l, box) => l.groups(box, ["Crypto", "Stocks, bonds, gold and more", "US sectors", "US index funds"].map((name) => ({ name, list: ideas.filter((d) => d.market === name) }))) },
  author: { say: "Who came up with it.", make: (l, box) => l.groups(box, [["Random", 0], ["Published", 1], ["Written by AI", 2]].map(([name, kind]) => ({ name, list: ideas.filter((d) => d.kind === kind) }))) },
  result: { say: "How far each strategy got. Green ones were written by AI.", make: (l, box) => l.groups(box, RESULTS.map((name, state) => ({ name, list: ideas.filter((d) => d.state === state) }))) },
  space: { say: "Higher is more growth. Green ones were written by AI. Drag to turn it.", turns: true, make: (l, box) => l.space(box) },
  numbers: { say: "Every result, sorted. Green ones were written by AI. Amber bars are losses.", sorts: true, make: (l, box, by) => l.numbers(box, by) },
};

/* The road: each scene is a stop, then each way of seeing the strategies is one more. Distances are in screens. */
const KEYS = Object.keys(VIEWS);
const STEP = 1;
const PER_VIEW = 0.62;
const LENGTH = LAST * STEP + (KEYS.length - 1) * PER_VIEW + 0.4;
const stops = [...scenes.map((_, n) => n * STEP), ...KEYS.slice(1).map((_, k) => LAST * STEP + (k + 1) * PER_VIEW)];
const screen = () => (story.offsetHeight - stage.offsetHeight) / LENGTH;
const placeOf = (stop) => story.offsetTop + stops[stop] * screen();
const travel = (stop, smooth) => scrollTo({ top: placeOf(stop), behavior: smooth && !calm ? "smooth" : "instant" });
if (!calm) road.push((y) => {
  const at = (y - story.offsetTop) / screen();
  return at < -0.2 || at > LENGTH - 0.33 ? 0 : (at >= LAST * STEP - 0.05 ? PER_VIEW : STEP) * screen();
});
/* On a touch screen the browser itself stops a swipe at each of these. */
if (touch && !calm) stops.forEach((s) => {
  const mark = document.createElement("i");
  mark.className = "snap";
  css(mark, `top:calc((100% - 100svh) * ${(s / LENGTH).toFixed(4)})`);
  story.append(mark);
});

function fallback() {
  document.documentElement.classList.add("plain");
  $$(".poster").forEach((i) => (i.src = i.dataset.src));
}

async function tell() {
  let narrow = innerWidth < 760;
  const data = await loadDays("days.bin.gz", weak ? 4 : narrow || touch ? 2 : 1);
  const dust = new Dust($("canvas", stage), data.days.length);
  const tag = $(".tag");
  const sharp = Math.min(devicePixelRatio || 1, weak ? 1.25 : 2);
  let ratio = sharp;
  let W, H, make, layers = [], view = "map", by = "growth", swap = 1, before = null, picked, progress = 0, live = true, hand = null, turn = -0.56, spin = 0, drag = null;

  /* Labels for one layout, placed in pixels over the canvas. */
  const labels = document.createElement("div");
  const named = document.createElement("div");
  const digits = document.createElement("div");
  const wires = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  marks.append(labels, named, digits, wires);
  digits.className = "digits";
  digits.innerHTML = ideas.map(() => "<span></span>").join("");
  const cells = $$("span", digits);

  const space = (scene) => {
    const text = $(".wrap", scenes[scene]);
    const top = text.offsetTop + text.offsetHeight + (H < 700 ? 14 : 34);
    const em = parseFloat(getComputedStyle(document.documentElement).fontSize) / 16; // large screens scale everything up
    const side = clamp(W * 0.05, 18, 80 * em);
    const w = Math.min(W - side * 2, 1280 * em);
    return { x: (W - w) / 2, y: top, w, h: Math.max(H - top - (narrow || H < 560 ? 40 : 56 * em), H < 560 ? 110 : 180) };
  };

  const build = (made) => ({ ...made, buffers: dust.layout(made) });
  /* Every way of seeing is worked out once per window size, ahead of time when the page is idle. */
  const kept = new Map();
  const idle = window.requestIdleCallback ?? ((f) => setTimeout(() => f({ timeRemaining: () => 0 }), 300));
  let round = 0;
  function pick() {
    const key = `${view} ${VIEWS[view].sorts ? by : ""}`;
    if (!kept.has(key)) kept.set(key, makeView(view, by));
    return kept.get(key);
  }
  function prepare() {
    const mine = ++round;
    const todo = KEYS.filter((k) => k !== view);
    const next = () => {
      const k = todo.shift();
      if (!k || mine !== round) return;
      const key = `${k} ${VIEWS[k].sorts ? by : ""}`;
      if (!kept.has(key)) kept.set(key, makeView(k, by));
      idle(next, { timeout: 4000 });
    };
    idle(next, { timeout: 4000 });
  }
  function makeView(view, by) {
    const box = space(LAST);
    const v = VIEWS[view];
    const inner = view === "map" || view === "rank" ? { ...box, x: box.x + (narrow ? 38 : 64), w: box.w - (narrow ? 44 : 72), h: box.h - 30 } : box;
    return build(v.make(make, inner, by));
  }

  function showLabels() {
    const { rules = [], ticks = [], foot, notes = [], heads = [], pivot } = picked;
    const box = space(LAST);
    const low = Math.max(0, ...rules.map((r) => r.y));
    fillIn(labels, rules.map((r) => `<i data-s="top:${r.y}px;left:${box.x}px;width:${box.w}px"><b>${r.text}</b></i>`).join("")
      + ticks.map((t) => `<span class="mid" data-s="left:${t.x}px;top:${low + 8}px">${t.text}</span>`).join("")
      + (foot ? `<span data-s="left:${box.x + (narrow ? 38 : 64)}px;top:${low + 8}px">${foot}</span>` : "")
      + (narrow || H < 560 ? "" : notes.map((n) => `<span class="aside">${n.text}</span>`).join(""))
      + heads.map((h) => `<span class="mid head" data-s="left:${h.x}px;top:${h.y}px"><b>${h.count}</b>${narrow ? h.text.replace(" and more", "") : h.text}</span>`).join(""));
    if (pivot) dust.pivot = pivot;
    wires.innerHTML = picked.axes ? picked.axes.map(([, , t]) => `<line/><text>${t}</text>`).join("") : clear(notes, box, low);
    digits.classList.toggle("on", view === "numbers");
    if (view === "numbers") {
      picked.seats.forEach((s, i) => {
        const d = ideas[i];
        cells[i].textContent = by === "sharpe" ? d.sharpe.toFixed(2).replace("-", "\u2212") : pct(d[by], narrow ? 0 : 1);
        cells[i].style.transform = `translate(${s.num.x}px,${s.num.y}px)`;
        cells[i].style.transitionDelay = calm ? "0s" : `${((s.num.y / H) * 0.25 + (i % 7) * 0.02).toFixed(2)}s`;
        cells[i].className = `k${d.kind}${d.state === 3 ? " won" : ""}`;
      });
    }
  }

  /* Each name goes to the clearest place near its ball: off the other balls, the rules and the other names. A line ties the two. */
  function clear(notes, box, low) {
    const taken = [];
    /* Whether the line of one name runs through another name. */
    const cuts = ({ ball, end }, o) => Array.from({ length: 21 }, (_, n) => ball.map((v, k) => mix(v, end[k], n / 20)))
      .some(([px, py]) => px > o.x - 5 && px < o.x + o.w + 5 && py > o.y - 3 && py < o.y + o.h + 3);
    return $$(".aside", labels).map((el, i) => {
      const { x, y, r } = notes[i];
      const [w, h] = [el.offsetWidth, el.offsetHeight];
      let best = { x: x + 24, y: y - h / 2, w, h, ball: [x, y], end: [x + 20, y], cost: Infinity };
      for (let far = r + 14; far < 260; far += 14) for (let k = 0; k < 24; k++) {
        const [c, s] = [Math.cos((k * Math.PI) / 12), Math.sin((k * Math.PI) / 12)];
        const at = { x: x + c * far - (Math.abs(c) < 0.3 ? w / 2 : c < 0 ? w : 0), y: y + s * far - h / 2, w, h };
        if (at.x < box.x + 60 || at.x + w > box.x + box.w || at.y < box.y || at.y + h > low) continue;
        Object.assign(at, { ball: [x, y], end: [clamp(x, at.x - 4, at.x + w + 4), clamp(y, at.y - 1, at.y + h + 1)] });
        if (taken.some((o) => (at.x < o.x + o.w + 8 && o.x < at.x + w + 8 && at.y < o.y + o.h + 8 && o.y < at.y + h + 8) || cuts(at, o) || cuts(o, at))) continue;
        const under = picked.seats.filter(({ px }) => Math.hypot(px.x - clamp(px.x, at.x, at.x + w), px.y - clamp(px.y, at.y, at.y + h)) < px.r * 1.4 + 3).length
          + picked.rules.filter((o) => o.y > at.y - 2 && o.y < at.y + h + 2).length;
        const cost = far / 60 + under * 2;
        if (cost < best.cost) best = { ...at, cost };
      }
      taken.push(best);
      css(el, `left:${best.x}px;top:${best.y}px`);
      const [tx, ty] = best.end;
      const long = Math.hypot(tx - x, ty - y);
      return long < r + 12 ? "" : `<line class="tie" x1="${x + ((tx - x) / long) * (r + 3)}" y1="${y + ((ty - y) / long) * (r + 3)}" x2="${tx}" y2="${ty}"/>`;
    }).join("");
  }

  function names() {
    const line = (d, where, cls = "") => {
      const s = where.seats[d.i].px;
      return `<p class="${cls}" data-s="left:${s.x}px;top:${s.y + s.r * 1.16}px">${d.name.split(narrow && !cls ? /[:,]/ : ":")[0]}<span>${d.state === 2 ? "Vetoed by ChatGPT" : cls ? `${author(d)}, ${d.market.split(",")[0].toLowerCase()}` : author(d)}</span></p>`;
    };
    fillIn(named, [3, 4].map((n) => `<div data-at="${n}">${ideas.filter((d) => (n === 3 ? d.state : d.state >= 2)).map((d) => line(d, layers[n], n === 4 && d.state === 3 ? "big" : "")).join("")}</div>`).join(""));
    /* On a small screen two names can meet: the lower one moves down. */
    $$("div", named).forEach((group) => {
      const words = document.createRange();
      const placed = [];
      $$("p", group).map((p) => {
        words.selectNodeContents(p);
        const { left, right, top, bottom } = words.getBoundingClientRect();
        return { p, left, right, top, bottom };
      }).sort((a, b) => a.top - b.top).forEach((n) => {
        const down = Math.max(0, ...placed.filter((o) => o.left < n.right && n.left < o.right && n.top < o.bottom + 6).map((o) => o.bottom + 8 - n.top));
        if (down) n.p.style.top = `${parseFloat(n.p.style.top) + down}px`;
        placed.push({ ...n, top: n.top + down, bottom: n.bottom + down });
      });
    });
  }

  function measure() {
    layers.forEach((l) => dust.drop(l.buffers));
    kept.forEach((v) => dust.drop(v.buffers));
    kept.clear();
    before = null;
    W = stage.clientWidth;
    H = stage.clientHeight;
    narrow = W < 760;
    dust.resize(W, H, ratio);
    make = makeLayouts(data, ideas, { W, H });
    layers = [make.hero(), make.days(), make.ideas(space(2)), make.eleven(space(3)), make.two(space(4))].map(build);
    picked = pick();
    prepare();
    names();
    showLabels();
    dust.snap = true;
  }

  function choose(nextView, nextBy = by) {
    if (nextView === view && nextBy === by) return;
    before = picked;
    [view, by] = [nextView, nextBy];
    controls();
    picked = pick();
    swap = calm ? 1 : 0;
    showLabels();
    if (calm) dust.snap = true;
  }
  function controls() {
    const v = VIEWS[view];
    $$(".picks button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.view === view));
    $$(".sorts button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.by === by));
    $(".sorts").hidden = !v.sorts;
    $(".turner").hidden = !v.turns;
    said.textContent = v.say;
    stage.classList.toggle("turns", !!v.turns);
  }
  $$(".picks button").forEach((b) => b.addEventListener("click", () => {
    asked = b.dataset.view;
    choose(asked);
    travel(LAST + KEYS.indexOf(asked));
  }));
  $$(".sorts button").forEach((b) => b.addEventListener("click", () => choose(view, b.dataset.by)));
  $(".picks").addEventListener("keydown", (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const all = $$(".picks button");
    const next = all[(all.indexOf(document.activeElement) + step + all.length) % all.length];
    next.focus();
    next.click();
  });
  const dial = $(".turner input");
  dial.addEventListener("input", () => {
    turn = (dial.value * Math.PI) / 180;
    fill(dial);
  });

  /* Tabbing to something in a scene brings that scene up. */
  story.addEventListener("focusin", (e) => {
    const n = scenes.findIndex((s) => s.contains(e.target));
    if (n >= 0 && Math.abs(progress - n) > 0.35) travel(n);
  });

  const seen = { hover: null };
  function hover() {
    const at = Math.round(progress);
    const layer = at === LAST ? picked : layers[at];
    let best = null;
    if (hand && layer?.seats && Math.abs(progress - at) < 0.1 && !drag)
      layer.seats.forEach((s, i) => {
        const [x, y] = s.px && at !== LAST ? [s.px.x, s.px.y] : s.px && !dust.turned ? [s.px.x, s.px.y] : (() => { const [px, py] = dust.project(s.at); return [(px / (W / H) + 1) * W / 2, ((1 - py) * H) / 2]; })();
        const reach = Math.max(s.px?.r ?? 0, 12) + 4;
        const far = view === "rank" && at === LAST ? (Math.abs(x - hand.x) < s.px.r / 2 && hand.y > space(LAST).y ? 0 : 99) : Math.hypot(x - hand.x, y - hand.y);
        if (far < reach && (!best || far < best.far)) best = { far, x, y: y - Math.min(s.px?.r ?? 8, 60), d: ideas[i] };
      });
    tag.classList.toggle("on", !!best);
    if (!best) return void (seen.hover = null);
    if (seen.hover !== best.d) tag.innerHTML = `${best.d.name}<span>${author(best.d)}. ${pct(best.d.growth)} a year, worst fall ${pct(best.d.fall)}. ${RESULTS[best.d.state]}.</span>`;
    seen.hover = best.d;
    const half = tag.offsetWidth / 2 + 10;
    tag.style.transform = `translate(${clamp(best.x, half, W - half)}px,${Math.max(best.y - 12, 120)}px) translate(-50%,-100%)`;
  }

  function wire() {
    if (!picked.axes) return;
    const at = (p) => { const [x, y] = dust.project(p); return [(x / (W / H) + 1) * W / 2, ((1 - y) * H) / 2]; };
    const lines = $$("line", wires);
    const texts = $$("text", wires);
    picked.axes.forEach(([a, b], i) => {
      const [[x1, y1], [x2, y2]] = [at(a), at(b)];
      Object.entries({ x1, y1, x2, y2 }).forEach(([k, v]) => lines[i].setAttribute(k, v.toFixed(1)));
      texts[i].setAttribute("x", i === 2 ? x2 : (x1 + x2) / 2);
      texts[i].setAttribute("y", i === 2 ? y2 - 12 : Math.max(y1, y2) + 24);
    });
  }

  let then = performance.now();
  let slow = 1 / 60;
  let since = 0;
  let last = 0;
  let watch = true;
  let ready = false;
  let asked = KEYS[0];
  let lost = false;
  let chapter = -1;
  const chapters = $$(".chapters button");
  chapters.forEach((c, n) => c.addEventListener("click", () => travel(n, true)));
  let lean = [0, 0];
  function frame(now) {
    const dt = clamp((now - then) / 1000, 0.001, 1 / 20);
    then = now;
    if (live) {
      const deep = clamp((scrollY - story.offsetTop) / (STEP * screen()), 0, LAST);
      /* Past the last scene, scrolling turns through the ways of seeing. */
      const turnTo = KEYS[Math.round(clamp(((scrollY - story.offsetTop) / screen() - LAST * STEP) / PER_VIEW, 0, KEYS.length - 1))];
      if (turnTo !== asked) {
        asked = turnTo;
        if (deep >= LAST - 0.01 || view !== KEYS[0]) choose(turnTo);
      }
      const from = Math.min(Math.floor(deep), LAST - 1);
      const t = calm ? Math.round(deep - from) : ease(clamp((deep - from - 0.28) / 0.44));
      const was = progress;
      progress = from + t;
      const layer = (n) => (n === LAST ? picked : layers[n]);
      if (swap < 1) swap = Math.min(1, swap + dt / 1.15);
      const [a, b, m] = progress > LAST - 0.002 && before && swap < 1 ? [before, picked, ease(swap)] : [layer(from), layer(from + 1), t];
      const turned = view === "space" && progress > LAST - 0.5;
      if (!drag) {
        turn += spin * dt;
        spin *= Math.exp(-dt * 2.2);
        if (turned && !calm && Math.abs(spin) < 0.05 && document.activeElement !== dial) turn += dt * 0.07;
      }
      const soft = calm ? 1 : 1 - Math.exp(-dt * 5);
      if (calm) spin = 0;
      const stood = `${dust.turn}`;
      dust.turned = turned;
      dust.turn = turned ? [mix(dust.turn[0], turn, soft), mix(dust.turn[1], -0.42, soft)] : [mix(dust.turn[0], 0, soft), mix(dust.turn[1], 0, soft)];
      if (!turned && Math.abs(dust.turn[0]) < 0.002) turn = -0.56;
      const lay = progress < 1.5 ? 1 : 0.25;
      const aim = hand && !calm ? [(hand.x / W - 0.5) * 0.09 * lay, (hand.y / H - 0.5) * 0.04 * lay] : [0, 0];
      lean = [mix(lean[0], aim[0], soft), mix(lean[1], aim[1], soft)];
      dust.lean = lean;
      dust.shade = clamp(1.6 - progress);
      dust.push = mix(dust.push, hand && hand.moved > now - 900 && !turned && !calm ? 1 : 0, soft);
      if (hand) {
        dust.hand = [(hand.x / W * 2 - 1) * (W / H), 1 - (hand.y / H) * 2, clamp(hand.vx, -3, 3), clamp(-hand.vy, -3, 3)];
        hand.vx *= 0.86;
        hand.vy *= 0.86;
      }
      /* Without movement, a new picture is drawn only when something has changed. */
      if (calm && (was !== progress || stood !== `${dust.turn}`)) dust.snap = true;
      if (!calm || dust.snap) dust.frame(dt, a.buffers, b.buffers, m);
      if (before && swap >= 1) {
        before = null;
      }
      scenes.forEach((s, n) => {
        const o = clamp(1 - Math.abs(progress - n) * 2.6);
        s.style.opacity = o;
        s.style.transform = `translateY(${((n - progress) * 46).toFixed(1)}px)`;
        s.classList.toggle("on", o > 0.5);
      });
      const end = clamp((progress - LAST + 0.18) * 6) * (swap < 0.55 ? 0 : 1);
      labels.style.opacity = end;
      wires.style.opacity = end;
      digits.style.opacity = view === "numbers" ? clamp((progress - LAST + 0.18) * 6) : 0;
      $$("div", named).forEach((n) => (n.style.opacity = clamp(1 - Math.abs(progress - n.dataset.at) * 7)));
      const here = Math.round(progress);
      if (here !== chapter) {
        chapter = here;
        chapters.forEach((c, n) => (n === here ? c.setAttribute("aria-current", "true") : c.removeAttribute("aria-current")));
      }
      wire();
      hover();
      /* A slow graphics chip gets a softer picture. If that gains nothing, the browser itself is capped, as in Low Power Mode. */
      slow = mix(slow, dt, 0.02);
      since += dt;
      if (watch && since > 2.5 && slow > 0.024) {
        const helped = !last || slow < last * 0.9;
        last = slow;
        since = 0;
        watch = helped && ratio > 1;
        ratio = helped ? Math.max(1, ratio * 0.75) : sharp;
        dust.resize(W, H, ratio);
      }
    }
    if (live) requestAnimationFrame(frame);
  }

  /* Nothing is drawn while the story is off the screen. */
  new IntersectionObserver(([e]) => {
    const was = live;
    live = e.isIntersecting && !lost;
    if (live && !was && ready) requestAnimationFrame(frame);
  }).observe(story);
  stage.addEventListener("pointermove", (e) => {
    const box = stage.getBoundingClientRect();
    const [x, y] = [e.clientX - box.left, e.clientY - box.top];
    if (drag) {
      turn = drag.turn + (x - drag.x) * 0.0065;
      spin = clamp((x - (hand?.x ?? x)) * 0.35, -4, 4);
      dial.value = ((((turn * 180) / Math.PI + 180) % 360) + 360) % 360 - 180;
      fill(dial);
    }
    if (e.pointerType === "touch" && !drag) return;
    hand = { x, y, vx: hand ? hand.vx * 0.5 + (x - hand.x) * 0.06 : 0, vy: hand ? hand.vy * 0.5 + (y - hand.y) * 0.06 : 0, moved: performance.now() };
  }, { passive: true });
  stage.addEventListener("pointerleave", () => (hand = null));
  stage.addEventListener("pointerdown", (e) => {
    if (!dust.turned || e.target.closest("button, input, a")) return;
    drag = { x: e.clientX - stage.getBoundingClientRect().left, turn };
    spin = 0;
    stage.setPointerCapture(e.pointerId);
  });
  ["pointerup", "pointercancel"].forEach((ev) => stage.addEventListener(ev, () => { drag = null; if (matchMedia("(hover: none)").matches) hand = null; }));
  dust.gl.canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); lost = true; live = false; fallback(); });
  let size = [innerWidth, 0];
  /* While a window is being dragged the picture only stretches; the points are laid out again once it settles. */
  let settle = 0;
  new ResizeObserver(() => {
    const now = [stage.clientWidth, stage.clientHeight];
    if (!ready || (now[0] === size[0] && Math.abs(now[1] - size[1]) < 2)) return;
    size = now;
    clearTimeout(settle);
    settle = setTimeout(measure, 140);
  }).observe(stage);

  controls();
  fill(dial);
  await document.fonts.ready;
  size = [stage.clientWidth, stage.clientHeight];
  measure();
  if (!calm && scrollY < innerHeight) dust.scatter(1.5);
  document.documentElement.classList.add("alive");
  ready = true;
  window.DUST = { get ratio() { return ratio; }, go: (n) => travel(n), get view() { return view; }, get progress() { return progress; } };
  requestAnimationFrame(frame);
}
tell().catch(fallback);

