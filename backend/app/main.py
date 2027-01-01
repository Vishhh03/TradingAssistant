from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.data.nse_universe import get_all_sectors, get_stock_profile, search_universe
from app.database import (
    add_watchlist_symbol,
    fetch_signals,
    get_db_counts,
    get_runtime_settings,
    get_watchlist_rows,
    get_watchlist_symbols,
    init_db,
    remove_watchlist_symbol,
    save_runtime_settings,
)
from app.schemas import (
    MarketPulseResponse,
    SettingsResponse,
    SettingsUpdateRequest,
    SignalCard,
    StockDeepCheckResponse,
    TrendRadarResponse,
    WatchlistItemResponse,
)
from app.services.ai_engine import test_ai_connection
from app.services.market_data import get_ist_market_session, get_market_pulse, get_ticker_snapshot
from app.services.pipeline import build_stock_deep_check, get_scan_status, run_ingestion_cycle
from app.services.trend_engine import build_trend_radar

_bg_task: asyncio.Task[None] | None = None


async def _background_poller() -> None:
    await asyncio.sleep(2.0)
    # Bootstrap initial scan if DB has no signals yet
    if get_db_counts()["signals_total"] == 0:
        await run_ingestion_cycle(max_ai_signals=12)

    while True:
        settings = get_runtime_settings()
        interval = settings.get("poll_interval_sec", 120)
        await asyncio.sleep(interval)
        await run_ingestion_cycle(max_ai_signals=10)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global _bg_task
    init_db()
    _bg_task = asyncio.create_task(_background_poller())
    try:
        yield
    finally:
        if _bg_task:
            _bg_task.cancel()


app = FastAPI(
    title="NSE/BSE Factual Catalyst & Trend Intelligence",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health() -> dict:
    settings = get_runtime_settings()
    return {
        "ok": True,
        "session": get_ist_market_session().model_dump(),
        "db_counts": get_db_counts(),
        "scan": get_scan_status(),
        "ai_engine": settings["active_engine_label"],
    }


@app.get("/api/pulse", response_model=MarketPulseResponse)
async def pulse(force: bool = False) -> MarketPulseResponse:
    return await get_market_pulse(force=force)


@app.post("/api/scan")
async def trigger_scan() -> dict:
    return await run_ingestion_cycle(max_ai_signals=15)


@app.get("/api/signals")
async def list_signals(
    horizon: str = Query("all", pattern="^(all|intraday|swing)$"),
    only_fresh: bool = False,
    watchlist_only: bool = False,
    sector: Optional[str] = None,
    source_type: Optional[str] = None,
    min_conviction: int = Query(1, ge=1, le=10),
    limit: int = Query(60, ge=1, le=150),
) -> dict:
    raw_cards = fetch_signals(limit=150)
    watchlist_syms = get_watchlist_symbols()
    filtered: list[dict] = []

    for c in raw_cards:
        c["in_watchlist"] = c.get("symbol") in watchlist_syms
        if watchlist_only and not c["in_watchlist"]:
            continue
        if sector and sector != "ALL" and c.get("sector") != sector:
            continue
        if source_type and source_type != "ALL" and c.get("event", {}).get("source_type") != source_type:
            continue
        if only_fresh and c.get("priced_in", {}).get("score", 100) >= 45:
            continue
        if c.get("conviction_score", 0) < min_conviction:
            continue
        if horizon == "intraday" and c.get("intraday", {}).get("score", 0) < 6:
            continue
        if horizon == "swing" and c.get("swing", {}).get("score", 0) < 6:
            continue
        filtered.append(c)

    if horizon == "intraday":
        filtered.sort(key=lambda x: (-x.get("intraday", {}).get("score", 0), x.get("priced_in", {}).get("score", 50)))
    elif horizon == "swing":
        filtered.sort(key=lambda x: (-x.get("swing", {}).get("score", 0), x.get("priced_in", {}).get("score", 50)))

    return {
        "signals": filtered[:limit],
        "total": len(filtered),
        "sectors": get_all_sectors(),
        "scan": get_scan_status(),
    }


@app.get("/api/stock/{symbol}", response_model=StockDeepCheckResponse)
async def inspect_stock(symbol: str, refresh_ai: bool = True) -> StockDeepCheckResponse:
    return await build_stock_deep_check(symbol, refresh_ai=refresh_ai)


@app.get("/api/stocks/search")
async def stock_search(q: str = "") -> dict:
    return {"results": search_universe(q, limit=15)}


@app.get("/api/trends", response_model=TrendRadarResponse)
async def trends() -> TrendRadarResponse:
    pulse_data = await get_market_pulse()
    return build_trend_radar(pulse_data)


@app.get("/api/watchlist", response_model=list[WatchlistItemResponse])
async def get_watchlist() -> list[WatchlistItemResponse]:
    rows = get_watchlist_rows()
    signals = fetch_signals(limit=120)
    latest_verdict_by_sym: dict[str, str] = {}
    for s in signals:
        sym = s.get("symbol")
        if sym and sym not in latest_verdict_by_sym:
            latest_verdict_by_sym[sym] = s.get("intraday", {}).get("verdict", "")

    snaps = await asyncio.gather(*[get_ticker_snapshot(r["symbol"]) for r in rows], return_exceptions=True)
    out: list[WatchlistItemResponse] = []
    for r, snap in zip(rows, snaps):
        prof = get_stock_profile(r["symbol"])
        ltp = None
        chg = None
        if not isinstance(snap, Exception) and snap:
            ltp = snap.ltp
            chg = snap.day_change_pct
        out.append(
            WatchlistItemResponse(
                symbol=r["symbol"],
                company_name=prof.company_name,
                sector=prof.sector,
                added_at=r["added_at"],
                notes=r.get("notes", ""),
                ltp=ltp,
                day_change_pct=chg,
                latest_signal_verdict=latest_verdict_by_sym.get(r["symbol"]),
            )
        )
    return out


class WatchlistAddBody(BaseModel):
    symbol: str
    notes: str = ""


@app.post("/api/watchlist")
async def add_to_watchlist(body: WatchlistAddBody) -> dict:
    sym = body.symbol.upper().strip()
    if sym:
        add_watchlist_symbol(sym, body.notes)
    return {"ok": True, "symbol": sym}


@app.delete("/api/watchlist/{symbol}")
async def delete_from_watchlist(symbol: str) -> dict:
    remove_watchlist_symbol(symbol)
    return {"ok": True, "symbol": symbol.upper().strip()}


@app.get("/api/settings", response_model=SettingsResponse)
async def read_settings() -> SettingsResponse:
    s = get_runtime_settings()
    return SettingsResponse(
        ai_provider=s["ai_provider"],
        gemini_configured=s["gemini_configured"],
        gemini_key_masked=s["gemini_key_masked"],
        openai_configured=s["openai_configured"],
        openai_base_url=s["openai_base_url"],
        openai_model=s["openai_model"],
        poll_interval_sec=s["poll_interval_sec"],
        active_engine_label=s["active_engine_label"],
    )


@app.post("/api/settings", response_model=SettingsResponse)
async def update_settings(body: SettingsUpdateRequest) -> SettingsResponse:
    payload: dict = {}
    if body.ai_provider is not None:
        payload["ai_provider"] = body.ai_provider
    if body.gemini_api_key is not None and body.gemini_api_key != "":
        payload["gemini_api_key"] = body.gemini_api_key
    if body.openai_base_url is not None:
        payload["openai_base_url"] = body.openai_base_url
    if body.openai_api_key is not None and body.openai_api_key != "":
        payload["openai_api_key"] = body.openai_api_key
    if body.openai_model is not None:
        payload["openai_model"] = body.openai_model
    if body.poll_interval_sec is not None:
        payload["poll_interval_sec"] = str(max(30, body.poll_interval_sec))

    s = save_runtime_settings(payload)
    return SettingsResponse(
        ai_provider=s["ai_provider"],
        gemini_configured=s["gemini_configured"],
        gemini_key_masked=s["gemini_key_masked"],
        openai_configured=s["openai_configured"],
        openai_base_url=s["openai_base_url"],
        openai_model=s["openai_model"],
        poll_interval_sec=s["poll_interval_sec"],
        active_engine_label=s["active_engine_label"],
    )


@app.post("/api/settings/test-ai")
async def test_ai() -> dict:
    return await test_ai_connection()
