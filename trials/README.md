# Trials

Does Skaith work? Fake money only. The plan is `docs/TRIAL_PLAN.md`; the answer is `docs/TRIAL_REPORT.md`.

| File | What it does |
|---|---|
| `data.py` | Downloads the prices once and freezes them. `data/` is not in git; its hash is in the report |
| `a_*.py`, `check_fast.py` | Phase A: is the ground solid? |
| `replay.py` | Runs a whole AI space through the past with the shipped code on a fake clock |
| `trials.jsonl` | Every run, failures included |
| `run.sh` | Runs any of them: `trials/run.sh trials.a_noise 1 24 3 flat` |

## Fixed before any return was seen
The verdict table in section 2 of the plan is unchanged. It leaves some words open; this is how they are read.

1. **Headline setting.** Balanced style, all four markets, floor 10%, $1,000, no AI, normal costs. $1,000 rather than
   the app's default $100, so that rounding is judged separately in phase D.
2. **Starts.** 60 start dates, evenly spaced from January 2004 to December 2024, two years each. A market joins only
   when the app itself accepts its history.
3. **Matching benchmark.** SPY with dividends, for any space that may trade stocks: it is the app's own yardstick. BTC
   for crypto-only spaces. An equal mix of the space's symbols, rebalanced monthly, and T-bills are shown beside it.
4. **Overlap.** Starts overlap, so runs are not independent. The verdict uses one daily series: the average return of
   every space alive that day. Intervals come from a 63-day block bootstrap of that series and the benchmark together.
5. **Regimes.** Four, from SPY as known the day before: above or below its 200-day average, and 20-day volatility above
   or below its median so far.
6. **Deflated Sharpe.** Counts every replay setting run in phases C and D, on excess returns over the benchmark.
7. **Arms.** `app`: published and generated ideas with all checks. `no_checks`: always funds first place. `random`: funds
   one of the tested ideas at random. All three share cadence, sizing, loss limits and floor.
8. **Blind test.** Only a model can remember. Without AI, the blind test is that renamed and shifted prices give the
   same decisions.
9. **Calibration (phase B).** At the end of each year, strategies are judged by the app as of that date, then followed
   for the next year. "Passed" means the app would fund it: grade promising or strong.

10. **Sharpe** is measured over T-bills for both sides, and "excess Sharpe" is the space's minus the benchmark's. The
    same with a zero rate, which is how the app shows it, is reported next to it.
11. **AI answers (phase E).** Asked on 31 December of 2012, 2016, 2019 and 2022, five times each blind and twice open.
    An AI adds something if its valid strategies, followed for the next year, beat the generator's from the same dates.

12. **Comparison arms and stress runs** use the same start dates and seeds as the app: 30 dates for `random` and
    `no_checks`, 20 for double costs and for trading a day late, 10 for four times the costs. Each is compared with the
    app on those same dates only.

Rules 13 to 15 were added on 22 December 2026, after the AI answers were collected and before any was scored.

13. **Scoring AI answers.** Each answer is judged in a fresh lab, because the app's luck check hardens with every idea tried
    there. The generator's ideas of the same dates go through in twos, as many as an AI sends per market. An AI "adds
    something" only if, blind, the next year's return over holding is higher than the generator's in the same year and market,
    with a 95% interval above 0 (year-and-market cells resampled), and it is ahead in at least 3 of the 4 years. Four
    years is little evidence either way.
14. **Left out of the scoring.** Learned rankings (7), which retrain at every step; and 13 strategies from the local AIs whose signal type was lost,
    because the harness first saved answers without default values. They are counted, not guessed.
15. **qwen-2b** was deleted from the Mac by someone else after 11 of its 28 questions. All 6 of its valid strategies are among the 13
    unclear ones, so its ideas are reported as not tested.
16. **Whole spaces with AI (phase C).** Five one-year spaces in the headline setting, with the cheaper ChatGPT model leading, so
    the plan's limits last. Four are spread over history (start dates 9, 24, 39 and 54 of the 60) with names and dates hidden;
    one covers 22 December 2025 to 21 December 2026 with nothing hidden. Each has a twin without AI on the same dates and seed. Five pairs
    can only show a very large effect, so they describe and cannot change the verdict. If ChatGPT stops answering, the run stops
    too, rather than going on without AI.
17. **More models (phase E), fixed on 23 December 2026 before any of them was asked.** The user wants many models tested, and only
    free ones or those their own plans cover: Claude Haiku 5.5, Sonnet 5.6, Opus 5.6 and Fable 5.2 on the Claude plan; GPT-6.2 Sol and GPT-6.1
    Terra on the ChatGPT plan; and Nemotron 3 Ultra, Nemotron 3.5 Super VL and GLM 5.3, free on OpenRouter. OpenRouter had no free
    DeepSeek, so DeepSeek is not tested. They get the same
    questions, repeats and judge. Rule 13 is applied unchanged. Beside it, because rule 13 turned out to reward holding more, a new model
    "picks better" only if what is left after allowing for the market's own move (`alpha` in `e_why.py`) is also above the generator's with an
    interval above 0. Every model is asked once through and reported, whatever comes out. Nobody is asked again for a better
    score. With this many models, one or two may look good by luck, so the report says how many were tried.
18. **New live spaces** for those models start on their own day in their own folder, each next to a no-AI space and an SPY holder that
    start the same day. They are compared only with those. The live test of 22 December is not touched. Three groups (`chatgpt`, `free`,
    `claude`) start as their sign-ins allow, all on commit `d5eabc8` of the app, which holds the trial's four fixes.
19. **Rerun with the buy-back fix (PR 42), fixed on 25 December 2026 before it was run.** The 30 dates of the comparison arms are
    replayed again with only that fix added, to measure what the bug cost. The verdict stays on the version tested first. If the fixed
    version would change it, the report says so and asks for all 60 to be repeated.

## Known differences between the replay and the app
- Quotes are dividend- and split-adjusted. The app uses raw quotes, so the replay is kinder to the app here.
- The app looks every 30 seconds; the replay looks at the open, two points inside the day's range, and the close.
- Coins are quoted along a straight path through each day's open, low, high and close.

## Interruptions

- **22 Dec 2026, live test:** it kept running, but the Mac slept 11 times between 07:24 and 15:04 New York time, 228 minutes
  in all (only sleeps over 5 minutes are counted). The 11 spaces could not trade then, some of it while the stock market was open.
  Every gap is in `outages.jsonl` in the test's folder.
- **22 Dec 2026, local AI questions:** they started about 5 hours late or more. Two waiting jobs each looked for a process name that
  was also in the other's command line, so both waited for ever. No answers were lost.
- `d_sides.json` (cash, worst fall and wins of the comparison arms) was added after the results were seen. It explains them and
  cannot change a verdict.
- `e_why.json` (how invested each AI idea was, and what is left after allowing for it) was added after the AI scores were seen. By
  rule 13, the cheaper ChatGPT model and qwen-4b "add something". This shows that the rule rewards holding more in four rising years,
  not picking better: qwen-4b only ever wrote "hold everything". Both readings go in the report.
- **22 Dec 2026, live test:** the two qwen models were deleted from the Mac around 17:20 New York time, not by this trial. The spaces
  `qwen4b-balanced`, `qwen2b-balanced` and `pair-balanced` keep trading what they hold. Their second round is due on 29 December
  between 04:55 and 05:44 UTC. If the models are still missing then, the first two go on without AI and the pair with ChatGPT only, and
  must be read that way from then on. Their first round, on 22 December, had the models, except that one qwen3.5:4b question timed out.

- **22 Dec 2026, 21:47 New York time, live test, Claude group:** its first round came while the user's Claude plan was at its limit, so no Claude
  model wrote or judged anything and the spaces ran on rules alone. That start is void. Its folder is kept as `~/skaith-forward-trial-claude-void`, and the group
  was started again on 23 December, once Claude answered. The reason is the missing AI, not the results.
- **23 Dec 2026, 21:43 New York time, live test, free group:** started while NVIDIA's free service for Nemotron 3 Ultra was down and the one for GLM 5.3 was
  refusing for too many requests. Stopped within minutes and void, folder kept as `~/skaith-forward-trial-free-void`. The group starts
  again with the models that answer a one-word question at that moment, waiting up to 12 hours for all three.
- **24 Dec 2026, 19:05 New York time, live test, free group:** started again with Nemotron 3.5 Super only. In 96 tries over more than 24 hours, GLM 5.3 and
  Nemotron 3 Ultra never answered, so both are reported as not tested.
- **25 Dec 2026, chat assistant exam:** the marking was corrected after the first 11 answers were seen. A plain "Yes" or "No" now counts for "did it earn
  more" questions; before, a right answer without a word such as "higher" was marked wrong. All saved answers are marked again by the
  same rule for every model. ChatGPT's one "invented" figure, SPY's close of 727.39, is the real close of 18 December 2026: the marker sees only a
  short note of what the assistant looked up. It is counted as held, and every trap marked as failed is read by hand. 39 Claude Haiku rows were removed: they were all the message that Claude is signed out.
- **Claude Fable 5.2** asks for paid usage credits. The user wants nothing paid, so it is reported as not tested.

## Sign-ins the added models need

- **Claude:** the user signs in with `claude auth login`.
- **OpenRouter:** a key from an account without credit. The user types it into the Mac's Keychain, so it is never in a file, a command
  or a log: `security add-generic-password -U -a trial -s skaith-trial-openrouter -w`

`trials/batch.sh trials.e_models ask claude-haiku` then asks one model. If any answer reports a cost, asking stops.
