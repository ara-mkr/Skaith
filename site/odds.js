import { $, $$, calm, usd, css, fill, segment, touch, weak } from "./lib.js";
import { odds } from "./round.js";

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
      const best = Math.min(devicePixelRatio || 1, 2);
      let sharp = best;
      let resting = false;
      let slow = 0;
      const size = () => {
        pot.size(canvas.parentElement.clientWidth, canvas.parentElement.clientHeight, resting ? best : sharp);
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
        /* A struggling graphics chip gets a softer picture instead of a slower one. */
        slow = now - then > 26 ? slow + 1 : Math.max(0, slow - 1);
        if (slow > 14 && sharp > 0.8) {
          sharp = Math.max(0.8, sharp * 0.7);
          slow = 0;
          size();
        }
        const moving = pot.frame((now - then) / 1000);
        /* Once the coins lie still there is time for a sharp picture again. */
        if (sharp < best && moving === resting) {
          resting = !moving;
          size();
        }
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

