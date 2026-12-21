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

const DEFAULT_API_URL = "http://localhost:8000";

export function getApiBaseUrl(): string {
  return process.env.NEXT_PUBLIC_API_URL ?? DEFAULT_API_URL;
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch(`${getApiBaseUrl()}/health`, {
    method: "GET",
    cache: "no-store",
    signal,
  });

  if (!response.ok) {
    throw new Error(`Health check failed with HTTP ${response.status}`);
  }

  return (await response.json()) as HealthResponse;
}
