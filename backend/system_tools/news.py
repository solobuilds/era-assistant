from __future__ import annotations

import os
import time
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

import requests


class NewsApiError(RuntimeError):
    pass


@dataclass(frozen=True)
class NewsArticle:
    title: str
    description: Optional[str]
    url: str
    source: Optional[str]
    author: Optional[str]
    published_at: Optional[str]
    image_url: Optional[str]


@dataclass(frozen=True)
class NewsApiResult:
    ok: bool
    endpoint: str
    query: Dict[str, Any]
    articles: List[NewsArticle]
    total_results: Optional[int]
    timestamp: int
    message: str


def _get_api_key(explicit_api_key: Optional[str] = None) -> str:
    """
    Resolve API key from:
      1) explicit argument
      2) environment variable NEWSAPI_KEY
    """
    key = (explicit_api_key or "").strip()
    if key:
        return key

    key = (os.environ.get("NEWSAPI_KEY") or "").strip()
    if not key:
        raise NewsApiError("Missing NewsAPI key. Set environment variable NEWSAPI_KEY.")
    return key


def _base_url() -> str:
    """
    NewsAPI base URL is fixed per your requirement.
    """
    return "https://newsapi.org/v2"


def _headers(api_key: str) -> Dict[str, str]:
    # NewsAPI supports apiKey query param and also X-Api-Key header.
    return {
        "X-Api-Key": api_key,
        "Accept": "application/json",
        "User-Agent": "era_v2/1.0 (newsapi client)",
    }


def _parse_articles(payload: Any) -> List[NewsArticle]:
    """
    NewsAPI schema:
      {
        "status": "ok",
        "totalResults": 123,
        "articles": [
          {
            "source": {"id": "...", "name": "..."},
            "author": "...",
            "title": "...",
            "description": "...",
            "url": "https://...",
            "urlToImage": "https://...",
            "publishedAt": "2026-01-01T00:00:00Z",
            "content": "..."
          }
        ]
      }
    """
    if not isinstance(payload, dict):
        return []

    items = payload.get("articles")
    if not isinstance(items, list):
        return []

    out: List[NewsArticle] = []
    for it in items:
        if not isinstance(it, dict):
            continue

        url = str(it.get("url") or "").strip()
        if not url:
            continue

        title = str(it.get("title") or "Untitled").strip() or "Untitled"
        description = it.get("description")
        description = str(description).strip() if description is not None else None

        source_val = it.get("source")
        source = None
        if isinstance(source_val, dict):
            source = str(source_val.get("name") or "").strip() or None
        elif isinstance(source_val, str):
            source = source_val.strip() or None

        author = it.get("author")
        author = str(author).strip() if author is not None else None

        published_at = it.get("publishedAt")
        published_at = str(published_at).strip() if published_at is not None else None

        image_url = it.get("urlToImage")
        image_url = str(image_url).strip() if image_url is not None else None

        out.append(
            NewsArticle(
                title=title,
                description=description,
                url=url,
                source=source,
                author=author,
                published_at=published_at,
                image_url=image_url,
            )
        )

    return out


def fetch_latest_news(
    *,
    query: Optional[str] = None,
    topic: Optional[str] = None,
    country: Optional[str] = None,
    language: Optional[str] = None,
    limit: int = 10,
    api_key: Optional[str] = None,
    endpoint: str = "top-headlines",
    timeout_s: int = 15,
) -> NewsApiResult:
    """
    Fetch news from NewsAPI.org v2.

    Endpoints supported here:
      - top-headlines  (default)
      - everything

    Parameters mapping:
      - query/topic -> q
      - country -> country (only for top-headlines)
      - language -> language (supported by both; for everything it's optional)
      - limit -> pageSize

    Notes:
      - NewsAPI requires API key (NEWSAPI_KEY).
      - 'top-headlines' is best for "latest news" and supports country.
      - If you want more control (sources, domains, from/to dates), extend this function.
    """
    key = _get_api_key(api_key)
    base = _base_url()

    endpoint_norm = (endpoint or "").strip().lower()
    if endpoint_norm not in ("top-headlines", "everything"):
        raise NewsApiError("endpoint must be 'top-headlines' or 'everything'.")

    q = (query or topic or "").strip() or None
    if not q and endpoint_norm == "everything":
        # NewsAPI 'everything' strongly expects q or other filters; keep it strict.
        raise NewsApiError("For endpoint='everything', provide query/topic (q).")

    limit_i = max(1, min(int(limit), 100))  # NewsAPI pageSize max is 100

    params: Dict[str, Any] = {"pageSize": limit_i}
    if q:
        params["q"] = q

    if language:
        params["language"] = str(language).strip()

    if endpoint_norm == "top-headlines":
        # country is only valid for top-headlines
        if country:
            params["country"] = str(country).strip()

    url = f"{base}/{endpoint_norm}"

    ts = int(time.time())
    try:
        resp = requests.get(
            url,
            headers=_headers(key),
            params=params,
            timeout=float(timeout_s),
        )
    except Exception as e:
        raise NewsApiError(f"NewsAPI request failed: {e}") from e

    # NewsAPI returns JSON even on errors, with:
    # {"status":"error","code":"apiKeyInvalid","message":"..."}
    try:
        payload = resp.json()
    except Exception as e:
        raise NewsApiError(f"NewsAPI returned non-JSON response: {e}") from e

    if resp.status_code >= 400 or (
        isinstance(payload, dict) and payload.get("status") == "error"
    ):
        code = payload.get("code") if isinstance(payload, dict) else None
        msg = payload.get("message") if isinstance(payload, dict) else None
        detail = msg or (resp.text.strip() if resp.text else "No details")
        if code:
            raise NewsApiError(f"NewsAPI error ({code}): {detail}")
        raise NewsApiError(f"NewsAPI error {resp.status_code}: {detail}")

    articles = _parse_articles(payload)

    total_results: Optional[int] = None
    if isinstance(payload, dict) and "totalResults" in payload:
        try:
            total_results = int(payload.get("totalResults"))
        except Exception:
            total_results = None

    return NewsApiResult(
        ok=True,
        endpoint=endpoint_norm,
        query={
            "q": q,
            "country": country if endpoint_norm == "top-headlines" else None,
            "language": language,
            "limit": limit_i,
            "url": url,
            "params": params,
        },
        articles=articles,
        total_results=total_results,
        timestamp=ts,
        message="News fetched.",
    )


def fetch_latest_news_payload(**kwargs: Any) -> Dict[str, Any]:
    """
    JSON-serializable wrapper for Socket.IO responses.
    """
    res = fetch_latest_news(**kwargs)
    d = asdict(res)
    # Ensure articles are dicts
    d["articles"] = [asdict(a) for a in res.articles]
    return d
