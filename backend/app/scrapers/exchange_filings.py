from __future__ import annotations

import asyncio
import hashlib
import io
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import feedparser
from bs4 import BeautifulSoup
from pypdf import PdfReader

from app.database import get_cached_pdf_text, save_cached_pdf_text
from app.scrapers.http_client import DEFAULT_HEADERS, create_async_client, get_nse_cookies

IST = timezone(timedelta(hours=5, minutes=30))

NSE_RSS_FEEDS = [
    {
        "name": "NSE Announcements",
        "url": "https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml",
        "kind": "ANNOUNCEMENT",
    },
    {
        "name": "NSE Corporate Actions",
        "url": "https://nsearchives.nseindia.com/content/RSS/Corporate_action.xml",
        "kind": "CORPORATE_ACTION",
    },
    {
        "name": "NSE Board Meetings",
        "url": "https://nsearchives.nseindia.com/content/RSS/Board_Meetings.xml",
        "kind": "BOARD_MEETING",
    },
]


def _parse_iso_dt(raw: str | None) -> str:
    if not raw:
        return datetime.now(timezone.utc).isoformat()
    raw = raw.strip()
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        return dt.astimezone(timezone.utc).isoformat()
    except Exception:
        pass
    for fmt in (
        "%d-%b-%Y %H:%M:%S",
        "%d-%m-%Y %H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%d-%b-%Y",
    ):
        try:
            dt = datetime.strptime(raw, fmt).replace(tzinfo=IST)
            return dt.astimezone(timezone.utc).isoformat()
        except Exception:
            continue
    return datetime.now(timezone.utc).isoformat()


def _clean_html(text: str) -> str:
    if not text:
        return ""
    if "<" in text and ">" in text:
        text = BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def _extract_pdf_link_from_text(text: str, link: str) -> str:
    if link and ".pdf" in link.lower():
        return link
    m = re.search(r"https?://[^\s<>\"']+\.pdf", text or "", re.IGNORECASE)
    return m.group(0) if m else ""


async def extract_pdf_facts(pdf_url: str, max_pages: int = 4) -> str:
    if not pdf_url:
        return ""
    cached = get_cached_pdf_text(pdf_url)
    if cached is not None:
        return cached

    extracted = ""
    try:
        headers = {**DEFAULT_HEADERS}
        if "bseindia.com" in pdf_url.lower():
            headers["Referer"] = "https://www.bseindia.com/"
        elif "nseindia.com" in pdf_url.lower():
            headers["Referer"] = "https://www.nseindia.com/"

        async with create_async_client(timeout=8.0, headers=headers) as client:
            resp = await client.get(pdf_url)
            if resp.status_code == 200 and resp.content:
                raw_bytes = resp.content[: 2_500_000]
                reader = PdfReader(io.BytesIO(raw_bytes))
                chunks: list[str] = []
                for page in reader.pages[:max_pages]:
                    txt = page.extract_text() or ""
                    if txt.strip():
                        chunks.append(txt.strip())
                joined = re.sub(r"\s+", " ", " ".join(chunks)).strip()
                extracted = joined[:2200]
    except Exception:
        extracted = ""

    save_cached_pdf_text(pdf_url, extracted)
    return extracted


async def fetch_nse_rss() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (filing_items, upcoming_board_items) from official NSE RSS XML feeds."""
    filings: list[dict[str, Any]] = []
    upcoming: list[dict[str, Any]] = []

    async with create_async_client(timeout=12.0, headers={**DEFAULT_HEADERS, "Referer": "https://www.nseindia.com/"}) as client:
        tasks = [client.get(f["url"]) for f in NSE_RSS_FEEDS]
        responses = await asyncio.gather(*tasks, return_exceptions=True)

    for feed_meta, resp in zip(NSE_RSS_FEEDS, responses):
        if isinstance(resp, Exception) or getattr(resp, "status_code", 0) != 200:
            continue
        parsed = feedparser.parse(resp.text)
        for entry in parsed.entries[:40]:
            title = _clean_html(getattr(entry, "title", "") or "")
            summary = _clean_html(getattr(entry, "summary", "") or getattr(entry, "description", "") or "")
            link = (getattr(entry, "link", "") or "").strip()
            pub = _parse_iso_dt(getattr(entry, "published", None) or getattr(entry, "updated", None))
            pdf_url = _extract_pdf_link_from_text(summary, link)

            if feed_meta["kind"] in ("BOARD_MEETING", "CORPORATE_ACTION"):
                sym_guess = ""
                if ":" in title:
                    sym_guess = title.split(":", 1)[0].strip().upper()
                elif " - " in title:
                    sym_guess = title.split(" - ", 1)[0].strip().upper()
                purpose = summary or title
                date_match = re.search(r"(\d{2}-[A-Za-z]{3}-\d{4}|\d{2}/\d{2}/\d{4})", f"{title} {summary}")
                event_date = date_match.group(1) if date_match else pub[:10]
                dedup_k = hashlib.sha1(f"{sym_guess}|{event_date}|{purpose[:80]}".encode()).hexdigest()[:16]
                upcoming.append(
                    {
                        "dedup_key": dedup_k,
                        "symbol": sym_guess[:20] or "NSE",
                        "company_name": title.split("|")[0][:80],
                        "event_date": event_date,
                        "purpose": purpose[:240],
                        "source_url": link,
                    }
                )
            else:
                if not title:
                    continue
                filings.append(
                    {
                        "source_type": "NSE_FILING",
                        "source_name": "NSE Official RSS",
                        "title": title,
                        "summary": summary,
                        "pdf_url": pdf_url,
                        "url": link or pdf_url,
                        "published_at": pub,
                    }
                )
    return filings, upcoming


async def fetch_nse_json_announcements() -> list[dict[str, Any]]:
    """Supplement NSE RSS with NSE equities corporate announcements JSON API."""
    items: list[dict[str, Any]] = []
    try:
        async with create_async_client(timeout=12.0) as client:
            cookies = await get_nse_cookies(client)
            resp = await client.get(
                "https://www.nseindia.com/api/corporate-announcements?index=equities",
                headers={
                    **DEFAULT_HEADERS,
                    "Accept": "application/json, text/plain, */*",
                    "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-announcements",
                },
                cookies=cookies,
            )
            if resp.status_code != 200:
                return items
            data = resp.json()
            if not isinstance(data, list):
                return items
            for row in data[:40]:
                sym = (row.get("symbol") or "").strip().upper()
                desc = (row.get("desc") or "").strip()
                att_text = (row.get("attchmntText") or "").strip()
                pdf_url = (row.get("attchmntFile") or "").strip()
                if pdf_url and not pdf_url.startswith("http"):
                    pdf_url = f"https://nsearchives.nseindia.com/corporate/{pdf_url.lstrip('/')}"
                sm_name = (row.get("sm_name") or "").strip()
                dt_raw = row.get("an_dt") or row.get("sort_date") or ""
                title = f"{sym} ({sm_name}): {desc}" if sym else desc
                if not title:
                    continue
                items.append(
                    {
                        "source_type": "NSE_FILING",
                        "source_name": "NSE Corporate API",
                        "title": title,
                        "summary": att_text or desc,
                        "pdf_url": pdf_url,
                        "url": pdf_url or "https://www.nseindia.com/companies-listing/corporate-filings-announcements",
                        "published_at": _parse_iso_dt(dt_raw),
                        "explicit_symbol": sym,
                    }
                )
    except Exception:
        return items
    return items


async def fetch_bse_announcements() -> list[dict[str, Any]]:
    """Fetch live corporate announcements from BSE public API."""
    items: list[dict[str, Any]] = []
    now_ist = datetime.now(IST)
    prev_ist = now_ist - timedelta(days=2)
    params = {
        "strCat": "-1",
        "strPrevDate": prev_ist.strftime("%Y%m%d"),
        "strScrip": "",
        "strSearch": "P",
        "strToDate": now_ist.strftime("%Y%m%d"),
        "strType": "C",
        "subcategory": "-1",
    }
    try:
        async with create_async_client(
            timeout=12.0,
            headers={
                **DEFAULT_HEADERS,
                "Accept": "application/json, text/plain, */*",
                "Referer": "https://www.bseindia.com/",
                "Origin": "https://www.bseindia.com",
            },
        ) as client:
            resp = await client.get(
                "https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w",
                params=params,
            )
            if resp.status_code != 200:
                return items
            payload = resp.json()
            rows = payload.get("Table", []) if isinstance(payload, dict) else []
            for row in rows[:40]:
                comp = (row.get("SLONGNAME") or "").strip()
                head = _clean_html(row.get("HEADLINE") or row.get("NEWSSUB") or "")
                more = _clean_html(row.get("MORE") or "")
                att = (row.get("ATTACHMENTNAME") or "").strip()
                pdf_url = (
                    f"https://www.bseindia.com/xml-data/corpfiling/AttachLive/{att}"
                    if att
                    else ""
                )
                dt_raw = row.get("NEWS_DT") or row.get("DT_TM") or ""
                if not head:
                    continue
                items.append(
                    {
                        "source_type": "BSE_FILING",
                        "source_name": "BSE Corporate API",
                        "title": f"{comp}: {head}" if comp else head,
                        "summary": more or head,
                        "pdf_url": pdf_url,
                        "url": pdf_url or "https://www.bseindia.com/corporates/ann.html",
                        "published_at": _parse_iso_dt(dt_raw),
                    }
                )
    except Exception:
        return items
    return items


async def gather_exchange_filings() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    (nse_rss, upcoming), nse_json, bse_items = await asyncio.gather(
        fetch_nse_rss(),
        fetch_nse_json_announcements(),
        fetch_bse_announcements(),
    )
    combined = nse_json + nse_rss + bse_items
    return combined, upcoming
