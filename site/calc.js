/* Any amount, any floor: where the space would be shut down. */
import { $, clamp, fill, usd } from "./lib.js";

const MOST = 250_000; // the app refuses any single order above this
const amount = $("#amount");
const floor = $("#floor");
const show = () => {
  const typed = Number(amount.value.replace(/[^\d]/g, "")) || 0;
  const used = clamp(typed, 50, MOST);
  $("#share").textContent = `${floor.value}%`;
  $("#dead").textContent = usd((used * floor.value) / 100);
  $("#fix").textContent = typed === used ? "" : typed < 50 ? " (the smallest amount is $50)" : " (the largest amount is $250,000)";
  fill(floor);
};
amount.addEventListener("input", show);
amount.addEventListener("blur", () => (amount.value = clamp(Number(amount.value.replace(/[^\d]/g, "")) || 50, 50, MOST).toLocaleString("en-US")));
floor.addEventListener("input", show);
$(".floor-calc").addEventListener("submit", (e) => e.preventDefault());
show();
