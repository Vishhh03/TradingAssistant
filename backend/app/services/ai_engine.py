from __future__ import annotations

import asyncio
import json
from typing import Any, Optional

import httpx

from app.database import get_runtime_settings
from app.schemas import (
    AIAnalystVerdict,
    HorizonPlaybook,
    MaterialityResult,
    PricedInResult,
    StockProfile,
    TickerSnapshot,
)

SYSTEM_PROMPT = """You are an institutional Indian equity (NSE/BSE) research & trading analyst.
Your ONLY job is to synthesize strictly factual, source-grounded intelligence for an active intraday AND short-term swing trader.
CRITICAL RULES:
1. Cite ONLY numbers, prices, dates, ratios, and headlines explicitly present in the Fact Packet. NEVER invent order sizes, P/E ratios, target prices, or dates.
2. Separate hype from materiality: explicitly state whether an order/deal is needle-moving relative to TTM Revenue and Market Cap.
3. Explicitly evaluate whether the catalyst is ALREADY PRICED IN using the provided 5D pre-news return, today's ATR consumption, VWAP distance, RVOL, and duplicate source count.
4. Explain the contextual sector/sub-industry/raw-material backdrop provided.
5. Give concise, disciplined Intraday AND 2-15 Day Swing execution plans with exact invalidation levels."""


def build_deterministic_verdict(
    symbol: str,
    profile: StockProfile,
    event_title: str,
    event_summary: str,
    pdf_excerpt: str,
    source_name: str,
    snapshot: Optional[TickerSnapshot],
    materiality: MaterialityResult,
    priced_in: PricedInResult,
    intraday: HorizonPlaybook,
    swing: HorizonPlaybook,
    direction: str,
    sector_headlines: list[str],
    macro_notes: list[str],
) -> AIAnalystVerdict:
    ltp_str = f"₹{snapshot.ltp:,.2f} ({snapshot.day_change_pct or 0.0:+.2f}%)" if snapshot and snapshot.ltp else "Price N/A"
    vwap_str = f"₹{snapshot.vwap:,.2f} ({snapshot.vwap_dist_pct or 0.0:+.2f}% vs VWAP)" if snapshot and snapshot.vwap else "VWAP N/A"

    headline = (
        f"{symbol} ({ltp_str}): {event_title[:110]} — {materiality.label} materiality, "
        f"{priced_in.label} ({priced_in.score}/100)."
    )

    facts: list[str] = [f"Source ({source_name}): {event_title}"]
    if pdf_excerpt:
        snippet = pdf_excerpt[:220].strip()
        facts.append(f"Filing/PDF detail: {snippet}...")
    elif event_summary and event_summary.lower() != event_title.lower():
        facts.append(f"Summary detail: {event_summary[:220].strip()}")
    facts.append(materiality.explanation)
    if snapshot and snapshot.mcap_cr:
        pe_txt = f" | TTM P/E: {snapshot.pe_ratio:.1f}x" if snapshot.pe_ratio else ""
        opm_txt = f" | OPM: {snapshot.opm_pct:.1f}%" if snapshot.opm_pct is not None else ""
        facts.append(f"Scale: Mcap ₹{snapshot.mcap_cr:,.0f} Cr{opm_txt}{pe_txt}.")

    sec_parts = [f"{profile.sector} / {profile.sub_industry}."]
    if macro_notes:
        sec_parts.append("Macro/RM drivers: " + "; ".join(macro_notes[:2]) + ".")
    if sector_headlines:
        sec_parts.append("Sector backdrop: " + " | ".join(sector_headlines[:2]))
    else:
        sec_parts.append("No abnormal negative sector shock detected in current wire scan.")
    contextual_sector_read = " ".join(sec_parts)

    if snapshot and snapshot.ltp:
        priced_in_assessment = (
            f"{priced_in.summary} Today sits at {vwap_str}; "
            f"20D SMA ₹{snapshot.sma_20 or 0:,.2f} & 50D SMA ₹{snapshot.sma_50 or 0:,.2f}."
        )
    else:
        priced_in_assessment = priced_in.summary

    intraday_plan = f"{intraday.verdict} (Score {intraday.score}/10). " + " ".join(intraday.rationale)
    swing_plan = f"{swing.verdict} (Score {swing.score}/10). " + " ".join(swing.rationale)

    risks: list[str] = []
    if priced_in.score >= 65:
        risks.append(f"High Priced-In Risk ({priced_in.score}/100): prior run-up or >1.2x ATR move increases sell-the-news pullback odds.")
    if materiality.label == "LOW":
        risks.append("Low financial materiality relative to company revenue; headline pop may fade intraday.")
    if snapshot and snapshot.adtv_cr is not None and snapshot.adtv_cr < 10.0:
        risks.append(f"Moderate/thin liquidity (ADTV ₹{snapshot.adtv_cr:.1f} Cr) — watch bid-ask spreads.")
    if snapshot and snapshot.atr_14:
        risks.append(f"Invalidation below 1x/2x ATR buffer (14D ATR ₹{snapshot.atr_14:,.2f} or {snapshot.atr_pct or 0:.2f}%/day).")
    if not risks:
        risks.append("Verify full exchange PDF execution timeline and broader Nifty/VIX regime before sizing.")

    sent = "POSITIVE" if direction == "POSITIVE" else "NEGATIVE" if direction == "NEGATIVE" else "NEUTRAL"
    return AIAnalystVerdict(
        headline_verdict=headline,
        sentiment_direction=sent,  # type: ignore[arg-type]
        what_happened_facts=facts[:4],
        contextual_sector_read=contextual_sector_read,
        priced_in_assessment=priced_in_assessment,
        intraday_plan=intraday_plan,
        swing_plan=swing_plan,
        key_risks_and_invalidation=risks[:4],
    )


def _build_fact_packet_prompt(
    symbol: str,
    profile: StockProfile,
    event_title: str,
    event_summary: str,
    pdf_excerpt: str,
    source_name: str,
    first_seen_at: str,
    duplicate_count: int,
    snapshot: Optional[TickerSnapshot],
    materiality: MaterialityResult,
    priced_in: PricedInResult,
    intraday: HorizonPlaybook,
    swing: HorizonPlaybook,
    sector_headlines: list[str],
    macro_notes: list[str],
) -> str:
    snap_dict = snapshot.model_dump() if snapshot else {}
    packet = {
        "symbol": symbol,
        "company": profile.company_name,
        "sector": profile.sector,
        "sub_industry": profile.sub_industry,
        "competitors": profile.competitors,
        "event": {
            "title": event_title,
            "summary": event_summary[:600],
            "pdf_excerpt": pdf_excerpt[:1400],
            "source_name": source_name,
            "first_seen_at": first_seen_at,
            "duplicate_count": duplicate_count,
        },
        "quantitative_snapshot": snap_dict,
        "materiality_math": materiality.model_dump(),
        "priced_in_math": priced_in.model_dump(),
        "deterministic_playbooks": {
            "intraday": intraday.model_dump(),
            "swing": swing.model_dump(),
        },
        "contextual_sector_headlines": sector_headlines[:5],
        "macro_and_raw_material_context": macro_notes[:4],
    }
    return f"Analyze this verified NSE/BSE Fact Packet and return structured JSON:\n{json.dumps(packet, ensure_ascii=False)}"


def _call_gemini_sync(api_key: str, prompt: str) -> AIAnalystVerdict:
    from google import genai

    client = genai.Client(api_key=api_key)
    interaction = client.interactions.create(
        model="gemini-4-hydrogen",
        system_instruction=SYSTEM_PROMPT,
        input=prompt,
        generation_config={"thinking_level": "medium"},
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": AIAnalystVerdict.model_json_schema(),
        },
    )
    return AIAnalystVerdict.model_validate_json(interaction.output_text)


async def _call_openai_compatible(base_url: str, api_key: str, model: str, prompt: str) -> AIAnalystVerdict:
    url = (base_url.rstrip("/") if base_url else "https://api.openai.com/v1") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    schema_str = json.dumps(AIAnalystVerdict.model_json_schema())
    payload = {
        "model": model,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": SYSTEM_PROMPT + f"\nReturn ONLY valid JSON matching schema: {schema_str}",
            },
            {"role": "user", "content": prompt},
        ],
    }
    async with httpx.AsyncClient(timeout=25.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        raw_content = data["choices"][0]["message"]["content"]
        return AIAnalystVerdict.model_validate_json(raw_content)


async def synthesize_factual_verdict(
    symbol: str,
    profile: StockProfile,
    event_title: str,
    event_summary: str,
    pdf_excerpt: str,
    source_name: str,
    first_seen_at: str,
    duplicate_count: int,
    snapshot: Optional[TickerSnapshot],
    materiality: MaterialityResult,
    priced_in: PricedInResult,
    intraday: HorizonPlaybook,
    swing: HorizonPlaybook,
    direction: str,
    sector_headlines: list[str],
    macro_notes: list[str],
    allow_llm: bool = True,
) -> tuple[AIAnalystVerdict, str]:
    """Return (AIAnalystVerdict, provider_label). Falls back seamlessly to Quant Fact Engine."""
    settings = get_runtime_settings()
    provider = settings["ai_provider"]

    if allow_llm and provider != "quant_only":
        prompt = _build_fact_packet_prompt(
            symbol=symbol,
            profile=profile,
            event_title=event_title,
            event_summary=event_summary,
            pdf_excerpt=pdf_excerpt,
            source_name=source_name,
            first_seen_at=first_seen_at,
            duplicate_count=duplicate_count,
            snapshot=snapshot,
            materiality=materiality,
            priced_in=priced_in,
            intraday=intraday,
            swing=swing,
            sector_headlines=sector_headlines,
            macro_notes=macro_notes,
        )

        # Try Gemini 4 Hydrogen first when configured
        if provider in ("auto", "gemini") and settings["gemini_api_key"]:
            try:
                verdict = await asyncio.to_thread(_call_gemini_sync, settings["gemini_api_key"], prompt)
                return verdict, "gemini-4-hydrogen"
            except Exception:
                pass

        # Try OpenAI-compatible / Ollama if configured
        if provider in ("auto", "openai_compatible") and (settings["openai_api_key"] or settings["openai_base_url"]):
            try:
                verdict = await _call_openai_compatible(
                    settings["openai_base_url"],
                    settings["openai_api_key"],
                    settings["openai_model"],
                    prompt,
                )
                return verdict, f"openai:{settings['openai_model']}"
            except Exception:
                pass

    verdict = build_deterministic_verdict(
        symbol=symbol,
        profile=profile,
        event_title=event_title,
        event_summary=event_summary,
        pdf_excerpt=pdf_excerpt,
        source_name=source_name,
        snapshot=snapshot,
        materiality=materiality,
        priced_in=priced_in,
        intraday=intraday,
        swing=swing,
        direction=direction,
        sector_headlines=sector_headlines,
        macro_notes=macro_notes,
    )
    return verdict, "quant_fact_engine"


async def test_ai_connection() -> dict[str, Any]:
    settings = get_runtime_settings()
    if settings["gemini_api_key"]:
        try:
            def _ping() -> str:
                from google import genai
                client = genai.Client(api_key=settings["gemini_api_key"])
                res = client.interactions.create(
                    model="gemini-3.5-flash-lite",
                    input="Reply with exactly OK",
                    generation_config={"thinking_level": "low"},
                )
                return (res.output_text or "").strip()

            out = await asyncio.to_thread(_ping)
            return {"ok": True, "provider": "gemini-3.5-flash-lite / gemini-4-hydrogen", "reply": out}
        except Exception as exc:
            return {"ok": False, "provider": "gemini", "error": str(exc)}

    if settings["openai_api_key"] or settings["openai_base_url"]:
        try:
            url = (settings["openai_base_url"].rstrip("/") if settings["openai_base_url"] else "https://api.openai.com/v1") + "/chat/completions"
            headers = {"Content-Type": "application/json"}
            if settings["openai_api_key"]:
                headers["Authorization"] = f"Bearer {settings['openai_api_key']}"
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.post(
                    url,
                    headers=headers,
                    json={"model": settings["openai_model"], "messages": [{"role": "user", "content": "Reply OK"}]},
                )
                r.raise_for_status()
            return {"ok": True, "provider": settings["openai_model"], "reply": "OK"}
        except Exception as exc:
            return {"ok": False, "provider": "openai_compatible", "error": str(exc)}

    return {
        "ok": True,
        "provider": "quant_fact_engine",
        "reply": "Deterministic Quant Fact Engine active (no external LLM key configured).",
    }
