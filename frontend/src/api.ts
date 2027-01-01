import type {
  MarketPulseResponse,
  SettingsResponse,
  SignalCard,
  StockDeepCheckResponse,
  TrendRadarResponse,
  WatchlistItem,
} from "./types";

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    const msg = await res.text();
    throw new Error(msg || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getPulse: (force = false) => req<MarketPulseResponse>(`/api/pulse?force=${force}`),

  triggerScan: () => req<Record<string, unknown>>("/api/scan", { method: "POST" }),

  getSignals: (params: {
    horizon?: string;
    only_fresh?: boolean;
    watchlist_only?: boolean;
    sector?: string;
    source_type?: string;
    min_conviction?: number;
  }) => {
    const sp = new URLSearchParams();
    if (params.horizon) sp.set("horizon", params.horizon);
    if (params.only_fresh) sp.set("only_fresh", "true");
    if (params.watchlist_only) sp.set("watchlist_only", "true");
    if (params.sector && params.sector !== "ALL") sp.set("sector", params.sector);
    if (params.source_type && params.source_type !== "ALL") sp.set("source_type", params.source_type);
    if (params.min_conviction) sp.set("min_conviction", String(params.min_conviction));
    return req<{
      signals: SignalCard[];
      total: number;
      sectors: string[];
      scan: Record<string, unknown>;
    }>(`/api/signals?${sp.toString()}`);
  },

  inspectStock: (symbol: string, refreshAi = true) =>
    req<StockDeepCheckResponse>(`/api/stock/${encodeURIComponent(symbol)}?refresh_ai=${refreshAi}`),

  searchStocks: (q: string) =>
    req<{ results: { symbol: string; company_name: string; sector: string; sub_industry: string }[] }>(
      `/api/stocks/search?q=${encodeURIComponent(q)}`
    ),

  getTrends: () => req<TrendRadarResponse>("/api/trends"),

  getWatchlist: () => req<WatchlistItem[]>("/api/watchlist"),

  addWatchlist: (symbol: string, notes = "") =>
    req<{ ok: boolean }>("/api/watchlist", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ symbol, notes }),
    }),

  removeWatchlist: (symbol: string) =>
    req<{ ok: boolean }>(`/api/watchlist/${encodeURIComponent(symbol)}`, { method: "DELETE" }),

  getSettings: () => req<SettingsResponse>("/api/settings"),

  saveSettings: (body: {
    ai_provider?: string;
    gemini_api_key?: string;
    openai_base_url?: string;
    openai_api_key?: string;
    openai_model?: string;
    poll_interval_sec?: number;
  }) =>
    req<SettingsResponse>("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),

  testAI: () => req<{ ok: boolean; provider: string; reply?: string; error?: string }>("/api/settings/test-ai", { method: "POST" }),
};
