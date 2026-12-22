"use client";

export const PRICE_TYPES = ["price", "sma", "ema", "highest", "lowest"];

export const NO_WINDOW = ["price", "ibs"];

export const INDICATORS: [string, string][] = [
  ["price", "Price"],
  ["sma", "Average price"],
  ["ema", "Exponential average"],
  ["highest", "Previous high"],
  ["lowest", "Previous low"],
  ["roc", "Return"],
  ["rsi", "RSI"],
  ["zscore", "Z-score"],
  ["volatility", "Volatility"],
  ["drawdown", "Drop from high"],
  ["atr_pct", "Daily range"],
  ["volume_ratio", "Volume vs average"],
  ["ibs", "Place in day's range"],
];

export const DEFAULT_WINDOW: Record<string, number> = { sma: 200, ema: 50, highest: 55, lowest: 20, roc: 126, rsi: 2, zscore: 20, volatility: 20, drawdown: 252, atr_pct: 14, volume_ratio: 20 };
