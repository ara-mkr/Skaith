import { $, $$, calm, clamp, mix, fill, weak } from "./lib.js";
import { reports, checks } from "./round.js";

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

