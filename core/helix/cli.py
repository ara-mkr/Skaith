"""Command-line entrypoint for Helix Quant (`helix`)."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import webbrowser
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path

from helix import __version__
from helix.audit import AuditLog
from helix.config import get_settings
from helix.data.quality import check_bars_quality
from helix.data.sources import DataSourceConfigError
from helix.data.sources.alpaca import AlpacaDataSource
from helix.data.sources.ccxt_src import CcxtDataSource
from helix.data.sources.fred import FredDataSource
from helix.data.sources.news import AlpacaNewsSource
from helix.data.sources.polygon import PolygonDataSource
from helix.data.sources.sec_edgar import SecEdgarSource
from helix.data.store import DataStore
from helix.data.universe import BUILTIN_UNIVERSES, seed_builtin_universe
from helix.domain.types import AssetClass, Timeframe
from helix.risk import KillSwitch


def _parse_iso_datetime(value: str) -> datetime:
    if "T" not in value:
        parsed_date = date.fromisoformat(value)
        return datetime(parsed_date.year, parsed_date.month, parsed_date.day, tzinfo=UTC)
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _split_symbols(raw: str) -> list[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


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

    data_parser = subparsers.add_parser("data", help="Point-in-time market data commands.")
    data_sub = data_parser.add_subparsers(dest="data_command", required=True)

    pull_parser = data_sub.add_parser("pull", help="Pull data into the DuckDB/Parquet store.")
    pull_parser.add_argument(
        "--source",
        required=True,
        choices=["alpaca", "ccxt", "polygon", "news", "edgar", "fred"],
    )
    pull_parser.add_argument("--symbols", required=True, help="Comma-separated symbols/series IDs.")
    pull_parser.add_argument(
        "--tf",
        default="1d",
        choices=[tf.value for tf in Timeframe],
        help="Bar timeframe (default: 1d).",
    )
    pull_parser.add_argument("--start", required=True, help="ISO date or datetime (UTC).")
    pull_parser.add_argument("--end", default=None, help="Optional ISO end date/datetime (UTC).")
    pull_parser.add_argument("--exchange", default="binance", help="ccxt exchange id.")
    pull_parser.add_argument("--data-dir", default=None, help="Override store directory.")

    quality_parser = data_sub.add_parser("quality", help="Run quality checks on stored bars.")
    quality_parser.add_argument("--source", required=True)
    quality_parser.add_argument("--symbols", required=True)
    quality_parser.add_argument("--tf", default="1d", choices=[tf.value for tf in Timeframe])
    quality_parser.add_argument("--as-of", default=None, help="ISO UTC timestamp (default: now).")
    quality_parser.add_argument("--data-dir", default=None)

    status_parser = data_sub.add_parser("status", help="Summarize stored Parquet datasets.")
    status_parser.add_argument("--data-dir", default=None)

    seed_parser = data_sub.add_parser(
        "seed-universe",
        help="Seed a built-in universe definition into the store.",
    )
    seed_parser.add_argument("--name", required=True, choices=sorted(BUILTIN_UNIVERSES.keys()))
    seed_parser.add_argument("--data-dir", default=None)

    kill_parser = subparsers.add_parser(
        "kill", help="Trigger the persistent kill switch and halt all trading."
    )
    kill_parser.add_argument("--reason", default="cli_manual_kill")
    kill_parser.add_argument("--flatten", action="store_true")
    kill_parser.add_argument("--data-dir", default=None)

    reset_parser = subparsers.add_parser(
        "kill-reset", help="Manually reset the kill switch (requires --confirm RESET)."
    )
    reset_parser.add_argument("--confirm", required=True)
    reset_parser.add_argument("--data-dir", default=None)

    open_parser = subparsers.add_parser(
        "open", help="Open the Helix Quant dashboard in a standalone Chrome app window."
    )
    open_parser.add_argument("--url", default="http://localhost:3000")

    return parser


def _handle_data(args: argparse.Namespace) -> int:
    settings = get_settings()
    data_dir = Path(args.data_dir) if args.data_dir else settings.helix_data_dir
    store = DataStore(data_dir)

    if args.data_command == "status":
        print(json.dumps(store.summarize(), indent=2, sort_keys=True))
        return 0

    if args.data_command == "seed-universe":
        count = seed_builtin_universe(store, args.name)
        spec = BUILTIN_UNIVERSES[args.name]
        print(
            json.dumps(
                {
                    "universe": spec.name,
                    "written": count,
                    "survivorship_bias_free": spec.survivorship_bias_free,
                    "bias_note": spec.bias_note,
                },
                indent=2,
            )
        )
        return 0

    if args.data_command == "quality":
        symbols = _split_symbols(args.symbols)
        tf = Timeframe(args.tf)
        as_of = _parse_iso_datetime(args.as_of) if args.as_of else datetime.now(tz=UTC)
        bars = store.get_bars(source=args.source, symbols=symbols, timeframe=tf, as_of=as_of)
        asset_class = AssetClass.CRYPTO if args.source.lower() == "ccxt" else AssetClass.EQUITY
        report = check_bars_quality(bars, timeframe=tf, asset_class=asset_class, as_of=as_of)
        print(report.model_dump_json(indent=2))
        return 0 if report.passed else 1

    symbols = _split_symbols(args.symbols)
    start = _parse_iso_datetime(args.start)
    end = _parse_iso_datetime(args.end) if args.end else None
    tf = Timeframe(args.tf)

    try:
        if args.source == "alpaca":
            written = store.write_bars(
                AlpacaDataSource.from_settings(settings).fetch_bars(symbols, tf, start, end)
            )
        elif args.source == "ccxt":
            written = store.write_bars(
                CcxtDataSource(args.exchange).fetch_bars(symbols, tf, start, end)
            )
        elif args.source == "polygon":
            written = store.write_bars(
                PolygonDataSource.from_settings(settings).fetch_bars(symbols, tf, start, end)
            )
        elif args.source == "news":
            written = store.write_news(
                AlpacaNewsSource.from_settings(settings).fetch_news(symbols, start, end)
            )
        elif args.source == "edgar":
            written = store.write_filings(
                SecEdgarSource.from_settings(settings).fetch_filings(
                    symbols,
                    start_date=start.date(),
                )
            )
        else:
            written = store.write_macro(
                FredDataSource.from_settings(settings).fetch_series(
                    symbols,
                    start_date=start.date(),
                    end_date=end.date() if end else None,
                )
            )
    except DataSourceConfigError as exc:
        print(json.dumps({"error": str(exc), "source": args.source}))
        return 1

    print(
        json.dumps(
            {
                "source": args.source,
                "symbols": symbols,
                "timeframe": tf.value,
                "rows_written": written,
                "data_dir": str(data_dir),
            },
            indent=2,
        )
    )
    return 0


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

    if args.command == "data":
        return _handle_data(args)

    if args.command == "kill":
        settings = get_settings()
        data_dir = Path(args.data_dir) if args.data_dir else settings.helix_data_dir
        ks = KillSwitch(data_dir, audit_log=AuditLog(data_dir))
        print(json.dumps(ks.trigger(args.reason, flatten=args.flatten), indent=2))
        return 0

    if args.command == "kill-reset":
        settings = get_settings()
        data_dir = Path(args.data_dir) if args.data_dir else settings.helix_data_dir
        ks = KillSwitch(data_dir, audit_log=AuditLog(data_dir))
        try:
            state = ks.reset(args.confirm)
        except ValueError as exc:
            print(json.dumps({"error": str(exc)}))
            return 1
        print(json.dumps(state.model_dump(mode="json"), indent=2))
        return 0

    if args.command == "open":
        url = str(args.url)
        for binary in ("google-chrome", "chromium", "chromium-browser"):
            path = shutil.which(binary)
            if path:
                subprocess.Popen([path, f"--app={url}"])  # noqa: S603
                print(json.dumps({"opened": url, "browser": path}))
                return 0
        webbrowser.open(url)
        print(json.dumps({"opened": url, "browser": "default"}))
        return 0

    parser.error(f"Unknown command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
