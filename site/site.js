import Lenis from "./vendor/lenis.js";
import { $, $$, calm, css, road, touch, weak } from "./lib.js";

document.documentElement.classList.add("run");

/* Wheel scrolling with weight. Keyboards, touch and reduced motion keep the browser's own. */
let flick = { from: 0, way: 0, last: 0, full: 0, hard: 0 };
/* Where a page asks for it, one flick moves one step, however hard it was. Carrying on moves the next one. */
function brake(e) {
  const step = road.map((f) => f(lenis.targetScroll)).find(Boolean);
  if (!step || !e.event.type.startsWith("wheel") || e.event.ctrlKey) return true;
  const now = e.event.timeStamp; // when the wheel moved, not when we got round to it
  const way = Math.sign(e.deltaY);
  const hard = Math.abs(e.deltaY);
  /* What is left of a flick only ever gets weaker, so anything as strong as before is a new push. */
  const gap = now - flick.last;
  const push = hard > 20 && hard >= flick.hard * 0.98;
  if (way !== flick.way || gap > 400 || (push && (gap > 140 || (flick.full && now - flick.full > 500)))) flick = { from: lenis.targetScroll, way, last: now, full: 0, hard };
  flick.last = now;
  flick.hard = hard;
  const room = Math.max(0, step - Math.abs(lenis.targetScroll - flick.from));
  if (hard >= room) {
    e.deltaY = way * room;
    flick.full ||= now;
  }
  return true;
}
const lenis = calm || touch ? null : new Lenis({ lerp: 0.075, wheelMultiplier: 1.05, anchors: { offset: -90 }, autoRaf: true, virtualScroll: brake });

/* Downloads name the visitor's system when it is one we build for. */
const system = /Mac/.test(navigator.platform) && !navigator.maxTouchPoints ? "Mac" : /Linux/.test(navigator.platform) && !/Android/.test(navigator.userAgent) ? "Linux" : "";
if (system) $$(".get:not(.small)").forEach((a) => (a.textContent = `Download for ${system}`));

/* Navigation */
{
  const nav = $("#nav");
  const glide = $(".glide", nav);
  const burger = $(".burger", nav);
  const open = (on) => {
    nav.classList.toggle("open", on);
    burger.setAttribute("aria-expanded", on);
  };
  $$(".links a", nav).forEach((el) => el.addEventListener("pointerenter", () => css(glide, `opacity:1;width:${el.offsetWidth}px;transform:translateX(${el.offsetLeft}px)`)));
  $(".links", nav).addEventListener("pointerleave", () => css(glide, "opacity:0"));
  burger.addEventListener("click", () => open(!nav.classList.contains("open")));
  document.addEventListener("click", (e) => nav.contains(e.target) || open(false));
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !nav.classList.contains("open")) return;
    open(false);
    burger.focus();
  });
}

/* The footer's dust is only fetched when the visitor gets near it. */
if (!calm && !weak && window.WebGL2RenderingContext) {
  const near = new IntersectionObserver(([e]) => {
    if (!e.isIntersecting) return;
    near.disconnect();
    import("./footer.js").then((m) => m.start($("footer"))).catch(() => $("footer").classList.remove("live"));
  }, { rootMargin: "80% 0px" });
  near.observe($("footer"));
}

/* Phones cannot run the app, so offer to pass the link to a computer. */
if (touch && !system) {
  const source = $(".source");
  if (source) source.hidden = true;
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

/* Pictures rise into place once. */
if (!calm) {
  const rise = new IntersectionObserver((all) => all.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); rise.unobserve(e.target); } }), { rootMargin: "0px 0px -12% 0px" });
  $$(".wall figure, .veto, .photo, .shot").forEach((f) => { f.classList.add("rises"); rise.observe(f); });
}

