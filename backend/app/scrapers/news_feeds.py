from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote_plus

import feedparser
from bs4 import BeautifulSoup

from app.scrapers.http_client import create_async_client

NEWS_RSS_FEEDS = [
    {
        "source_type": "PIB_POLICY",
        "source_name": "PIB Govt Press Releases",
        "url": "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=1",
    },
    {
        "source_type": "PIB_POLICY",
        "source_name": "PIB & India Policy Wire",
        "url": "https://news.google.com/rss/search?q=(PIB+OR+SEBI+OR+RBI+OR+%22Union+Cabinet%22+OR+PLI+scheme)+India+when:3d&hl=en-IN&gl=IN&ceid=IN:en",
    },
    {
        "source_type": "NEWS_WIRE",
        "source_name": "Indian Equities Catalyst Wire",
        "url": "https://news.google.com/rss/search?q=(NSE+OR+BSE)+(order+win+OR+quarterly+results+OR+acquisition+OR+USFDA+OR+capex)+when:2d&hl=en-IN&gl=IN&ceid=IN:en",
    },
    {
        "source_type": "NEWS_WIRE",
        "source_name": "Business Standard Markets",
        "url": "https://www.business-standard.com/rss/markets-106.rss",
    },
    {
        "source_type": "NEWS_WIRE",
        "source_name": "ET Markets",
        "url": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    },
    {
        "source_type": "NEWS_WIRE",
        "source_name": "ET Stocks",
        "url": "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms",
    },
    {
        "source_type": "NEWS_WIRE",
        "source_name": "ET Industry",
        "url": "https://economictimes.indiatimes.com/industry/rssfeeds/13352306.cms",
    },
    {
        "source_type": "NEWS_WIRE",
        "source_name": "Moneycontrol Latest",
        "url": "https://www.moneycontrol.com/rss/latestnews.xml",
    },
    {
        "source_type": "NEWS_WIRE",
        "source_name": "Moneycontrol Buzzing",
        "url": "https://www.moneycontrol.com/rss/buzzingstocks.xml",
    },
    {
        "source_type": "NEWS_WIRE",
        "source_name": "Livemint Markets",
        "url": "https://www.livemint.com/rss/markets",
    },
    {
        "source_type": "NEWS_WIRE",
        "source_name": "Livemint Companies",
        "url": "https://www.livemint.com/rss/companies",
    },
]


def _clean_text(text: str) -> str:
    if not text:
        return ""
    if "<" in text and ">" in text:
        text = BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def _parse_dt(raw: str | None) -> str:
    if not raw:
        return datetime.now(timezone.utc).isoformat()
    try:
        dt = parsedate_to_datetime(raw.strip())
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except Exception:
        return datetime.now(timezone.utc).isoformat()


async def _fetch_single_rss(client: Any, feed: dict[str, str], limit: int = 25) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        resp = await client.get(feed["url"])
        if resp.status_code != 200:
            return items
        parsed = feedparser.parse(resp.text)
        for entry in parsed.entries[:limit]:
            title = _clean_text(getattr(entry, "title", "") or "")
            summary = _clean_text(getattr(entry, "summary", "") or getattr(entry, "description", "") or "")
            link = (getattr(entry, "link", "") or "").strip()
            pub = _parse_dt(getattr(entry, "published", None) or getattr(entry, "updated", None))
            if not title:
                continue
            items.append(
                {
                    "source_type": feed["source_type"],
                    "source_name": feed["source_name"],
                    "title": title,
                    "summary": summary[:800],
                    "pdf_url": "",
                    "url": link,
                    "published_at": pub,
                }
            )
    except Exception:
        return items
    return items


async def gather_news_wires() -> list[dict[str, Any]]:
    async with create_async_client(timeout=10.0) as client:
        batches = await asyncio.gather(
            *[_fetch_single_rss(client, f, limit=20) for f in NEWS_RSS_FEEDS],
            return_exceptions=True,
        )
    all_items: list[dict[str, Any]] = []
    for batch in batches:
        if isinstance(batch, list):
            all_items.extend(batch)
    return all_items


async def fetch_contextual_news(
    company_name: str,
    symbol: str,
    sub_industry: str,
    sector: str,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Fetch targeted company-specific and sector/product/field news via Google News India RSS."""
    clean_comp = re.sub(r"\b(Ltd|Limited|Corp|Corporation|India|Company)\b", "", company_name, flags=re.IGNORECASE).strip()
    q_company = f'"{clean_comp}" OR "{symbol}" (NSE OR BSE OR stock OR order OR results) when:7d'
    q_sector = f'("{sub_industry}" OR "{sector}") India (demand OR policy OR price OR tender OR export OR margin) when:14d'

    url_company = f"https://news.google.com/rss/search?q={quote_plus(q_company)}&hl=en-IN&gl=IN&ceid=IN:en"
    url_sector = f"https://news.google.com/rss/search?q={quote_plus(q_sector)}&hl=en-IN&gl=IN&ceid=IN:en"

    async def _pull(url: str, scope: str) -> list[dict[str, str]]:
        out: list[dict[str, str]] = []
        seen: set[str] = set()
        try:
            async with create_async_client(timeout=8.0) as client:
                resp = await client.get(url)
                if resp.status_code != 200:
                    return out
                parsed = feedparser.parse(resp.text)
                for entry in parsed.entries[:10]:
                    raw_title = _clean_text(getattr(entry, "title", "") or "")
                    source = ""
                    if " - " in raw_title:
                        parts = raw_title.rsplit(" - ", 1)
                        title = parts[0].strip()
                        source = parts[1].strip()
                    else:
                        title = raw_title
                        source = "Google News India"
                    key = title.lower()[:70]
                    if not title or key in seen:
                        continue
                    seen.add(key)
                    out.append(
                        {
                            "title": title,
                            "source": source,
                            "published_at": _parse_dt(getattr(entry, "published", None)),
                            "url": (getattr(entry, "link", "") or "").strip(),
                            "scope": scope,
                        }
                    )
        except Exception:
            return out
        return out

    comp_news, sec_news = await asyncio.gather(
        _pull(url_company, "COMPANY"),
        _pull(url_sector, "SECTOR_PRODUCT"),
    )
    return comp_news, sec_news
