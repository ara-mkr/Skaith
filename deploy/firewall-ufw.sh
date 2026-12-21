#!/usr/bin/env bash
# Hardened UFW firewall setup for a quAIntitative VPS (run as root after review).
# Locks all inbound ports except SSH, HTTP (ACME), and HTTPS.
# Database (5432), Redis, API (8000), and Web (3000) stay internal to Docker/loopback.

set -euo pipefail

echo "Configuring UFW firewall for quAIntitative..."
ufw --force reset
ufw default deny incoming
ufw default allow outgoing

# Allow SSH with brute-force rate limiting
ufw limit 22/tcp comment "SSH rate-limited"

# Allow HTTPS (Caddy TLS proxy) and HTTP (Let's Encrypt redirect)
ufw allow 80/tcp comment "HTTP ACME redirect"
ufw allow 443/tcp comment "HTTPS Caddy proxy"
ufw allow 443/udp comment "HTTP/3 QUIC"

# Optional: uncomment to allow private Tailscale mesh access only
# ufw allow in on tailscale0

ufw --force enable
ufw status verbose
