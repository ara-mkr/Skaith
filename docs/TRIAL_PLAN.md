# Trial plan: does it actually work?

**Question.** Give the app any amount of pretend money, any market and any supported AI. After costs, does it beat simply holding the market,
and by enough that luck is an unlikely explanation?

**No real money, ever.** Only simulated spaces and, at most, an Alpaca *paper* account. `HELIX_MODE` stays `paper`, no live keys are saved, and
the live-money routes are tested only for refusing.

"No" is a useful answer. The verdict rules in section 2 are fixed before any result is seen and are not loosened afterwards.

## 1. What counts as good returns
Every result is shown beside these, on the same days, with the same costs:
- Holding SPY. Holding BTC for the crypto market. An equal-weight mix of the market's own symbols, rebalanced monthly. Cash at the T-bill rate.
- **Random picker:** the same pipeline with ideas chosen at random. If the AI does not beat this, the AI adds nothing.
- **No AI:** published and generated strategies only (`builtin` author).
- **No checks:** always funds the first-placed idea. Shows whether the checks help or only cost return.

Measures: yearly growth after costs, worst fall, Sharpe, Sortino, share of months ahead of the benchmark, turnover, cost paid, time in cash,
shutdown rate, and AI cost per round.

## 2. Verdict, decided in advance
| Verdict | All of these must hold |
|---|---|
| **Works** | Beats the matching benchmark after costs in both the replay and the blind test; 95% block-bootstrap interval for the excess Sharpe is above 0; deflated Sharpe at least 95%, counting every variant tried; still ahead at double costs; ahead in at least 3 of 4 market regimes |
| **Protects, does not beat** | Growth within 2 points a year of the benchmark, with a worst fall at least a third smaller, and the interval for that difference is above 0 |
| **Unproven** | Ahead, but an interval includes 0 or it fails one stress |
| **Does not work** | Otherwise |

Record this table's commit in the report. Any change after the first result is listed there with its reason.

## 3. Traps, and what guards against each
1. **The AI remembers the past.** A model asked about 2020 already knows what happened. So: (a) the main AI evidence uses only dates after each
   model's knowledge cutoff; (b) older dates are also run *blind*: symbols renamed, dates shifted, prices rescaled. Report known against blind.
   A large gap means memory, not skill.
2. **Peeking ahead.** Replays serve data through an `as_of` wall. Test it by corrupting every price after the decision date: decisions must be
   byte-for-byte unchanged.
3. **Assets that survived.** The markets were chosen knowing they did well. Say so, and add at least one market with dead or poor assets if
   point-in-time data is available for free.
4. **Trying until it works.** Log every run in `trials.jsonl`, failures included. The deflated Sharpe uses that count.
5. **The sealed fifth.** It is opened once, at the end, for finalists named beforehand.
6. **Kind fills.** Next-open fills, fees, spread and impact. Repeat at 2x and 4x costs and a day late.

## 4. Phases
### A. Foundation (stop if this fails)
- Run the full test suite, lint and types. Record the commit, dependency lock and data hash.
- Data audit for every symbol: gaps, splits, dividends, stale days, time zones. Compare a sample with a second source.
- Check the accounting: rebuild 50 random fills by hand; cash + holdings = value every day; never below zero, never borrowed.
- Known answers: buy-and-hold must equal the index less costs; an oracle that sees tomorrow must win hugely; pure noise prices must produce
  no "strong" verdicts beyond the expected false-positive rate over at least 200 noise markets.

### B. Strategies without AI
- All published strategies, on every market they fit, walk-forward, with the full checks, by regime (2000-02, 2008, 2020, 2022, calm years).
- The generated search, the learned ranking, ensembles, and the volatility overlay. Parameter heatmaps, not single best points.
- Calibration: of strategies the checks passed on earlier data, what share made money in the following year, against those that failed?
  **This is the most important number for the product's main claim.**

### C. Time-machine replay of whole AI spaces
- Build a replay harness that drives `MissionKeeper` and `PaperDesk` with a fake clock and as-of data, weekly rounds, in a throwaway data
  folder. It must call the shipped code, not a copy.
- Without AI: at least 60 start dates spread over history, each running 1 to 3 years. Report the whole spread, not the best run.
- With AI: post-cutoff dates first, then blind older dates. Use overlapping starts but correct the statistics for the overlap.
- Compare the app's predicted odds (bad, middle, good year, shutdown) with what happened. Good odds are calibrated: about 5% of runs should
  end below the "1 in 20" line.

### D. Settings matrix
Covering-array sample (every pair of values appears together at least once), not every combination:
- **Amount:** $50, $100, $1,000, $25,000, $1,000,000. Small amounts expose rounding and minimum order size; large ones expose impact.
- **Style:** every one the app offers. **Floor:** 10%, 50% and one custom. **Markets:** each alone, pairs, all four.
- **Team:** one model; two models with veto; no model.

### E. Different kinds of AI
Same dates, same data, same prompts, at least 5 repeats each because answers vary:
- Claude, ChatGPT and Gemini, one stronger and one cheaper model of each, plus one open-weight model through OpenRouter and at least two local
  ones through Ollama. Then pairs: strong+strong, strong+local, two of the same.
- Measure: valid strategies per round, pass rate, returns against random, agreement between repeats, how often a veto was right (follow the
  vetoed strategy afterwards), invented numbers, tokens, cost and time.
- Use whatever is already connected. **Ask the user before anything that costs money**, with an estimate, and set a hard cap in
  `llm_daily_budget_usd`. Local and subscription models come first. A provider that is not connected is reported as not tested.

### F. Every feature, end to end
Drive the real app as a user would. For each: normal use, bad input, network loss, restart in the middle.
- AI spaces: create, think now, pause, resume, change team, cash out, reach the floor, shut down for good, refuse to restart, delete.
- Single-strategy spaces: loss limit, sell-out, review, blocked restart, lessons reused.
- Research: editor, report, all 13 checks, search, seal and one-time opening, job cancel.
- Copilot: 60 questions with known answers, 20 traps (invented figures, "just buy it", prompt injection inside a strategy name or news text).
- Charts, watchlist, activity log, notifications, settings, passcode, kill switch, the hand-trading coach if it is merged.
- Alpaca paper route if the user has connected a paper key. Live route: confirm that it refuses at every missing condition.
- Faults: stale quotes, provider timeouts, malformed AI answers, two rounds at once, clock change, full disk, a crash between funding and saving.

### G. Forward paper trading
The only test nobody can fool, and it takes calendar time. Start it in the first days, alongside the rest.
- At least 8 spaces at once: 2 single models, 1 pair, 1 no-AI and 1 random, across two styles, plus SPY and BTC holders.
- Runs in its own data folder on a separate port, never the user's. Snapshot daily; freeze the code version; log every outage.
- Reviews at 30 and 90 days. Say plainly how little 30 days can prove, and show the interval.
- Needs a machine that stays on. Ask the user whether to use their Mac or a server before relying on either.

### H. Attack the result
- Try to break every positive finding: drop the best 5 days, the best asset and the best year; shift dates; swap the benchmark; shuffle signals.
- Rerun the headline result from a clean checkout with one command.

## 5. Output
- `trials/` holds the harness, configurations, seeds and `trials.jsonl`; big data stays out of git. `make trial-report` rebuilds everything.
- `docs/TRIAL_REPORT.md`: the verdict in the first line, then one table per question, equity curves against the benchmarks, what failed, and
  what was not tested. Plain words.
- Bugs: a failing test and a fix in its own small PR. **Never tune the product on the data that judges it**: a fix that changes decisions
  restarts the affected phase, and the old result stays in the log.
- A list of which claims on the website the evidence supports, and which must change.

## 6. Order
A, then G starts at once and runs in the background, then B, C without AI, D, F, E, C with AI, H, report. Post a one-screen summary after each phase.
