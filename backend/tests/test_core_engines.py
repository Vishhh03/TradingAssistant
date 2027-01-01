from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from datetime import datetime, timezone

from app.data.nse_universe import find_policy_spillover_symbols, match_entities_in_text
from app.database import init_db
from app.schemas import MarketIndexItem, MarketPulseResponse, MarketSessionStatus, TickerSnapshot
from app.services.dedup import (
    classify_event_category,
    extract_inr_crore_value,
    is_routine_noise,
    merge_similar_in_batch,
    normalize_raw_item,
)
from app.services.quant_engine import (
    compute_dual_horizon_playbooks,
    compute_materiality,
    compute_priced_in,
)
from app.services.trend_engine import build_trend_radar


def test_noise_filter_drops_spam_keeps_catalysts():
    assert is_routine_noise("Intimation regarding Loss of Share Certificate under Reg 39(3)") is True
    assert is_routine_noise("Closure of Trading Window for Q3 FY26 results") is True
    assert is_routine_noise("Newspaper Publication of Financial Results") is True

    assert is_routine_noise("BEL bags order worth Rs 1,450 crore from Ministry of Defence") is False
    assert is_routine_noise("Sun Pharma receives USFDA approval for generic inhaler") is False
    assert is_routine_noise("Closure of trading window and board meeting for buyback & results") is False


def test_extract_inr_crore_value():
    assert extract_inr_crore_value("Company wins order worth ₹ 1,240.5 crore from Railways") == 1240.5
    assert extract_inr_crore_value("Contract valued at Rs. 4,500 lakh") == 45.0
    assert extract_inr_crore_value("Deal worth INR 850 million over 2 years") == 85.0
    assert extract_inr_crore_value("Export order of $20 million", usd_inr=85.0) == 170.0


def test_entity_matching_and_deduplication():
    assert "HAL" in match_entities_in_text("Hindustan Aeronautics Ltd signs MoU for helicopters")
    assert "INDIGO" in match_entities_in_text("InterGlobe Aviation expands fleet")

    t1 = "2026-12-30T05:00:00+00:00"
    t2 = "2026-12-30T07:30:00+00:00"
    n1 = normalize_raw_item(
        {
            "source_type": "NSE_FILING",
            "source_name": "NSE Corporate API",
            "title": "BEL bags defence radar order worth Rs 850 crore",
            "summary": "Bharat Electronics wins radar contract",
            "published_at": t1,
        }
    )
    n2 = normalize_raw_item(
        {
            "source_type": "NEWS_WIRE",
            "source_name": "Moneycontrol",
            "title": "Bharat Electronics bags radar order worth Rs 850 crore - Moneycontrol",
            "summary": "BEL order win",
            "published_at": t2,
        }
    )
    merged = merge_similar_in_batch([n1, n2])
    assert len(merged) == 1
    assert merged[0]["duplicate_count"] == 2
    assert merged[0]["first_seen_at"] == t1
    assert len(merged[0]["sources"]) == 2


def test_materiality_and_priced_in_sell_the_news_vs_fresh():
    snap_fresh = TickerSnapshot(
        symbol="BEL",
        yahoo_symbol="BEL.NS",
        company_name="Bharat Electronics Ltd",
        ltp=302.0,
        prev_close=300.0,
        open_price=300.5,
        day_change_pct=0.67,
        vwap=301.0,
        vwap_dist_pct=0.33,
        atr_14=6.0,
        atr_pct=2.0,
        day_range_atr_used=0.33,
        ret_3d_pre_pct=0.5,
        ret_5d_pre_pct=1.1,
        ret_20d_pre_pct=3.0,
        rvol=1.6,
        sma_20=298.0,
        sma_50=285.0,
        high_52w=340.0,
        low_52w=180.0,
        adtv_cr=450.0,
        mcap_cr=220000.0,
        ttm_revenue_cr=20000.0,
    )
    mat_high = compute_materiality(2500.0, "ORDER_WIN", snap_fresh)
    assert mat_high.label == "HIGH"
    assert mat_high.pct_of_revenue == 12.5

    mat_low = compute_materiality(80.0, "ORDER_WIN", snap_fresh)
    assert mat_low.label == "LOW"

    now_iso = datetime.now(timezone.utc).isoformat()
    pi_fresh = compute_priced_in(snap_fresh, now_iso, duplicate_count=1, direction="POSITIVE")
    assert pi_fresh.score < 35
    assert pi_fresh.label == "Fresh / Undiscovered"

    snap_extended = snap_fresh.model_copy(
        update={
            "ltp": 330.0,
            "prev_close": 318.0,
            "day_change_pct": 3.77,
            "day_range_atr_used": 2.0,
            "ret_5d_pre_pct": 11.5,
            "sma_20": 290.0,
        }
    )
    pi_trap = compute_priced_in(snap_extended, "2026-12-29T04:00:00+00:00", duplicate_count=5, direction="POSITIVE")
    assert pi_trap.score >= 78
    assert pi_trap.label == "Priced-In Trap"

    intraday, swing, conv = compute_dual_horizon_playbooks(snap_extended, mat_high, pi_trap, "POSITIVE", 0.5)
    assert "SELL-THE-NEWS" in intraday.verdict
    assert conv <= 5


def test_policy_and_macro_spillover():
    init_db()
    hits = find_policy_spillover_symbols("MNRE announces new ALMM solar PV module PLI incentives")
    syms = [h["symbol"] for h in hits]
    assert "WAAREEENER" in syms or "PREMIERENE" in syms

    pulse = MarketPulseResponse(
        session=MarketSessionStatus(state="AFTER_HOURS", ist_time="18:00:00 IST", ist_date="30 Dec 2026", note="Test"),
        indices=[],
        sectors=[],
        macros=[
            MarketIndexItem(key="BRENT", label="BRENT CRUDE", symbol="BZ=F", price=70.5, change_pct=-2.4, category="MACRO"),
            MarketIndexItem(key="USDINR", label="USD / INR", symbol="INR=X", price=85.2, change_pct=0.45, category="MACRO"),
        ],
        fetched_at=datetime.now(timezone.utc).isoformat(),
    )
    radar = build_trend_radar(pulse)
    brent_tw = [s for s in radar.second_order_spillovers if s.trigger_name == "Brent Crude Oil" and s.impact_direction == "TAILWIND"]
    assert brent_tw
    tw_syms = [x["symbol"] for x in brent_tw[0].affected_symbols]
    assert "INDIGO" in tw_syms
    assert "ASIANPAINT" in tw_syms
