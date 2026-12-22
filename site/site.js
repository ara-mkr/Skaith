import Lenis from "./vendor/lenis.js";
import { $, $$, calm, css, road, touch, weak } from "./lib.js";

document.documentElement.classList.add("run");

/* Wheel scrolling with weight. Keyboards, touch and reduced motion keep the browser's own. */
/* Where a page asks for it, the wheel has a top speed. It only ever slows, never stops or pushes back, and it lets go
   when someone clearly wants through: three quick flicks, or a wheel kept spinning. */
const go = { way: 0, last: 0, spare: 0, peak: 0, low: 0, since: 0, pushes: [], free: false };
function limit(e) {
  if (!e.event.type.startsWith("wheel") || e.event.ctrlKey || !e.deltaY) return true;
  const now = e.event.timeStamp; // when the wheel moved, not when we got round to it
  const way = Math.sign(e.deltaY);
  const hard = Math.abs(e.deltaY);
  const gap = now - go.last;
  const fresh = way !== go.way || gap > 350;
  if (way !== go.way) go.pushes = [];
  if (fresh) go.free = false;
  /* A flick swells, then fades. Swelling again after it has faded is a new push. */
  const faded = go.low < go.peak * 0.6;
  if (fresh || gap > 140 || (faded && hard > go.low * 1.5 + 15)) {
    Object.assign(go, { peak: hard, low: hard, since: now });
    go.pushes = [...go.pushes.filter((t) => now - t < 1600), now];
  }
  go.peak = Math.max(go.peak, hard);
  go.low = hard === go.peak ? hard : Math.min(go.low, hard);
  if (hard < go.peak * 0.6) go.since = now;
  Object.assign(go, { way, last: now });
  const step = road.map((f) => f(lenis.targetScroll)).find(Boolean);
  if (!step) return true;
  const speed = step / 1200; // one step in 1.2 seconds
  go.spare = Math.min(step * 0.15, go.spare + gap * speed);
  if (hard > go.spare && (go.pushes.length > 2 || now - go.since > 900)) go.free = true;
  if (go.free) return true;
  /* Never quite nothing: Lenis hands a zero back to the browser, which would then scroll at full speed. */
  const allowed = Math.max(0.01, Math.min(hard, go.spare));
  go.spare = Math.max(0, go.spare - allowed);
  e.deltaY = way * allowed;
  return true;
}
const lenis = calm || touch ? null : new Lenis({ lerp: 0.075, wheelMultiplier: 1.05, anchors: { offset: -90 }, autoRaf: true, virtualScroll: limit });
/* The scrollbar, and anything else that moves the page itself, always wins over a scroll still gliding. */
if (lenis) addEventListener("scroll", () => {
  if (lenis.isScrolling === "smooth" && Math.abs(scrollY - lenis.animatedScroll) > 4) lenis.scrollTo(scrollY, { immediate: true, force: true });
}, { passive: true });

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

