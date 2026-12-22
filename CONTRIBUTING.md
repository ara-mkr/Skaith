# Contributing

Thanks for looking. Bug reports, strategies, data sources, translations and code are all welcome.

## Set up

You need [uv](https://docs.astral.sh/uv/) and Node 22.

```bash
git clone https://github.com/ara-mkr/quAIntitative.git
cd quAIntitative
(cd core && uv sync && uv run pytest -n auto)
(cd web && npm ci)
```

Run the engine and the interface in two terminals:

```bash
uv run --project core uvicorn helix.api.main:app --app-dir core --port 8000
```

```bash
npm --prefix web run dev
```

`helix` is the project's first name and still the name of the Python package.

## Branches

There is one long-lived branch, `main`, and it always works. Branch from it, open a pull request into it, and the branch is
deleted when it merges. Please don't stack branches on each other.

## Before you open a pull request

```bash
cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -n auto
```

```bash
cd web && npm run typecheck && npm run lint && npm run build
```

## Rules that are not negotiable

They are in [AGENTS.md](AGENTS.md), and they apply to people as well as to AI agents. In short:

- Nothing may place a real order without every existing condition. Models never place orders at all.
- Strategies never see the future, and the sealed data stays sealed.
- Never make a result look better than it is. A strategy that fails is reported as failing.
- Only MIT, Apache-2.0 or BSD code may be copied in, with a line in `THIRD_PARTY_NOTICES.md`.

## Adding a strategy

Add it to `core/helix/research/catalog.py` with its published source and its published settings. Don't tune it: the report should
judge the idea, not the fitting. It is welcome even if it fails.

By contributing you agree that your work is released under the [MIT license](LICENSE).
