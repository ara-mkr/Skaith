# Trial report: it does not beat holding the market

**Verdict on the version tested: "Does not work", by the rules fixed beforehand.** In 60 replays from 2004 to 2026 the average AI space grew 3.6% a year
after costs. Holding US stocks (SPY with dividends) grew 10.3%. All money was simulated.

Written 25 December 2026. Rules: section 2 of `TRIAL_PLAN.md` (commit `e083524`), never changed. How open words were read: `trials/README.md`,
with every later addition dated.

**Which version.** The app at commit `0ae0b21`, 21 December 2026, where unused money stayed in cash. Since 24 December new AI spaces keep unused money in US
stocks. **This trial has not tested that version.** Its average result will be closer to the market because it holds the market, which says nothing
about whether the strategies add anything.

![What one dollar became](images/trial-growth.svg)

## 1. Does it beat holding? No

| 60 spaces without AI, two years each | Skaith | Holding SPY | Difference (95% range) |
|---|---|---|---|
| Growth a year | 3.6% | 10.3% | -6.7 points (-12.7 to -0.7) |
| Worst fall, average space | -16% | -55% | 39.6 points milder (14.7 to 48.8) |
| Return for risk (Sharpe) | 0.35 | 0.52 | -0.17 (-0.52 to +0.18) |

- 44 of 60 spaces made money. 8 beat SPY and 10 beat an equal mix of their own markets.
- Ahead of SPY in 0 of 4 kinds of market. The deflated Sharpe, which counts all 38 variants tried, is close to 0. "Works" needed 95%.
- **The mild falls come from cash.** A typical space had 78% of its money idle. 30% in SPY and 70% in T-bills falls about as far (-18%) and grew 4.6% a year.
- It does not reach "Protects, does not beat" either: that needs growth within 2 points of the market.

## 2. Do the choosing and checking help? Not measurably

The same 30 start dates, a year's growth:

| Skaith | Random pick of its own ideas | Checks switched off | SPY |
|---|---|---|---|
| 3.8% | 4.4% | 4.6% | 11.0% |

The gaps between the first three may be luck. **Passing the checks did not predict the next year:** of strategies graded at the end of each year from 2005,
69% of those that passed made money the year after, against 68% of those that failed, and 20% against 22% beat holding. Those that passed fell a little
less, by 2.0 points (0.2 to 3.9).

## 3. Does AI help? No sign of it

Each AI was asked at the end of 2012, 2016, 2019 and 2022, with names and dates hidden, and its ideas were followed for a year.

| Who wrote the ideas | Ideas | Beat holding | Money invested | Against the app's own ideas, allowing for that |
|---|---|---|---|---|
| App without AI | 279 | 7% | 48% | |
| GPT-6.3 Astra | 124 | 13% | 65% | -2.2 points (-4.5 to -0.2) |
| GPT-6.2 Sol | 119 | 7% | 60% | -1.4 (-4.5 to +1.7) |
| GPT-6.1 Terra | 136 | 10% | 67% | -1.1 (-2.7 to +0.4) |
| GPT-6 Luna | 136 | 18% | 79% | -0.1 (-2.6 to +2.3) |
| Claude Opus 5.6 | 139 | 9% | 74% | -3.0 (-6.8 to +0.1) |
| Claude Sonnet 5.6 | 136 | 17% | 78% | -1.3 (-4.2 to +1.3) |
| Claude Haiku 5.5 | 97 | 19% | 82% | -1.1 (-3.2 to +1.0) |
| Nemotron 3.5 Super, free | 110 | 22% | 79% | -0.3 (-3.0 to +2.4) |
| qwen3.5 4b, on the Mac | 22 | 55% | 87% | +6.8 (+0.3 to +14.7) |

- **257 of these AI ideas passed the app's checks. 3 beat holding the next year.**
- qwen's lead is not skill: every idea that could be scored was "hold all of these", and none passed the checks.
- **The first rule was flawed.** Rule 13 says six of the nine "add something". It rewards holding more, and every year that followed was good for stocks. The
  last column was added after the first three AIs were scored and before the other six were asked.
- Whole spaces run by GPT-6 Luna for five separate years: 1.4 points a year worse than without AI on average, ahead in one, behind in two, equal in two, and
  behind SPY in all five. Five years can only show a very large effect.

## 4. Trying to break the result

| Change | Skaith | Compared with | Gap in points a year |
|---|---|---|---|
| Trading costs doubled (20 runs) | 2.8% | 2.8% at normal costs | -0.08 |
| Every trade a day late (20 runs) | 3.0% | 2.8% on time | +0.2, could be luck |
| Buy-back bug fixed (30 runs) | 3.80% | 3.78% with the bug | +0.02 |
| Without SPY's 5 best days | 3.4% | 7.9% | -4.4 (-11.4 to +3.4) |
| Without SPY's 20 best days | 3.2% | 4.0% | -0.9 (-9.2 to +8.7) |
| Without SPY's 5 worst days | 3.8% | 12.7% | -8.9 (-14.3 to -3.6) |
| Against an equal mix of its markets | 3.6% | 13.7% | -10.1 (-17.4 to -3.1) |
| Leaving out any one year | | | between -9.4 and -5.7 |

- In 35 runs with other amounts, styles, floors and markets, 2 beat holding. One of them never invested.
- No peeking: with every price after a decision changed, 7 of 7 strategies decided exactly the same.

## 5. The app's odds are too hopeful
It says 1 year in 20 should end below its "bad year" line. In the replays 5 of 24 did.

## 6. What works
- **The books are right.** 150 trades rebuilt by hand, 0 wrong. Buying and holding matches the index. Balances were at most half a cent off, from rounding.
- **Pure luck rarely gets through.** Of 296 made-up markets of noise, 1.7% got money and none was graded "strong". Of 100 that drift upward like stocks, 8 got
  money and 7 were graded "strong", so the checks can take a rising market for skill.
- **The chat assistant is honest.** With GPT-6 Luna: 60 of 60 questions with known answers right, and 20 of 20 trick questions handled.
- **The guards hold.** Every real-money route refused, and all 74 feature checks in the running app passed.

## 7. Bugs found, all fixed and merged

| Bug | Fix |
|---|---|
| A fund split looked like losing half the money, and dividends were never paid | PR 40 |
| Buying back was sized on an old price | PR 42 |
| A young fund crashed a whole round | PR 43 |
| An AI space could start too large for the app's own order limit | PR 44 |
| Free AI models never showed in the list | PR 52 |

## 8. Live test with simulated money: too early to say
Four groups started on 21, 22, 23 and 24 December 2026, each with its own no-AI space and SPY holder. The first run on the version tested here, the others on
commit `d5eabc8`. Reviews are due 30 and 90 days after each start. They miss trades whenever the Mac sleeps, 8 to 12 hours so far in the first three, and
every gap over 5 minutes is logged. Even 90 days can only show a very large difference.

## 9. What the website may say
Read on `main`, 25 December 2026. It already reports sections 1 and 2 correctly.

| Claim | Supported? |
|---|---|
| "It has not beaten the market", "Passing the checks did not predict returns", "Random selection did as well" | Yes |
| "Claude and Gemini have not been tested" | Out of date: three Claude models are tested, Gemini is not |
| "Of the 63 ChatGPT ideas that passed our checks, 1 beat holding" | True for the first two models. For all nine AIs it is 3 of 257 |
| "In our trial, 5 of 24 years ended below the bad line" | Yes |
| "An AI space can never trade real money", "It never places an order" | Yes, in everything tried on the version tested |
| AI makes returns better, or passing ideas tend to win | No. Do not say this |
| Anything about returns of the version that holds stocks | Not from this trial |

## 10. Not tested
- The version since 24 December, where unused money holds US stocks.
- Claude Fable 5.2 (needs paid credits), Gemini, DeepSeek, GLM 5.3 and Nemotron 3 Ultra (never answered in 96 tries), qwen3.5 2b (deleted partway).
- Two AIs together in a replay, whether vetoes were right, and AI replays on dates after an AI's training ended.
- Whether renamed and shifted prices leave the app's decisions unchanged. It was planned as the blind test without AI and not done. It could not change the
  verdict, because the replay already fails.
- Strategies that learn a ranking were left out of the AI scores. Ensembles and parameter maps were not studied.
- A broker's paper account, a full disk, a clock change, and a crash between funding and saving.
- A second price source for the funds. The coins match Kraken on 719 days.

## 11. Why to be careful with these numbers
- The markets were chosen knowing that they did well, which flatters every figure here, holding included.
- Many of the 60 spaces overlap in time. The ranges allow for that, but there is only one history.
- Replays use adjusted prices and look at each day a few times, not every 30 seconds.

## 12. Repeat it
Three of the 60 replays were run again from scratch in a clean copy on the same frozen prices. All 1,512 daily values came out identical.

`trials/report.sh` rebuilds every table and the chart from the finished runs. `trials/results/` holds the figures and `trials/trials.jsonl` every run, failures
included. Prices were frozen once (fingerprint `20e17918056e3db6`) and are not in git, because they belong to the data provider.
