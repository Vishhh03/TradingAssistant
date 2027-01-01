from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from app.data.nse_universe import get_stock_profile
from app.database import (
    get_recent_non_noise_events,
    get_events_for_symbol,
    get_watchlist_symbols,
    signal_exists,
    upsert_event,
    upsert_signal,
    upsert_upcoming_event,
)
from app.schemas import (
    ContextualNewsItem,
    MaterialityResult,
    RawEventItem,
    SignalCard,
    StockDeepCheckResponse,
)
from app.scrapers.exchange_filings import extract_pdf_facts, gather_exchange_filings
from app.scrapers.news_feeds import fetch_contextual_news, gather_news_wires
from app.services.ai_engine import synthesize_factual_verdict
from app.services.dedup import extract_inr_crore_value, merge_similar_in_batch, normalize_raw_item
from app.services.market_data import get_market_pulse, get_ticker_snapshot
from app.services.quant_engine import (
    compute_dual_horizon_playbooks,
    compute_materiality,
    compute_priced_in,
    infer_headline_direction,
)

_SCAN_LOCK = asyncio.Lock()
_LAST_SCAN_INFO: dict[str, Any] = {
    "last_scan_at": None,
    "last_new_events": 0,
    "last_signals_built": 0,
    "status": "idle",
}


def get_scan_status() -> dict[str, Any]:
    return dict(_LAST_SCAN_INFO)


def _macro_notes_for_profile(profile: Any, pulse: Any) -> tuple[list[str], list[dict[str, Any]], float | None]:
    macro_map = {m.symbol: m for m in pulse.macros}
    sector_map = {s.symbol: s for s in pulse.sectors}
    idx_map = {i.symbol: i for i in pulse.indices}

    sec_item = sector_map.get(profile.nse_sector_index) or idx_map.get(profile.nse_sector_index)
    sec_chg = sec_item.change_pct if sec_item else None

    notes: list[str] = []
    rm_rows: list[dict[str, Any]] = []
    for rm in profile.raw_materials:
        m = macro_map.get(rm.macro_symbol)
        price = m.price if m else None
        chg = m.change_pct if m else None
        if price is not None:
            notes.append(f"{rm.name}: {price:,.2f} ({chg or 0.0:+.2f}%) — {rm.rationale}")
        rm_rows.append(
            {
                "name": rm.name,
                "macro_symbol": rm.macro_symbol,
                "direction": rm.direction,
                "price": price,
                "change_pct": chg,
                "rationale": rm.rationale,
            }
        )
    return notes, rm_rows, sec_chg


async def run_ingestion_cycle(max_ai_signals: int = 12) -> dict[str, Any]:
    """Run one full scrape -> PDF enrich -> dedup -> quant -> AI signal cycle."""
    if _SCAN_LOCK.locked():
        return {"status": "already_running", **get_scan_status()}

    async with _SCAN_LOCK:
        _LAST_SCAN_INFO["status"] = "scanning"
        try:
            pulse, (filings, upcoming), wires = await asyncio.gather(
                get_market_pulse(),
                gather_exchange_filings(),
                gather_news_wires(),
            )

            # Save upcoming board meetings / corporate actions
            for up in upcoming:
                upsert_upcoming_event(up)

            usd_inr = 85.0
            for m in pulse.macros:
                if m.key == "USDINR" and m.price:
                    usd_inr = float(m.price)

            raw_all = filings + wires
            normalized = [normalize_raw_item(r, usd_inr=usd_inr) for r in raw_all if r.get("title")]
            deduped = merge_similar_in_batch(normalized)

            # Enrich top non-noise exchange filings with PDF excerpts (bounded to 6 per cycle)
            pdf_targets = [
                e for e in deduped
                if not e["is_noise"] and e["pdf_url"] and e["source_type"] in ("NSE_FILING", "BSE_FILING")
            ][:6]
            if pdf_targets:
                pdf_texts = await asyncio.gather(
                    *[extract_pdf_facts(e["pdf_url"]) for e in pdf_targets],
                    return_exceptions=True,
                )
                for ev, ptxt in zip(pdf_targets, pdf_texts):
                    if isinstance(ptxt, str) and ptxt:
                        ev["pdf_excerpt"] = ptxt
                        val = extract_inr_crore_value(f"{ev['title']} {ptxt}", usd_inr=usd_inr)
                        if val:
                            ev["extracted_value_cr"] = val

            new_events = 0
            touched_events: list[tuple[int, dict[str, Any]]] = []
            for ev in deduped:
                ev_id, is_new = upsert_event(ev)
                if is_new:
                    new_events += 1
                if not ev["is_noise"] and ev["matched_symbols"]:
                    touched_events.append((ev_id, ev))

            # Also pick up any recent non-noise matched events without signals yet
            recent_clean = get_recent_non_noise_events(limit=60)
            seen_ids = {eid for eid, _ in touched_events}
            for rev in recent_clean:
                if rev["id"] not in seen_ids and rev.get("matched_symbols"):
                    touched_events.append((int(rev["id"]), rev))

            # Recent sector headlines index for contextual read
            sector_headline_index: dict[str, list[str]] = {}
            for rev in recent_clean:
                for sec in rev.get("sector_tags", []):
                    sector_headline_index.setdefault(sec, []).append(rev["title"])

            watchlist_syms = get_watchlist_symbols()
            signals_built = 0
            llm_budget = 6  # Cap external LLM calls per cycle to stay fast and free-tier friendly

            for ev_id, ev in touched_events[:max_ai_signals]:
                primary_sym = ev["matched_symbols"][0]
                if signal_exists(ev_id, primary_sym) and ev.get("duplicate_count", 1) <= 1:
                    continue

                profile = get_stock_profile(primary_sym)
                snap = await get_ticker_snapshot(primary_sym)
                direction = infer_headline_direction(ev["title"], f"{ev.get('summary', '')} {ev.get('pdf_excerpt', '')}")
                materiality = compute_materiality(ev.get("extracted_value_cr"), ev.get("event_category", "GENERAL"), snap)
                priced_in = compute_priced_in(snap, ev["first_seen_at"], ev.get("duplicate_count", 1), direction)

                macro_notes, _rm_rows, sec_chg = _macro_notes_for_profile(profile, pulse)
                intraday, swing, conviction = compute_dual_horizon_playbooks(
                    snap, materiality, priced_in, direction, sec_chg, pulse
                )

                sec_headlines = [
                    h for h in sector_headline_index.get(profile.sector, []) if h != ev["title"]
                ][:4]

                use_llm = llm_budget > 0 and (
                    ev.get("source_type") in ("NSE_FILING", "BSE_FILING", "PIB_POLICY")
                    or conviction >= 7
                    or primary_sym in watchlist_syms
                )
                if use_llm:
                    llm_budget -= 1

                ai_verdict, ai_provider = await synthesize_factual_verdict(
                    symbol=primary_sym,
                    profile=profile,
                    event_title=ev["title"],
                    event_summary=ev.get("summary", ""),
                    pdf_excerpt=ev.get("pdf_excerpt", ""),
                    source_name=ev["source_name"],
                    first_seen_at=ev["first_seen_at"],
                    duplicate_count=ev.get("duplicate_count", 1),
                    snapshot=snap,
                    materiality=materiality,
                    priced_in=priced_in,
                    intraday=intraday,
                    swing=swing,
                    direction=direction,
                    sector_headlines=sec_headlines,
                    macro_notes=macro_notes,
                    allow_llm=use_llm,
                )

                now_iso = datetime.now(timezone.utc).isoformat()
                card = SignalCard(
                    event=RawEventItem(id=ev_id, **ev),
                    symbol=primary_sym,
                    company_name=snap.company_name if snap and snap.company_name else profile.company_name,
                    sector=profile.sector,
                    sub_industry=profile.sub_industry,
                    snapshot=snap,
                    sector_index_change_pct=sec_chg,
                    materiality=materiality,
                    priced_in=priced_in,
                    intraday=intraday,
                    swing=swing,
                    conviction_score=conviction,
                    ai_provider=ai_provider,
                    ai_verdict=ai_verdict,
                    in_watchlist=primary_sym in watchlist_syms,
                    updated_at=now_iso,
                )

                upsert_signal(
                    {
                        "event_id": ev_id,
                        "symbol": primary_sym,
                        "created_at": now_iso,
                        "updated_at": now_iso,
                        "materiality_pct_rev": materiality.pct_of_revenue,
                        "materiality_pct_mcap": materiality.pct_of_mcap,
                        "materiality_label": materiality.label,
                        "priced_in_score": priced_in.score,
                        "priced_in_label": priced_in.label,
                        "intraday_verdict": intraday.verdict,
                        "intraday_score": intraday.score,
                        "swing_verdict": swing.verdict,
                        "swing_score": swing.score,
                        "conviction_score": conviction,
                        "ai_provider": ai_provider,
                        "analysis_json": card.model_dump_json(),
                    }
                )
                signals_built += 1

            _LAST_SCAN_INFO.update(
                {
                    "last_scan_at": datetime.now(timezone.utc).isoformat(),
                    "last_new_events": new_events,
                    "last_signals_built": signals_built,
                    "raw_fetched": len(raw_all),
                    "deduped_count": len(deduped),
                    "status": "idle",
                }
            )
            return dict(_LAST_SCAN_INFO)
        except Exception as exc:
            _LAST_SCAN_INFO["status"] = f"error: {exc}"
            return dict(_LAST_SCAN_INFO)


async def build_stock_deep_check(symbol: str, refresh_ai: bool = True) -> StockDeepCheckResponse:
    """On-demand 360-degree check for ANY NSE/BSE ticker: live OHLCV, priced-in, sector context, and dual playbook."""
    sym = symbol.upper().strip()
    snap, pulse = await asyncio.gather(
        get_ticker_snapshot(sym, force=True),
        get_market_pulse(),
    )
    profile = get_stock_profile(
        sym,
        fallback_name=snap.company_name,
        fallback_sector=snap.sector or "Indian Equities",
    )

    comp_news_raw, sec_news_raw = await fetch_contextual_news(
        company_name=profile.company_name,
        symbol=sym,
        sub_industry=profile.sub_industry,
        sector=profile.sector,
    )
    db_events = get_events_for_symbol(sym, limit=12)

    macro_notes, rm_rows, sec_chg = _macro_notes_for_profile(profile, pulse)
    rs_pct = (
        round((snap.day_change_pct or 0.0) - sec_chg, 2)
        if snap.day_change_pct is not None and sec_chg is not None
        else None
    )

    # Use latest exchange filing/news if available, otherwise latest contextual company news
    if db_events:
        top_ev = db_events[0]
        lead_title = top_ev["title"]
        lead_summary = top_ev.get("summary", "")
        lead_pdf = top_ev.get("pdf_excerpt", "")
        lead_src = top_ev["source_name"]
        lead_seen = top_ev["first_seen_at"]
        lead_dups = top_ev.get("duplicate_count", 1)
        lead_cat = top_ev.get("event_category", "GENERAL")
        lead_val = top_ev.get("extracted_value_cr")
    elif comp_news_raw:
        top_c = comp_news_raw[0]
        lead_title = top_c["title"]
        lead_summary = ""
        lead_pdf = ""
        lead_src = top_c["source"]
        lead_seen = top_c["published_at"]
        lead_dups = len(comp_news_raw)
        lead_cat = "GENERAL"
        lead_val = extract_inr_crore_value(lead_title)
    else:
        lead_title = f"Technical & sector check for {sym} (no breaking catalyst in last 7 days)"
        lead_summary = ""
        lead_pdf = ""
        lead_src = "Market Scan"
        lead_seen = datetime.now(timezone.utc).isoformat()
        lead_dups = 1
        lead_cat = "GENERAL"
        lead_val = None

    direction = infer_headline_direction(lead_title, f"{lead_summary} {lead_pdf}")
    materiality = compute_materiality(lead_val, lead_cat, snap)
    priced_in = compute_priced_in(snap, lead_seen, lead_dups, direction)
    intraday, swing, _conv = compute_dual_horizon_playbooks(
        snap, materiality, priced_in, direction, sec_chg, pulse
    )

    sec_headlines = [item["title"] for item in sec_news_raw[:5]]
    ai_verdict, ai_provider = await synthesize_factual_verdict(
        symbol=sym,
        profile=profile,
        event_title=lead_title,
        event_summary=lead_summary,
        pdf_excerpt=lead_pdf,
        source_name=lead_src,
        first_seen_at=lead_seen,
        duplicate_count=lead_dups,
        snapshot=snap,
        materiality=materiality,
        priced_in=priced_in,
        intraday=intraday,
        swing=swing,
        direction=direction,
        sector_headlines=sec_headlines,
        macro_notes=macro_notes,
        allow_llm=refresh_ai,
    )

    watchlist_syms = get_watchlist_symbols()
    return StockDeepCheckResponse(
        symbol=sym,
        profile=profile,
        snapshot=snap,
        sector_index_change_pct=sec_chg,
        relative_strength_pct=rs_pct,
        in_watchlist=sym in watchlist_syms,
        priced_in=priced_in,
        intraday=intraday,
        swing=swing,
        ai_provider=ai_provider,
        ai_verdict=ai_verdict,
        company_filings_and_news=[RawEventItem(**e) for e in db_events],
        contextual_company_news=[ContextualNewsItem(**c) for c in comp_news_raw],
        contextual_sector_news=[ContextualNewsItem(**s) for s in sec_news_raw],
        raw_material_snapshot=rm_rows,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
