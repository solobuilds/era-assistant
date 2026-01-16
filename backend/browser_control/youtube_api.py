"""
YouTube Data API (v3) helper for ERA Jarvis.

Purpose
-------
Resolve a natural-language query into an exact YouTube "watch" URL (fast),
so browser automation can simply open:
  https://www.youtube.com/watch?v=<videoId>

Requirements
------------
- Set environment variable: YOUTUBE_API_KEY
  (e.g., in your .env)

Notes
-----
- This module does not "play" video itself. It only resolves/searches via API.
- Playback is done by your browser controller (Playwright) by navigating to the watch URL.
- This uses `requests` (already in your requirements.txt).
- We load dotenv here (best-effort) so YOUTUBE_API_KEY works even if the caller
  forgot to call load_dotenv() earlier.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode

import requests
from dotenv import load_dotenv

# Best-effort: load .env so YOUTUBE_API_KEY is available.
# If the app already called load_dotenv(), this is a no-op.
load_dotenv()


class YouTubeAPIError(RuntimeError):
    pass


@dataclass(frozen=True)
class YouTubeVideo:
    video_id: str
    title: str
    channel_title: Optional[str] = None
    published_at: Optional[str] = None

    @property
    def watch_url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.video_id}"


YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
DEFAULT_TIMEOUT_S = 15


def _api_key() -> str:
    key = (os.getenv("YOUTUBE_API_KEY") or "").strip()
    if not key:
        raise YouTubeAPIError(
            "Missing YOUTUBE_API_KEY in environment. "
            "Set YOUTUBE_API_KEY in your .env (and ensure dotenv is loaded)."
        )
    return key


def _get(
    path: str,
    params: Dict[str, Any],
    *,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    session: Optional[requests.Session] = None,
) -> Dict[str, Any]:
    url = f"{YOUTUBE_API_BASE}/{path.lstrip('/')}"
    params = dict(params)
    params["key"] = _api_key()

    s = session or requests
    try:
        resp = s.get(url, params=params, timeout=timeout_s)
    except Exception as e:
        raise YouTubeAPIError(f"YouTube API request failed: {e}") from e

    if resp.status_code != 200:
        # Try to parse JSON error payload
        try:
            payload = resp.json()
        except Exception:
            payload = {"raw": resp.text[:2000]}
        raise YouTubeAPIError(f"YouTube API error {resp.status_code}: {payload}")

    try:
        return resp.json()
    except Exception as e:
        raise YouTubeAPIError(f"Failed to decode YouTube API JSON: {e}") from e


def search_videos(
    query: str,
    *,
    max_results: int = 5,
    region_code: str = "IN",
    relevance_language: str = "en",
    safe_search: str = "moderate",
    timeout_s: int = DEFAULT_TIMEOUT_S,
    session: Optional[requests.Session] = None,
) -> List[YouTubeVideo]:
    """
    Search YouTube videos using Data API v3 "search" endpoint.

    Returns a list of YouTubeVideo (video_id + title + channel + published_at).
    """
    q = (query or "").strip()
    if not q:
        raise YouTubeAPIError("search_videos requires a non-empty query.")

    max_results = max(1, min(int(max_results or 5), 25))

    payload = _get(
        "search",
        params={
            "part": "snippet",
            "q": q,
            "type": "video",
            "maxResults": max_results,
            "regionCode": region_code,
            "relevanceLanguage": relevance_language,
            "safeSearch": safe_search,
        },
        timeout_s=timeout_s,
        session=session,
    )

    items = payload.get("items") or []
    out: List[YouTubeVideo] = []
    for it in items:
        id_part = it.get("id") or {}
        snippet = it.get("snippet") or {}
        vid = (id_part.get("videoId") or "").strip()
        title = (snippet.get("title") or "").strip()
        if not vid or not title:
            continue
        out.append(
            YouTubeVideo(
                video_id=vid,
                title=title,
                channel_title=(snippet.get("channelTitle") or None),
                published_at=(snippet.get("publishedAt") or None),
            )
        )
    return out


def resolve_watch_url(
    query_or_url: str,
    *,
    max_results: int = 5,
    region_code: str = "IN",
    relevance_language: str = "en",
    safe_search: str = "moderate",
    timeout_s: int = DEFAULT_TIMEOUT_S,
    session: Optional[requests.Session] = None,
) -> Tuple[str, Optional[YouTubeVideo], List[YouTubeVideo]]:
    """
    Resolve a user input into a YouTube watch URL.

    If input already looks like a YouTube watch URL, return it immediately.

    Returns:
      (watch_url, chosen_video_or_none, candidates_list)

    - watch_url: the URL to open in Chrome
    - chosen_video_or_none: populated when resolved via API
    - candidates_list: list of search candidates (for optional UI/logging)
    """
    s = (query_or_url or "").strip()
    if not s:
        raise YouTubeAPIError("resolve_watch_url requires a non-empty input.")

    # If already a YouTube URL, normalize to watch url if possible, else return as-is.
    lower = s.lower()
    if "youtube.com/" in lower or "youtu.be/" in lower:
        # Basic normalization for youtu.be/<id>
        if "youtu.be/" in lower:
            # extract last path segment
            vid = s.split("youtu.be/")[-1].split("?")[0].split("#")[0].strip("/")
            if vid:
                return (f"https://www.youtube.com/watch?v={vid}", None, [])
        # Already a youtube.com URL
        return (s, None, [])

    # Otherwise treat as a search query
    candidates = search_videos(
        s,
        max_results=max_results,
        region_code=region_code,
        relevance_language=relevance_language,
        safe_search=safe_search,
        timeout_s=timeout_s,
        session=session,
    )
    if not candidates:
        raise YouTubeAPIError(f"No YouTube results found for query: {s}")

    chosen = candidates[0]
    return (chosen.watch_url, chosen, candidates)


def build_search_url(query: str) -> str:
    """
    Convenience helper: build a YouTube search URL for the web UI.
    Useful fallback if API fails.
    """
    q = (query or "").strip()
    if not q:
        raise YouTubeAPIError("build_search_url requires a non-empty query.")
    return f"https://www.youtube.com/results?{urlencode({'search_query': q})}"


def health_check(*, timeout_s: int = DEFAULT_TIMEOUT_S) -> Dict[str, Any]:
    """
    Quick sanity check that API key works by performing a tiny search.
    """
    t0 = time.time()
    vids = search_videos("test", max_results=1, timeout_s=timeout_s)
    return {
        "ok": True,
        "latency_ms": int((time.time() - t0) * 1000),
        "sample": vids[0].watch_url if vids else None,
    }
