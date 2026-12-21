# Risk Controls

_To be implemented and documented in Phase 6 (100% branch coverage required on `helix/risk/`)._

Design invariants:
- Default mode is **paper** (`HELIX_MODE=paper`, `ALPACA_PAPER=true`, `CCXT_SANDBOX=true`).
- Every order passes deterministic pre-trade checks before reaching any broker; AI/LLM outputs never place orders.
- Persistent kill switch cancels open orders, optionally flattens, and requires a manual reset.
- Going live requires all three: `HELIX_MODE=live`, passing the Phase 9 promotion gate, and typing the dashboard confirmation phrase.
