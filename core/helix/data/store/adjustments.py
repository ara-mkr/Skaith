from __future__ import annotations

import polars as pl

from helix.domain.types import (
    CorporateActionType,
)


def apply_point_in_time_adjustments(
    bars: pl.DataFrame,
    actions: pl.DataFrame,
) -> pl.DataFrame:
    """Compute backward-adjusted OHLCV columns using already PIT-filtered actions."""
    if bars.is_empty():
        return bars.with_columns(
            pl.lit(1.0).cast(pl.Float64).alias("adj_factor"),
            pl.col("open").alias("adj_open"),
            pl.col("high").alias("adj_high"),
            pl.col("low").alias("adj_low"),
            pl.col("close").alias("adj_close"),
            pl.col("volume").alias("adj_volume"),
        )

    if actions.is_empty():
        return bars.with_columns(
            pl.lit(1.0).cast(pl.Float64).alias("adj_factor"),
            pl.col("open").alias("adj_open"),
            pl.col("high").alias("adj_high"),
            pl.col("low").alias("adj_low"),
            pl.col("close").alias("adj_close"),
            pl.col("volume").alias("adj_volume"),
        )

    parts: list[pl.DataFrame] = []
    for key, sym_bars in bars.group_by("symbol", maintain_order=True):
        sym = str(key[0])
        sym_actions = actions.filter(pl.col("symbol") == sym).sort("ex_date")
        ordered = sym_bars.sort("event_time")
        if sym_actions.is_empty():
            parts.append(
                ordered.with_columns(
                    pl.lit(1.0).cast(pl.Float64).alias("adj_factor"),
                    pl.col("open").alias("adj_open"),
                    pl.col("high").alias("adj_high"),
                    pl.col("low").alias("adj_low"),
                    pl.col("close").alias("adj_close"),
                    pl.col("volume").alias("adj_volume"),
                )
            )
            continue

        bar_dates = ordered["event_time"].dt.date().to_list()
        bar_closes = ordered["close"].to_list()
        price_factors = [1.0] * len(bar_dates)
        vol_factors = [1.0] * len(bar_dates)

        for action in sym_actions.iter_rows(named=True):
            ex_date = action["ex_date"]
            atype = action["action_type"]
            if atype in {CorporateActionType.SPLIT.value, CorporateActionType.REVERSE_SPLIT.value}:
                ratio = float(action["split_ratio"])
                if ratio <= 0.0:
                    continue
                for idx, bdate in enumerate(bar_dates):
                    if bdate < ex_date:
                        price_factors[idx] /= ratio
                        vol_factors[idx] *= ratio
            elif atype == CorporateActionType.DIVIDEND.value:
                cash = float(action["cash_amount"])
                prior_close: float | None = None
                for idx, bdate in enumerate(bar_dates):
                    if bdate < ex_date:
                        prior_close = float(bar_closes[idx])
                if prior_close is not None and prior_close > cash and cash > 0.0:
                    div_factor = (prior_close - cash) / prior_close
                    for idx, bdate in enumerate(bar_dates):
                        if bdate < ex_date:
                            price_factors[idx] *= div_factor

        enriched = (
            ordered.with_columns(
                pl.Series("adj_factor", price_factors, dtype=pl.Float64),
                pl.Series("_vol_factor", vol_factors, dtype=pl.Float64),
            )
            .with_columns(
                (pl.col("open") * pl.col("adj_factor")).alias("adj_open"),
                (pl.col("high") * pl.col("adj_factor")).alias("adj_high"),
                (pl.col("low") * pl.col("adj_factor")).alias("adj_low"),
                (pl.col("close") * pl.col("adj_factor")).alias("adj_close"),
                (pl.col("volume") * pl.col("_vol_factor")).alias("adj_volume"),
            )
            .drop("_vol_factor")
        )
        parts.append(enriched)

    return pl.concat(parts, how="vertical").sort(["symbol", "event_time"])
