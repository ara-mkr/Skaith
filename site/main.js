import { Dust, loadDays, makeLayouts } from "./dust.js";
import Lenis from "./vendor/lenis.js";

document.documentElement.classList.add("run");
const $ = (q, el = document) => el.querySelector(q);
const $$ = (q, el = document) => [...el.querySelectorAll(q)];
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const mix = (a, b, t) => a + (b - a) * t;
const ease = (t) => t * t * (3 - 2 * t);
const pct = (v, d = 0) => `${(v * 100).toFixed(d).replace("-", "\u2212")}%`;
const usd = (v) => `$${Math.round(v).toLocaleString("en-US")}`;
const { reports, checks, odds } = window.ROUND;
const ideas = window.ROUND.ideas.map(([name, kind, by, market, growth, fall, sharpe, state], i) => ({ name, kind, by, market, growth, fall, sharpe, state, i }));
const RESULTS = ["Beaten", "Checked, no money", "Vetoed", "Got money"];
const author = (d) => (d.by === "Generated" ? "Random" : d.by);
/* Styles go in through the object model, so the page's policy needs no inline styles. */
const css = (el, text) => text.split(";").forEach((rule) => {
  const at = rule.indexOf(":");
  if (at > 0) el.style.setProperty(rule.slice(0, at).trim(), rule.slice(at + 1).trim());
});
const fill_in = (el, html) => {
  el.innerHTML = html;
  $$("[data-s]", el).forEach((n) => css(n, n.dataset.s));
};
const touch = matchMedia("(pointer: coarse)").matches;
/* A small machine, or a visitor saving data, gets fewer points and no film. */
const saving = !!navigator.connection?.saveData;
const weak = saving || navigator.hardwareConcurrency <= 4 || navigator.deviceMemory <= 4;

/* Wheel scrolling with weight. Keyboards, touch and reduced motion keep the browser's own. */
const lenis = calm || touch ? null : new Lenis({ lerp: 0.075, wheelMultiplier: 1.05, anchors: { offset: -60 }, autoRaf: true });

/* Downloads name the visitor's system when it is one we build for. */
const system = /Mac/.test(navigator.platform) && !navigator.maxTouchPoints ? "Mac" : /Linux/.test(navigator.platform) && !/Android/.test(navigator.userAgent) ? "Linux" : "";
if (system) $$(".get:not(.small)").forEach((a) => (a.textContent = `Download for ${system}`));

/* Navigation */
{
  const nav = $("#nav");
  const glide = $(".glide");
  const preview = $(".preview");
  const triggers = $$("[aria-controls=sheet]");
  /* The menu's pictures are only fetched once somebody opens it. */
  preview.innerHTML = ["round", "views", "chart", "copilot", "checks", "veto"].map((n) => `<img data-n="${n}" alt="">`).join("");
  let wanted = "round";
  const show = (n) => {
    wanted = n;
    $$("img", preview).forEach((i) => {
      if (i.dataset.n === n && nav.classList.contains("open") && preview.offsetParent && !i.src) i.src = `shots/small/${n}.webp`;
      i.classList.toggle("on", i.dataset.n === n);
    });
  };
  const open = (on) => {
    nav.classList.toggle("open", on);
    triggers.forEach((t) => t.setAttribute("aria-expanded", on));
    if (on) show(wanted);
  };
  show("round");
  $$(".links > a, .links > button").forEach((el) =>
    el.addEventListener("pointerenter", () => {
      css(glide, `opacity:1;width:${el.offsetWidth}px;transform:translateX(${el.offsetLeft}px)`);
      if (el.tagName === "A") open(false);
    }),
  );
  $(".links").addEventListener("pointerleave", () => (glide.style.opacity = 0));
  triggers.forEach((t) => t.addEventListener("click", () => open(!nav.classList.contains("open"))));
  nav.addEventListener("pointerleave", () => matchMedia("(hover: hover)").matches && open(false));
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !nav.classList.contains("open")) return;
    open(false);
    triggers.find((t) => t.offsetParent)?.focus();
  });
  $$(".menu a").forEach((a) => {
    ["pointerenter", "focus"].forEach((ev) => a.addEventListener(ev, () => a.dataset.shot && show(a.dataset.shot)));
    a.addEventListener("click", () => open(false));
  });
  const stick = () => nav.classList.toggle("stuck", scrollY > 24);
  addEventListener("scroll", stick, { passive: true });
  stick();
}

/* The story. Real market days gather into 118 ideas, compete, and then rearrange any way the visitor likes. */
const story = $(".story");
const stage = $(".stage");
const scenes = $$(".scene");
const marks = $(".marks");
const said = $(".said");
const STEP = 1.15; // screens of scrolling between two scenes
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

function fallback() {
  document.documentElement.classList.add("plain");
  $$(".poster").forEach((i) => (i.src = i.dataset.src));
}

{
  const rows = [...ideas].sort((a, b) => b.state - a.state || b.sharpe - a.sharpe);
  $(".table .scroll").innerHTML = `<table><thead><tr><th scope="col">Strategy</th><th scope="col">From</th><th scope="col">Market</th><th scope="col">Growth a year</th><th scope="col">Worst fall</th><th scope="col">Return for risk (Sharpe)</th><th scope="col">Result</th></tr></thead><tbody>${rows.map((d) => `<tr><th scope="row">${d.name}</th><td>${author(d)}</td><td>${d.market}</td><td>${pct(d.growth, 1)}</td><td>${pct(d.fall)}</td><td>${d.sharpe.toFixed(2).replace("-", "\u2212")}</td><td>${RESULTS[d.state]}</td></tr>`).join("")}</tbody></table>`;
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
    return { x: (W - w) / 2, y: top, w, h: Math.max(H - top - (narrow || H < 560 ? 40 : 56), H < 560 ? 110 : 180) };
  };

  const build = (made) => ({ ...made, buffers: dust.layout(made) });
  function pick() {
    const box = space(LAST);
    const v = VIEWS[view];
    const inner = view === "map" || view === "rank" ? { ...box, x: box.x + (narrow ? 38 : 64), w: box.w - (narrow ? 44 : 72), h: box.h - 30 } : box;
    return build(v.make(make, inner, by));
  }

  function showLabels() {
    const { rules = [], ticks = [], foot, notes: found = [], heads = [], pivot } = picked;
    const box = space(LAST);
    const low = Math.max(0, ...rules.map((r) => r.y));
    /* Names never sit on top of each other. */
    const notes = found.map((n) => ({ ...n })).sort((a, b) => a.y - b.y);
    notes.forEach((n, i) => i && (n.y = Math.max(n.y, notes[i - 1].y + 24)));
    fill_in(labels, rules.map((r) => `<i data-s="top:${r.y}px;left:${box.x}px;width:${box.w}px"><b>${r.text}</b></i>`).join("")
      + ticks.map((t) => `<span class="mid" data-s="left:${t.x}px;top:${low + 8}px">${t.text}</span>`).join("")
      + (foot ? `<span data-s="left:${box.x + (narrow ? 38 : 64)}px;top:${low + 8}px">${foot}</span>` : "")
      + (narrow ? "" : notes.map((n) => `<span class="aside" data-s="left:${n.x + 24}px;top:${n.y - 11}px">${n.text}</span>`).join(""))
      + heads.map((h) => `<span class="mid head" data-s="left:${h.x}px;top:${h.y}px"><b>${h.count}</b>${narrow ? h.text.replace(" and more", "") : h.text}</span>`).join(""));
    if (pivot) dust.pivot = pivot;
    wires.innerHTML = picked.axes ? picked.axes.map(([, , t]) => `<line/><text>${t}</text>`).join("") : "";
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

  function names() {
    const line = (d, where, cls = "") => {
      const s = where.seats[d.i].px;
      return `<p class="${cls}" data-s="left:${s.x}px;top:${s.y + s.r * 1.16}px">${d.name.split(narrow && !cls ? /[:,]/ : ":")[0]}<span>${d.state === 2 ? "Vetoed by ChatGPT" : cls ? `${author(d)}, ${d.market.split(",")[0].toLowerCase()}` : author(d)}</span></p>`;
    };
    fill_in(named, [3, 4].map((n) => `<div data-at="${n}">${ideas.filter((d) => (n === 3 ? d.state : d.state >= 2)).map((d) => line(d, layers[n], n === 4 && d.state === 3 ? "big" : "")).join("")}</div>`).join(""));
  }

  function measure() {
    layers.forEach((l) => dust.drop(l.buffers));
    if (picked) dust.drop(picked.buffers);
    if (before) dust.drop(before.buffers);
    before = null;
    W = stage.clientWidth;
    H = stage.clientHeight;
    narrow = W < 760;
    dust.resize(W, H, ratio);
    make = makeLayouts(data, ideas, { W, H });
    layers = [make.hero(), make.days(), make.ideas(space(2)), make.eleven(space(3)), make.two(space(4))].map(build);
    picked = pick();
    names();
    showLabels();
    dust.snap = true;
  }

  function choose(nextView, nextBy = by) {
    if (nextView === view && nextBy === by) return;
    if (before) dust.drop(before.buffers);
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
  $$(".picks button").forEach((b) => b.addEventListener("click", () => choose(b.dataset.view)));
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
    if (n >= 0 && Math.abs(progress - n) > 0.35) scrollTo({ top: story.offsetTop + n * STEP * innerHeight, behavior: "instant" });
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
  let lost = false;
  let chapter = -1;
  const chapters = $$(".chapters button");
  chapters.forEach((c, n) => c.addEventListener("click", () => scrollTo({ top: story.offsetTop + n * STEP * innerHeight, behavior: calm ? "instant" : "smooth" })));
  let lean = [0, 0];
  function frame(now) {
    const dt = clamp((now - then) / 1000, 0.001, 1 / 20);
    then = now;
    if (live) {
      const deep = clamp((scrollY - story.offsetTop) / (STEP * innerHeight), 0, LAST);
      const from = Math.min(Math.floor(deep), LAST - 1);
      const t = calm ? Math.round(deep - from) : ease(clamp((deep - from - 0.22) / 0.56));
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
      const soft = 1 - Math.exp(-dt * 5);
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
      if (calm && was !== progress) dust.snap = true;
      if (!calm || dust.snap || turned || drag) dust.frame(dt, a.buffers, b.buffers, m);
      if (before && swap >= 1) {
        dust.drop(before.buffers);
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
      wires.style.opacity = picked.axes ? end : 0;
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
  window.DUST = { get ratio() { return ratio; }, go: (n) => scrollTo({ top: story.offsetTop + n * STEP * innerHeight, behavior: "instant" }), get progress() { return progress; } };
  requestAnimationFrame(frame);
}
tell().catch(fallback);

/* The checks */
{
  const ids = ["history", "trades", "sharpe", "benchmark", "alpha", "validation", "dsr", "perturbation", "costs", "delay", "drawdown", "timing", "pbo"];
  const icon = (ok) => `<svg viewBox="0 0 16 16" fill="none" stroke="var(${ok ? "--ink" : "--amber"})" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${ok ? "M3 8.5l3.2 3.2L13 5" : "M4 4l8 8M12 4l-8 8"}"/></svg>`;
  const rows = $(".rows");
  const detail = $(".detail");
  const ends = { 3: "Got money.", 2: "Passed, then vetoed by ChatGPT.", 1: "Got nothing." };
  rows.innerHTML = reports.map((r, i) => `<li><button type="button" aria-pressed="false" data-i="${i}"><span class="n">${r.name}</span><span class="pips" aria-hidden="true">${ids.map((id) => `<i class="${r.checks[id] ? (r.checks[id][0] ? "" : "no") : "na"}"></i>`).join("")}</span><span class="sr">${ids.filter((id) => r.checks[id]?.[0]).length} of ${Object.keys(r.checks).length} checks passed</span></button></li>`).join("");
  const pick = (i) => {
    const r = reports[i];
    $$("button", rows).forEach((b, k) => b.setAttribute("aria-pressed", k === i));
    const done = ids.filter((id) => r.checks[id]);
    detail.innerHTML = `<h3>${r.name}</h3><p>${r.by === "Generated" ? "Random idea" : r.by === "Published" ? "Published strategy" : `Written by ${r.by}`}. ${ends[r.state]}</p><ul>${done.map((id) => `<li title="${checks[id][1]}">${icon(r.checks[id][0])}<span>${checks[id][0]}<span class="sr">${r.checks[id][0] ? ", passed" : ", failed"}</span></span><em>${r.checks[id][1].replace("-", "\u2212")}</em></li>`).join("")}</ul>`;
  };
  rows.addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) pick(+b.dataset.i); });
  pick(0);
}

const fill = (input) => input.style.setProperty("--fill", `${((input.value - input.min) / (input.max - input.min)) * 100}%`);
const segment = (seg, onChange) => $$("button", seg).forEach((b, i, all) => b.addEventListener("click", () => {
  seg.dataset.at = i;
  all.forEach((x, k) => x.setAttribute("aria-pressed", k === i));
  onChange(i);
}));

/* The odds: a bad, a middle and a good year, month by month, in coins. */
{
  const box = $("#odds");
  const input = $(".months input", box);
  const canvas = $(".pot canvas", box);
  const labels = $$(".years p", box);
  let to = "bold";
  let pot = null;
  let touched = false;
  const update = () => {
    const month = +input.value;
    const o = odds[to];
    const money = [0, 2, 4].map((k) => o.fan[month][k] * 100);
    fill(input);
    $(".months output", box).textContent = month ? `Month ${month}` : "Today";
    labels.forEach((l, k) => ($("b", l).textContent = usd(money[k])));
    input.setAttribute("aria-valuetext", `${month ? `Month ${month}` : "Today"}: bad ${usd(money[0])}, middle ${usd(money[1])}, good ${usd(money[2])}`);
    pot?.set(money);
  };
  const say = () => {
    const o = odds[to];
    $(".outcome", box).textContent = `${to === "bold" ? "Bold" : "Balanced"} runs one strategy, ${o.by}. ${Math.round(o.lose * 100)} in 100 end the year with less than they started, and ${o.double < 0.001 ? "almost none double" : `${Math.round(o.double * 100)} in 100 double at some point`}.`;
  };
  segment($(".seg", box), (i) => {
    to = ["balanced", "bold"][i];
    say();
    update();
  });
  input.addEventListener("input", () => {
    touched = true;
    update();
  });
  const place = () => pot.places().forEach(([x, y], k) => (css(labels[k], `left:${(x * 100).toFixed(2)}%;top:${(y * 100).toFixed(2)}%`)));

  /* Plays the year once when it first comes into view. */
  function play() {
    input.value = 0;
    update();
    const tick = () => {
      if (touched || +input.value >= 12) return;
      input.value = +input.value + 1;
      update();
      setTimeout(tick, 420);
    };
    setTimeout(tick, 1100);
  }
  const near = new IntersectionObserver(async ([e]) => {
    if (!e.isIntersecting) return;
    near.disconnect();
    try {
      const { makePot } = await import("./pot.js");
      pot = makePot(canvas, calm);
      let live = false;
      let seen = false;
      let then = performance.now();
      const size = () => {
        pot.size(canvas.parentElement.clientWidth, canvas.parentElement.clientHeight, Math.min(devicePixelRatio || 1, weak ? 1 : 2));
        place();
      };
      box.classList.add("solid");
      size();
      new ResizeObserver(size).observe(canvas.parentElement);
      new IntersectionObserver(([v]) => {
        if (!v.isIntersecting || seen) return;
        seen = true;
        if (calm || touched) update();
        else play();
      }, { threshold: 0.35 }).observe(canvas);
      if (!calm) box.addEventListener("pointermove", (v) => v.pointerType !== "touch" && pot.turn((v.clientX / innerWidth - 0.5) * 0.34), { passive: true });
      let running = false;
      const loop = (now) => {
        pot.frame((now - then) / 1000);
        then = now;
        running = live;
        if (running) requestAnimationFrame(loop);
      };
      new IntersectionObserver(([v]) => {
        live = v.isIntersecting;
        if (live && !running) {
          running = true;
          then = performance.now();
          requestAnimationFrame(loop);
        }
      }).observe(canvas);
    } catch {
      canvas.remove();
    }
  }, { rootMargin: "120% 0px" });
  if (!weak) near.observe(box); // without the coins, the three figures stand alone
  say();
  update();
}

/* The mark: dust gathers into the eye and its candle as the three steps go by. */
{
  const box = $("#how");
  const pin = $(".pin", box);
  const canvas = $("canvas", box);
  const spot = $(".spot", box);
  const solid = $("img", spot);
  const steps = $$("li", box);
  const still = () => box.classList.remove("live");
  if (!calm && window.WebGL2RenderingContext) {
    box.classList.add("live");
    const near = new IntersectionObserver(async ([e]) => {
      if (!e.isIntersecting) return;
      near.disconnect();
      try {
        const { makeMark } = await import("./mark.js");
        const mark = await makeMark(canvas, weak ? 9000 : touch ? 16000 : 32000);
        let live = false, running = false, at = 0, hand = [-9999, -9999], push = 0, moved = 0;
        const size = () => {
          const a = pin.getBoundingClientRect();
          const b = solid.getBoundingClientRect();
          mark.size(a.width, a.height, Math.min(devicePixelRatio || 1, weak ? 1 : 2), { x: b.left - a.left, y: b.top - a.top, side: b.width });
        };
        const loop = (now) => {
          const r = box.getBoundingClientRect();
          /* Starts gathering as the section comes into view, and is whole well before it leaves. */
          const goal = clamp((innerHeight * 0.6 - r.top) / (r.height - innerHeight * 0.55));
          at += (goal - at) * 0.1;
          const whole = ease(clamp((at - 0.86) / 0.1));
          solid.style.opacity = whole;
          push += ((now - moved < 900 ? 1 : 0) - push) * 0.08;
          mark.draw(at, now / 1000, 1 - whole * 0.9, hand, push);
          steps.forEach((li, i) => li.classList.toggle("on", at > [0.08, 0.42, 0.72][i]));
          running = live;
          if (running) requestAnimationFrame(loop);
        };
        pin.addEventListener("pointermove", (v) => {
          const a = pin.getBoundingClientRect();
          hand = [v.clientX - a.left, v.clientY - a.top];
          moved = performance.now();
        }, { passive: true });
        canvas.addEventListener("webglcontextlost", (v) => { v.preventDefault(); live = false; still(); });
        new ResizeObserver(size).observe(pin);
        new IntersectionObserver(([v]) => {
          live = v.isIntersecting;
          if (live && !running) {
            running = true;
            size();
            requestAnimationFrame(loop);
          }
        }).observe(box);
      } catch {
        still();
      }
    }, { rootMargin: "100% 0px" });
    near.observe(box);
  }
}

/* Phones cannot run the app, so offer to pass the link to a computer. */
if (touch && !system) {
  $(".source").hidden = true;
  $$(".send").forEach((b) => {
    b.hidden = false;
    b.addEventListener("click", async () => {
      const link = "https://github.com/ara-mkr/Skaith/releases/latest";
      try {
        if (navigator.share) await navigator.share({ title: "Skaith", url: link });
        else {
          await navigator.clipboard.writeText(link);
          b.textContent = "Link copied";
        }
      } catch { /* the visitor closed the share sheet */ }
    });
  });
}

/* The glass: scrolling moves the camera along real candles to the sealed ones. */
if (!calm && !weak) {
  const box = $("#sealed");
  const canvas = $("canvas", box);
  const pen = canvas.getContext("2d");
  const COUNT = 97;
  const frames = Array(COUNT).fill(null);
  let live = false, at = 0, drawn = -1, ready = 0;
  const near = new IntersectionObserver(([e]) => {
    if (!e.isIntersecting) return;
    near.disconnect();
    /* Coarse to fine, so a slow connection still gets a whole move. */
    const order = [8, 4, 2, 1].flatMap((n) => frames.map((_, i) => i).filter((i) => i % n === 0 && (n === 8 || i % (n * 2))));
    const next = async () => {
      const i = order.shift();
      if (i === undefined) return;
      try {
        /* Decoded up front, so that drawing a frame never has to wait. */
        frames[i] = await createImageBitmap(await (await fetch(`art/glass/${String(i).padStart(2, "0")}.webp`)).blob());
        drawn = -1;
        if (++ready === 13) box.classList.add("ready");
      } catch { /* the still stays */ }
      next();
    };
    for (let k = 0; k < 4; k++) next();
  }, { rootMargin: "150% 0px" });
  near.observe(box);
  box.classList.add("rolls");
  const size = () => {
    const ratio = Math.min(devicePixelRatio || 1, 1.5);
    canvas.width = canvas.clientWidth * ratio;
    canvas.height = canvas.clientHeight * ratio;
    drawn = -1;
  };
  new ResizeObserver(size).observe(canvas);
  new IntersectionObserver(([e]) => { const was = live; live = e.isIntersecting; if (live && !was) requestAnimationFrame(roll); }).observe(box);
  const nearest = (i, step) => { while (i >= 0 && i < COUNT && !frames[i]) i += step; return frames[i] ? i : -1; };
  function roll() {
    const r = box.getBoundingClientRect();
    const goal = clamp(-r.top / (r.height - innerHeight)) * (COUNT - 1);
    at = mix(at, goal, 0.16);
    if (Math.abs(at - drawn) > 0.004 && ready >= 13) {
      drawn = at;
      const low = nearest(Math.floor(at), -1);
      const high = nearest(Math.ceil(at), 1);
      const paint = (i, a) => {
        if (i < 0) return;
        const { width: w, height: h } = frames[i];
        const s = Math.max(canvas.width / w, canvas.height / h);
        pen.globalAlpha = a;
        pen.drawImage(frames[i], (canvas.width - w * s) * mix(0.5, 0.72, at / (COUNT - 1)), (canvas.height - h * s) / 2, w * s, h * s);
      };
      paint(low < 0 ? high : low, 1);
      if (high > low && low >= 0) paint(high, (at - low) / (high - low));
    }
    if (live) requestAnimationFrame(roll);
  }
}

/* Pictures rise into place once. */
if (!calm) {
  const rise = new IntersectionObserver((all) => all.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); rise.unobserve(e.target); } }), { rootMargin: "0px 0px -12% 0px" });
  $$(".wall figure, .veto, .photo").forEach((f) => { f.classList.add("rises"); rise.observe(f); });
}
