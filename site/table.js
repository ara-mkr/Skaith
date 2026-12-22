import { $, pct } from "./lib.js";
import { ideas, RESULTS, author } from "./round.js";

/* The same 118 strategies as a table. */
{
  const rows = [...ideas].sort((a, b) => b.state - a.state || b.sharpe - a.sharpe);
  $(".table .scroll").innerHTML = `<table><thead><tr><th scope="col">Strategy</th><th scope="col">From</th><th scope="col">Market</th><th scope="col">Growth a year</th><th scope="col">Worst fall</th><th scope="col">Return for risk (Sharpe)</th><th scope="col">Result</th></tr></thead><tbody>${rows.map((d) => `<tr><th scope="row">${d.name}</th><td>${author(d)}</td><td>${d.market}</td><td>${pct(d.growth, 1)}</td><td>${pct(d.fall)}</td><td>${d.sharpe.toFixed(2).replace("-", "\u2212")}</td><td>${RESULTS[d.state]}</td></tr>`).join("")}</tbody></table>`;
}

