# Risk Controls

The deterministic risk engine (`helix/risk/`) sits between portfolio construction and every broker
adapter. **No AI/LLM output can bypass it.** Both `helix/risk/` and `helix/backtest/fills.py` are
maintained at **100% statement and branch coverage**.

## Portfolio Construction (`helix/portfolio/construction.py`)
- Volatility targeting (default 10–15% annual, capped by `max_leverage`).
- Inverse-volatility risk parity across strategies.
- Fractional Kelly cap strictly bounded at `<= 0.25`.
- Per-asset (`max_asset_weight=0.20`) and per-sector (`max_sector_weight=0.40`) gross caps.
- Rebalance bands (`band=0.02`) to suppress low-signal turnover.

## Pre-Trade Deterministic Checks (`helix/risk/engine.py`)
Every order passes **all** checks or is rejected and written to the append-only audit log:
1. Persistent kill-switch `HALT` flag
2. Reconciliation mismatch → triggers kill switch & halts
3. Valid positive equity, price, and quantity
4. Max daily loss (default 2%) → stops trading for the day
5. Max drawdown from peak (default 10%) → **triggers persistent kill switch**
6. Restricted symbols blocklist
7. Trading hours window (optional UTC open/close gate)
8. Stale data check (`now - data_timestamp <= max_data_age_seconds`)
9. Duplicate `client_order_id` detection
10. Order rate limit (default 20 orders / minute)
11. Fat-finger price check (limit/stop price within ±5% of reference price)
12. Max order notional, max position % of equity, max gross exposure, max leverage (default `1.0x`), and max net exposure

## Kill Switch (`helix/risk/kill_switch.py`)
- Triggered via dashboard button, `helix kill`, or `POST /api/v1/risk/kill`.
- Cancels all open orders, optionally flattens positions, writes `kill_switch.json`, and logs to `audit.jsonl`.
- Persists across process restarts until manually reset with exact confirmation `"RESET"` (`helix kill-reset --confirm RESET` or `POST /api/v1/risk/reset`).
