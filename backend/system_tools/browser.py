from __future__ import annotations

import os
import re
import subprocess
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional
from urllib.parse import quote_plus


class BrowserOpenError(RuntimeError):
    pass


@dataclass(frozen=True)
class OpenResult:
    ok: bool
    target: str
    message: str


_URL_RE = re.compile(r"^https?://", re.IGNORECASE)


def _require_windows() -> None:
    if os.name != "nt":
        raise BrowserOpenError("This feature is only supported on Windows 10/11.")


def _normalize_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        raise BrowserOpenError("URL is required.")
    # Allow users to say "google.com" and still open it.
    if not _URL_RE.match(url):
        url = "https://" + url
    return url


def open_url_default_browser(url: str, new_tab: bool = True) -> OpenResult:
    """
    Open a URL in the user's default browser.
    """
    _require_windows()
    u = _normalize_url(url)
    try:
        opened = webbrowser.open(u, new=2 if new_tab else 0, autoraise=True)
    except Exception as e:
        raise BrowserOpenError(f"Failed to open URL: {u}") from e

    if not opened:
        # webbrowser.open can return False without raising
        raise BrowserOpenError(f"Default browser refused to open URL: {u}")
    return OpenResult(True, u, "Opened in default browser.")


def open_in_chrome(
    url: str, profile_dir: Optional[str] = None, new_window: bool = False
) -> OpenResult:
    """
    Open a URL specifically in Google Chrome.

    Notes:
    - This uses the 'start chrome ...' strategy so it works when Chrome is installed normally.
    - profile_dir can be used to point at a specific Chrome user data directory.
      Example: profile_dir=r\"C:\\Users\\<you>\\AppData\\Local\\Google\\Chrome\\User Data\"
    """
    _require_windows()
    u = _normalize_url(url)

    args = ["cmd", "/c", "start", "", "chrome"]
    if new_window:
        args.append("--new-window")
    if profile_dir:
        args.append(f'--user-data-dir="{profile_dir}"')
    args.append(u)

    try:
        cp = subprocess.run(args, capture_output=True, text=True, check=False)
    except Exception as e:
        raise BrowserOpenError("Failed to launch Chrome.") from e

    # start returns 0 even if chrome fails to open; keep it permissive but provide output
    if cp.returncode != 0:
        msg = (
            cp.stderr or cp.stdout or ""
        ).strip() or f"Chrome launch failed (code {cp.returncode})"
        raise BrowserOpenError(msg)

    return OpenResult(True, u, "Opened in Chrome.")


def open_file_explorer(path: str) -> OpenResult:
    """
    Open Windows File Explorer at the given path.
    """
    _require_windows()

    p = (path or "").strip()
    if not p:
        raise BrowserOpenError("Path is required.")
    p = str(Path(p).expanduser())

    try:
        # explorer accepts both folders and files; for files it selects them in parent folder.
        subprocess.run(["explorer", p], check=False)
    except Exception as e:
        raise BrowserOpenError(f"Failed to open Explorer at: {p}") from e

    return OpenResult(True, p, "Opened in File Explorer.")


def open_app_by_shell(app: str) -> OpenResult:
    """
    Open an application using Windows shell (best-effort).
    Examples:
      - 'calc'
      - 'notepad'
      - 'ms-settings:'
      - 'msedge'
      - full path to exe
    """
    _require_windows()
    a = (app or "").strip()
    if not a:
        raise BrowserOpenError("App identifier is required.")

    try:
        # Use cmd/start to let Windows resolve app paths and URI schemes.
        cp = subprocess.run(
            ["cmd", "/c", "start", "", a], capture_output=True, text=True, check=False
        )
    except Exception as e:
        raise BrowserOpenError(f"Failed to open app: {a}") from e

    if cp.returncode != 0:
        msg = (
            cp.stderr or cp.stdout or ""
        ).strip() or f"Failed to open app (code {cp.returncode})"
        raise BrowserOpenError(msg)

    return OpenResult(True, a, "Opened application (shell).")


# ---- Common web destinations / shortcuts ----

COMMON_LINKS: Dict[str, str] = {
    # Social / accounts
    "github": "https://github.com/",
    "linkedin": "https://www.linkedin.com/",
    "x": "https://x.com/",
    "twitter": "https://x.com/",
    "instagram": "https://www.instagram.com/",
    "facebook": "https://www.facebook.com/",
    "reddit": "https://www.reddit.com/",
    "youtube": "https://www.youtube.com/",
    "spotify": "https://open.spotify.com/",
    # Productivity / presentation tools
    "canva": "https://www.canva.com/",
    "google_slides": "https://slides.google.com/",
    "slides": "https://slides.google.com/",
    "docs": "https://docs.google.com/",
    "sheets": "https://sheets.google.com/",
    "drive": "https://drive.google.com/",
    # Mail
    "gmail": "https://mail.google.com/",
    # Misc
    "google": "https://www.google.com/",
}


def open_common_destination(name: str, prefer_chrome: bool = True) -> OpenResult:
    """
    Open a common destination by a friendly key (e.g., 'canva', 'google_slides', 'github').

    prefer_chrome:
      - True: uses Chrome for consistency with your "Gmail via Chrome automation" requirement
      - False: uses default browser
    """
    _require_windows()
    key = (name or "").strip().lower()
    if not key:
        raise BrowserOpenError("Destination name is required.")

    url = COMMON_LINKS.get(key)
    if not url:
        raise BrowserOpenError(
            f"Unknown destination '{name}'. Known: {', '.join(sorted(COMMON_LINKS.keys()))}"
        )

    if prefer_chrome:
        return open_in_chrome(url)
    return open_url_default_browser(url)


def open_gmail_in_chrome() -> OpenResult:
    """
    Convenience wrapper for Gmail.
    """
    return open_in_chrome(COMMON_LINKS["gmail"])


def play_youtube(query_or_url: str) -> OpenResult:
    """
    Play a YouTube song/video:
    - If a URL is provided, open it.
    - Otherwise, search YouTube for the query.
    """
    _require_windows()
    s = (query_or_url or "").strip()
    if not s:
        raise BrowserOpenError("query_or_url is required for YouTube playback.")

    if _URL_RE.match(s):
        return open_in_chrome(s)

    q = quote_plus(s)
    return open_in_chrome(f"https://www.youtube.com/results?search_query={q}")


def play_spotify(query_or_url: str) -> OpenResult:
    """
    Play a Spotify song:
    - If a Spotify URL is provided, open it.
    - Otherwise, search Spotify Web for the query.
    """
    _require_windows()
    s = (query_or_url or "").strip()
    if not s:
        raise BrowserOpenError("query_or_url is required for Spotify playback.")

    if _URL_RE.match(s):
        return open_in_chrome(s)

    q = quote_plus(s)
    return open_in_chrome(f"https://open.spotify.com/search/{q}")
