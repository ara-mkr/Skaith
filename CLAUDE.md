# Skaith

@AGENTS.md

`PLAN.md` is the original design and all ten of its phases are built. Read it for background, but don't start its phases again.
Current status and open items are in `docs/PROGRESS.md`.

## Goal

Skaith is meant to trade real money. The live gate stays as it is, and no agent places a live order. It first has to show that
it works: keep running paper simulations across Claude, GPT and free or cheap models. Nothing in the app, README or website
says it works until the runs show it, and so far they don't.

## UI work

Before changing any interface in `web/` or `desktop/`, read sections 0, 1, 2 and 13 of `docs/UI_UX_PLAN.md`, then the
section for the part you are changing. Section 13 lists what must never appear in the app, and section 15 has the build order
and what each pull request must show. The plan does not cover the website in `site/`.

## Commands

Run from the repo root.

- Install, also needed in a new worktree: `(cd core && uv sync) && (cd web && npm ci)`
- Check `core/`: `(cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -n auto)`
- One test file: `(cd core && uv run pytest tests/test_risk.py)`
- Check `web/`: `(cd web && npm run typecheck && npm run lint && npm run build)`. It has no tests, so also look at the change in a browser.
- Run the app: start `api` (port 8010, data in `data/dev`) and `web` (port 3000) from `.claude/launch.json`

## Gotchas

- `helix` in the Python package, the `HELIX_` settings and the Mac bundle identifier is the old name, kept on purpose. Don't rename it.
- `core/helix/strategies/`, `core/helix/live/`, the DuckDB store and the ensemble router are older modules that the interface
  doesn't use. They are still tested, so don't delete them. New strategies go in `core/helix/research/catalog.py`.
- The desktop app ships `web/` as a static export (`HELIX_STATIC=1`), so pages can't depend on a Next.js server. The normal
  build doesn't catch this; `./desktop/build.sh` does.
- `npm run build` in `web/` overwrites `.next` and breaks a running dev server. Stop the server first.
