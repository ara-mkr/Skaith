const $ = (q, el = document) => el.querySelector(q);
const $$ = (q, el = document) => [...el.querySelectorAll(q)];
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const mix = (a, b, t) => a + (b - a) * t;
const pct = (v, d = 0) => `${(v * 100).toFixed(d).replace("-", "\u2212")}%`;
const usd = (v) => `$${Math.round(v).toLocaleString("en-US")}`;
const { ideas, reports, checks, odds } = window.ROUND;

const SHOTS = [
  ["space", "AI spaces", "What each pot is worth, what it holds, and how far it is from being shut down."],
  ["copilot", "Copilot", "Ask about a market or describe an idea. Any figure that is not in a test result gets flagged."],
  ["report", "Reports", "Decades of prices where they exist. The newest fifth stays sealed until you choose to look, once."],
  ["checks", "Checks", "Double costs, a day late, small changes, old crashes. Failures are kept, not hidden."],
  ["chart", "Charts", "Candles, indicators, comparisons and a watchlist, from one minute to one week."],
  ["research", "Strategies", "Eight published ones to start from, an editor for your own, and a search that charges itself for every try."],
];

/* Downloads name the visitor's system when it is one we build for. */
const system = /Mac/.test(navigator.platform) && !navigator.maxTouchPoints ? "Mac" : /Linux/.test(navigator.platform) && !/Android/.test(navigator.userAgent) ? "Linux" : "";
if (system) $$(".get:not(.small)").forEach((a) => (a.textContent = `Download for ${system}`));

/* Navigation */
{
  const nav = $("#nav");
  const glide = $(".glide");
  const preview = $(".preview");
  const triggers = $$("[aria-controls=sheet]");
  preview.innerHTML = SHOTS.concat([["round"]]).map(([n]) => `<img data-n="${n}" alt="" loading="lazy" src="shots/${n}.webp">`).join("");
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
    a.addEventListener("click", () => {
      open(false);
      if (a.dataset.tab) selectTab(a.dataset.tab);
    });
  });
  const stick = () => nav.classList.toggle("stuck", scrollY > 24);
  addEventListener("scroll", stick, { passive: true });
  stick();
}

/* The story: 118 dots that spell $100, then compete until two are left. */
{
  const story = $(".story");
  const canvas = $("canvas", story);
  const ctx = canvas.getContext("2d");
  const stage = $(".stage");
  const tag = $(".tag");
  const key = $(".key");
  const scenes = $$(".scene");
  const COLORS = [[95, 116, 126], [238, 243, 245], [108, 176, 247]];
  const INK = [238, 243, 245];
  const dots = ideas.map(([name, kind, by, market, growth, fall, sharpe, state], i) => ({ name, kind, by, market, growth, fall, sharpe, state, i, seed: ((i * 7919) % 118) / 118 }));
  const survivors = dots.filter((d) => d.state === 3);
  const vetoed = dots.find((d) => d.state === 2);
  let W, H, area, layouts, small, current = [], pointer = null;

  const axis = [0, 0.05, 0.25, 0.5, 1].map((v) => stage.appendChild(Object.assign(document.createElement("span"), { className: "axis", textContent: pct(v) })));
  const across = stage.appendChild(Object.assign(document.createElement("span"), { className: "axis", textContent: "Worst fall" }));
  const picks = [...survivors, vetoed].map((d) => {
    const el = stage.appendChild(Object.assign(document.createElement("p"), { className: "pick" }));
    el.innerHTML = `${d.name}<span>${d === vetoed ? "Vetoed by ChatGPT" : d.market}</span>`;
    return el;
  });

  /* "$100" as strokes, sampled evenly so that every idea gets one dot. */
  const glyphs = (() => {
    const strokes = ["M58 42C58 26 45 19 31 19C15 19 4 28 4 43C4 74 59 63 59 95C59 111 47 119 31 119C15 119 3 111 3 95", "M31 3V11M31 127V135", "M84 40L110 19V119", "M194 69A30 50 0 1 0 134 69A30 50 0 1 0 194 69", "M276 69A30 50 0 1 0 216 69A30 50 0 1 0 276 69"];
    const paths = strokes.map((d) => {
      const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
      p.setAttribute("d", d);
      return [p, p.getTotalLength()];
    });
    const total = paths.reduce((s, [, l]) => s + l, 0);
    return dots.map((_, i) => {
      let at = ((i + 0.5) / dots.length) * total;
      const [p] = paths.find(([, l]) => (at < l ? true : ((at -= l), false))) ?? paths.at(-1);
      const { x, y } = p.getPointAtLength(at);
      return [x / 276, y / 276];
    });
  })();

  const up = (v) => Math.sign(v) * Math.sqrt(Math.abs(v)); // spreads the crowd near zero

  function measure() {
    const ratio = Math.min(devicePixelRatio || 1, 2);
    W = stage.clientWidth;
    H = stage.clientHeight;
    canvas.width = W * ratio;
    canvas.height = H * ratio;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    small = W < 961;
    const edge = Math.max((W - 1344) / 2, 0) + clamp(W * 0.04, 20, 56);
    area = small ? { x: 44, y: 112, w: W - 70, h: H * 0.36 } : { x: W * 0.52, y: H * 0.19, w: W - edge - W * 0.52, h: H * 0.6 };
    const { x, y, w, h } = area;
    const r = small ? 3 : clamp(w / 125, 3.5, 6);
    const word = Math.min(w, (h / 138) * 276);
    const order = [...dots].sort((a, b) => b.kind - a.kind || a.i - b.i);
    const cols = small ? 13 : 12;
    const gap = Math.min(w / cols, h / Math.ceil(118 / cols));
    const place = new Map(order.map((d, k) => [d, k]));
    const plotX = (d) => x + (d.fall / 0.8) * w;
    const plotY = (v) => y + h - ((up(v) - up(-0.08)) / (up(1.25) - up(-0.08))) * h;
    const losers = dots.filter((d) => d.state === 0);
    const pileCols = small ? 27 : 36;
    const pile = new Map(losers.map((d, k) => [d, [x + ((k % pileCols) + 0.5) * (w / pileCols), y + h + (small ? 22 : 46) + Math.floor(k / pileCols) * r * 2.7]]));
    const final = [...survivors, vetoed];
    const seat = (d) => (small ? [x + 12, y + 30 + final.indexOf(d) * (h / 2.9)] : [x + 28, y + h * (0.14 + 0.33 * final.indexOf(d))]);
    layouts = [
      (d) => [x + (small ? (w - word) / 2 : w - word) + glyphs[d.i][0] * word, y + (h - word / 2) / 2 + glyphs[d.i][1] * word, r, INK, 1],
      (d) => { const k = place.get(d); return [x + ((k % cols) + 0.5) * gap + (w - cols * gap), y + (Math.floor(k / cols) + 0.5) * gap, r * 1.15, COLORS[d.kind], 1]; },
      (d) => [plotX(d), plotY(Math.max(d.growth, -0.07)), r, COLORS[d.kind], 0.9],
      (d) => (d.state ? [plotX(d), plotY(d.growth), r * 1.9, COLORS[d.kind], 1] : [...pile.get(d), r * 0.8, COLORS[d.kind], 0.3]),
      (d) => (d.state >= 2 ? [...seat(d), d.state === 3 ? r * 3.4 : r * 2, d.state === 3 ? COLORS[d.kind] : [238, 123, 118], 1] : [...(pile.get(d) ?? [x + w * (0.1 + 0.1 * (d.i % 9)), y + h + (small ? 22 : 46)]), r * 0.8, COLORS[d.kind], 0.22]),
    ];
    [0, 0.05, 0.25, 0.5, 1].forEach((v, k) => (axis[k].style.cssText = `left:${x - 40}px;top:${plotY(v) - 10}px;`));
    across.style.cssText = `left:${x}px;top:${y + h + 14}px;`;
    picks.forEach((el, k) => { const [px, py] = seat(final[k]); el.style.cssText = `left:${px + r * 3.4 + 18}px;top:${py - 24}px;`; });
  }

  /* 0 to 4: which scene the reader is in, with the change happening between two scenes. */
  function progress() {
    const mid = innerHeight * (small ? 0.6 : 0.5);
    let at = 0;
    scenes.forEach((s, i) => {
      if (!i) return;
      const into = clamp((mid + innerHeight * 0.35 - s.getBoundingClientRect().top) / (innerHeight * 0.75));
      if (into) at = i - 1 + into;
    });
    return calm ? Math.round(at) : at;
  }

  let shown = -1;
  function draw() {
    const p = progress();
    const from = Math.min(Math.floor(p), 3);
    const t = p - from;
    ctx.clearRect(0, 0, W, H);
    const plot = clamp(1 - Math.abs(p - 2.5) * 1.4 + 0.7);
    if (plot > 0.01) {
      ctx.strokeStyle = `rgba(38,53,61,${plot})`;
      axis.forEach((a) => { const ly = parseFloat(a.style.top) + 10; ctx.beginPath(); ctx.moveTo(area.x, ly); ctx.lineTo(area.x + area.w, ly); ctx.stroke(); });
    }
    current = dots.map((d) => {
      const s = clamp(t * 1.5 - d.seed * 0.5);
      const e = s < 0.5 ? 4 * s ** 3 : 1 - (-2 * s + 2) ** 3 / 2;
      const a = layouts[from](d);
      const b = layouts[from + 1](d);
      let [x, y, r] = [mix(a[0], b[0], e), mix(a[1], b[1], e), mix(a[2], b[2], e)];
      const c = a[3].map((v, k) => Math.round(mix(v, b[3][k], e)));
      if (pointer && !small && p < 0.5) {
        const [dx, dy] = [x - pointer.x, y - pointer.y];
        const push = clamp(1 - Math.hypot(dx, dy) / 90) * 14;
        const len = Math.hypot(dx, dy) || 1;
        x += (dx / len) * push;
        y += (dy / len) * push;
      }
      ctx.globalAlpha = mix(a[4], b[4], e);
      ctx.fillStyle = `rgb(${c})`;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, 7);
      ctx.fill();
      return { d, x, y, r };
    });
    ctx.globalAlpha = 1;
    axis.forEach((a) => (a.style.opacity = plot));
    across.style.opacity = plot * clamp((2.5 - p) * 5);
    key.style.opacity = clamp((p - 0.7) * 4) * clamp((3.7 - p) * 4);
    picks.forEach((el) => (el.style.opacity = p > 3.75 ? 1 : 0));
    shown = p;
    hover();
  }

  function hover() {
    const near = pointer && current.map((c) => ({ ...c, far: Math.hypot(c.x - pointer.x, c.y - pointer.y) })).sort((a, b) => a.far - b.far)[0];
    const on = near && near.far < 26 && shown < 3.6;
    tag.classList.toggle("on", !!on);
    if (!on) return;
    const { d } = near;
    tag.innerHTML = `${d.name}<span>${d.by === "Generated" ? "Random" : d.by}, ${pct(d.growth)} a year, worst fall ${pct(d.fall)}</span>`;
    const half = tag.offsetWidth / 2 + 8;
    tag.style.left = `${clamp(near.x, half, W - half)}px`;
    tag.style.top = `${near.y - near.r - 10}px`;
  }

  let queued = false;
  const queue = () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; if (story.getBoundingClientRect().bottom > 0) draw(); });
  };
  measure();
  draw();
  addEventListener("scroll", queue, { passive: true });
  addEventListener("resize", () => { measure(); queue(); });
  document.addEventListener("pointermove", (e) => {
    const box = stage.getBoundingClientRect();
    pointer = e.pointerType === "touch" || e.clientY > box.bottom ? null : { x: e.clientX, y: e.clientY - box.top };
    queue();
  }, { passive: true });

  /* On load the dots gather into the number, once. */
  if (!calm && scrollY < 40) {
    const real = layouts[0];
    const began = performance.now();
    const gather = (now) => {
      const t = clamp((now - began) / 1500);
      layouts[0] = (d) => {
        const s = 1 - (1 - clamp(t * 1.6 - d.seed * 0.6)) ** 4;
        const [x, y, r, c] = real(d);
        return [mix(area.x + area.w * d.seed, x, s), mix(area.y + area.h * ((d.i * 37) % 118) / 118, y, s), r, c, s];
      };
      if (t >= 1) layouts[0] = real;
      draw();
      if (t < 1) requestAnimationFrame(gather);
    };
    requestAnimationFrame(gather);
  }
}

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

/* The tour */
const tabs = $(".tabs");
const screen_ = $(".screen");
const ALTS = { space: "An AI space with its value, its strategy and the simulated year ahead", copilot: "The copilot answering a question about SPY with a table", report: "A strategy report with its rules, results and growth chart next to a sealed period", checks: "Eleven of twelve checks passed, above a chart of yearly returns", chart: "A Bitcoin candlestick chart with two averages and a watchlist", research: "A list of published strategies with their grades" };
tabs.innerHTML = SHOTS.map(([n, t, d], i) => `<button type="button" role="tab" data-n="${n}" aria-selected="${!i}" tabindex="${i ? -1 : 0}"><span class="t">${t}</span><span class="d"><span>${d}</span></span></button>`).join("");
screen_.innerHTML = SHOTS.map(([n], i) => `<img data-n="${n}" class="${i ? "" : "on"}" src="shots/${n}.webp" width="2880" height="1800" loading="lazy" alt="${ALTS[n]}">`).join("");
function selectTab(n, focus) {
  $$("button", tabs).forEach((b) => {
    const on = b.dataset.n === n;
    b.setAttribute("aria-selected", on);
    b.tabIndex = on ? 0 : -1;
    if (on && focus) b.focus();
  });
  if ($("img.on", screen_).dataset.n === n) return;
  $$("img", screen_).forEach((i) => { i.classList.toggle("was", i.classList.contains("on")); i.classList.toggle("on", i.dataset.n === n); });
}
tabs.addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) selectTab(b.dataset.n); });
tabs.addEventListener("keydown", (e) => {
  const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
  if (!step) return;
  e.preventDefault();
  const at = SHOTS.findIndex(([n]) => n === $("[aria-selected=true]", tabs).dataset.n);
  selectTab(SHOTS[(at + step + SHOTS.length) % SHOTS.length][0], true);
});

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

/* One model or two */
segment($("#models .seg"), (i) => {
  $$("#models .one").forEach((e) => e.classList.toggle("off", !!i));
  $$("#models .two").forEach((e) => e.classList.toggle("off", !i));
  $("#models .wide .first").style.transform = i ? "" : "translateY(90px)";
  $("#models .tall .first").style.transform = i ? "" : "translateX(103px)";
});

/* What runs where */
{
  const SAY = {
    engine: "The engine runs on your computer and answers to nobody else. Close the app and it stops.",
    records: "One folder holds every idea, trade and mistake. Copy it, back it up or delete it. There is no account.",
    keys: "Each key is encrypted on your disk and used only with the service it belongs to. The AI never sees your broker keys.",
    prices: "Daily prices come in for testing, and live ones for trading. Only the names of the symbols go out.",
    ai: "A hosted AI gets your question, prices and test results. Use a local model and nothing leaves at all.",
    broker: "Optional. Orders go to your own Alpaca account, where your money stays. The app has no way to withdraw it.",
  };
  const nodes = $$(".node");
  const say = (n) => { nodes.forEach((x) => { x.classList.toggle("on", x === n); x.setAttribute("aria-pressed", x === n); }); $(".said").textContent = SAY[n.dataset.say]; };
  nodes.forEach((n) => {
    ["pointerenter", "focus", "click"].forEach((ev) => n.addEventListener(ev, () => say(n)));
    n.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); say(n); } });
  });
  say(nodes[0]);
}

/* The end */
{
  const box = $("#end");
  const input = $("input", box);
  const status = $(".status", box);
  let last = "";
  const update = () => {
    const money = 8 * 125 ** (input.value / 1000);
    const over = money <= 10;
    fill(input);
    $(".money", box).textContent = usd(over ? 10 : money);
    input.setAttribute("aria-valuetext", usd(over ? 10 : money));
    box.classList.toggle("over", over);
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
}
