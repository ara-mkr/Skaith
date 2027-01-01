# Skaith Runbook

Covers **(a)** GitHub Codespaces, **(b)** VPS with Docker Compose + Caddy HTTPS + daily Postgres
backups, **(c)** Fly.io deployment, uptime monitoring, key rotation, going live, and emergency
recovery.

---

## (a) Development in GitHub Codespaces

1. Open the repository in **GitHub Codespaces** (uses `.devcontainer/devcontainer.json` with Python 3.12, Node 22, Docker-in-Docker, and `uv`).
2. `postCreateCommand` automatically installs `core` (`uv sync`) and `web` (`npm ci`).
3. Optionally copy `.env.example` → `.env` and fill in any API keys you have. Missing optional keys cleanly disable those features.
4. Boot all 4 services:
   ```bash
   docker compose up --build
   ```
5. Forwarded ports: Dashboard `3000`, API `8000` (`GET /health`, `GET /docs`), Postgres `5432`.
6. Open the dashboard as its own Chrome app window:
   ```bash
   helix open --url http://localhost:3000
   ```

---

## (b) VPS Deployment (Docker Compose + Caddy HTTPS + Daily Backups, < 15 min)

Tested target: Ubuntu 24.04 VPS ($5–10/mo Hetzner / DigitalOcean) with Docker + Compose v2.

1. **Install Docker & clone**
   ```bash
   curl -fsSL https://get.docker.com | sh
   git clone https://github.com/ara-mkr/Skaith.git
   cd Skaith
   ```
2. **Configure `.env`** (never commit `.env`!)
   ```bash
   cp .env.example .env
   chmod 600 .env
   ```
   Set at minimum:
   - `HELIX_MODE=paper` (always start on paper!)
   - `HELIX_DOMAIN=quant.yourdomain.com` (DNS A record pointing at VPS IP)
   - `HELIX_SECRET_KEY=<32+ random chars>` (`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`)
   - `POSTGRES_PASSWORD=<strong random password>` and update `DATABASE_URL`
   - `HELIX_AUTH_PASSWORD_HASH` (generate with `python3 -c "from helix.api.auth import hash_password; print(hash_password('...'))"`)
   - Optional: `HELIX_AUTH_TOTP_SECRET` (base32 secret), broker/data/LLM/Telegram keys (**use trade-only broker keys with no withdrawal permission**).
3. **Launch stack behind Caddy HTTPS**
   ```bash
   docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml up -d --build --wait
   ```
4. **Verify**
   ```bash
   curl -fsS https://quant.yourdomain.com/health
   ```
5. **Schedule daily Postgres backups (`cron`)**
   ```bash
   chmod +x deploy/backup_postgres.sh deploy/restore_postgres.sh
   (crontab -l 2>/dev/null; echo "15 3 * * * cd $(pwd) && ./deploy/backup_postgres.sh >> /var/log/helix-backup.log 2>&1") | crontab -
   ```
   Sync `./backups/` off-host daily (e.g., `rclone` to S3 / Backblaze B2).
6. **Restore & verify backup**
   ```bash
   ./deploy/restore_postgres.sh backups/helix-YYYYMMDDTHHMMSSZ.sql.gz
   ```

---

## (c) Fly.io Deployment

1. Install `flyctl` and authenticate: `fly auth login`.
2. Provision Postgres: `fly postgres create --name helix-quant-db`.
3. Create volume: `fly volumes create helix_data --size 10 --region iad`.
4. Set secrets: `fly secrets set HELIX_SECRET_KEY=... DATABASE_URL=... ALPACA_API_KEY=... ALPACA_SECRET_KEY=...`.
5. Deploy API: `fly deploy -c deploy/fly.toml`.
6. Deploy `web/` similarly pointing `NEXT_PUBLIC_API_URL` at the API app URL.

---

## (d) On a Mac, day and night

Paper money only. These survive a crash, a restart and signing out and in. A closed lid still stops them.

```bash
cd core
uv run helix always-on engine --data-dir ../data/dev   # the engine, on port 47615
uv run helix phone on                                  # prints a QR code for your phone
uv run helix always-on status
uv run helix always-on remove engine
```

`--live-tests` takes the folders of live paper tests, with commas, to show them on the phone page. To keep such a test itself
running, use `FORWARD_SET=stocks trials/forward.sh keep`, and `stop` to end it. Only one engine trades a data folder: open the app on the same
folder and it says "Watching only".

## Uptime Monitoring & Key Rotation

- **Uptime:** point Uptime Kuma / Better Stack / Healthchecks.io at `GET https://<domain>/health` (1-minute interval) and alert to Telegram/Slack.
- **Key rotation (every 90 days or immediately on suspicion):**
  1. Generate a new trade-only broker key and revoke the old key after verifying connectivity.
  2. Update `.env` (or re-submit encrypted via `/settings`), then restart: `docker compose restart api worker`.
  3. Rotate `HELIX_SECRET_KEY` only alongside re-encrypting `secrets.enc.json` and invalidating active browser sessions.

---

## Going Live Checklist (ALL 3 Gates Mandatory)

1. Strategy passes **all** Phase 9 promotion checks (`POST /api/v1/promotion/evaluate`):
   - Walk-forward OOS Sharpe ≥ 1.0 **after costs**
   - Deflated Sharpe Ratio ≥ 0.95, PBO ≤ 0.30
   - Locked 20% holdout passed **once** (logged in `holdout_access.jsonl`)
   - Monte Carlo 95th-percentile drawdown within tolerance
   - **≥ 30 trading days of paper trading** in expected range
   - Explicit user sign-off
2. Set `HELIX_MODE=live` and restart services.
3. Enter exact confirmation phrase in dashboard: `I UNDERSTAND THIS USES REAL MONEY`.
4. **Ramp carefully:** start live at **10% of intended size**. Scale to 100% only after another 30 live trading days inside expected range.

---

## Emergency Recovery & Kill Switch

- **Halt immediately:** click **KILL SWITCH** in the dashboard header, run `helix kill --flatten`, or `POST /api/v1/risk/kill`.
- **Inspect audit trail:** check `/orders` or `data/audit.jsonl` (reconciliation drift, drawdown triggers, risk rejections).
- **Resume safely:** resolve root cause first, confirm broker positions match ledger, then reset manually with exact phrase `RESET` (`helix kill-reset --confirm RESET`).
