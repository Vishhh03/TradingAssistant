from __future__ import annotations

import asyncio
import math
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd
import truststore
import yfinance as yf

try:
    truststore.inject_into_ssl()
except Exception:
    pass

from app.data.nse_universe import get_stock_profile
from app.schemas import MarketIndexItem, MarketPulseResponse, MarketSessionStatus, TickerSnapshot

IST = timezone(timedelta(hours=5, minutes=30))

_YF_SEMAPHORE = asyncio.Semaphore(4)
_QUOTE_CACHE: dict[str, tuple[float, TickerSnapshot]] = {}
_INFO_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_PULSE_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}

PULSE_SYMBOLS = [
    ("NIFTY50", "NIFTY 50", "^NSEI", "INDIA_INDEX"),
    ("BANKNIFTY", "BANK NIFTY", "^NSEBANK", "INDIA_INDEX"),
    ("INDIAVIX", "INDIA VIX", "^INDIAVIX", "VOLATILITY"),
    ("NASDAQ_FUT", "NASDAQ 100 FUT", "NQ=F", "MACRO"),
    ("USDINR", "USD / INR", "INR=X", "MACRO"),
    ("BRENT", "BRENT CRUDE", "BZ=F", "MACRO"),
    ("GOLD", "GOLD", "GC=F", "MACRO"),
    ("COPPER", "COPPER", "HG=F", "MACRO"),
    ("US10Y", "US 10Y YIELD", "^TNX", "MACRO"),
]

SECTOR_INDEX_MAP = [
    ("CNXIT", "Nifty IT", "^CNXIT"),
    ("NSEBANK", "Nifty Bank", "^NSEBANK"),
    ("CNXAUTO", "Nifty Auto", "^CNXAUTO"),
    ("CNXPHARMA", "Nifty Pharma", "^CNXPHARMA"),
    ("CNXMETAL", "Nifty Metal", "^CNXMETAL"),
    ("CNXENERGY", "Nifty Energy", "^CNXENERGY"),
    ("CNXINFRA", "Nifty Infra", "^CNXINFRA"),
    ("CNXFMCG", "Nifty FMCG", "^CNXFMCG"),
]


def _clean_float(val: Any, digits: int = 2) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return round(f, digits)
    except Exception:
        return None


def get_ist_market_session() -> MarketSessionStatus:
    now_ist = datetime.now(IST)
    hhmm = now_ist.hour * 100 + now_ist.minute
    weekday = now_ist.weekday()  # 0=Mon, 6=Sun

    if weekday >= 5:
        state = "AFTER_HOURS"
        note = "Weekend — displaying last completed NSE session levels"
    elif 900 <= hhmm < 915:
        state = "PRE_OPEN"
        note = "NSE Pre-Open equilibrium discovery window (09:00–09:15 IST)"
    elif 915 <= hhmm <= 1530:
        state = "LIVE_MARKET"
        note = "NSE/BSE Cash & F&O live session (09:15–15:30 IST)"
    else:
        state = "AFTER_HOURS"
        note = "After market hours — showing latest session prices & pre-market cues"

    return MarketSessionStatus(
        state=state,
        ist_time=now_ist.strftime("%H:%M:%S IST"),
        ist_date=now_ist.strftime("%d %b %Y"),
        note=note,
    )


def _intraday_elapsed_fraction() -> float:
    """Estimate fraction of NSE 375-minute trading day elapsed for RVOL normalization."""
    now_ist = datetime.now(IST)
    if now_ist.weekday() >= 5:
        return 1.0
    start = now_ist.replace(hour=9, minute=15, second=0, microsecond=0)
    end = now_ist.replace(hour=15, minute=30, second=0, microsecond=0)
    if now_ist <= start or now_ist >= end:
        return 1.0
    elapsed_min = (now_ist - start).total_seconds() / 60.0
    return max(0.08, min(1.0, elapsed_min / 375.0))


def _fetch_fast_pair_sync(yahoo_symbol: str) -> tuple[Optional[float], Optional[float]]:
    try:
        df = yf.Ticker(yahoo_symbol).history(period="1mo", interval="1d", auto_adjust=False)
        if df is None or df.empty:
            return None, None
        closes = df["Close"].dropna()
        if closes.empty:
            return None, None
        last = float(closes.iloc[-1])
        prev = float(closes.iloc[-2]) if len(closes) >= 2 else float(df["Open"].iloc[-1])
        chg = ((last - prev) / prev * 100.0) if prev and prev != 0 else 0.0
        return _clean_float(last, 2), _clean_float(chg, 2)
    except Exception:
        return None, None


async def get_market_pulse(force: bool = False) -> MarketPulseResponse:
    session = get_ist_market_session()
    ttl = 60.0 if session.state == "LIVE_MARKET" else 240.0
    now = time.time()
    cached = _PULSE_CACHE.get("data")
    if not force and cached is not None and (now - float(_PULSE_CACHE.get("ts") or 0.0)) < ttl:
        cached.session = session
        return cached

    all_targets = [(k, lbl, sym, cat) for k, lbl, sym, cat in PULSE_SYMBOLS] + [
        (k, lbl, sym, "SECTOR") for k, lbl, sym in SECTOR_INDEX_MAP
    ]

    async def _pull(item: tuple[str, str, str, str]) -> MarketIndexItem:
        k, lbl, sym, cat = item
        async with _YF_SEMAPHORE:
            price, chg = await asyncio.to_thread(_fetch_fast_pair_sync, sym)
        return MarketIndexItem(key=k, label=lbl, symbol=sym, price=price, change_pct=chg, category=cat)  # type: ignore[arg-type]

    results = await asyncio.gather(*[_pull(t) for t in all_targets])

    indices = [r for r in results if r.category in ("INDIA_INDEX", "VOLATILITY")]
    sectors = [r for r in results if r.category == "SECTOR"]
    macros = [r for r in results if r.category == "MACRO"]

    resp = MarketPulseResponse(
        session=session,
        indices=indices,
        sectors=sectors,
        macros=macros,
        fetched_at=datetime.now(timezone.utc).isoformat(),
    )
    _PULSE_CACHE["ts"] = now
    _PULSE_CACHE["data"] = resp
    return resp


def _fetch_ticker_snapshot_sync(symbol: str) -> TickerSnapshot:
    sym = symbol.upper().strip()
    profile = get_stock_profile(sym)
    session = get_ist_market_session()
    is_live = session.state == "LIVE_MARKET"

    chosen_yahoo = f"{sym}.NS"
    tk = yf.Ticker(chosen_yahoo)
    daily = tk.history(period="1y", interval="1d", auto_adjust=False)
    if daily is None or daily.empty:
        chosen_yahoo = f"{sym}.BO"
        tk = yf.Ticker(chosen_yahoo)
        daily = tk.history(period="1y", interval="1d", auto_adjust=False)

    if daily is None or daily.empty:
        return TickerSnapshot(
            symbol=sym,
            yahoo_symbol=chosen_yahoo,
            company_name=profile.company_name,
            sector=profile.sector,
            industry=profile.sub_industry,
            data_as_of=datetime.now(timezone.utc).isoformat(),
            is_live_session=is_live,
        )

    daily = daily.dropna(subset=["Close"]).copy()
    intraday = pd.DataFrame()
    try:
        intraday = tk.history(period="5d", interval="5m", auto_adjust=False)
    except Exception:
        intraday = pd.DataFrame()

    # Slow fundamentals cached for 15 min
    now = time.time()
    info: dict[str, Any] = {}
    if sym in _INFO_CACHE and (now - _INFO_CACHE[sym][0]) < 900.0:
        info = _INFO_CACHE[sym][1]
    else:
        try:
            raw_info = tk.info or {}
            if isinstance(raw_info, dict):
                info = raw_info
                _INFO_CACHE[sym] = (now, info)
        except Exception:
            info = {}

    last_row = daily.iloc[-1]
    prev_row = daily.iloc[-2] if len(daily) >= 2 else last_row

    ltp = float(last_row["Close"])
    prev_close = float(prev_row["Close"]) if len(daily) >= 2 else float(last_row["Open"])
    open_price = float(last_row["Open"])
    day_high = float(last_row["High"])
    day_low = float(last_row["Low"])
    day_vol = float(last_row["Volume"]) if not math.isnan(last_row["Volume"]) else 0.0

    # Refine LTP/High/Low/VWAP using latest 5m session bars if available
    vwap_val: Optional[float] = None
    if intraday is not None and not intraday.empty:
        intraday = intraday.dropna(subset=["Close"]).copy()
        if not intraday.empty:
            latest_date = intraday.index[-1].date()
            sess_bars = intraday[intraday.index.date == latest_date]
            if not sess_bars.empty:
                tp = (sess_bars["High"] + sess_bars["Low"] + sess_bars["Close"]) / 3.0
                vol_sum = float(sess_bars["Volume"].sum())
                if vol_sum > 0:
                    vwap_val = float((tp * sess_bars["Volume"]).sum() / vol_sum)
                # Use latest 5m close if fresher
                bar_last = float(sess_bars["Close"].iloc[-1])
                if bar_last > 0:
                    ltp = bar_last
                if float(sess_bars["High"].max()) > 0:
                    day_high = max(day_high, float(sess_bars["High"].max()))
                if float(sess_bars["Low"].min()) > 0:
                    day_low = min(day_low, float(sess_bars["Low"].min()))

    day_change_pct = ((ltp - prev_close) / prev_close * 100.0) if prev_close else 0.0
    gap_pct = ((open_price - prev_close) / prev_close * 100.0) if prev_close else 0.0
    vwap_dist_pct = ((ltp - vwap_val) / vwap_val * 100.0) if vwap_val else None

    # 14D ATR using prior sessions + current
    highs = daily["High"]
    lows = daily["Low"]
    closes = daily["Close"]
    prev_c = closes.shift(1)
    tr = pd.concat(
        [
            (highs - lows).abs(),
            (highs - prev_c).abs(),
            (lows - prev_c).abs(),
        ],
        axis=1,
    ).max(axis=1)
    atr_14_series = tr.rolling(14).mean()
    atr_14 = float(atr_14_series.iloc[-1]) if not atr_14_series.dropna().empty else float((highs - lows).tail(14).mean())
    atr_pct = (atr_14 / prev_close * 100.0) if prev_close and atr_14 else None
    day_range_atr_used = (abs(ltp - prev_close) / atr_14) if atr_14 and atr_14 > 0 else None

    # Pre-news run-ups ending at prev_close (separates prior run-up from today's move)
    ret_3d_pre = None
    ret_5d_pre = None
    ret_20d_pre = None
    if len(closes) >= 5 and prev_close:
        c_3 = float(closes.iloc[-5]) if len(closes) >= 5 else float(closes.iloc[0])
        ret_3d_pre = ((prev_close - c_3) / c_3 * 100.0) if c_3 else None
    if len(closes) >= 7 and prev_close:
        c_5 = float(closes.iloc[-7])
        ret_5d_pre = ((prev_close - c_5) / c_5 * 100.0) if c_5 else None
    if len(closes) >= 22 and prev_close:
        c_20 = float(closes.iloc[-22])
        ret_20d_pre = ((prev_close - c_20) / c_20 * 100.0) if c_20 else None

    # RVOL & ADTV (₹ Cr)
    hist_vols = daily["Volume"].iloc[:-1].tail(20)
    avg_vol_20 = float(hist_vols.mean()) if not hist_vols.empty else 0.0
    rvol = None
    if avg_vol_20 > 0 and day_vol > 0:
        frac = _intraday_elapsed_fraction() if is_live else 1.0
        rvol = (day_vol / frac) / avg_vol_20

    adtv_cr = None
    if len(daily) >= 2:
        tail20 = daily.iloc[:-1].tail(20)
        turnovers = (tail20["Close"] * tail20["Volume"]).dropna()
        if not turnovers.empty:
            adtv_cr = float(turnovers.mean()) / 1e7

    sma_20 = float(closes.tail(20).mean()) if len(closes) >= 5 else ltp
    sma_50 = float(closes.tail(50).mean()) if len(closes) >= 20 else sma_20
    high_52w = float(highs.max())
    low_52w = float(lows.min())
    dist_52w_high = ((ltp - high_52w) / high_52w * 100.0) if high_52w else None

    mcap_cr = _clean_float((info.get("marketCap") or 0) / 1e7, 1) if info.get("marketCap") else None
    if mcap_cr is None:
        try:
            fi_mcap = getattr(tk.fast_info, "market_cap", None)
            if fi_mcap:
                mcap_cr = _clean_float(float(fi_mcap) / 1e7, 1)
        except Exception:
            pass
    ttm_rev_cr = _clean_float((info.get("totalRevenue") or 0) / 1e7, 1) if info.get("totalRevenue") else None
    opm_raw = info.get("operatingMargins")
    opm_pct = _clean_float(float(opm_raw) * 100.0, 1) if opm_raw is not None else None
    pe_ratio = _clean_float(info.get("trailingPE"), 1)

    data_as_of = str(daily.index[-1])[:19]

    return TickerSnapshot(
        symbol=sym,
        yahoo_symbol=chosen_yahoo,
        company_name=info.get("longName") or info.get("shortName") or profile.company_name,
        ltp=_clean_float(ltp, 2),
        prev_close=_clean_float(prev_close, 2),
        open_price=_clean_float(open_price, 2),
        day_high=_clean_float(day_high, 2),
        day_low=_clean_float(day_low, 2),
        day_change_pct=_clean_float(day_change_pct, 2),
        gap_pct=_clean_float(gap_pct, 2),
        vwap=_clean_float(vwap_val, 2),
        vwap_dist_pct=_clean_float(vwap_dist_pct, 2),
        atr_14=_clean_float(atr_14, 2),
        atr_pct=_clean_float(atr_pct, 2),
        day_range_atr_used=_clean_float(day_range_atr_used, 2),
        ret_3d_pre_pct=_clean_float(ret_3d_pre, 2),
        ret_5d_pre_pct=_clean_float(ret_5d_pre, 2),
        ret_20d_pre_pct=_clean_float(ret_20d_pre, 2),
        rvol=_clean_float(rvol, 2),
        sma_20=_clean_float(sma_20, 2),
        sma_50=_clean_float(sma_50, 2),
        high_52w=_clean_float(high_52w, 2),
        low_52w=_clean_float(low_52w, 2),
        dist_52w_high_pct=_clean_float(dist_52w_high, 2),
        adtv_cr=_clean_float(adtv_cr, 2),
        mcap_cr=mcap_cr,
        ttm_revenue_cr=ttm_rev_cr,
        opm_pct=opm_pct,
        pe_ratio=pe_ratio,
        sector=profile.sector,
        industry=info.get("industry") or profile.sub_industry,
        data_as_of=data_as_of,
        is_live_session=is_live,
    )


async def get_ticker_snapshot(symbol: str, force: bool = False) -> TickerSnapshot:
    sym = symbol.upper().strip()
    session = get_ist_market_session()
    ttl = 45.0 if session.state == "LIVE_MARKET" else 240.0
    now = time.time()
    if not force and sym in _QUOTE_CACHE:
        ts, snap = _QUOTE_CACHE[sym]
        if (now - ts) < ttl:
            return snap

    async with _YF_SEMAPHORE:
        snap = await asyncio.to_thread(_fetch_ticker_snapshot_sync, sym)
    _QUOTE_CACHE[sym] = (now, snap)
    return snap
