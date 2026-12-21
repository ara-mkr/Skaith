export type Timeframe = "1m" | "5m" | "15m" | "1h" | "4h" | "1D" | "1W";

export interface DatabaseHealth {
  dialect: string;
  status: "ok" | "unavailable";
}

export interface HealthResponse {
  status: "ok";
  version: string;
  mode: "paper" | "live";
  database: DatabaseHealth;
  features: Record<string, boolean>;
}

export interface KillSwitchState {
  halted: boolean;
  reason: string;
  triggered_at: string | null;
  reset_at: string | null;
}

export interface RiskLimits {
  max_position_pct: number;
  max_order_notional: number;
  max_gross_exposure_pct: number;
  max_net_exposure_pct: number;
  max_leverage: number;
  max_daily_loss_pct: number;
  max_drawdown_pct: number;
  max_orders_per_minute: number;
  fat_finger_pct: number;
  max_data_age_seconds: number;
  restricted_symbols: string[];
  enforce_trading_hours: boolean;
  market_open_utc_hour: number;
  market_close_utc_hour: number;
}

export interface OverviewData {
  mode: "paper" | "live";
  halted: boolean;
  equity: number;
  today_pnl: number;
  gross_exposure_pct: number;
  positions: Array<{ symbol: string; quantity: number; market_value: number; pnl: number }>;
  recent_fills: Array<{ symbol: string; side: string; quantity: number; price: number }>;
  risk_limits: RiskLimits;
  briefing: string;
  demo_mode: boolean;
}

export interface BarItem {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface BarsResponse {
  symbol: string;
  timeframe: Timeframe;
  count: number;
  demo: boolean;
  source?: string;
  bars: BarItem[];
}

export interface WatchlistItem {
  symbol: string;
  name: string;
  asset_class: "ETF" | "Equity" | "Crypto";
  last: number;
  change: number;
  change_pct: number;
  volume: number;
  rvol: number;
  rsi14: number;
  high: number;
  low: number;
  sparkline: number[];
  demo: boolean;
  source?: string;
}

export interface MacroResponse {
  fear_greed: { value: number; classification: string; timestamp: number } | null;
  fx_rates: Record<string, number>;
  sources: string[];
}

export interface PlaybookChapter {
  id: string;
  title: string;
  category: string;
  principles: string[];
  formulas: string[];
  red_flags: string[];
}

export interface AiModelProvider {
  id: string;
  label: string;
  configured: boolean;
  default_model: string;
  requires_key: boolean;
}

export type EnsembleStrategy = "single" | "cascade" | "blend" | "vote";

export interface ModelSlot {
  provider: string;
  model: string;
}

export interface EnsembleConfig {
  strategy: EnsembleStrategy;
  primary: ModelSlot;
  secondary: ModelSlot | null;
  min_cascade_chars: number;
}

export interface EnsembleStepTrace {
  slot: "primary" | "secondary";
  provider: string;
  model: string;
  role: string;
  ok: boolean;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  text: string;
  error: string;
}

export interface EnsembleResult {
  strategy: EnsembleStrategy;
  mode: "live_llm" | "partial_live" | "offline_playbook";
  final_reply: string;
  escalated: boolean;
  agreement_score: number | null;
  total_input_tokens: number;
  total_output_tokens: number;
  total_latency_ms: number;
  steps: EnsembleStepTrace[];
}

export interface LocalModelInfo {
  provider: string;
  name: string;
  parameter_size: string;
  quantization: string;
  family: string;
  size_gb: number;
  free_local: boolean;
}

export interface LocalModelsResponse {
  models: LocalModelInfo[];
  sources: Array<{ id: string; base_url: string; online: boolean; install_hint: string }>;
}

export interface SubscriptionCliItem {
  id: string;
  label: string;
  binary: string;
  installed: boolean;
  path: string;
  auth_mode: string;
  direct_http_callable: boolean;
  note: string;
  docs_url: string;
}

export interface FundingStatus {
  mode: "paper" | "live";
  custody: string;
  live_broker_locked: boolean;
  paper_spaces_equity: number;
  paper_spaces_count: number;
  brokers: Array<{
    id: string;
    name: string;
    asset_classes: string[];
    configured: boolean;
    paper_default: boolean;
    funding_url: string;
    funding_method: string;
  }>;
  security_checklist: string[];
}

export interface WatchlistResponse {
  items: WatchlistItem[];
  demo: boolean;
}

export interface BacktestTrade {
  fill_id: string;
  timestamp: string;
  symbol: string;
  side: string;
  quantity: number;
  price: number;
  total_cost: number;
}

export interface MonthlyReturn {
  year: number;
  month: number;
  return_pct: number;
}

export interface BacktestRun {
  strategy_id: string;
  symbol: string;
  bars_count?: number;
  demo_data: boolean;
  created_at: string;
  metrics: {
    total_return: number;
    cagr: number;
    annual_volatility: number;
    sharpe: number;
    sortino: number;
    calmar?: number;
    max_drawdown: number;
    hit_rate: number;
    profit_factor?: number;
    total_trades: number;
    total_costs: number;
    turnover?: number;
    exposure?: number;
  };
  dsr: number;
  pbo_estimate: number | null;
  equity_curve: Array<{ timestamp: string; equity: number }>;
  benchmark_curve?: Array<{ timestamp: string; equity: number }>;
  drawdown_curve?: Array<{ timestamp: string; drawdown: number }>;
  monthly_returns?: MonthlyReturn[];
  trades?: BacktestTrade[];
}

export interface StrategyInfo {
  id: string;
  name: string;
  stage: "research" | "validated" | "paper" | "live";
  enabled: boolean;
  params: Record<string, unknown>;
  paper_days: number;
}

export interface AuditEvent {
  timestamp: string;
  category: string;
  action: string;
  payload: Record<string, unknown>;
}

export interface SettingsPayload {
  mode: "paper" | "live";
  features: Record<string, boolean>;
  encrypted_keys: Record<string, boolean>;
  role_providers: Record<string, string>;
  risk_limits: RiskLimits;
  auth_enabled: boolean;
}

export interface SpendPayload {
  daily_budget_usd: number;
  spend_by_provider: Record<string, number>;
  total_usd: number;
}

export interface PromotionInput {
  strategy_id: string;
  version: string;
  oos_sharpe_after_costs: number;
  dsr: number;
  pbo: number;
  holdout_passed: boolean;
  holdout_logged: boolean;
  mc_p95_drawdown: number;
  paper_trading_days: number;
  paper_in_expected_range: boolean;
  user_signed_off: boolean;
  live_days_in_range: number;
}

export interface PromotionReport {
  strategy_id: string;
  version: string;
  checks: Record<string, boolean>;
  passed: boolean;
  recommended_size_fraction: number;
  stage: string;
}

export interface LiveGateResult {
  allowed: boolean;
  effective_mode: "paper" | "live";
  reasons?: string[];
  checks?: Record<string, boolean>;
}

const DEFAULT_API_URL = "http://localhost:8000";

export function getApiBaseUrl(): string {
  return process.env.NEXT_PUBLIC_API_URL ?? DEFAULT_API_URL;
}

export function getWsUrl(): string {
  return `${getApiBaseUrl().replace(/^http/, "ws")}/ws/live`;
}

async function apiJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    ...init,
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(`HTTP ${response.status}: ${detail}`);
  }
  return (await response.json()) as T;
}

export const fetchHealth = (signal?: AbortSignal) =>
  apiJson<HealthResponse>("/health", { signal });
export const fetchOverview = () => apiJson<OverviewData>("/api/v1/overview");
export const fetchRiskStatus = () => apiJson<KillSwitchState>("/api/v1/risk/status");
export const triggerKillSwitch = (reason: string, flatten: boolean) =>
  apiJson<Record<string, unknown>>("/api/v1/risk/kill", {
    method: "POST",
    body: JSON.stringify({ reason, flatten }),
  });
export const resetKillSwitch = (confirmation: string) =>
  apiJson<KillSwitchState>("/api/v1/risk/reset", {
    method: "POST",
    body: JSON.stringify({ confirmation }),
  });
export const fetchBars = (symbol: string, count: number, timeframe: Timeframe = "1D") =>
  apiJson<BarsResponse>(
    `/api/v1/bars?symbol=${encodeURIComponent(symbol)}&count=${count}&timeframe=${encodeURIComponent(timeframe)}`
  );
export const fetchWatchlist = () => apiJson<WatchlistResponse>("/api/v1/watchlist");
export const fetchBacktests = () => apiJson<{ runs: BacktestRun[] }>("/api/v1/backtests");
export const launchBacktest = (strategy_id: string, symbol: string, bars: number) =>
  apiJson<BacktestRun>("/api/v1/backtests/run", {
    method: "POST",
    body: JSON.stringify({ strategy_id, symbol, bars }),
  });
export const fetchStrategies = () => apiJson<{ strategies: StrategyInfo[] }>("/api/v1/strategies");
export const toggleStrategy = (id: string, enabled: boolean) =>
  apiJson<StrategyInfo>(`/api/v1/strategies/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify({ enabled }),
  });
export const fetchAiOutputs = () => apiJson<{ outputs: AuditEvent[] }>("/api/v1/ai/outputs");
export const fetchAiSpend = () => apiJson<SpendPayload>("/api/v1/ai/spend");
export const sendAiChat = (question: string) =>
  apiJson<{
    reply: string;
    provider: string;
    model?: string;
    mode?: string;
    keys_configured: boolean;
  }>("/api/v1/ai/chat", {
    method: "POST",
    body: JSON.stringify({ question }),
  });
export const fetchMacro = () => apiJson<MacroResponse>("/api/v1/market/macro");
export const fetchAiPlaybook = () =>
  apiJson<{ chapters: PlaybookChapter[] }>("/api/v1/ai/playbook");
export const fetchAiModels = () =>
  apiJson<{ role_providers: Record<string, string>; providers: AiModelProvider[] }>(
    "/api/v1/ai/models"
  );
export const fetchLocalModels = () => apiJson<LocalModelsResponse>("/api/v1/ai/local-models");
export const fetchSubscriptions = () =>
  apiJson<{ items: SubscriptionCliItem[]; local_cli_exec_enabled: boolean }>(
    "/api/v1/ai/subscriptions"
  );
export const fetchEnsembleConfig = () =>
  apiJson<{
    config: EnsembleConfig;
    strategies: Array<{ id: EnsembleStrategy; label: string; summary: string }>;
  }>("/api/v1/ai/ensemble");
export const saveEnsembleConfig = (config: EnsembleConfig) =>
  apiJson<{ config: EnsembleConfig }>("/api/v1/ai/ensemble", {
    method: "PUT",
    body: JSON.stringify(config),
  });
export const runEnsembleChat = (question: string, config?: EnsembleConfig) =>
  apiJson<EnsembleResult>("/api/v1/ai/ensemble/run", {
    method: "POST",
    body: JSON.stringify({ question, config }),
  });
export const fetchFundingStatus = () => apiJson<FundingStatus>("/api/v1/funding/status");
export const transferSpaceCapital = (id: string, amount: number) =>
  apiJson<QuantSpace>(`/api/v1/spaces/${encodeURIComponent(id)}/transfer`, {
    method: "POST",
    body: JSON.stringify({ amount }),
  });
export const fetchAudit = (category?: string) =>
  apiJson<{ events: AuditEvent[] }>(
    category && category !== "all"
      ? `/api/v1/audit?category=${encodeURIComponent(category)}`
      : "/api/v1/audit"
  );
export const fetchSettings = () => apiJson<SettingsPayload>("/api/v1/settings");
export const saveSecretKey = (key: string, value: string) =>
  apiJson<{ updated: string; configured: boolean }>("/api/v1/settings/keys", {
    method: "PUT",
    body: JSON.stringify({ key, value }),
  });
export const saveRoleProvider = (role: string, provider: string) =>
  apiJson<{ role_providers: Record<string, string> }>("/api/v1/settings/roles", {
    method: "PUT",
    body: JSON.stringify({ role, provider }),
  });
export const saveRiskLimits = (limits: RiskLimits, confirm_loosen: boolean) =>
  apiJson<{ risk_limits: RiskLimits }>("/api/v1/settings/risk", {
    method: "PUT",
    body: JSON.stringify({ limits, confirm_loosen }),
  });
export const evaluatePromotion = (input: PromotionInput) =>
  apiJson<PromotionReport>("/api/v1/promotion/evaluate", {
    method: "POST",
    body: JSON.stringify(input),
  });
export type SpaceStatus = "running" | "paused" | "cooldown" | "depleted";
export type RiskProfile = "conservative" | "balanced" | "aggressive";

export interface SpacePosition {
  symbol: string;
  qty: number;
  avg_price: number;
  last_price: number;
  market_value: number;
  unrealized_pnl: number;
}

export interface SpaceTrade {
  trade_id: string;
  timestamp: string;
  symbol: string;
  side: "buy" | "sell";
  qty: number;
  price: number;
  fee: number;
  realized_pnl: number;
  reason: string;
}

export interface SpaceAlert {
  alert_id: string;
  timestamp: string;
  severity: "info" | "warn" | "critical";
  title: string;
  message: string;
}

export interface SpacePostMortem {
  id: string;
  timestamp: string;
  trigger: string;
  summary: string;
  stats: Record<string, number | string>;
  lessons: string[];
  next_hypotheses: string[];
  analyst_mode: "deterministic_rules";
}

export interface QuantSpace {
  id: string;
  name: string;
  mode: "paper";
  strategy_id: string;
  symbols: string[];
  risk_profile: RiskProfile;
  starting_capital: number;
  cash: number;
  equity: number;
  peak_equity: number;
  realized_pnl: number;
  total_fees: number;
  max_loss_streak: number;
  consecutive_losses: number;
  max_drawdown_pct: number;
  min_equity_floor: number;
  status: SpaceStatus;
  cooldown_reason: string;
  cooldown_until: string | null;
  bar_cursor: number;
  cycles_run: number;
  positions: Record<string, SpacePosition>;
  equity_curve: Array<{ timestamp: string; equity: number }>;
  trades: SpaceTrade[];
  alerts: SpaceAlert[];
  post_mortems: SpacePostMortem[];
  created_at: string;
  updated_at: string;
  last_step_at: string | null;
  demo_data: boolean;
}

export interface SpacesListResponse {
  spaces: QuantSpace[];
  total_equity: number;
  running_count: number;
  cooldown_count: number;
}

export interface CreateSpacePayload {
  name: string;
  symbols: string[];
  strategy_id: string;
  starting_capital: number;
  risk_profile: RiskProfile;
  max_loss_streak: number;
  max_drawdown_pct?: number;
  min_equity_floor_pct: number;
}

export const fetchSpaces = () => apiJson<SpacesListResponse>("/api/v1/spaces");
export const createSpace = (payload: CreateSpacePayload) =>
  apiJson<QuantSpace>("/api/v1/spaces", {
    method: "POST",
    body: JSON.stringify(payload),
  });
export const stepSpace = (id: string, steps: number) =>
  apiJson<QuantSpace>(`/api/v1/spaces/${encodeURIComponent(id)}/step`, {
    method: "POST",
    body: JSON.stringify({ steps }),
  });
export const toggleSpaceStatus = (id: string, status: "running" | "paused") =>
  apiJson<QuantSpace>(`/api/v1/spaces/${encodeURIComponent(id)}/toggle`, {
    method: "POST",
    body: JSON.stringify({ status }),
  });
export const liquidateSpace = (id: string) =>
  apiJson<QuantSpace>(`/api/v1/spaces/${encodeURIComponent(id)}/liquidate`, {
    method: "POST",
  });
export const resetSpace = (id: string) =>
  apiJson<QuantSpace>(`/api/v1/spaces/${encodeURIComponent(id)}/reset`, {
    method: "POST",
  });
export const deleteSpace = (id: string) =>
  apiJson<{ deleted: string }>(`/api/v1/spaces/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });

export const checkLiveGate = (promotion_passed: boolean, confirmation_text: string) =>
  apiJson<LiveGateResult>("/api/v1/promotion/live-check", {
    method: "POST",
    body: JSON.stringify({ promotion_passed, confirmation_text }),
  });
