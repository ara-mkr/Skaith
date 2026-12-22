# Rules for the AI agent building quAIntitative

You are building the system described in `PLAN.md`. Read it fully before writing code.

## How to work
1. `main` is the only long-lived branch and always works. The ten phases of the plan are done and in it.
2. For each piece of work: branch from `main`, build, write tests, run them, update the docs, commit, push, and open a
   PR into `main` with evidence (test output, numbers). Merge it once its checks pass, and the branch is deleted. Never
   stack a branch on an unmerged one.
3. Commit small and often. Never leave finished work uncommitted or unpushed.
4. If something in the plan is impossible or clearly wrong, write the problem and your fix in
   `docs/DECISIONS.md` and carry on. Don't silently skip it.
5. Keep `docs/PROGRESS.md` updated: which phase, what's done, what's next, known issues.

## Hard rules (never break these)
- **Never place a live (real-money) order.** Use paper or sandbox endpoints only. The live path must exist, but it
  must be gated exactly as in PLAN.md Phase 7 and Phase 9.
- **No look-ahead.** Strategies see data only through `ctx.data.get(..., as_of=ctx.now)`.
- **LLMs never place orders.** They produce validated JSON features and explanations only.
- **Never commit secrets.** `.env` is gitignored. Use `.env.example` with empty values.
- **Never fake results.** Don't hardcode metrics, don't tune on the holdout, don't delete bad runs. If a strategy is
  bad, report that it's bad.
- **Licenses:** copy only MIT, Apache-2.0 or BSD code, with attribution in `THIRD_PARTY_NOTICES.md`. No GPL or AGPL.
  No code from unlicensed repos.
- Every bug fix starts with a failing test. Risk and fill logic keep 100% branch coverage.

## Definition of "done" for any task
Tests pass, types check, lint is clean, docs are updated, it's committed and pushed.
