export interface MarketIndexItem {
  key: string;
  label: string;
  symbol: string;
  price: number | null;
  change_pct: number | null;
  category: "INDIA_INDEX" | "VOLATILITY" | "SECTOR" | "MACRO";
}

export interface MarketSessionStatus {
  state: "PRE_OPEN" | "LIVE_MARKET" | "AFTER_HOURS";
  ist_time: string;
  ist_date: string;
  note: string;
}

export interface MarketPulseResponse {
  session: MarketSessionStatus;
  indices: MarketIndexItem[];
  sectors: MarketIndexItem[];
  macros: MarketIndexItem[];
  fetched_at: string;
}

export interface TickerSnapshot {
  symbol: string;
  yahoo_symbol: string;
  company_name: string;
  ltp: number | null;
  prev_close: number | null;
  open_price: number | null;
  day_high: number | null;
  day_low: number | null;
  day_change_pct: number | null;
  gap_pct: number | null;
  vwap: number | null;
  vwap_dist_pct: number | null;
  atr_14: number | null;
  atr_pct: number | null;
  day_range_atr_used: number | null;
  ret_3d_pre_pct: number | null;
  ret_5d_pre_pct: number | null;
  ret_20d_pre_pct: number | null;
  rvol: number | null;
  sma_20: number | null;
  sma_50: number | null;
  high_52w: number | null;
  low_52w: number | null;
  dist_52w_high_pct: number | null;
  adtv_cr: number | null;
  mcap_cr: number | null;
  ttm_revenue_cr: number | null;
  opm_pct: number | null;
  pe_ratio: number | null;
  sector: string | null;
  industry: string | null;
  data_as_of: string;
  is_live_session: boolean;
}

export interface MaterialityResult {
  extracted_value_cr: number | null;
  pct_of_revenue: number | null;
  pct_of_mcap: number | null;
  label: "MASSIVE" | "HIGH" | "MODERATE" | "LOW" | "QUALITATIVE" | "UNKNOWN";
  explanation: string;
}

export interface PricedInFactor {
  name: string;
  points: number;
  max_points: int;
  detail: string;
}

type int = number;

export interface PricedInResult {
  score: number;
  label: "Fresh / Undiscovered" | "Partially Priced-In" | "Mostly Priced-In" | "Priced-In Trap";
  factors: PricedInFactor[];
  summary: string;
}

export interface HorizonPlaybook {
  verdict: string;
  score: number;
  bias: "BULLISH" | "BEARISH" | "NEUTRAL" | "AVOID";
  key_levels: Record<string, number | null>;
  rationale: string[];
}

export interface AIAnalystVerdict {
  headline_verdict: string;
  sentiment_direction: "POSITIVE" | "NEGATIVE" | "MIXED" | "NEUTRAL";
  what_happened_facts: string[];
  contextual_sector_read: string;
  priced_in_assessment: string;
  intraday_plan: string;
  swing_plan: string;
  key_risks_and_invalidation: string[];
}

export interface RawEventItem {
  id: number | null;
  dedup_key: string;
  source_type: "NSE_FILING" | "BSE_FILING" | "PIB_POLICY" | "NEWS_WIRE";
  source_name: string;
  title: string;
  summary: string;
  pdf_url: string;
  pdf_excerpt: string;
  url: string;
  first_seen_at: string;
  latest_seen_at: string;
  duplicate_count: number;
  sources: string[];
  matched_symbols: string[];
  sector_tags: string[];
  is_noise: boolean;
  event_category: string;
  extracted_value_cr: number | null;
}

export interface SignalCard {
  event: RawEventItem;
  symbol: string;
  company_name: string;
  sector: string;
  sub_industry: string;
  snapshot: TickerSnapshot | null;
  sector_index_change_pct: number | null;
  materiality: MaterialityResult;
  priced_in: PricedInResult;
  intraday: HorizonPlaybook;
  swing: HorizonPlaybook;
  conviction_score: number;
  ai_provider: string;
  ai_verdict: AIAnalystVerdict;
  in_watchlist: boolean;
  updated_at: string;
}

export interface ContextualNewsItem {
  title: string;
  source: string;
  published_at: string;
  url: string;
  scope: "COMPANY" | "SECTOR_PRODUCT";
}

export interface RawMaterialSnapshot {
  name: string;
  macro_symbol: string;
  direction: "positive" | "inverse";
  price: number | null;
  change_pct: number | null;
  rationale: string;
}

export interface StockProfile {
  symbol: string;
  company_name: string;
  aliases: string[];
  sector: string;
  sub_industry: string;
  nse_sector_index: string;
  competitors: string[];
  policy_keywords: string[];
}

export interface StockDeepCheckResponse {
  symbol: string;
  profile: StockProfile;
  snapshot: TickerSnapshot;
  sector_index_change_pct: number | null;
  relative_strength_pct: number | null;
  in_watchlist: boolean;
  priced_in: PricedInResult;
  intraday: HorizonPlaybook;
  swing: HorizonPlaybook;
  ai_provider: string;
  ai_verdict: AIAnalystVerdict;
  company_filings_and_news: RawEventItem[];
  contextual_company_news: ContextualNewsItem[];
  contextual_sector_news: ContextualNewsItem[];
  raw_material_snapshot: RawMaterialSnapshot[];
  generated_at: string;
}

export interface SectorVelocityItem {
  sector: string;
  nse_sector_index: string;
  index_change_pct: number | null;
  catalyst_count_7d: number;
  positive_count_7d: number;
  velocity_score: number;
  top_symbols: string[];
  recent_themes: string[];
}

export interface SpilloverPlay {
  trigger_name: string;
  trigger_type: "MACRO_COMMODITY" | "POLICY_PIB";
  trigger_move_or_headline: string;
  impact_direction: "TAILWIND" | "HEADWIND";
  affected_symbols: { symbol: string; company_name: string; sector: string }[];
  rationale: string;
  source_url: string;
}

export interface UpcomingCatalystItem {
  symbol: string;
  company_name: string;
  event_date: string;
  purpose: string;
  source_url: string;
}

export interface TrendRadarResponse {
  sector_velocities: SectorVelocityItem[];
  second_order_spillovers: SpilloverPlay[];
  upcoming_catalysts: UpcomingCatalystItem[];
  generated_at: string;
}

export interface WatchlistItem {
  symbol: string;
  company_name: string;
  sector: string;
  added_at: string;
  notes: string;
  ltp: number | null;
  day_change_pct: number | null;
  latest_signal_verdict: string | null;
}

export interface SettingsResponse {
  ai_provider: string;
  gemini_configured: boolean;
  gemini_key_masked: string;
  openai_configured: boolean;
  openai_base_url: string;
  openai_model: string;
  poll_interval_sec: number;
  active_engine_label: string;
}
