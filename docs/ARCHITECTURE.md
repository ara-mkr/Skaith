# Architecture

One idea shapes the design: **the code that decides in a backtest is the code that decides live.** There is one strategy
interpreter, one set of indicators and one cost model.

```
Yahoo / Kraken  ->  HistoryStore          closed, adjusted, fingerprinted daily bars
                       |
                 BacktestEngine           event-driven; orders fill at the next open
                       |
  StrategySpec -> SpecStrategy.decide     the only place a trading decision is made
                       |            \
                 EvidenceLab         PaperDesk            forward in time, every 30 seconds
                 (reports, seal)     (spaces, breakers) -> RiskEngine -> simulator or your broker
                       |                    |
                 StrategySearch       LossReviewer        what went wrong, tested fixes, lessons
                       \                    /
             Copilot (research actions only)   MissionKeeper (AI spaces: a pot, rounds, a floor)
                                |
                     FastAPI  ->  Next.js interface  ->  browser or desktop window
```

## Where things live

| Path | Job |
|---|---|
| `core/helix/data/history.py` | Real prices. Drops unfinished bars. Raises an error rather than inventing data. |
| `core/helix/features/panel.py` | Indicators over a (time, symbol) table. Each row may use only earlier rows. |
| `core/helix/research/spec.py` | A strategy as validated data, never code. Identity ignores its name. |
| `core/helix/research/strategy.py` | Interpreter used by both the backtest and the desk. |
| `core/helix/research/ranker.py` | Walk-forward gradient boosting for the learned ranking strategy. |
| `core/helix/research/evidence.py` | Reports, checks, and the sealed holdout. |
| `core/helix/research/search.py` | Tries many ideas and charges the winner for all of them. |
| `core/helix/research/jobs.py` | Background work with progress and cancel. |
| `core/helix/spaces/desk.py` | Spaces: decisions, fills, loss limits, notifications, reconciliation. |
| `core/helix/spaces/review.py` | Loss review and lessons. |
| `core/helix/spaces/live.py`, `venue.py` | Conditions for real money, and the broker connection. |
| `core/helix/missions/keeper.py` | AI spaces: the pot, rounds of thinking, funding, shutdown. |
| `core/helix/missions/authors.py` | Prompts and strict parsing: models write strategies and may veto. |
| `core/helix/missions/odds.py` | Sizes by risk, and the simulated year ahead. |
| `core/helix/ai/fusion.py` | Two models presented as one. |
| `core/helix/ai/providers/subscription.py` | Claude and ChatGPT plans through the vendors' own apps. |
| `core/helix/ai/copilot.py` | The model's action list, validation loop and number checking. |
| `core/helix/api/` | HTTP routes, services wiring, firewall, passcode, encrypted keys. |
| `web/` | The interface. A static export of it is served by the desktop app. |
| `desktop/` | Native window, packaging recipe and build script. |

Older modules (`helix/strategies`, `helix/live`, the DuckDB store, the ensemble router) still work and are tested. The
interface does not use them.

## State on disk

Plain files in one data folder, written atomically: `history/` (Parquet prices), `research/` (runs, searches, attempts, seal
dates and openings), `spaces/`, `missions/`, `copilot/`, `audit.jsonl` (append-only), `lessons.jsonl`, `preferences.json`,
`secrets.enc.json`. A lock file lets only one process trade a folder.
