"""Command-line entrypoint for Helix Quant (`helix`)."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence

from helix import __version__
from helix.config import get_settings


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="helix",
        description="Helix Quant CLI (self-hosted AI quant trading system).",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("version", help="Print the installed Helix Quant version.")
    subparsers.add_parser(
        "status",
        help="Print current mode and non-secret integration flags.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Execute the Helix CLI command and return an exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "version":
        print(f"helix-quant {__version__}")
        return 0

    if args.command == "status":
        settings = get_settings()
        payload = {
            "version": __version__,
            "mode": settings.helix_mode,
            "alpaca_paper": settings.alpaca_paper,
            "ccxt_sandbox": settings.ccxt_sandbox,
            "features": settings.feature_flags(),
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0

    parser.error(f"Unknown command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
