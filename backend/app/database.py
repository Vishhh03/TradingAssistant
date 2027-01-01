from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator, Optional

from app.config import DB_PATH, get_env_defaults, mask_secret


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH, timeout=20.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        cur = conn.cursor()
        cur.executescript(
            """
            PRAGMA journal_mode=WAL;

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dedup_key TEXT UNIQUE NOT NULL,
                source_type TEXT NOT NULL,
                source_name TEXT NOT NULL,
                title TEXT NOT NULL,
                summary TEXT DEFAULT '',
                pdf_url TEXT DEFAULT '',
                pdf_excerpt TEXT DEFAULT '',
                url TEXT DEFAULT '',
                first_seen_at TEXT NOT NULL,
                latest_seen_at TEXT NOT NULL,
                duplicate_count INTEGER DEFAULT 1,
                sources_json TEXT DEFAULT '[]',
                matched_symbols_json TEXT DEFAULT '[]',
                sector_tags_json TEXT DEFAULT '[]',
                is_noise INTEGER DEFAULT 0,
                event_category TEXT DEFAULT 'GENERAL',
                extracted_value_cr REAL
            );

            CREATE INDEX IF NOT EXISTS idx_events_seen ON events(first_seen_at DESC);
            CREATE INDEX IF NOT EXISTS idx_events_noise ON events(is_noise);

            CREATE TABLE IF NOT EXISTS signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id INTEGER NOT NULL,
                symbol TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                materiality_pct_rev REAL,
                materiality_pct_mcap REAL,
                materiality_label TEXT DEFAULT 'UNKNOWN',
                priced_in_score INTEGER DEFAULT 0,
                priced_in_label TEXT DEFAULT '',
                intraday_verdict TEXT DEFAULT '',
                intraday_score INTEGER DEFAULT 5,
                swing_verdict TEXT DEFAULT '',
                swing_score INTEGER DEFAULT 5,
                conviction_score INTEGER DEFAULT 5,
                ai_provider TEXT DEFAULT 'quant_fact_engine',
                analysis_json TEXT NOT NULL,
                UNIQUE(event_id, symbol),
                FOREIGN KEY(event_id) REFERENCES events(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_signals_updated ON signals(updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_signals_symbol ON signals(symbol);

            CREATE TABLE IF NOT EXISTS upcoming_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dedup_key TEXT UNIQUE NOT NULL,
                symbol TEXT NOT NULL,
                company_name TEXT DEFAULT '',
                event_date TEXT NOT NULL,
                purpose TEXT NOT NULL,
                source_url TEXT DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS watchlist (
                symbol TEXT PRIMARY KEY,
                added_at TEXT NOT NULL,
                notes TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS pdf_cache (
                pdf_url TEXT PRIMARY KEY,
                extracted_text TEXT DEFAULT '',
                fetched_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )

        # Pre-seed a diverse starter watchlist only when empty
        count = cur.execute("SELECT COUNT(*) FROM watchlist").fetchone()[0]
        if count == 0:
            now = utc_now_iso()
            starter = [
                ("HAL", now, "Defence & Aerospace leader"),
                ("BEL", now, "Defence electronics order-win tracker"),
                ("TATAPOWER", now, "Power & solar proxy"),
                ("TRENT", now, "High-growth retail"),
                ("TCS", now, "IT & USD/INR bellwether"),
                ("INDIGO", now, "Aviation & Brent crude inverse proxy"),
            ]
            cur.executemany(
                "INSERT OR IGNORE INTO watchlist(symbol, added_at, notes) VALUES (?, ?, ?)",
                starter,
            )


def get_runtime_settings() -> dict[str, Any]:
    defaults = get_env_defaults()
    with get_conn() as conn:
        rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
        stored = {r["key"]: r["value"] for r in rows}

    merged = dict(defaults)
    for k, v in stored.items():
        if v is not None:
            merged[k] = v

    try:
        poll_sec = max(30, int(merged.get("poll_interval_sec", "120")))
    except ValueError:
        poll_sec = 120

    gemini_key = merged.get("gemini_api_key", "")
    openai_key = merged.get("openai_api_key", "")
    openai_url = merged.get("openai_base_url", "")
    provider = merged.get("ai_provider", "auto")

    if provider == "quant_only":
        active_label = "Quant Fact Engine (Deterministic)"
    elif provider == "gemini" and gemini_key:
        active_label = "Gemini 4 Hydrogen + Quant Engine"
    elif provider == "openai_compatible" and (openai_key or openai_url):
        active_label = f"OpenAI-Compatible ({merged.get('openai_model', 'gpt-4o-mini')})"
    elif gemini_key:
        active_label = "Gemini 4 Hydrogen + Quant Engine"
    elif openai_key or openai_url:
        active_label = f"OpenAI-Compatible ({merged.get('openai_model', 'gpt-4o-mini')})"
    else:
        active_label = "Quant Fact Engine (Zero-Key)"

    return {
        "ai_provider": provider,
        "gemini_api_key": gemini_key,
        "gemini_configured": bool(gemini_key),
        "gemini_key_masked": mask_secret(gemini_key),
        "openai_base_url": openai_url,
        "openai_api_key": openai_key,
        "openai_configured": bool(openai_key or openai_url),
        "openai_model": merged.get("openai_model", "gpt-4o-mini"),
        "poll_interval_sec": poll_sec,
        "active_engine_label": active_label,
    }


def save_runtime_settings(updates: dict[str, Any]) -> dict[str, Any]:
    with get_conn() as conn:
        for k, v in updates.items():
            if v is None:
                continue
            conn.execute(
                "INSERT INTO app_settings(key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (k, str(v).strip()),
            )
    return get_runtime_settings()


def upsert_event(event_data: dict[str, Any]) -> tuple[int, bool]:
    """Insert or merge a deduplicated event. Returns (event_id, is_new)."""
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT * FROM events WHERE dedup_key = ?", (event_data["dedup_key"],)
        ).fetchone()
        if existing:
            sources = json.loads(existing["sources_json"] or "[]")
            for s in event_data.get("sources", []):
                if s not in sources:
                    sources.append(s)
            symbols = json.loads(existing["matched_symbols_json"] or "[]")
            for sym in event_data.get("matched_symbols", []):
                if sym not in symbols:
                    symbols.append(sym)
            sectors = json.loads(existing["sector_tags_json"] or "[]")
            for sec in event_data.get("sector_tags", []):
                if sec not in sectors:
                    sectors.append(sec)

            pdf_url = existing["pdf_url"] or event_data.get("pdf_url", "")
            pdf_excerpt = existing["pdf_excerpt"] or event_data.get("pdf_excerpt", "")
            extracted_val = existing["extracted_value_cr"] or event_data.get("extracted_value_cr")
            summary = existing["summary"] if len(existing["summary"] or "") >= len(event_data.get("summary", "")) else event_data.get("summary", "")

            conn.execute(
                """
                UPDATE events SET
                    latest_seen_at = ?,
                    duplicate_count = duplicate_count + 1,
                    sources_json = ?,
                    matched_symbols_json = ?,
                    sector_tags_json = ?,
                    pdf_url = ?,
                    pdf_excerpt = ?,
                    extracted_value_cr = ?,
                    summary = ?
                WHERE id = ?
                """,
                (
                    event_data["latest_seen_at"],
                    json.dumps(sources),
                    json.dumps(symbols),
                    json.dumps(sectors),
                    pdf_url,
                    pdf_excerpt,
                    extracted_val,
                    summary,
                    existing["id"],
                ),
            )
            return int(existing["id"]), False

        cur = conn.execute(
            """
            INSERT INTO events (
                dedup_key, source_type, source_name, title, summary, pdf_url, pdf_excerpt,
                url, first_seen_at, latest_seen_at, duplicate_count, sources_json,
                matched_symbols_json, sector_tags_json, is_noise, event_category, extracted_value_cr
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_data["dedup_key"],
                event_data["source_type"],
                event_data["source_name"],
                event_data["title"],
                event_data.get("summary", ""),
                event_data.get("pdf_url", ""),
                event_data.get("pdf_excerpt", ""),
                event_data.get("url", ""),
                event_data["first_seen_at"],
                event_data["latest_seen_at"],
                int(event_data.get("duplicate_count", 1)),
                json.dumps(event_data.get("sources", [event_data["source_name"]])),
                json.dumps(event_data.get("matched_symbols", [])),
                json.dumps(event_data.get("sector_tags", [])),
                1 if event_data.get("is_noise") else 0,
                event_data.get("event_category", "GENERAL"),
                event_data.get("extracted_value_cr"),
            ),
        )
        return int(cur.lastrowid), True


def get_recent_non_noise_events(limit: int = 120) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM events WHERE is_noise = 0 ORDER BY first_seen_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [_row_to_event(r) for r in rows]


def get_events_for_symbol(symbol: str, limit: int = 15) -> list[dict[str, Any]]:
    sym = symbol.upper().strip()
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT * FROM events
            WHERE is_noise = 0 AND matched_symbols_json LIKE ?
            ORDER BY first_seen_at DESC
            LIMIT ?
            """,
            (f'%"{sym}"%', limit),
        ).fetchall()
    return [_row_to_event(r) for r in rows]


def _row_to_event(r: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": r["id"],
        "dedup_key": r["dedup_key"],
        "source_type": r["source_type"],
        "source_name": r["source_name"],
        "title": r["title"],
        "summary": r["summary"] or "",
        "pdf_url": r["pdf_url"] or "",
        "pdf_excerpt": r["pdf_excerpt"] or "",
        "url": r["url"] or "",
        "first_seen_at": r["first_seen_at"],
        "latest_seen_at": r["latest_seen_at"],
        "duplicate_count": r["duplicate_count"] or 1,
        "sources": json.loads(r["sources_json"] or "[]"),
        "matched_symbols": json.loads(r["matched_symbols_json"] or "[]"),
        "sector_tags": json.loads(r["sector_tags_json"] or "[]"),
        "is_noise": bool(r["is_noise"]),
        "event_category": r["event_category"] or "GENERAL",
        "extracted_value_cr": r["extracted_value_cr"],
    }


def upsert_signal(signal_row: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO signals (
                event_id, symbol, created_at, updated_at,
                materiality_pct_rev, materiality_pct_mcap, materiality_label,
                priced_in_score, priced_in_label,
                intraday_verdict, intraday_score,
                swing_verdict, swing_score,
                conviction_score, ai_provider, analysis_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(event_id, symbol) DO UPDATE SET
                updated_at=excluded.updated_at,
                materiality_pct_rev=excluded.materiality_pct_rev,
                materiality_pct_mcap=excluded.materiality_pct_mcap,
                materiality_label=excluded.materiality_label,
                priced_in_score=excluded.priced_in_score,
                priced_in_label=excluded.priced_in_label,
                intraday_verdict=excluded.intraday_verdict,
                intraday_score=excluded.intraday_score,
                swing_verdict=excluded.swing_verdict,
                swing_score=excluded.swing_score,
                conviction_score=excluded.conviction_score,
                ai_provider=excluded.ai_provider,
                analysis_json=excluded.analysis_json
            """,
            (
                signal_row["event_id"],
                signal_row["symbol"],
                signal_row["created_at"],
                signal_row["updated_at"],
                signal_row.get("materiality_pct_rev"),
                signal_row.get("materiality_pct_mcap"),
                signal_row.get("materiality_label", "UNKNOWN"),
                signal_row.get("priced_in_score", 0),
                signal_row.get("priced_in_label", ""),
                signal_row.get("intraday_verdict", ""),
                signal_row.get("intraday_score", 5),
                signal_row.get("swing_verdict", ""),
                signal_row.get("swing_score", 5),
                signal_row.get("conviction_score", 5),
                signal_row.get("ai_provider", "quant_fact_engine"),
                signal_row["analysis_json"],
            ),
        )


def signal_exists(event_id: int, symbol: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM signals WHERE event_id = ? AND symbol = ?",
            (event_id, symbol),
        ).fetchone()
    return row is not None


def fetch_signals(limit: int = 80) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT s.*, e.first_seen_at, e.is_noise
            FROM signals s
            JOIN events e ON s.event_id = e.id
            WHERE e.is_noise = 0
            ORDER BY e.first_seen_at DESC, s.conviction_score DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [json.loads(r["analysis_json"]) for r in rows]


def upsert_upcoming_event(item: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO upcoming_events (dedup_key, symbol, company_name, event_date, purpose, source_url, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(dedup_key) DO UPDATE SET
                event_date=excluded.event_date,
                purpose=excluded.purpose,
                source_url=excluded.source_url,
                updated_at=excluded.updated_at
            """,
            (
                item["dedup_key"],
                item["symbol"],
                item.get("company_name", ""),
                item["event_date"],
                item["purpose"],
                item.get("source_url", ""),
                utc_now_iso(),
            ),
        )


def get_upcoming_events(limit: int = 40) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT symbol, company_name, event_date, purpose, source_url FROM upcoming_events ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_watchlist_rows() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT symbol, added_at, notes FROM watchlist ORDER BY added_at DESC").fetchall()
    return [dict(r) for r in rows]


def get_watchlist_symbols() -> set[str]:
    return {r["symbol"] for r in get_watchlist_rows()}


def add_watchlist_symbol(symbol: str, notes: str = "") -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO watchlist(symbol, added_at, notes) VALUES (?, ?, ?) "
            "ON CONFLICT(symbol) DO UPDATE SET notes=excluded.notes",
            (symbol.upper().strip(), utc_now_iso(), notes),
        )


def remove_watchlist_symbol(symbol: str) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM watchlist WHERE symbol = ?", (symbol.upper().strip(),))


def get_cached_pdf_text(pdf_url: str) -> Optional[str]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT extracted_text FROM pdf_cache WHERE pdf_url = ?", (pdf_url,)
        ).fetchone()
    return row["extracted_text"] if row else None


def save_cached_pdf_text(pdf_url: str, text: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO pdf_cache(pdf_url, extracted_text, fetched_at) VALUES (?, ?, ?) "
            "ON CONFLICT(pdf_url) DO UPDATE SET extracted_text=excluded.extracted_text, fetched_at=excluded.fetched_at",
            (pdf_url, text, utc_now_iso()),
        )


def get_db_counts() -> dict[str, int]:
    with get_conn() as conn:
        events_total = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        events_clean = conn.execute("SELECT COUNT(*) FROM events WHERE is_noise = 0").fetchone()[0]
        signals_total = conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0]
        upcoming_total = conn.execute("SELECT COUNT(*) FROM upcoming_events").fetchone()[0]
    return {
        "events_total": events_total,
        "events_clean": events_clean,
        "signals_total": signals_total,
        "upcoming_total": upcoming_total,
    }
