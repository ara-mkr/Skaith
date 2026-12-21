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
  count: number;
  demo: boolean;
  bars: BarItem[];
}

export interface BacktestRun {
  strategy_id: string;
  symbol: string;
  demo_data: boolean;
  created_at: string;
  metrics: {
    total_return: number;
    cagr: number;
    annual_volatility: number;
    sharpe: number;
    sortino: number;
    max_drawdown: number;
    hit_rate: number;
    total_trades: number;
    total_costs: number;
  };
  dsr: number;
  pbo_estimate: number | null;
  equity_curve: Array<{ timestamp: string; equity: number }>;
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
export const fetchBars = (symbol: string, count: number) =>
  apiJson<BarsResponse>(`/api/v1/bars?symbol=${encodeURIComponent(symbol)}&count=${count}`);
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
  apiJson<{ reply: string; provider: string; keys_configured: boolean }>("/api/v1/ai/chat", {
    method: "POST",
    body: JSON.stringify({ question }),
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
