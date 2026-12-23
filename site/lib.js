/* Small helpers shared by every page. */
export const $ = (q, el = document) => el.querySelector(q);
export const $$ = (q, el = document) => [...el.querySelectorAll(q)];
export const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
export const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
export const mix = (a, b, t) => a + (b - a) * t;
export const ease = (t) => t * t * (3 - 2 * t);
export const pct = (v, d = 0) => `${(v * 100).toFixed(d).replace("-", "\u2212")}%`;
export const usd = (v) => `$${Math.round(v).toLocaleString("en-US")}`;
/* Styles go in through the object model, so the page's policy needs no inline styles. */
export const css = (el, text) => text.split(";").forEach((rule) => {
  const at = rule.indexOf(":");
  if (at > 0) el.style.setProperty(rule.slice(0, at).trim(), rule.slice(at + 1).trim());
});
export const fillIn = (el, html) => {
  el.innerHTML = html;
  $$("[data-s]", el).forEach((n) => css(n, n.dataset.s));
};
/* A page can say how long a step is at a given place. The wheel then takes at least 1.2 seconds for each. */
export const road = [];
export const touch = matchMedia("(pointer: coarse)").matches;
/* A small machine, or a visitor saving data, gets fewer points and no film. */
export const saving = !!navigator.connection?.saveData;
export const weak = saving || navigator.hardwareConcurrency <= 4 || navigator.deviceMemory <= 4;

export const fill = (input) => input.style.setProperty("--fill", `${((input.value - input.min) / (input.max - input.min)) * 100}%`);
export const segment = (seg, onChange) => $$("button", seg).forEach((b, i, all) => b.addEventListener("click", () => {
  seg.dataset.at = i;
  all.forEach((x, k) => x.setAttribute("aria-pressed", k === i));
  onChange(i);
}));

