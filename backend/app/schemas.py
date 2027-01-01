from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class MarketIndexItem(BaseModel):
    key: str
    label: str
    symbol: str
    price: Optional[float] = None
    change_pct: Optional[float] = None
    category: Literal["INDIA_INDEX", "VOLATILITY", "SECTOR", "MACRO"] = "INDIA_INDEX"


class MarketSessionStatus(BaseModel):
    state: Literal["PRE_OPEN", "LIVE_MARKET", "AFTER_HOURS"]
    ist_time: str
    ist_date: str
    note: str


class MarketPulseResponse(BaseModel):
    session: MarketSessionStatus
    indices: list[MarketIndexItem]
    sectors: list[MarketIndexItem]
    macros: list[MarketIndexItem]
    fetched_at: str


class RawMaterialDriver(BaseModel):
    macro_symbol: str
    name: str
    direction: Literal["positive", "inverse"]
    rationale: str


class StockProfile(BaseModel):
    symbol: str
    company_name: str
    aliases: list[str]
    sector: str
    sub_industry: str
    nse_sector_index: str
    raw_materials: list[RawMaterialDriver] = Field(default_factory=list)
    competitors: list[str] = Field(default_factory=list)
    policy_keywords: list[str] = Field(default_factory=list)


class TickerSnapshot(BaseModel):
    symbol: str
    yahoo_symbol: str
    company_name: str
    ltp: Optional[float] = None
    prev_close: Optional[float] = None
    open_price: Optional[float] = None
    day_high: Optional[float] = None
    day_low: Optional[float] = None
    day_change_pct: Optional[float] = None
    gap_pct: Optional[float] = None
    vwap: Optional[float] = None
    vwap_dist_pct: Optional[float] = None
    atr_14: Optional[float] = None
    atr_pct: Optional[float] = None
    day_range_atr_used: Optional[float] = None
    ret_3d_pre_pct: Optional[float] = None
    ret_5d_pre_pct: Optional[float] = None
    ret_20d_pre_pct: Optional[float] = None
    rvol: Optional[float] = None
    sma_20: Optional[float] = None
    sma_50: Optional[float] = None
    high_52w: Optional[float] = None
    low_52w: Optional[float] = None
    dist_52w_high_pct: Optional[float] = None
    adtv_cr: Optional[float] = None
    mcap_cr: Optional[float] = None
    ttm_revenue_cr: Optional[float] = None
    opm_pct: Optional[float] = None
    pe_ratio: Optional[float] = None
    sector: Optional[str] = None
    industry: Optional[str] = None
    data_as_of: str = ""
    is_live_session: bool = False


class MaterialityResult(BaseModel):
    extracted_value_cr: Optional[float] = None
    pct_of_revenue: Optional[float] = None
    pct_of_mcap: Optional[float] = None
    label: Literal["MASSIVE", "HIGH", "MODERATE", "LOW", "QUALITATIVE", "UNKNOWN"] = "UNKNOWN"
    explanation: str


class PricedInFactor(BaseModel):
    name: str
    points: int
    max_points: int
    detail: str


class PricedInResult(BaseModel):
    score: int = Field(ge=0, le=100)
    label: Literal["Fresh / Undiscovered", "Partially Priced-In", "Mostly Priced-In", "Priced-In Trap"]
    factors: list[PricedInFactor] = Field(default_factory=list)
    summary: str


class HorizonPlaybook(BaseModel):
    verdict: str
    score: int = Field(ge=1, le=10)
    bias: Literal["BULLISH", "BEARISH", "NEUTRAL", "AVOID"]
    key_levels: dict[str, Any] = Field(default_factory=dict)
    rationale: list[str] = Field(default_factory=list)


class AIAnalystVerdict(BaseModel):
    headline_verdict: str = Field(description="One crisp factual sentence summarizing the catalyst and market reaction.")
    sentiment_direction: Literal["POSITIVE", "NEGATIVE", "MIXED", "NEUTRAL"]
    what_happened_facts: list[str] = Field(description="2 to 4 hard factual bullet points grounded strictly in the provided filing/news and numbers.")
    contextual_sector_read: str = Field(description="How peer news, sub-industry trends, and raw-material/macro drivers frame this event.")
    priced_in_assessment: str = Field(description="Factual read on pre-news run-up, ATR extension, RVOL, and VWAP distance.")
    intraday_plan: str = Field(description="Actionable intraday setup or why to stand aside, citing VWAP/ATR/liquidity.")
    swing_plan: str = Field(description="Actionable 2-15 day swing setup or why to avoid, citing SMA/RS/materiality.")
    key_risks_and_invalidation: list[str] = Field(description="2 to 4 concrete risks or invalidation triggers.")


class RawEventItem(BaseModel):
    id: Optional[int] = None
    dedup_key: str
    source_type: Literal["NSE_FILING", "BSE_FILING", "PIB_POLICY", "NEWS_WIRE"]
    source_name: str
    title: str
    summary: str = ""
    pdf_url: str = ""
    pdf_excerpt: str = ""
    url: str = ""
    first_seen_at: str
    latest_seen_at: str
    duplicate_count: int = 1
    sources: list[str] = Field(default_factory=list)
    matched_symbols: list[str] = Field(default_factory=list)
    sector_tags: list[str] = Field(default_factory=list)
    is_noise: bool = False
    event_category: str = "GENERAL"
    extracted_value_cr: Optional[float] = None


class SignalCard(BaseModel):
    event: RawEventItem
    symbol: str
    company_name: str
    sector: str
    sub_industry: str
    snapshot: Optional[TickerSnapshot] = None
    sector_index_change_pct: Optional[float] = None
    materiality: MaterialityResult
    priced_in: PricedInResult
    intraday: HorizonPlaybook
    swing: HorizonPlaybook
    conviction_score: int = Field(ge=1, le=10)
    ai_provider: str
    ai_verdict: AIAnalystVerdict
    in_watchlist: bool = False
    updated_at: str


class ContextualNewsItem(BaseModel):
    title: str
    source: str
    published_at: str
    url: str
    scope: Literal["COMPANY", "SECTOR_PRODUCT"]


class StockDeepCheckResponse(BaseModel):
    symbol: str
    profile: StockProfile
    snapshot: TickerSnapshot
    sector_index_change_pct: Optional[float] = None
    relative_strength_pct: Optional[float] = None
    in_watchlist: bool = False
    priced_in: PricedInResult
    intraday: HorizonPlaybook
    swing: HorizonPlaybook
    ai_provider: str
    ai_verdict: AIAnalystVerdict
    company_filings_and_news: list[RawEventItem] = Field(default_factory=list)
    contextual_company_news: list[ContextualNewsItem] = Field(default_factory=list)
    contextual_sector_news: list[ContextualNewsItem] = Field(default_factory=list)
    raw_material_snapshot: list[dict[str, Any]] = Field(default_factory=list)
    generated_at: str


class SectorVelocityItem(BaseModel):
    sector: str
    nse_sector_index: str
    index_change_pct: Optional[float] = None
    catalyst_count_7d: int
    positive_count_7d: int
    velocity_score: float
    top_symbols: list[str]
    recent_themes: list[str]


class SpilloverPlay(BaseModel):
    trigger_name: str
    trigger_type: Literal["MACRO_COMMODITY", "POLICY_PIB"]
    trigger_move_or_headline: str
    impact_direction: Literal["TAILWIND", "HEADWIND"]
    affected_symbols: list[dict[str, str]]
    rationale: str
    source_url: str = ""


class UpcomingCatalystItem(BaseModel):
    symbol: str
    company_name: str
    event_date: str
    purpose: str
    source_url: str = ""


class TrendRadarResponse(BaseModel):
    sector_velocities: list[SectorVelocityItem]
    second_order_spillovers: list[SpilloverPlay]
    upcoming_catalysts: list[UpcomingCatalystItem]
    generated_at: str


class WatchlistItemResponse(BaseModel):
    symbol: str
    company_name: str
    sector: str
    added_at: str
    notes: str = ""
    ltp: Optional[float] = None
    day_change_pct: Optional[float] = None
    latest_signal_verdict: Optional[str] = None


class SettingsResponse(BaseModel):
    ai_provider: str
    gemini_configured: bool
    gemini_key_masked: str
    openai_configured: bool
    openai_base_url: str
    openai_model: str
    poll_interval_sec: int
    active_engine_label: str


class SettingsUpdateRequest(BaseModel):
    ai_provider: Optional[str] = None
    gemini_api_key: Optional[str] = None
    openai_base_url: Optional[str] = None
    openai_api_key: Optional[str] = None
    openai_model: Optional[str] = None
    poll_interval_sec: Optional[int] = None
