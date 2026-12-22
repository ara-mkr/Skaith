"""JSON and standalone dark-mode HTML backtest report generator."""

from __future__ import annotations

import html
import json
from collections import defaultdict

from helix.backtest.engine import BacktestResult
from helix.backtest.metrics import BacktestMetrics, compute_metrics


def _monthly_returns(result: BacktestResult) -> dict[int, dict[int, float]]:
    if len(result.equity_curve) < 2:
        return {}
    by_month_end: dict[tuple[int, int], float] = {}
    for pt in result.equity_curve:
        by_month_end[(pt.timestamp.year, pt.timestamp.month)] = pt.equity

    keys = sorted(by_month_end.keys())
    out: dict[int, dict[int, float]] = defaultdict(dict)
    prev_eq = result.equity_curve[0].equity
    for year, month in keys:
        end_eq = by_month_end[(year, month)]
        if prev_eq > 0.0:
            out[year][month] = end_eq / prev_eq - 1.0
        prev_eq = end_eq
    return dict(out)


def _svg_polyline(values: list[float], *, width: int = 860, height: int = 180) -> str:
    if len(values) < 2:
        return ""
    lo = min(values)
    hi = max(values)
    span = hi - lo if hi > lo else 1.0
    points = []
    n = len(values) - 1
    for i, val in enumerate(values):
        x = (i / n) * width
        y = height - ((val - lo) / span) * (height - 16) - 8
        points.append(f"{x:.1f},{y:.1f}")
    return " ".join(points)


def build_report_dict(
    result: BacktestResult, metrics: BacktestMetrics | None = None
) -> dict[str, object]:
    """Build a JSON-serializable report dictionary."""
    m = metrics or compute_metrics(result)
    return {
        "strategy_name": result.strategy_name,
        "timeframe": result.config.timeframe.value,
        "cost_model": result.config.cost_model.name,
        "elapsed_seconds": round(result.elapsed_seconds, 4),
        "metrics": m.model_dump(),
        "monthly_returns": _monthly_returns(result),
        "equity_curve": [
            {"timestamp": pt.timestamp.isoformat(), "equity": round(pt.equity, 4)}
            for pt in result.equity_curve
        ],
        "benchmark_curve": [
            {"timestamp": ts.isoformat(), "equity": round(val, 4)}
            for ts, val in result.benchmark_curve
        ],
        "trades": [
            {
                "symbol": t.symbol,
                "side": t.side.value,
                "quantity": round(t.quantity, 6),
                "entry_time": t.entry_time.isoformat(),
                "exit_time": t.exit_time.isoformat(),
                "entry_price": round(t.entry_price, 6),
                "exit_price": round(t.exit_price, 6),
                "gross_pnl": round(t.gross_pnl, 4),
                "costs": round(t.costs, 4),
                "net_pnl": round(t.net_pnl, 4),
            }
            for t in result.trades
        ],
        "pdt_warnings": [
            {
                "timestamp": w.timestamp.isoformat(),
                "equity": round(w.equity, 2),
                "day_trades_in_window": w.day_trades_in_window,
                "symbol": w.symbol,
            }
            for w in result.pdt_warnings
        ],
    }


def render_report_json(result: BacktestResult, metrics: BacktestMetrics | None = None) -> str:
    """Serialize a backtest report to JSON."""
    return json.dumps(build_report_dict(result, metrics), indent=2)


def render_report_html(result: BacktestResult, metrics: BacktestMetrics | None = None) -> str:
    """Render a standalone dark-mode HTML backtest report with inline SVG charts."""
    m = metrics or compute_metrics(result)
    eq_vals = [pt.equity for pt in result.equity_curve]
    peaks: list[float] = []
    cur = 0.0
    for v in eq_vals:
        cur = max(cur, v)
        peaks.append(cur)
    dd_vals = [(v / p - 1.0) * 100.0 if p > 0 else 0.0 for v, p in zip(eq_vals, peaks, strict=True)]
    eq_svg = _svg_polyline(eq_vals)
    dd_svg = _svg_polyline(dd_vals, height=110)
    bench_svg = (
        _svg_polyline([v for _, v in result.benchmark_curve]) if result.benchmark_curve else ""
    )

    monthly = _monthly_returns(result)
    month_rows = []
    for year in sorted(monthly.keys()):
        cells = []
        for month in range(1, 13):
            ret = monthly[year].get(month)
            if ret is None:
                cells.append("<td>—</td>")
            else:
                color = "#10b981" if ret >= 0 else "#f43f5e"
                cells.append(f'<td style="color:{color}">{ret * 100:+.1f}%</td>')
        month_rows.append(f"<tr><th>{year}</th>{''.join(cells)}</tr>")

    cost_rows = "".join(
        f"<tr><td>{html.escape(k)}</td><td>${v:,.2f}</td></tr>" for k, v in m.cost_breakdown.items()
    )
    trade_rows = "".join(
        f"<tr><td>{html.escape(t.symbol)}</td><td>{html.escape(t.side.value)}</td>"
        f"<td>{t.quantity:.4f}</td><td>{t.entry_price:.2f}</td><td>{t.exit_price:.2f}</td>"
        f"<td>${t.costs:.2f}</td><td>${t.net_pnl:+,.2f}</td></tr>"
        for t in result.trades[:200]
    )

    title = html.escape(result.strategy_name)
    bench_el = (
        '<polyline fill="none" stroke="#71717a" stroke-width="1.5" '
        f'stroke-dasharray="4 3" points="{bench_svg}" />'
        if bench_svg
        else ""
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>quAIntitative Backtest — {title}</title>
<style>
  body {{
    background:#09090b; color:#f4f4f5;
    font-family:ui-monospace,SFMono-Regular,monospace; margin:24px;
  }}
  h1, h2 {{ font-family:ui-sans-serif,system-ui,sans-serif; }}
  .grid {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px; margin:16px 0; }}
  .card {{ background:#0f0f12; border:1px solid #23232a; border-radius:6px; padding:12px; }}
  .label {{ color:#a1a1aa; font-size:11px; text-transform:uppercase; }}
  .val {{ font-size:18px; font-weight:600; margin-top:4px; }}
  table {{
    width:100%; border-collapse:collapse; font-size:12px;
    background:#0f0f12; border:1px solid #23232a;
  }}
  th, td {{ padding:6px 8px; border-bottom:1px solid #23232a; text-align:right; }}
  th:first-child, td:first-child {{ text-align:left; }}
  svg {{ width:100%; background:#0f0f12; border:1px solid #23232a; border-radius:6px; }}
</style>
</head>
<body>
  <h1>quAIntitative — {title}</h1>
  <p style="color:#a1a1aa;font-size:12px;">
    Cost model: {html.escape(result.config.cost_model.name)}
    · Timeframe: {result.config.timeframe.value}
    · Elapsed: {result.elapsed_seconds:.2f}s
  </p>
  <div class="grid">
    <div class="card">
      <div class="label">Total Return</div>
      <div class="val">{m.total_return * 100:+.2f}%</div>
    </div>
    <div class="card">
      <div class="label">CAGR</div>
      <div class="val">{m.cagr * 100:+.2f}%</div>
    </div>
    <div class="card">
      <div class="label">Sharpe</div>
      <div class="val">{m.sharpe:.2f}</div>
    </div>
    <div class="card">
      <div class="label">Max Drawdown</div>
      <div class="val">{m.max_drawdown * 100:.2f}%</div>
    </div>
    <div class="card">
      <div class="label">Sortino</div>
      <div class="val">{m.sortino:.2f}</div>
    </div>
    <div class="card">
      <div class="label">Hit Rate</div>
      <div class="val">{m.hit_rate * 100:.1f}%</div>
    </div>
    <div class="card">
      <div class="label">Total Costs</div>
      <div class="val">${m.total_costs:,.2f}</div>
    </div>
    <div class="card">
      <div class="label">Trades</div>
      <div class="val">{m.total_trades}</div>
    </div>
  </div>
  <h2>Equity Curve</h2>
  <svg viewBox="0 0 860 180">
    {bench_el}
    <polyline fill="none" stroke="#10b981" stroke-width="2" points="{eq_svg}" />
  </svg>
  <h2>Drawdown (%)</h2>
  <svg viewBox="0 0 860 110">
    <polyline fill="none" stroke="#f43f5e" stroke-width="1.5" points="{dd_svg}" />
  </svg>
  <h2>Monthly Returns</h2>
  <table>
    <thead><tr>
      <th>Year</th><th>Jan</th><th>Feb</th><th>Mar</th><th>Apr</th><th>May</th><th>Jun</th>
      <th>Jul</th><th>Aug</th><th>Sep</th><th>Oct</th><th>Nov</th><th>Dec</th>
    </tr></thead>
    <tbody>{"".join(month_rows)}</tbody>
  </table>
  <h2>Cost Breakdown</h2>
  <table>
    <thead><tr><th>Component</th><th>Amount</th></tr></thead>
    <tbody>{cost_rows}</tbody>
  </table>
  <h2>Trades (first 200)</h2>
  <table>
    <thead><tr>
      <th>Symbol</th><th>Side</th><th>Qty</th><th>Entry</th>
      <th>Exit</th><th>Costs</th><th>Net PnL</th>
    </tr></thead>
    <tbody>{trade_rows}</tbody>
  </table>
</body>
</html>
"""
