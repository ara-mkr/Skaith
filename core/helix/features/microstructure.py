"""Microstructure features derived from OHLCV and order book snapshots."""

from __future__ import annotations


def order_book_imbalance(bid_size: float, ask_size: float) -> float:
    """Top-of-book imbalance in [-1, 1]; positive implies bid pressure."""
    total = bid_size + ask_size
    if total <= 0.0:
        return 0.0
    return (bid_size - ask_size) / total


def relative_spread_bps(best_bid: float, best_ask: float) -> float:
    """Relative bid-ask spread in basis points."""
    mid = 0.5 * (best_bid + best_ask)
    if mid <= 0.0 or best_ask < best_bid:
        return 0.0
    return ((best_ask - best_bid) / mid) * 10_000.0


def amihud_illiquidity(abs_return: float, dollar_volume: float) -> float:
    """Single-bar Amihud illiquidity proxy (`|ret| / dollar_volume`)."""
    if dollar_volume <= 0.0:
        return 0.0
    return abs(abs_return) / dollar_volume
