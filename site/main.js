import { Dust, loadDays, makeLayouts } from "./dust.js";
import Lenis from "./vendor/lenis.js";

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

/* Wheel scrolling with weight. Keyboards, touch and reduced motion keep the browser's own. */
const lenis = calm ? null : new Lenis({ lerp: 0.075, wheelMultiplier: 1.05, anchors: { offset: -60 }, autoRaf: true });

/* Downloads name the visitor's system when it is one we build for. */
const system = /Mac/.test(navigator.platform) && !navigator.maxTouchPoints ? "Mac" : /Linux/.test(navigator.platform) && !/Android/.test(navigator.userAgent) ? "Linux" : "";
if (system) $$(".get:not(.small)").forEach((a) => (a.textContent = `Download for ${system}`));

/* Navigation */
{
  const nav = $("#nav");
  const glide = $(".glide");
  const preview = $(".preview");
  const triggers = $$("[aria-controls=sheet]");
  preview.innerHTML = ["round", "views", "chart", "copilot", "checks", "veto"].map((n) => `<img data-n="${n}" alt="" loading="lazy" src="shots/${n}.webp">`).join("");
  const show = (n) => $$("img", preview).forEach((i) => i.classList.toggle("on", i.dataset.n === n));
  const open = (on) => {
    nav.classList.toggle("open", on);
    triggers.forEach((t) => t.setAttribute("aria-expanded", on));
  };
  show("round");
  $$(".links > a, .links > button").forEach((el) =>
    el.addEventListener("pointerenter", () => {
      glide.style.cssText = `opacity:1;width:${el.offsetWidth}px;transform:translateX(${el.offsetLeft}px)`;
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
  map: { say: "Each ball is one strategy. Up is more growth a year. Left is a smaller worst fall, the biggest drop from a high.", make: (l, box) => l.map(box) },
  rank: { say: "Every strategy from first to last.", sorts: true, make: (l, box, by) => l.rank(box, by) },
  market: { say: "What each strategy trades.", make: (l, box) => l.groups(box, ["Crypto", "Stocks, bonds, gold and more", "US sectors", "US index funds"].map((name) => ({ name, list: ideas.filter((d) => d.market === name) }))) },
  author: { say: "Who came up with it.", make: (l, box) => l.groups(box, [["Random", 0], ["Published", 1], ["Written by AI", 2]].map(([name, kind]) => ({ name, list: ideas.filter((d) => d.kind === kind) }))) },
  result: { say: "How far each strategy got.", make: (l, box) => l.groups(box, RESULTS.map((name, state) => ({ name, list: ideas.filter((d) => d.state === state) }))) },
  space: { say: "Higher is more growth. Drag to turn it.", turns: true, make: (l, box) => l.space(box) },
  numbers: { say: "Every result, sorted. The bars are drawn to scale.", sorts: true, make: (l, box, by) => l.numbers(box, by) },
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
  const narrow = innerWidth < 760;
  const data = await loadDays("days.bin.gz", narrow ? 2 : 1);
  const dust = new Dust($("canvas", stage), data.days.length);
  const tag = $(".tag");
  let ratio = Math.min(devicePixelRatio || 1, 2);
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
    const side = clamp(W * 0.05, 18, 80);
    const w = Math.min(W - side * 2, 1280);
    return { x: (W - w) / 2, y: top, w, h: Math.max(H - top - (narrow ? 34 : 56), 180) };
  };

  const build = (made) => ({ ...made, buffers: dust.layout(made) });
  function pick() {
    const box = space(LAST);
    const v = VIEWS[view];
    const inner = view === "map" || view === "rank" ? { ...box, x: box.x + (narrow ? 38 : 64), w: box.w - (narrow ? 44 : 72), h: box.h - 30 } : box;
    return build(v.make(make, inner, by));
  }

  function showLabels() {
    const { rules = [], ticks = [], foot, notes = [], heads = [], pivot } = picked;
    const box = space(LAST);
    const low = Math.max(0, ...rules.map((r) => r.y));
    labels.innerHTML = rules.map((r) => `<i style="top:${r.y}px;left:${box.x}px;width:${box.w}px"><b>${r.text}</b></i>`).join("")
      + ticks.map((t) => `<span class="mid" style="left:${t.x}px;top:${low + 8}px">${t.text}</span>`).join("")
      + (foot ? `<span style="left:${box.x + (narrow ? 38 : 64)}px;top:${low + 8}px">${foot}</span>` : "")
      + (narrow ? "" : notes.map((n) => `<span class="aside" style="left:${n.x + 24}px;top:${n.y - 11}px">${n.text}</span>`).join(""))
      + heads.map((h) => `<span class="mid head" style="left:${h.x}px;top:${h.y}px"><b>${h.count}</b>${narrow ? h.text.replace(" and more", "") : h.text}</span>`).join("");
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
      return `<p class="${cls}" style="left:${s.x}px;top:${s.y + s.r * 1.16}px">${d.name.split(narrow && !cls ? /[:,]/ : ":")[0]}<span>${d.state === 2 ? "Vetoed by ChatGPT" : cls ? `${author(d)}, ${d.market.split(",")[0].toLowerCase()}` : author(d)}</span></p>`;
    };
    named.innerHTML = [3, 4].map((n) => `<div data-at="${n}">${ideas.filter((d) => (n === 3 ? d.state : d.state >= 2)).map((d) => line(d, layers[n], n === 4 && d.state === 3 ? "big" : "")).join("")}</div>`).join("");
  }

  function measure() {
    layers.forEach((l) => dust.drop(l.buffers));
    if (picked) dust.drop(picked.buffers);
    if (before) dust.drop(before.buffers);
    before = null;
    W = stage.clientWidth;
    H = stage.clientHeight;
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
      wire();
      hover();
      /* A slow graphics chip gets a softer picture before it gets a stutter. */
      slow = mix(slow, dt, 0.02);
      if (slow > 0.024 && ratio > 1) {
        ratio = Math.max(1, ratio * 0.75);
        slow = 1 / 60;
        dust.resize(W, H, ratio);
      }
    }
    requestAnimationFrame(frame);
  }

  new IntersectionObserver(([e]) => (live = e.isIntersecting)).observe(story);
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
  dust.gl.canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); live = false; fallback(); });
  let size = [innerWidth, 0];
  new ResizeObserver(() => {
    const now = [stage.clientWidth, stage.clientHeight];
    if (now[0] === size[0] && Math.abs(now[1] - size[1]) < 2) return;
    size = now;
    measure();
  }).observe(stage);

  controls();
  fill(dial);
  await document.fonts.ready;
  size = [stage.clientWidth, stage.clientHeight];
  measure();
  if (!calm && scrollY < innerHeight) dust.scatter(1.5);
  document.documentElement.classList.add("alive");
  window.DUST = { get ratio() { return ratio; }, go: (n) => scrollTo({ top: story.offsetTop + n * STEP * innerHeight, behavior: "instant" }), get progress() { return progress; } };
  requestAnimationFrame(frame);
}
tell().catch(fallback);

/* The checks */
{
  const ids = ["history", "trades", "sharpe", "benchmark", "alpha", "validation", "dsr", "perturbation", "costs", "delay", "drawdown", "timing", "pbo"];
  const icon = (ok) => `<svg viewBox="0 0 16 16" fill="none" stroke="var(${ok ? "--green" : "--red"})" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${ok ? "M3 8.5l3.2 3.2L13 5" : "M4 4l8 8M12 4l-8 8"}"/></svg>`;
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

/* The odds */
{
  const box = $("#odds");
  const svg = $(".fan", box);
  const input = $("input", box);
  let to = "bold";
  let fan = odds.bold.fan.map((r) => [...r]);
  const small = matchMedia("(max-width: 960px)");
  let right = 640;
  const X = (m) => 60 + (m / 12) * (right - 60);
  const Y = (v) => 400 - ((v - 0.6) / 1.45) * 370;
  function draw() {
    right = small.matches ? 330 : 640;
    svg.setAttribute("viewBox", small.matches ? "0 0 440 445" : "0 0 760 445");
    const start = Math.round(50 * 200 ** (input.value / 100) / 10) * 10;
    $("output", box).textContent = usd(start);
    fill(input);
    const line = (k, back) => { const p = fan.map((r, m) => `${X(m).toFixed(1)},${Y(r[k]).toFixed(1)}`); return (back ? p.reverse() : p).join("L"); };
    const last = fan[12];
    const o = odds[to];
    const ends = [[4, "1 in 20 ends above"], [2, "Middle"], [0, "1 in 20 ends below"]];
    svg.innerHTML = `<title>After a year: middle ${usd(last[2] * start)}, one in twenty below ${usd(last[0] * start)}, one in twenty above ${usd(last[4] * start)}</title>
      <line x1="60" x2="${right}" y1="${Y(1)}" y2="${Y(1)}" stroke="var(--line)"/><text x="0" y="${Y(1) + 5}">${usd(start)}</text>
      <path d="M${line(4)}L${line(0, true)}Z" fill="var(--blue)" opacity=".13"/><path d="M${line(3)}L${line(1, true)}Z" fill="var(--blue)" opacity=".22"/>
      <path d="M${line(2)}" fill="none" stroke="var(--blue)" stroke-width="2.5"/>
      ${ends.map(([k, t]) => `<circle cx="${right}" cy="${Y(last[k])}" r="4" fill="var(--blue)"/><text class="big" x="${right + 12}" y="${Y(last[k]) - 2}">${usd(last[k] * start)}</text><text x="${right + 12}" y="${Y(last[k]) + 16}">${t.replace("1 in 20 ends ", "1 in 20 ")}</text>`).join("")}
      <text x="60" y="432">Today</text><text x="${right}" y="432" text-anchor="end">A year from now</text>
`;
    $(".outcome", box).textContent = `${o.by}: ${Math.round(o.lose * 100)} in 100 end the year lower, ${o.double < 0.001 ? "almost none double" : `${Math.round(o.double * 100)} in 100 double at some point`}.`;
  }
  small.addEventListener("change", draw);
  segment($(".seg", box), (i) => {
    to = ["balanced", "bold"][i];
    const from = fan.map((r) => [...r]);
    const goal = odds[to].fan;
    const began = performance.now();
    (function step(now) {
      const t = calm ? 1 : 1 - (1 - clamp((now - began) / 600)) ** 3;
      fan = from.map((r, m) => r.map((v, k) => mix(v, goal[m][k], t)));
      draw();
      if (t < 1) requestAnimationFrame(step);
    })(began);
  });
  input.addEventListener("input", draw);
  draw();
}

/* The end */
{
  const box = $("#end");
  const input = $("input", box);
  const status = $(".status", box);
  let last = "";
  let pot = null;
  const update = () => {
    const money = 8 * 125 ** (input.value / 1000);
    const over = money <= 10;
    fill(input);
    $(".money", box).textContent = usd(over ? 10 : money);
    input.setAttribute("aria-valuetext", usd(over ? 10 : money));
    box.classList.toggle("over", over);
    pot?.set(over ? 10 : money, over);
    const text = over
      ? "Shut down for good. Everything is sold, nothing is owed, and it cannot restart. You keep the record of every idea, every trade and what went wrong."
      : money < 60 ? "Down. Strategies that hit their loss limit are sold, reviewed and never used here again. It thinks again with what is left."
      : money < 130 ? "Started with $100. It trades only what passed the checks. With nothing good enough, it waits in cash."
      : money < 200 ? "Growing. It still cannot borrow, and each strategy keeps its own loss limit."
      : "Doubled. You get a message, and it carries on.";
    if (text !== last) status.textContent = last = text;
  };
  input.addEventListener("input", update);
  update();

  /* The coins load only when the reader gets close. */
  const canvas = $(".pot canvas", box);
  const near = new IntersectionObserver(async ([e]) => {
    if (!e.isIntersecting) return;
    near.disconnect();
    try {
      const { makePot } = await import("./pot.js");
      pot = makePot(canvas, calm);
      let live = false;
      let then = performance.now();
      const size = () => pot.size(canvas.parentElement.clientWidth, canvas.parentElement.clientHeight, Math.min(devicePixelRatio || 1, 2));
      size();
      new ResizeObserver(size).observe(canvas.parentElement);
      new IntersectionObserver(([v]) => {
        if (v.isIntersecting && !live) update();
        live = v.isIntersecting;
      }).observe(canvas);
      if (!calm) box.addEventListener("pointermove", (v) => v.pointerType !== "touch" && pot.turn((v.clientX / innerWidth - 0.5) * 0.7), { passive: true });
      requestAnimationFrame(function loop(now) {
        if (live) pot.frame((now - then) / 1000);
        then = now;
        requestAnimationFrame(loop);
      });
      box.classList.add("solid");
    } catch {
      canvas.remove();
    }
  }, { rootMargin: "120% 0px" });
  near.observe(box);
}

/* The glass: scrolling moves the camera along real candles to the sealed ones. */
if (!calm) {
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
