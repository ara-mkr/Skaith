# Runbook

_Expanded in Phase 9 to cover VPS + Caddy HTTPS + daily Postgres backups + Fly.io + key rotation._

## Local / Codespaces Quick Start (Phase 0)

1. Optionally copy `.env.example` to `.env` and fill in any keys you have.
   ```bash
   cp .env.example .env
   ```
   Missing optional keys simply disable those integrations.
2. Start all 4 services:
   ```bash
   docker compose up --build
   ```
3. Verify:
   - API health: `curl http://127.0.0.1:8000/health`
   - OpenAPI docs: `http://127.0.0.1:8000/docs`
   - Dashboard: `http://127.0.0.1:3000/`
4. Stop services:
   ```bash
   docker compose down
   ```
   (Use `docker compose down -v` only if you want to erase local Postgres data.)
