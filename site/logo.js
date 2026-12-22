import { road, $, $$, calm, clamp, ease, touch, weak } from "./lib.js";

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
    road.push((y) => (y > box.offsetTop - innerHeight * 0.4 && y < box.offsetTop + box.offsetHeight - innerHeight * 1.05 ? innerHeight * 0.8 : 0));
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
          const whole = ease(clamp((at - 0.88) / 0.08));
          solid.style.opacity = whole;
          push += ((now - moved < 900 ? 1 : 0) - push) * 0.08;
          /* The dust stops giving way before the solid mark shows, so nobody can uncover it, and none is left once it is solid. */
          mark.draw(at, now / 1000, 1 - whole, hand, push * (1 - ease(clamp((at - 0.76) / 0.1))));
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

