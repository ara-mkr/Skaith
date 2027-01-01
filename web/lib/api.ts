/** Typed client for the engine. Same-origin when served by the desktop app. */

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly fields: { field: string; message: string }[] = [],
  ) {
    super(message);
  }
}

export async function api<T>(path: string, init?: { method?: string; body?: unknown }): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/v1${path}`, {
      method: init?.method ?? "GET",
      headers: init?.body === undefined ? {} : { "Content-Type": "application/json" },
      body: init?.body === undefined ? undefined : JSON.stringify(init.body),
      cache: "no-store",
    });
  } catch {
    throw new ApiError("The engine is not answering. Check that it is running.", 0);
  }
  if (res.ok) return (await res.json()) as T;
  const data: unknown = await res.json().catch(() => null);
  const detail = (data as { detail?: unknown } | null)?.detail;
  if (Array.isArray(detail)) {
    const fields = detail.map((d: { field?: string; loc?: string[]; message?: string; msg?: string }) => ({
      field: d.field ?? (d.loc ?? []).slice(1).join("."),
      message: d.message ?? d.msg ?? "Not valid",
    }));
    throw new ApiError(fields[0]?.message ?? "That was not accepted", res.status, fields);
  }
  throw new ApiError(
    typeof detail === "string" ? detail : `The request failed (${res.status})`,
    res.status,
  );
}

export const post = <T>(path: string, body: unknown = {}) => api<T>(path, { method: "POST", body });
export const put = <T>(path: string, body: unknown) => api<T>(path, { method: "PUT", body });
export const del = <T>(path: string) => api<T>(path, { method: "DELETE" });

/** The read-only page for a phone. `qr` is a drawing of `link` made by the engine. */
export interface PhonePage {
  on: boolean;
  running: boolean;
  problem: string;
  link: string;
  by_address: string;
  qr: string;
}

export type Grade = "fail" | "weak" | "promising" | "strong";
export type Timeframe = "1m" | "5m" | "15m" | "1h" | "4h" | "1D" | "1W";

export interface Stats {
  total_return: number;
  cagr: number;
  volatility: number;
  sharpe: number;
  sortino: number;
  max_drawdown: number;
  calmar: number;
  worst_day: number;
  longest_drawdown_days: number;
  years: number;
}
export interface Operand {
  indicator: string;
  window?: number | null;
  multiplier?: number;
}
export interface Condition {
  left: Operand;
  op: "above" | "below" | "crosses_above" | "crosses_below";
  right: Operand | number;
}
export interface Spec {
  name: string;
  thesis: string;
  universe: string[];
  benchmark: string;
  signal: {
    kind: "rules" | "rotation" | "allocation" | "learned_rank";
    entry?: Condition[];
    exit?: Condition[];
    scores?: { lookback: number; weight?: number }[];
    skip?: number;
    top_k?: number;
    min_score?: number | null;
    horizon?: number;
  };
  sizing: {
    method: "equal" | "inverse_vol";
    max_weight: number;
    max_gross: number;
    target_volatility: number | null;
    vol_window: number;
  };
  exits: {
    stop_loss: number | null;
    take_profit: number | null;
    trailing_stop: number | null;
    max_hold_bars: number | null;
  };
  regime: { symbol: string; conditions: Condition[] } | null;
  rebalance: "daily" | "weekly" | "monthly";
  min_trade: number;
}
export interface CurvePoint {
  date: string;
  strategy: number;
  benchmark: number;
  drawdown: number;
  benchmark_drawdown: number;
  exposure: number;
}
export interface Check {
  id: string;
  label: string;
  passed: boolean;
  critical: boolean;
  value: string;
  threshold: string;
  why: string;
}
export interface Holdout {
  opened_at: string;
  start: string;
  end: string;
  strategy: Stats;
  benchmark: Stats;
  passed: boolean;
  summary: string;
  curve: CurvePoint[];
}
interface Percentiles {
  p05: number;
  p25: number;
  p50: number;
  p75: number;
  p95: number;
}
export interface Report {
  id: string;
  created_at: string;
  engine_version: string;
  strategy_id: string | null;
  spec: Spec;
  spec_fingerprint: string;
  rules: string[];
  data: { symbol: string; source: string; first_bar: string; last_bar: string; rows: number; fingerprint: string }[];
  data_fingerprint: string;
  cost_model: string;
  warnings: string[];
  start: string;
  validation_start: string;
  holdout_start: string;
  end: string;
  strategy: Stats;
  benchmark: Stats;
  in_sample: Stats;
  validation: Stats;
  beta: number;
  alpha_annual: number;
  alpha_t_stat: number;
  exposure: number;
  turnover_annual: number;
  total_costs: number;
  trade_count: number;
  hit_rate: number;
  profit_factor: number;
  avg_hold_days: number;
  curve: CurvePoint[];
  yearly: { year: number; strategy: number; benchmark: number }[];
  monthly: { year: number; month: number; strategy: number; benchmark: number }[];
  stress: { name: string; start: string; end: string; strategy: number; benchmark: number }[];
  contributions: { symbol: string; pnl: number; trades: number }[];
  trades: {
    symbol: string;
    entry_date: string;
    exit_date: string;
    entry_price: number;
    exit_price: number;
    net_pnl: number;
    return: number;
    days: number;
  }[];
  dsr: number;
  trials: number;
  pbo: number | null;
  timing_p_value: number | null;
  perturbations: { change: string; sharpe: number }[];
  cost_stress: { scenario: string; sharpe: number; cagr: number }[];
  monte_carlo: { total_return: Percentiles; sharpe: Percentiles; max_drawdown: Percentiles };
  checks: Check[];
  verdict: { grade: Grade; headline: string; summary: string };
  holdout: Holdout | null;
  elapsed_seconds: number;
}
export interface RunRow {
  id: string;
  created_at: string;
  name: string;
  kind: string;
  universe: string[];
  strategy_id: string | null;
  spec_fingerprint: string;
  grade: Grade;
  headline: string;
  sharpe: number;
  cagr: number;
  max_drawdown: number;
  benchmark_sharpe: number;
  checks_passed: number;
  checks_total: number;
  holdout: boolean | null;
  /** The symbol it is measured against. */
  benchmark: string;
  /** Growth of 1, evenly spaced from `seen_from` to `seen_to`. Sealed data is never in it. */
  spark: number[];
  benchmark_spark: number[];
  seen_from: string | null;
  seen_to: string | null;
}
export interface CatalogItem {
  id: string;
  spec: Spec;
  rules: string[];
  latest_run: RunRow | null;
}
export interface Universe {
  id: string;
  name: string;
  symbols: string[];
  benchmark: string;
  warning: string;
}
export interface Job {
  id: string;
  kind: string;
  title: string;
  status: "queued" | "running" | "done" | "failed" | "cancelled";
  progress: number;
  message: string;
  result: Record<string, string | null> | null;
  error: string;
  created_at: string;
}
export interface Attempt {
  name: string;
  kind: string;
  fingerprint: string;
  sharpe: number;
  cagr: number;
  max_drawdown: number;
  in_bounds: boolean;
  rank: number;
}
export interface Search {
  id: string;
  created_at: string;
  goal: { universe_id: string | null; min_sharpe: number; max_drawdown: number; attempts: number };
  symbols: string[];
  attempts: Attempt[];
  luck_sharpe: number;
  pbo: number | null;
  winner_run_id: string | null;
  met_goal: boolean;
  summary: string;
}
export type SearchRow = Omit<Search, "attempts"> & { attempts: number };
export interface Holding {
  symbol: string;
  quantity: number;
  average_price: number;
  price: number;
  value: number;
  weight: number;
  pnl: number;
}
export type Venue = "simulated" | "broker_paper" | "broker_live";
export interface SpaceRow {
  id: string;
  name: string;
  strategy: string;
  universe: string[];
  benchmark: string;
  grade: Grade | "";
  source_run_id: string | null;
  status: "running" | "paused" | "halted";
  status_reason: string;
  venue: Venue;
  capital: number;
  equity: number;
  cash: number;
  total_return: number;
  day_return: number;
  /** Fall from the peak and loss today, as the loss limits measure them. */
  drawdown: number;
  limit_day: number;
  /** The limits then leave out the stocks that hold the strategy's unused money. */
  limits_own_trades: boolean;
  limits: { max_drawdown: number; max_daily_loss: number; auto_restart: boolean };
  waiting_orders: number;
  mission_id: string | null;
  holdings: Holding[];
  spark: number[];
  created_at: string;
  last_bar: string | null;
}
export interface Fill {
  id: string;
  symbol: string;
  side: "buy" | "sell";
  quantity: number;
  price: number;
  cost: number;
  filled_at: string;
  decided_at: string;
  decision_price: number;
  reason: string;
  realized_pnl: number | null;
  space?: string;
  space_id?: string;
}
export interface SpaceEvent {
  at: string;
  kind: "info" | "decision" | "fill" | "warning" | "halt";
  text: string;
  space?: string;
  space_id?: string;
}
export interface Review {
  status: "done";
  finished_at: string;
  decision: "restart" | "replace";
  headline: string;
  explanation: string;
  causes: { title: string; detail: string }[];
  mistakes: string[];
  lesson: string;
  written_by: string;
  replacement_run_id: string | null;
  replacement_name: string;
  restart_after: string | null;
}
export interface MoneyPoint {
  at: string;
  equity: number;
  benchmark: number;
}
export interface SpaceDetail extends SpaceRow {
  rules: string[];
  orders: {
    id: string;
    symbol: string;
    side: "buy" | "sell";
    quantity: number;
    decided_at: string;
    decision_price: number;
    reason: string;
    note: string;
  }[];
  fills: Fill[];
  events: SpaceEvent[];
  curve: MoneyPoint[];
  review: Review | null;
  tracking: {
    days: number;
    in_range: boolean | null;
    summary: string;
    actual?: number;
    expected_low?: number;
    expected_high?: number;
  } | null;
}
export type Market = "crypto" | "cross_asset" | "sectors" | "us_index";
export type StyleId = "careful" | "balanced" | "bold";
export interface AiSpaceRow {
  id: string;
  name: string;
  status: "alive" | "paused" | "cashed_out" | "dead";
  stage: string;
  capital: number;
  value: number;
  cash: number;
  floor_value: number;
  peak: number;
  total_return: number;
  day_return: number;
  benchmark_return: number;
  ai_cost: number;
  style: StyleId;
  team: string[];
  strategies: string[];
  invested: number;
  spark: number[];
  created_at: string;
  end_reason: string;
  next_cycle_at: string | null;
}
export interface Idea {
  name: string;
  author: string;
  market: Market;
  fingerprint: string;
  rules: string[];
  code: Record<string, unknown> | null;
  status: "waiting" | "tested" | "rejected";
  problem: string;
  sharpe: number | null;
  cagr: number | null;
  max_drawdown: number | null;
  score: number | null;
  winner: boolean;
}
export interface MarketResult {
  market: Market;
  tried: number;
  luck_sharpe: number;
  winner: string;
  author: string;
  beaten: string;
  run_id: string | null;
  search_id: string;
  grade: Grade | "";
  passed: boolean;
  reason: string;
  rehearsal_growth: number | null;
  rehearsal_benchmark: number | null;
}
export interface Odds {
  shut_down: number;
  lose_money: number;
  double: number;
  low: number;
  middle: number;
  high: number;
  fan: { month: number; p05: number; p25: number; p50: number; p75: number; p95: number }[];
  exposure: number;
  years_of_data: number;
}
export interface Cycle {
  id: string;
  at: string;
  trigger: "start" | "schedule" | "stop" | "asked";
  models: string[];
  views: { author: string; text: string }[];
  ideas: Idea[];
  markets: MarketResult[];
  decision: string;
  decided_by: string;
  vetoed: { name: string; by: string; reason: string }[];
  chosen: string[];
  odds: Odds | null;
  notes: string[];
  cost_usd: number;
  seconds: number;
}
export interface AiSpace extends AiSpaceRow {
  floor: number;
  markets: Market[];
  team_choice: Team;
  sleeves: {
    space_id: string;
    /** "core" is not a strategy: it holds the money that no strategy is using. */
    market: Market | "core";
    name: string;
    author: string;
    run_id: string;
    weight: number;
    opened_at: string;
    space: SpaceRow;
    tracking: SpaceDetail["tracking"];
  }[];
  plan: { name: string; weight: number }[];
  retired: { name: string; author: string; market: Market; closed_at: string; put_in: number; came_out: number; reason: string }[];
  cycles: Cycle[];
  events: { at: string; kind: "info" | "decision" | "good" | "warning" | "end"; text: string }[];
  curve: MoneyPoint[];
  live: Cycle | null;
}
export interface LiveReadiness {
  checks: { id: string; label: string; passed: boolean; detail: string }[];
  ready: boolean;
  max_capital: number;
  phrase: string;
}
export interface Overview {
  mode: "paper" | "live";
  version: string;
  /** The regular US session, holidays and early closes included. */
  market: { open: boolean; changes_at: string };
  unread: number;
  halted: boolean;
  halt_reason: string;
  desk: { active: boolean; primary: boolean; last_update: string | null; problem: string };
  equity: number;
  capital: number;
  cash: number;
  day_pnl: number;
  total_pnl: number;
  exposure: number;
  allocations: { symbol: string; value: number; weight: number }[];
  curve: MoneyPoint[];
  spaces: number;
  running: number;
  space_rows: SpaceRow[];
  ai_spaces: AiSpaceRow[];
  recent_fills: Fill[];
  recent_events: SpaceEvent[];
  recent_runs: RunRow[];
  ai_spend_today: number;
}
export interface Notice {
  id: string;
  at: string;
  kind: "gain" | "loss" | "halt" | "review" | "trade" | "daily" | "system";
  title: string;
  body: string;
  space_id: string | null;
  read: boolean;
}
export interface NotifyPrefs {
  moves: boolean;
  move_step: number;
  trades: boolean;
  daily: boolean;
  /** About notices the computer itself shows. */
  hide_amounts: boolean;
  sound: boolean;
  menu_bar: boolean;
}
export interface ModelRef {
  provider: string;
  model: string;
}
export interface Team {
  lead: ModelRef | null;
  partner: ModelRef | null;
}
export interface AIStatus {
  assistant: { name: string; chosen: string };
  preference: ModelRef & { partner: ModelRef | null };
  active: { provider: string; model: string };
  providers: {
    id: string;
    label: string;
    ready: boolean;
    default_model: string;
    kind: "key" | "plan" | "local";
    installed: boolean;
    help: string;
    models: string[];
  }[];
  daily_budget_usd: number;
}
export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  status: "working" | "done" | "failed";
  steps: { kind: string; label: string; status: "running" | "done" | "failed"; detail: string }[];
  run_ids: string[];
  search_ids: string[];
  unverified: string[];
  provider: string;
  model: string;
  created_at: string;
}
/** What the desk asks the copilot. `replace` edits the last question instead of adding one. */
export interface Ask {
  text: string;
  conversation_id: string | null;
  replace?: boolean;
}
export interface Conversation {
  id: string;
  title: string;
  messages: ChatMessage[];
}
export interface RiskLimits {
  max_position_pct: number;
  max_order_notional: number;
  max_gross_exposure_pct: number;
  max_daily_loss_pct: number;
  max_drawdown_pct: number;
  max_orders_per_minute: number;
  [key: string]: unknown;
}
export interface AppSettings {
  mode: string;
  encrypted_keys: Record<string, boolean>;
  /** The last four characters of each saved key. Never of a secret. */
  key_endings: Record<string, string>;
  features: Record<string, boolean>;
  ai: AIStatus;
  notify: NotifyPrefs;
  /** Where Alpaca sends the browser back to after a sign-in. */
  broker_callback: string;
  passcode_set: boolean;
  risk_limits: RiskLimits;
  data_dir: string;
  price_files: number;
}
export interface BrokerAccount {
  connected: boolean;
  equity: number | null;
  cash: number | null;
  blocked: boolean;
  message: string;
}
export interface AuditEvent {
  timestamp: string;
  category: string;
  action: string;
  payload: Record<string, unknown>;
}
export interface BarItem {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}
export interface WatchRow {
  symbol: string;
  name: string;
  asset_class: string;
  available: boolean;
  last?: number;
  change?: number;
  change_pct?: number;
  volume?: number;
  rvol?: number | null;
  rsi14?: number;
  sparkline?: number[];
}

// Trading by hand ------------------------------------------------------------------------------

export type Shape = { label: string; why: string } & (
  | { kind: "level"; price: number; role: "support" | "resistance" | "other" }
  | { kind: "zone"; top: number; bottom: number; start: number | null }
  | { kind: "trend_line"; start: number; start_price: number; end: number; end_price: number; extend: boolean }
  | { kind: "risk_reward"; entry: number; stop: number; target: number }
  | { kind: "marker"; time: number; price: number; shape: "up" | "down" | "dot" }
  | { kind: "note"; time: number; price: number }
);
export interface Drawing {
  id: string;
  symbol: string;
  author: string;
  created_at: string;
  shape: Shape;
  words: string;
}
export interface Ticket {
  symbol: string;
  side: "buy" | "sell";
  quantity: number;
  stop: number | null;
  target: number | null;
}
export interface TradeWarning {
  id: string;
  level: "caution" | "high";
  title: string;
  text: string;
}
export interface Preview {
  ticket: Ticket;
  price: number;
  value: number;
  cost: number;
  account_share: number;
  loss_at_stop: number | null;
  gain_at_target: number | null;
  size_for_small_risk: number | null;
  problems: string[];
  warnings: TradeWarning[];
  market_open: boolean;
}
export interface HandPosition {
  symbol: string;
  quantity: number;
  average_price: number;
  opened_at: string;
  stop: number | null;
  target: number | null;
  price: number;
  value: number;
  share: number;
  pnl: number;
  pnl_share: number;
}
export interface HandTrade {
  symbol: string;
  opened_at: string;
  closed_at: string;
  quantity: number;
  entry: number;
  exit: number;
  pnl: number;
  pnl_share: number;
  stop: number | null;
  risked: number | null;
  multiple: number | null;
  ended_by: "you" | "stop" | "target";
  warnings: string[];
}
export interface FeedbackPoint {
  id: string;
  tone: "good" | "bad";
  title: string;
  text: string;
}
export interface HandFeedback {
  record: {
    trades: number;
    wins: number;
    win_rate: number;
    average_win: number;
    average_loss: number;
    total: number;
    per_trade: number;
    best: number;
    worst: number;
  } | null;
  last: FeedbackPoint[];
  habits: FeedbackPoint[];
  note: string;
}
export interface HandAccount {
  started: true;
  halted: boolean;
  capital: number;
  cash: number;
  value: number;
  total_return: number;
  day_pnl: number;
  positions: HandPosition[];
  orders: (Ticket & { id: string; note: string; decided_at: string; decision_price: number })[];
  fills: (Ticket & { id: string; price: number; cost: number; filled_at: string; reason: "you" | "stop" | "target" })[];
  trades: HandTrade[];
  events: { at: string; text: string }[];
  feedback: HandFeedback;
}
export interface CoachMessage {
  id: string;
  role: "user" | "coach";
  text: string;
  status: "working" | "done" | "failed";
  symbol: string;
  spoken: boolean;
  drawings: string[];
  ticket: { side: "buy" | "sell"; quantity: number | null; stop: number | null; target: number | null } | null;
  by: string;
  note: string;
  created_at: string;
}
export interface VoiceState {
  status: "missing" | "downloading" | "ready" | "failed";
  done: number;
  total: number;
  error: string;
  possible: boolean;
  name: string;
}
export interface CoachState {
  name: string;
  has_ai: boolean;
  messages: CoachMessage[];
}

export const fetchBars = (symbol: string, count = 500, timeframe: Timeframe = "1D") =>
  api<{ symbol: string; bars: BarItem[]; source: string }>(
    `/bars?symbol=${encodeURIComponent(symbol)}&count=${count}&timeframe=${timeframe}`,
  );
