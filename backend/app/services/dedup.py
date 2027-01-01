from __future__ import annotations

import hashlib
import re
from typing import Any, Optional

from app.data.nse_universe import NSE_UNIVERSE, find_policy_spillover_symbols, match_entities_in_text

NOISE_PATTERNS = [
    r"\bloss of share certificate",
    r"\bduplicate share certificate",
    r"\bclosure of trading window",
    r"\btrading window\b",
    r"\binvestor grievance",
    r"\bnewspaper publication",
    r"\bnewspaper advertisement",
    r"\breg\.?\s*74\s*\(5\)",
    r"\bregulation\s*74\s*\(5\)",
    r"\breconciliation of share capital",
    r"\bcertificate under reg",
    r"\bpostal ballot notice",
    r"\bvoting results",
    r"\bscrutinizer",
    r"\bstrike off\b",
    r"\bchange in rta\b",
    r"\bhoroscope\b",
    r"\bastrology\b",
    r"\bweather\b",
    r"\bcricket\b",
    r"\bbollywood\b",
]

HIGH_SIGNAL_OVERRIDE = [
    r"\border\b",
    r"\bcontract\b",
    r"\bawarded\b",
    r"\bacquisition\b",
    r"\bmerger\b",
    r"\bdemerger\b",
    r"\bcapex\b",
    r"\bexpansion\b",
    r"\bbuyback\b",
    r"\bbonus\b",
    r"\bsplit\b",
    r"\bsebi\b",
    r"\busfda\b",
    r"\brbi\b",
    r"\bpli\b",
]

_STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "ltd", "limited", "india",
    "corp", "shares", "share", "stock", "stocks", "news", "says", "into", "over",
    "after", "amid", "here", "why", "what", "how", "are", "was", "has", "have",
    "will", "its", "their", "under", "regulation", "reg", "sebi", "nse", "bse",
    "disclosure", "intimation", "pursuant", "update", "press", "release",
}


def is_routine_noise(title: str, summary: str = "") -> bool:
    blob = f"{title} {summary}".lower()
    if any(re.search(pat, blob) for pat in NOISE_PATTERNS):
        if not any(re.search(ov, blob) for ov in HIGH_SIGNAL_OVERRIDE):
            return True
    return False


def classify_event_category(title: str, summary: str = "", source_type: str = "") -> str:
    blob = f"{title} {summary}".lower()
    if any(k in blob for k in ("order win", "bagged", "bags order", "awarded contract", "letter of intent", "loi", "loa", "work order", "contract worth", "order worth")):
        return "ORDER_WIN"
    if any(k in blob for k in ("quarterly results", "q1", "q2", "q3", "q4", "financial results", "ebitda", "net profit", "pat rises", "pat falls", "revenue")):
        return "EARNINGS"
    if any(k in blob for k in ("acquires", "acquisition", "merger", "demerger", "stake sale", "joint venture", "jv", "amalgamation")):
        return "M_AND_A"
    if any(k in blob for k in ("capex", "capacity expansion", "new plant", "commissioned", "greenfield", "brownfield")):
        return "CAPEX"
    if source_type == "PIB_POLICY" or any(k in blob for k in ("rbi", "sebi", "usfda", "form 483", "eir", "ministry", "cabinet", "customs duty", "anti-dumping", "pli scheme", "tariff", "gst council")):
        return "POLICY_REGULATORY"
    if any(k in blob for k in ("buyback", "dividend", "bonus", "stock split", "rights issue", "qip", "fund raise")):
        return "DIVIDEND_SPLIT"
    if any(k in blob for k in ("upgrade", "downgrade", "target price", "brokerage", "jefferies", "clsa", "goldman", "morgan stanley", "motilal", "kotak")):
        return "ANALYST_RATING"
    if any(k in blob for k in ("resignation", "appointed", "ceo", "cfo", "md ")):
        return "MANAGEMENT"
    if any(k in blob for k in ("crude", "brent", "rupee", "fed", "inflation", "fii", "nifty", "sensex", "sector")):
        return "MACRO_SECTOR"
    return "GENERAL"


def extract_inr_crore_value(text: str, usd_inr: float = 85.0) -> Optional[float]:
    """Extract largest plausible monetary deal/order size normalized to INR Crores."""
    if not text:
        return None
    candidates: list[float] = []

    # 1) INR Crores: Rs 1,250.5 crore / ₹ 450 Cr / INR 800 Crs
    for m in re.finditer(
        r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)\s*(?:crore|crores|cr\.?|crs\.?)\b",
        text,
        flags=re.IGNORECASE,
    ):
        val = _safe_num(m.group(1))
        if val and 1.0 <= val <= 500_000:
            candidates.append(val)

    # 2) INR Lakhs: Rs 4,500 lakh -> 45.0 Cr
    for m in re.finditer(
        r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)\s*(?:lakh|lakhs|lac|lacs)\b",
        text,
        flags=re.IGNORECASE,
    ):
        val = _safe_num(m.group(1))
        if val and val >= 10.0:
            candidates.append(round(val / 100.0, 2))

    # 3) INR Millions: INR 850 million -> 85.0 Cr (10M = 1 Cr)
    for m in re.finditer(
        r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)\s*(?:million|mn)\b",
        text,
        flags=re.IGNORECASE,
    ):
        val = _safe_num(m.group(1))
        if val and val >= 1.0:
            candidates.append(round(val / 10.0, 2))

    # 4) USD Millions: $25 million / USD 120 mn -> val * usd_inr / 10 Cr
    for m in re.finditer(
        r"(?:\$|usd|us\$)\s*([\d,]+(?:\.\d+)?)\s*(?:million|mn|m)\b",
        text,
        flags=re.IGNORECASE,
    ):
        val = _safe_num(m.group(1))
        if val and 0.5 <= val <= 50_000:
            candidates.append(round((val * usd_inr) / 10.0, 2))

    # 5) USD Billions: $1.2 billion -> val * 1000 * usd_inr / 10 Cr
    for m in re.finditer(
        r"(?:\$|usd|us\$)\s*([\d,]+(?:\.\d+)?)\s*(?:billion|bn)\b",
        text,
        flags=re.IGNORECASE,
    ):
        val = _safe_num(m.group(1))
        if val and 0.05 <= val <= 500:
            candidates.append(round(val * 100.0 * usd_inr, 2))

    return max(candidates) if candidates else None


def _safe_num(raw: str) -> Optional[float]:
    try:
        return float(raw.replace(",", ""))
    except Exception:
        return None


def _tokenize(text: str) -> set[str]:
    clean = re.sub(r"\s*[-|]\s*(moneycontrol|economic times|livemint|business standard|ndtv profit|pulse).*$", "", text, flags=re.IGNORECASE)
    words = re.findall(r"[a-z0-9]{3,}", clean.lower())
    return {w for w in words if w not in _STOPWORDS}


def build_dedup_key(title: str, matched_symbols: list[str], event_category: str, published_iso: str) -> str:
    tokens = sorted(_tokenize(title))[:8]
    day_bucket = (published_iso or "")[:10]
    sym_part = ",".join(sorted(matched_symbols[:3])) if matched_symbols else "MACRO"
    raw = f"{day_bucket}|{sym_part}|{event_category}|{' '.join(tokens)}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


def normalize_raw_item(raw: dict[str, Any], usd_inr: float = 85.0) -> dict[str, Any]:
    title = (raw.get("title") or "").strip()
    summary = (raw.get("summary") or "").strip()
    pdf_excerpt = (raw.get("pdf_excerpt") or "").strip()
    source_type = raw.get("source_type", "NEWS_WIRE")
    full_blob = f"{title} {summary} {pdf_excerpt}"

    explicit_sym = (raw.get("explicit_symbol") or "").upper().strip()
    matched = match_entities_in_text(full_blob)
    if explicit_sym and explicit_sym in NSE_UNIVERSE and explicit_sym not in matched:
        matched.insert(0, explicit_sym)
    elif explicit_sym and not matched:
        matched = [explicit_sym]

    noise = is_routine_noise(title, summary)
    category = classify_event_category(title, f"{summary} {pdf_excerpt}", source_type)

    # For PIB / Macro policy items with no explicit ticker, map policy keywords to beneficiaries
    if not matched and (source_type == "PIB_POLICY" or category == "POLICY_REGULATORY"):
        spill = find_policy_spillover_symbols(full_blob, limit=3)
        matched = [s["symbol"] for s in spill]

    sector_tags: list[str] = []
    for sym in matched:
        if sym in NSE_UNIVERSE:
            sec = NSE_UNIVERSE[sym]["sector"]
            if sec not in sector_tags:
                sector_tags.append(sec)

    extracted_val = extract_inr_crore_value(full_blob, usd_inr=usd_inr)
    pub_iso = raw.get("published_at") or ""
    dedup_key = build_dedup_key(title, matched, category, pub_iso)

    return {
        "dedup_key": dedup_key,
        "source_type": source_type,
        "source_name": raw.get("source_name", "Wire"),
        "title": title,
        "summary": summary,
        "pdf_url": raw.get("pdf_url", ""),
        "pdf_excerpt": pdf_excerpt,
        "url": raw.get("url", ""),
        "first_seen_at": pub_iso,
        "latest_seen_at": pub_iso,
        "duplicate_count": 1,
        "sources": [raw.get("source_name", "Wire")],
        "matched_symbols": matched,
        "sector_tags": sector_tags,
        "is_noise": noise,
        "event_category": category,
        "extracted_value_cr": extracted_val,
    }


def merge_similar_in_batch(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse rewritten headlines from different portals within the same batch."""
    merged: list[dict[str, Any]] = []
    token_cache: list[set[str]] = []

    for item in items:
        toks = _tokenize(item["title"])
        syms = set(item["matched_symbols"])
        matched_idx: Optional[int] = None

        for idx, existing in enumerate(merged):
            if existing["dedup_key"] == item["dedup_key"]:
                matched_idx = idx
                break
            ex_syms = set(existing["matched_symbols"])
            if syms and ex_syms and (syms & ex_syms) and existing["event_category"] == item["event_category"]:
                ex_toks = token_cache[idx]
                union = toks | ex_toks
                if union and (len(toks & ex_toks) / len(union)) >= 0.45:
                    matched_idx = idx
                    break

        if matched_idx is not None:
            target = merged[matched_idx]
            target["duplicate_count"] += 1
            for s in item["sources"]:
                if s not in target["sources"]:
                    target["sources"].append(s)
            if item["first_seen_at"] < target["first_seen_at"]:
                target["first_seen_at"] = item["first_seen_at"]
            if item["latest_seen_at"] > target["latest_seen_at"]:
                target["latest_seen_at"] = item["latest_seen_at"]
            if not target["pdf_url"] and item["pdf_url"]:
                target["pdf_url"] = item["pdf_url"]
            if not target["extracted_value_cr"] and item["extracted_value_cr"]:
                target["extracted_value_cr"] = item["extracted_value_cr"]
            if len(item["summary"]) > len(target["summary"]):
                target["summary"] = item["summary"]
        else:
            merged.append(item)
            token_cache.append(toks)

    return merged
