from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from app.schemas import (
    HorizonPlaybook,
    MarketPulseResponse,
    MaterialityResult,
    PricedInFactor,
    PricedInResult,
    TickerSnapshot,
)

POSITIVE_KEYWORDS = {
    "order", "bagged", "bags", "awarded", "surge", "jump", "rises", "profit up",
    "beat", "approval", "usfda", "eir", "expansion", "commissioned", "dividend",
    "buyback", "bonus", "upgrade", "partnership", "joint venture", "acquisition",
    "pli", "duty cut", "relief",
}
NEGATIVE_KEYWORDS = {
    "fall", "falls", "drop", "slump", "plunge", "penalty", "fine", "show cause",
    "form 483", "warning letter", "downgrade", "resigns", "resignation", "loss",
    "probe", "raid", "sebi order", "ban", "default", "fire", "shutdown", "miss",
}


def infer_headline_direction(title: str, summary: str = "") -> str:
    blob = f"{title} {summary}".lower()
    pos = sum(1 for k in POSITIVE_KEYWORDS if k in blob)
    neg = sum(1 for k in NEGATIVE_KEYWORDS if k in blob)
    if pos > neg:
        return "POSITIVE"
    if neg > pos:
        return "NEGATIVE"
    return "NEUTRAL"


def compute_materiality(
    extracted_value_cr: Optional[float],
    event_category: str,
    snapshot: Optional[TickerSnapshot],
) -> MaterialityResult:
    ttm_rev = snapshot.ttm_revenue_cr if snapshot else None
    mcap = snapshot.mcap_cr if snapshot else None

    if extracted_value_cr and ttm_rev and ttm_rev > 0:
        pct_rev = round((extracted_value_cr / ttm_rev) * 100.0, 2)
        pct_mcap = round((extracted_value_cr / mcap) * 100.0, 2) if mcap and mcap > 0 else None

        if pct_rev >= 20.0:
            label = "MASSIVE"
            note = f"₹{extracted_value_cr:,.1f} Cr equals {pct_rev:.1f}% of TTM revenue (₹{ttm_rev:,.0f} Cr) — needle-moving catalyst."
        elif pct_rev >= 5.0:
            label = "HIGH"
            note = f"₹{extracted_value_cr:,.1f} Cr equals {pct_rev:.1f}% of TTM revenue (₹{ttm_rev:,.0f} Cr) — meaningful addition."
        elif pct_rev >= 1.0:
            label = "MODERATE"
            note = f"₹{extracted_value_cr:,.1f} Cr equals {pct_rev:.1f}% of TTM revenue (₹{ttm_rev:,.0f} Cr) — incremental positive."
        else:
            label = "LOW"
            note = f"Headline ₹{extracted_value_cr:,.1f} Cr is only {pct_rev:.2f}% of TTM revenue (₹{ttm_rev:,.0f} Cr) — routine scale for this company."

        return MaterialityResult(
            extracted_value_cr=extracted_value_cr,
            pct_of_revenue=pct_rev,
            pct_of_mcap=pct_mcap,
            label=label,  # type: ignore[arg-type]
            explanation=note,
        )

    if extracted_value_cr:
        return MaterialityResult(
            extracted_value_cr=extracted_value_cr,
            label="MODERATE",
            explanation=f"Disclosed deal/order size ₹{extracted_value_cr:,.1f} Cr (TTM revenue baseline unavailable for exact % check).",
        )

    if event_category in ("EARNINGS", "M_AND_A", "POLICY_REGULATORY", "DIVIDEND_SPLIT"):
        return MaterialityResult(
            label="QUALITATIVE",
            explanation=f"Structural {event_category.replace('_', ' ').title()} event — verify margins, guidance, or policy scope rather than single order size.",
        )

    return MaterialityResult(
        label="UNKNOWN",
        explanation="No explicit ₹ Cr deal figure detected in headline/summary; evaluate price-volume confirmation.",
    )


def compute_priced_in(
    snapshot: Optional[TickerSnapshot],
    first_seen_at: str,
    duplicate_count: int,
    direction: str = "POSITIVE",
) -> PricedInResult:
    """Deterministic 0-100 Priced-In score with transparent factor breakdown."""
    if not snapshot or snapshot.ltp is None:
        return PricedInResult(
            score=25,
            label="Fresh / Undiscovered",
            factors=[
                PricedInFactor(
                    name="Market Data",
                    points=25,
                    max_points=100,
                    detail="Live OHLCV unavailable; defaulting to cautious neutral baseline.",
                )
            ],
            summary="Live intraday/daily price series unavailable to confirm extension.",
        )

    factors: list[PricedInFactor] = []
    sign = -1.0 if direction == "NEGATIVE" else 1.0

    # 1. Pre-news 5-day run-up (Leak / Anticipation check): 0-35 pts
    pre5 = (snapshot.ret_5d_pre_pct or 0.0) * sign
    atr_pct = max(1.0, snapshot.atr_pct or 2.2)
    runup_ratio = pre5 / atr_pct
    if runup_ratio >= 3.5 or pre5 >= 10.0:
        pts_pre = 35
    elif runup_ratio >= 2.0 or pre5 >= 6.0:
        pts_pre = 24
    elif runup_ratio >= 1.0 or pre5 >= 3.0:
        pts_pre = 12
    else:
        pts_pre = 0
    factors.append(
        PricedInFactor(
            name="Pre-News 5D Run-Up",
            points=pts_pre,
            max_points=35,
            detail=f"Prior 5D move was {snapshot.ret_5d_pre_pct or 0.0:+.2f}% vs 14D ATR of {atr_pct:.2f}% ({'stretched before news' if pts_pre >= 24 else 'quiet base prior to news'}).",
        )
    )

    # 2. Same-day ATR consumption: 0-35 pts
    atr_used = snapshot.day_range_atr_used or 0.0
    day_aligned = (snapshot.day_change_pct or 0.0) * sign > 0
    if day_aligned and atr_used >= 1.8:
        pts_atr = 35
    elif day_aligned and atr_used >= 1.2:
        pts_atr = 26
    elif day_aligned and atr_used >= 0.7:
        pts_atr = 15
    elif day_aligned and atr_used >= 0.35:
        pts_atr = 7
    else:
        pts_atr = 0
    factors.append(
        PricedInFactor(
            name="Same-Day ATR Extension",
            points=pts_atr,
            max_points=35,
            detail=f"Today's move ({snapshot.day_change_pct or 0.0:+.2f}%) consumed {atr_used:.2f}x of 14D ATR (₹{snapshot.atr_14 or 0:.1f}).",
        )
    )

    # 3. Media Saturation & Age since first-seen: 0-15 pts
    age_hours = 0.0
    try:
        dt = datetime.fromisoformat(first_seen_at.replace("Z", "+00:00"))
        age_hours = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0)
    except Exception:
        age_hours = 1.0

    pts_sat = min(15, max(0, (duplicate_count - 1) * 3) + (6 if age_hours >= 12 else 3 if age_hours >= 4 else 0))
    factors.append(
        PricedInFactor(
            name="Media Saturation & Age",
            points=pts_sat,
            max_points=15,
            detail=f"Seen across {duplicate_count} source(s); first detected {age_hours:.1f}h ago.",
        )
    )

    # 4. Technical Stretch vs 20D SMA: 0-15 pts
    sma20 = snapshot.sma_20 or snapshot.ltp
    sma_dist = ((snapshot.ltp - sma20) / sma20 * 100.0) * sign if sma20 else 0.0
    if sma_dist >= 10.0:
        pts_sma = 15
    elif sma_dist >= 5.0:
        pts_sma = 9
    elif sma_dist >= 2.0:
        pts_sma = 4
    else:
        pts_sma = 0
    factors.append(
        PricedInFactor(
            name="20D SMA Stretch",
            points=pts_sma,
            max_points=15,
            detail=f"LTP ₹{snapshot.ltp:,.2f} sits {((snapshot.ltp - sma20) / sma20 * 100.0) if sma20 else 0.0:+.2f}% from 20D SMA (₹{sma20:,.2f}).",
        )
    )

    total = max(0, min(100, pts_pre + pts_atr + pts_sat + pts_sma))
    if total < 30:
        label = "Fresh / Undiscovered"
    elif total < 55:
        label = "Partially Priced-In"
    elif total < 78:
        label = "Mostly Priced-In"
    else:
        label = "Priced-In Trap"

    summary = (
        f"Score {total}/100 ({label}): "
        f"5D pre-move {snapshot.ret_5d_pre_pct or 0.0:+.2f}%, today {snapshot.day_change_pct or 0.0:+.2f}% ({atr_used:.2f}x ATR), "
        f"RVOL {snapshot.rvol or 1.0:.2f}x."
    )
    return PricedInResult(
        score=total,
        label=label,  # type: ignore[arg-type]
        factors=factors,
        summary=summary,
    )


def compute_dual_horizon_playbooks(
    snapshot: Optional[TickerSnapshot],
    materiality: MaterialityResult,
    priced_in: PricedInResult,
    direction: str,
    sector_index_change_pct: Optional[float],
    market_pulse: Optional[MarketPulseResponse] = None,
) -> tuple[HorizonPlaybook, HorizonPlaybook, int]:
    """Compute side-by-side Intraday and Short-Term Swing (2-15D) playbooks + overall conviction (1-10)."""
    if not snapshot or snapshot.ltp is None:
        neutral = HorizonPlaybook(
            verdict="INSUFFICIENT PRICE DATA",
            score=4,
            bias="NEUTRAL",
            key_levels={},
            rationale=["Live NSE/BSE quote unavailable for this symbol."],
        )
        return neutral, neutral, 4

    ltp = snapshot.ltp
    vwap = snapshot.vwap or ltp
    atr = snapshot.atr_14 or (ltp * 0.02)
    rvol = snapshot.rvol or 1.0
    adtv = snapshot.adtv_cr
    sma20 = snapshot.sma_20 or ltp
    sma50 = snapshot.sma_50 or ltp

    # --- INTRADAY PLAYBOOK ---
    intraday_reasons: list[str] = []
    if adtv is not None and adtv < 5.0:
        intraday_verdict = "AVOID — LOW LIQUIDITY"
        intraday_score = 2
        intraday_bias = "AVOID"
        intraday_reasons.append(f"20D Avg Daily Turnover is ₹{adtv:.2f} Cr (< ₹5 Cr threshold) — high slippage/circuit risk.")
    elif direction == "NEGATIVE":
        if priced_in.score >= 70:
            intraday_verdict = "EXHAUSTED DROP — AVOID CHASING SHORT"
            intraday_score = 4
            intraday_bias = "AVOID"
        else:
            intraday_verdict = "BEARISH CATALYST — AVOID LONGS"
            intraday_score = 7 if rvol >= 1.5 else 5
            intraday_bias = "BEARISH"
        intraday_reasons.append(f"Negative catalyst; price vs VWAP ({snapshot.vwap_dist_pct or 0:+.2f}%) & RVOL {rvol:.2f}x.")
    elif materiality.label == "LOW":
        intraday_verdict = "NOISE / LOW MATERIALITY"
        intraday_score = 3
        intraday_bias = "NEUTRAL"
        intraday_reasons.append(materiality.explanation)
    else:
        # Positive or Qualitative catalyst
        if priced_in.score >= 75:
            intraday_verdict = "SELL-THE-NEWS / EXTENDED"
            intraday_score = 3
            intraday_bias = "AVOID"
            intraday_reasons.append("Pre-run-up + >1.5x ATR extension today creates high profit-booking risk.")
        elif priced_in.score >= 52 or (snapshot.vwap_dist_pct or 0.0) > 1.8:
            intraday_verdict = "VWAP PULLBACK WATCH"
            intraday_score = 7 if rvol >= 1.3 else 6
            intraday_bias = "BULLISH"
            intraday_reasons.append(f"Wait for retest near VWAP ₹{vwap:,.2f} rather than chasing {snapshot.vwap_dist_pct or 0:+.2f}% extension.")
        elif rvol >= 1.2 or materiality.label in ("MASSIVE", "HIGH"):
            intraday_verdict = "MOMENTUM BREAKOUT SETUP"
            intraday_score = 8 if materiality.label in ("MASSIVE", "HIGH") else 7
            intraday_bias = "BULLISH"
            intraday_reasons.append(f"Fresh catalyst ({priced_in.score}/100 priced-in) with RVOL {rvol:.2f}x and room inside 1x ATR.")
        else:
            intraday_verdict = "WATCH FOR VOLUME TRIGGER"
            intraday_score = 5
            intraday_bias = "NEUTRAL"
            intraday_reasons.append(f"Catalyst logged, awaiting RVOL expansion (>1.3x, currently {rvol:.2f}x) above VWAP ₹{vwap:,.2f}.")

    intraday_levels = {
        "ltp": ltp,
        "vwap": vwap,
        "prev_close": snapshot.prev_close,
        "atr_upper_1x": round((snapshot.prev_close or ltp) + atr, 2),
        "atr_lower_1x": round(max(0.0, (snapshot.prev_close or ltp) - atr), 2),
        "rvol": rvol,
    }
    intraday_pb = HorizonPlaybook(
        verdict=intraday_verdict,
        score=intraday_score,
        bias=intraday_bias,  # type: ignore[arg-type]
        key_levels=intraday_levels,
        rationale=intraday_reasons,
    )

    # --- SHORT-TERM SWING PLAYBOOK (2-15 DAYS) ---
    swing_reasons: list[str] = []
    above_sma20 = ltp >= sma20
    above_sma50 = ltp >= sma50
    rs_sec = round((snapshot.day_change_pct or 0.0) - (sector_index_change_pct or 0.0), 2) if sector_index_change_pct is not None else None

    if direction == "NEGATIVE":
        swing_verdict = "BEARISH — STAND ASIDE"
        swing_score = 3
        swing_bias = "AVOID"
        swing_reasons.append("Negative fundamental/regulatory trigger impairs 2-15D risk-reward.")
    elif materiality.label == "LOW":
        swing_verdict = "LOW SWING IMPACT"
        swing_score = 3
        swing_bias = "NEUTRAL"
        swing_reasons.append("Deal size is too small vs TTM revenue to re-rate multi-day earnings expectations.")
    elif materiality.label in ("MASSIVE", "HIGH") and priced_in.score < 55 and above_sma50:
        swing_verdict = "HIGH-CONVICTION SWING"
        swing_score = 9 if above_sma20 else 8
        swing_bias = "BULLISH"
        swing_reasons.append(f"{materiality.label} materiality + price above 50D SMA (₹{sma50:,.2f}) + not yet priced-in ({priced_in.score}/100).")
    elif above_sma20 and above_sma50 and priced_in.score < 72:
        swing_verdict = "TREND CONTINUATION SWING"
        swing_score = 7
        swing_bias = "BULLISH"
        swing_reasons.append(f"Uptrend intact above 20D SMA (₹{sma20:,.2f}) & 50D SMA (₹{sma50:,.2f}).")
    elif priced_in.score >= 75:
        swing_verdict = "WAIT FOR 3-5D CONSOLIDATION"
        swing_score = 5
        swing_bias = "NEUTRAL"
        swing_reasons.append("Short-term overbought; let price base near 20D SMA before multi-day entry.")
    else:
        swing_verdict = "ACCUMULATE ON BASE / SECTOR CONFIRM"
        swing_score = 6
        swing_bias = "NEUTRAL"
        swing_reasons.append(f"Below 20D/50D moving averages (20D: ₹{sma20:,.2f}) — wait for reclaim with volume.")

    if rs_sec is not None:
        swing_reasons.append(f"Relative strength vs sector index today: {rs_sec:+.2f}%.")

    swing_levels = {
        "sma_20": sma20,
        "sma_50": sma50,
        "high_52w": snapshot.high_52w,
        "invalidation_2atr": round(max(0.0, ltp - 2.0 * atr), 2),
        "target_2atr": round(ltp + 2.0 * atr, 2),
        "rs_vs_sector_pct": rs_sec,
    }
    swing_pb = HorizonPlaybook(
        verdict=swing_verdict,
        score=swing_score,
        bias=swing_bias,  # type: ignore[arg-type]
        key_levels=swing_levels,
        rationale=swing_reasons,
    )

    conviction = max(1, min(10, round((intraday_score * 0.45) + (swing_score * 0.55))))
    return intraday_pb, swing_pb, conviction
