from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from app.data.nse_universe import NSE_UNIVERSE, find_policy_spillover_symbols
from app.database import get_recent_non_noise_events, get_upcoming_events
from app.schemas import (
    MarketPulseResponse,
    SectorVelocityItem,
    SpilloverPlay,
    TrendRadarResponse,
    UpcomingCatalystItem,
)
from app.services.quant_engine import infer_headline_direction

MACRO_SPILLOVER_RULES = [
    {
        "macro_key": "BRENT",
        "trigger_name": "Brent Crude Oil",
        "up_threshold": 1.2,
        "down_threshold": -1.2,
        "down_tailwind_symbols": ["INDIGO", "ASIANPAINT", "BERGEPAINT", "PIDILITIND", "BPCL", "APOLLOTYRE"],
        "down_headwind_symbols": ["ONGC"],
        "up_tailwind_symbols": ["ONGC", "LT"],
        "up_headwind_symbols": ["INDIGO", "ASIANPAINT", "BPCL", "APOLLOTYRE"],
        "down_rationale": "Softer crude lowers ATF fuel (~38% of airline opex), paint solvents/TiO2, VAM monomer, and synthetic rubber input costs while expanding OMC retail fuel spreads.",
        "up_rationale": "Rising crude boosts upstream oil realizations (ONGC) & Middle East EPC capex (L&T), while squeezing aviation, paints, and tyre gross margins.",
    },
    {
        "macro_key": "USDINR",
        "trigger_name": "USD / INR Exchange Rate",
        "up_threshold": 0.25,
        "down_threshold": -0.25,
        "up_tailwind_symbols": ["TCS", "INFY", "HCLTECH", "SUNPHARMA", "DRREDDY", "DIVISLAB", "WAAREEENER"],
        "up_headwind_symbols": ["INDIGO", "HAL"],
        "down_tailwind_symbols": ["INDIGO"],
        "down_headwind_symbols": ["TCS", "INFY"],
        "up_rationale": "INR depreciation lifts USD-billed export realizations for Tier-1 IT, US-focused Pharma/CDMO, and solar exporters, while raising USD lease/import costs for aviation.",
        "down_rationale": "Stronger INR reduces USD aircraft lease/import burden while trimming export realization tailwinds for IT services.",
    },
    {
        "macro_key": "COPPER",
        "trigger_name": "Global Copper / Industrial Metals",
        "up_threshold": 1.0,
        "down_threshold": -1.0,
        "up_tailwind_symbols": ["HINDALCO", "VEDL", "NATIONALUM", "TATASTEEL"],
        "up_headwind_symbols": ["POLYCAB", "KEI", "CGPOWER"],
        "down_tailwind_symbols": ["POLYCAB", "KEI", "CGPOWER", "AMBER"],
        "down_headwind_symbols": ["HINDALCO", "VEDL"],
        "up_rationale": "Rising LME base metals expand smelter/metal producers' realizations while creating short-term RM pass-through lag for cables & transformers.",
        "down_rationale": "Cooling copper lowers working-capital and raw-material pressure for wire, cable, and transformer makers.",
    },
    {
        "macro_key": "GOLD",
        "trigger_name": "Global Gold Futures",
        "up_threshold": 0.8,
        "down_threshold": -0.8,
        "up_tailwind_symbols": ["TITAN", "MCX", "VEDL"],
        "up_headwind_symbols": [],
        "down_tailwind_symbols": ["TITAN"],
        "down_headwind_symbols": [],
        "up_rationale": "Higher bullion prices & volatility boost MCX derivatives turnover and lift Titan's jewellery ticket values (watch volume elasticity).",
        "down_rationale": "Dip in gold prices typically triggers retail jewellery restocking & wedding demand for Titan.",
    },
]


def build_trend_radar(pulse: MarketPulseResponse) -> TrendRadarResponse:
    events = get_recent_non_noise_events(limit=250)
    cutoff_7d = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    recent_events = [e for e in events if e["first_seen_at"] >= cutoff_7d]

    sector_idx_lookup = {s.key: s for s in pulse.sectors}
    macro_lookup = {m.key: m for m in pulse.macros}

    # 1. Sector Velocities
    sector_buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    sector_symbols: dict[str, set[str]] = defaultdict(set)
    sector_index_code: dict[str, str] = {}

    for sym, meta in NSE_UNIVERSE.items():
        sec = meta["sector"]
        sector_symbols[sec].add(sym)
        sector_index_code[sec] = meta["nse_sector_index"]

    for ev in recent_events:
        for sec in ev.get("sector_tags", []):
            sector_buckets[sec].append(ev)

    velocities: list[SectorVelocityItem] = []
    for sec, syms in sector_symbols.items():
        idx_code = sector_index_code.get(sec, "^NSEI")
        idx_clean = idx_code.lstrip("^")
        idx_item = sector_idx_lookup.get(idx_clean)
        idx_chg = idx_item.change_pct if idx_item else None

        ev_list = sector_buckets.get(sec, [])
        pos_count = sum(1 for e in ev_list if infer_headline_direction(e["title"], e["summary"]) == "POSITIVE")

        # Count top symbols mentioned
        sym_freq: dict[str, int] = defaultdict(int)
        themes: list[str] = []
        for e in ev_list:
            for s in e.get("matched_symbols", []):
                if s in syms:
                    sym_freq[s] += 1
            cat = e.get("event_category", "GENERAL").replace("_", " ").title()
            if cat != "General" and cat not in themes:
                themes.append(cat)

        top_syms = [k for k, _ in sorted(sym_freq.items(), key=lambda x: -x[1])[:4]]
        if not top_syms:
            top_syms = sorted(syms)[:3]

        vel_score = round((len(ev_list) * 1.5) + (pos_count * 2.0) + ((idx_chg or 0.0) * 3.0), 1)
        velocities.append(
            SectorVelocityItem(
                sector=sec,
                nse_sector_index=idx_code,
                index_change_pct=idx_chg,
                catalyst_count_7d=len(ev_list),
                positive_count_7d=pos_count,
                velocity_score=vel_score,
                top_symbols=top_syms,
                recent_themes=themes[:4] or ["Monitoring Catalysts"],
            )
        )

    velocities.sort(key=lambda x: (-x.velocity_score, -x.catalyst_count_7d))

    # 2. Second-Order Macro & Policy Spillovers
    spillovers: list[SpilloverPlay] = []
    for rule in MACRO_SPILLOVER_RULES:
        m_item = macro_lookup.get(rule["macro_key"])
        if not m_item or m_item.price is None:
            continue
        chg = m_item.change_pct or 0.0
        move_str = f"{m_item.price:,.2f} ({chg:+.2f}%)"

        # Always surface significant moves, or surface current regime even when quiet
        if chg <= rule["down_threshold"]:
            tw_syms = rule["down_tailwind_symbols"]
            hw_syms = rule["down_headwind_symbols"]
            rationale = rule["down_rationale"]
        elif chg >= rule["up_threshold"]:
            tw_syms = rule["up_tailwind_symbols"]
            hw_syms = rule["up_headwind_symbols"]
            rationale = rule["up_rationale"]
        else:
            # Mild move: still show directional sensitivity map for trader prep
            tw_syms = rule["down_tailwind_symbols"] if chg < 0 else rule["up_tailwind_symbols"]
            hw_syms = rule["down_headwind_symbols"] if chg < 0 else rule["up_headwind_symbols"]
            rationale = f"Current regime mild ({chg:+.2f}%). Sensitivity watch: " + (
                rule["down_rationale"] if chg < 0 else rule["up_rationale"]
            )

        if tw_syms:
            spillovers.append(
                SpilloverPlay(
                    trigger_name=rule["trigger_name"],
                    trigger_type="MACRO_COMMODITY",
                    trigger_move_or_headline=move_str,
                    impact_direction="TAILWIND",
                    affected_symbols=[
                        {
                            "symbol": s,
                            "company_name": NSE_UNIVERSE[s]["company_name"],
                            "sector": NSE_UNIVERSE[s]["sector"],
                        }
                        for s in tw_syms
                        if s in NSE_UNIVERSE
                    ],
                    rationale=rationale,
                )
            )
        if hw_syms:
            spillovers.append(
                SpilloverPlay(
                    trigger_name=rule["trigger_name"],
                    trigger_type="MACRO_COMMODITY",
                    trigger_move_or_headline=move_str,
                    impact_direction="HEADWIND",
                    affected_symbols=[
                        {
                            "symbol": s,
                            "company_name": NSE_UNIVERSE[s]["company_name"],
                            "sector": NSE_UNIVERSE[s]["sector"],
                        }
                        for s in hw_syms
                        if s in NSE_UNIVERSE
                    ],
                    rationale=rationale,
                )
            )

    # Add recent PIB Policy / Regulatory spillovers from DB
    policy_events = [
        e for e in recent_events
        if e["source_type"] == "PIB_POLICY" or e["event_category"] == "POLICY_REGULATORY"
    ][:6]
    for pe in policy_events:
        matches = find_policy_spillover_symbols(f"{pe['title']} {pe['summary']}", limit=4)
        if not matches and pe.get("matched_symbols"):
            matches = [
                {
                    "symbol": s,
                    "company_name": NSE_UNIVERSE[s]["company_name"] if s in NSE_UNIVERSE else s,
                    "sector": NSE_UNIVERSE[s]["sector"] if s in NSE_UNIVERSE else "Policy",
                    "reason": "Direct entity match in regulatory/policy headline",
                }
                for s in pe["matched_symbols"][:4]
            ]
        if matches:
            dir_lbl = "HEADWIND" if infer_headline_direction(pe["title"], pe["summary"]) == "NEGATIVE" else "TAILWIND"
            spillovers.append(
                SpilloverPlay(
                    trigger_name=pe["source_name"],
                    trigger_type="POLICY_PIB",
                    trigger_move_or_headline=pe["title"],
                    impact_direction=dir_lbl,  # type: ignore[arg-type]
                    affected_symbols=[
                        {"symbol": m["symbol"], "company_name": m["company_name"], "sector": m["sector"]}
                        for m in matches
                    ],
                    rationale=matches[0].get("reason", "Policy/regulatory keyword overlap"),
                    source_url=pe.get("url", ""),
                )
            )

    # 3. Upcoming Catalysts (Board Meetings & Corporate Actions)
    raw_up = get_upcoming_events(limit=35)
    upcoming = [UpcomingCatalystItem(**u) for u in raw_up]

    return TrendRadarResponse(
        sector_velocities=velocities,
        second_order_spillovers=spillovers,
        upcoming_catalysts=upcoming,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
