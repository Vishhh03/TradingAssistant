from __future__ import annotations

import ssl
import time
import httpx
import truststore

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
    "Connection": "keep-alive",
}

_nse_cookie_cache: dict[str, object] = {"cookies": None, "ts": 0.0}

try:
    _SSL_CTX: ssl.SSLContext | bool = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
except Exception:
    _SSL_CTX = True


def create_async_client(timeout: float = 12.0, headers: dict[str, str] | None = None) -> httpx.AsyncClient:
    merged = dict(DEFAULT_HEADERS)
    if headers:
        merged.update(headers)
    return httpx.AsyncClient(
        timeout=httpx.Timeout(timeout),
        headers=merged,
        follow_redirects=True,
        http2=False,
        verify=_SSL_CTX,
    )


async def get_nse_cookies(client: httpx.AsyncClient) -> httpx.Cookies | None:
    now = time.time()
    cached = _nse_cookie_cache.get("cookies")
    ts = float(_nse_cookie_cache.get("ts") or 0.0)
    if cached is not None and (now - ts) < 240.0:
        return cached  # type: ignore[return-value]

    try:
        resp = await client.get(
            "https://www.nseindia.com",
            headers={**DEFAULT_HEADERS, "Referer": "https://www.google.com/"},
        )
        if resp.status_code == 200 and len(resp.cookies) > 0:
            _nse_cookie_cache["cookies"] = resp.cookies
            _nse_cookie_cache["ts"] = now
            return resp.cookies
    except Exception:
        pass
    return None
