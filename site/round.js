/* The two real rounds in data.js, with names for their columns. */
export const { reports, checks, odds } = window.ROUND;
export const ideas = window.ROUND.ideas.map(([name, kind, by, market, growth, fall, sharpe, state], i) => ({ name, kind, by, market, growth, fall, sharpe, state, i }));
export const RESULTS = ["Beaten", "Checked, no money", "Vetoed", "Got money"];
export const author = (d) => (d.by === "Generated" ? "Random" : d.by);
