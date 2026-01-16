"""
Playwright-based browser control module for ERA Jarvis.

Goals
-----
- Full Chrome control (human-like): tabs, scrolling, clicking, typing, forms, downloads/uploads.
- Natural language -> browser actions (Hindi/Hinglish/English friendly).
- DOM intelligence: semantic detection, visible-only interaction, no hardcoded selectors required.
- Website-to-website: copy/paste, navigate, new tabs, maintain context.
- Read mode: extract visible text / headings, summarize hooks (LLM integration left to caller), TTS hooks (left to caller).
- Memory/context: last site, last copied text, last element refs, last action.
- Safety layer: confirmation required ONLY for payments and deletions.

What this update adds
---------------------
- Common destination expansion (e.g. "youtube kholo" -> https://www.youtube.com/)
- Multi-step command chaining using "and/aur/," (e.g. "youtube kholo and 2 page scroll karo and play 1 video")
- Repeated scroll counts (e.g. "2 page scroll" -> scroll down twice)
- YouTube "play first visible video" behavior on home/results pages
- YouTube Data API (v3) resolution (fast): resolve a query to an exact watch URL and open it in Chrome

Notes
-----
- This module is designed to be called by your orchestrator/agent that already does NL understanding.
  However, it includes a lightweight rule-based command router to get you started quickly.
- For Chrome control we use Playwright (sync API). Ensure:
    pip install playwright
    playwright install
- We NEVER claim elements exist unless we have located them in the live DOM.
- We act only on currently visible elements by default.

YouTube API
-----------
- Requires environment variable: YOUTUBE_API_KEY
- Used ONLY to resolve/search quickly; playback still happens via browser navigation to:
  https://www.youtube.com/watch?v=<videoId>

Clipboard paste
---------------
- Browser clipboard write often fails due to permissions (HTTPS + user gesture restrictions).
- Paste uses in-memory `last_copied_text` (Jarvis memory) and types it into the target field
  instead of relying on OS/browser clipboard permissions.

"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional, Tuple, Union

from playwright.sync_api import (
    Browser,
    BrowserContext,
    Download,
    Page,
    Playwright,
    sync_playwright,
)

from .youtube_api import YouTubeAPIError, resolve_watch_url

# ---- Common destinations / shortcuts (local to this module) ----
# NOTE: This is intentionally duplicated here (similar mapping exists elsewhere in the repo),
# because `browsercontrol.py` should be self-contained and must not rely on imports from
# other modules for basic URL shortcuts.
COMMON_LINKS: Dict[str, str] = {
    # Search
    "google": "https://www.google.com/",
    # Video
    "youtube": "https://www.youtube.com/",
    # Mail
    "gmail": "https://mail.google.com/",
    # Social / misc
    "github": "https://github.com/",
    "linkedin": "https://www.linkedin.com/",
    "x": "https://x.com/",
    "twitter": "https://x.com/",
    "instagram": "https://www.instagram.com/",
    "facebook": "https://www.facebook.com/",
    "reddit": "https://www.reddit.com/",
    "spotify": "https://open.spotify.com/",
    # Productivity
    "docs": "https://docs.google.com/",
    "sheets": "https://sheets.google.com/",
    "drive": "https://drive.google.com/",
}
from playwright.sync_api import (
    Error as PlaywrightError,
)
from playwright.sync_api import (
    TimeoutError as PlaywrightTimeoutError,
)

# -----------------------------
# Exceptions
# -----------------------------


class BrowserControlError(RuntimeError):
    """Base error for browser control module."""


class ElementNotFound(BrowserControlError):
    """Raised when a requested element cannot be found or is not visible."""


class AmbiguousTarget(BrowserControlError):
    """Raised when multiple plausible targets exist and clarification is required."""


class SafetyConfirmationRequired(BrowserControlError):
    """Raised when an action is deemed risky and needs user confirmation."""

    def __init__(self, message: str, pending_plan: Optional["ActionPlan"] = None):
        super().__init__(message)
        self.pending_plan = pending_plan


class BrowserNotStarted(BrowserControlError):
    """Raised when operations are attempted without an active page/context."""


# -----------------------------
# Data Models
# -----------------------------

RiskLevel = Literal["low", "medium", "high"]


@dataclass
class SafetyDecision:
    risk: RiskLevel
    reason: str
    requires_confirmation: bool


@dataclass
class MemoryState:
    # Context awareness
    last_url: Optional[str] = None
    last_title: Optional[str] = None
    last_action: Optional[str] = None

    # Clipboard-like memory (we keep our own too, OS clipboard integration is optional)
    last_copied_text: Optional[str] = None
    last_copied_html: Optional[str] = None

    # Element memory (best-effort: we store a locator hint, not a raw handle)
    last_target_selector: Optional[str] = None
    last_target_text: Optional[str] = None

    # Tab memory
    last_active_tab_index: int = 0
    last_opened_tabs: List[str] = field(default_factory=list)

    # Form memory
    last_filled_fields: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "last_url": self.last_url,
            "last_title": self.last_title,
            "last_action": self.last_action,
            "last_copied_text": self.last_copied_text,
            "last_copied_html": self.last_copied_html,
            "last_target_selector": self.last_target_selector,
            "last_target_text": self.last_target_text,
            "last_active_tab_index": self.last_active_tab_index,
            "last_opened_tabs": list(self.last_opened_tabs),
            "last_filled_fields": dict(self.last_filled_fields),
        }


@dataclass
class BrowserControllerConfig:
    # Launch / attach
    headless: bool = False
    slow_mo_ms: int = 0

    # Use persistent context for more "human-like" continuity (cookies, sessions)
    # If set, Playwright uses a persistent user data dir.
    user_data_dir: Optional[str] = None

    # If you want to attach to an already-running Chrome instance via CDP:
    # - Start Chrome with: chrome.exe --remote-debugging-port=9222 --user-data-dir="..."
    # - Then set attach_cdp_url="http://127.0.0.1:9222"
    attach_cdp_url: Optional[str] = None

    # Default viewport; keep None to let Chrome decide (more human-like)
    viewport: Optional[Dict[str, int]] = None

    # Timeouts
    default_timeout_ms: int = 15_000
    navigation_timeout_ms: int = 30_000

    # Downloads
    accept_downloads: bool = True
    downloads_path: Optional[str] = None  # if None, Playwright default

    # Locale / user agent
    locale: Optional[str] = "en-US"
    user_agent: Optional[str] = None

    # Safety keywords/patterns
    # Confirmation is required ONLY for:
    # - Payments / checkout flows
    # - Deletions / destructive removals
    #
    # Keep this list tight to avoid excessive confirmations.
    risky_text_patterns: Tuple[str, ...] = (
        # Payments / purchase
        r"\bpay\b",
        r"\bpayment\b",
        r"\bcheckout\b",
        r"\bplace order\b",
        r"\border\b",
        r"\bbuy now\b",
        r"\bpurchase\b",
        r"\bsubscribe\b",
        r"\bpricing\b",
        r"\bproceed to pay\b",
        r"\bconfirm payment\b",
        r"\bcomplete purchase\b",
        r"\bcard\b",
        r"\bupi\b",
        r"\bnetbanking\b",
        r"\bbank\b",
        r"\bwallet\b",
        r"\brazorpay\b",
        r"\bpaytm\b",
        r"\bphonepe\b",
        r"\bgpay\b",
        r"\bgoogle pay\b",
        # Deletions / destructive
        r"\bdelete\b",
        r"\bremove\b",
        r"\btrash\b",
        r"\bdiscard\b",
        r"\berase\b",
        r"\bclear\b",
        r"\bpermanently\b",
    )


@dataclass
class ElementCandidate:
    # Minimal representation of an element we can act on
    selector: str
    role: str
    name: str
    text: str
    tag: str
    score: float
    bbox: Optional[Dict[str, float]] = None

    def short(self) -> str:
        n = (self.name or "").strip()
        t = (self.text or "").strip()
        label = n if n else (t[:60] + ("…" if len(t) > 60 else ""))
        return f"{self.role}/{self.tag}: {label} (score={self.score:.2f})"


ActionType = Literal[
    "navigate",
    "open_new_tab",
    "close_tab",
    "switch_tab",
    "scroll",
    "scroll_pages",
    "click",
    "type",
    "fill_form",
    "select_dropdown",
    "copy_text",
    "paste_text",
    "read_page",
    "summarize_page",
    "highlight_points",
    "google_search",
    "play_youtube_first_video",
    "play_youtube_by_query",
    "download",
    "upload_file",
    "go_back",
    "go_forward",
    "refresh",
]


@dataclass
class Action:
    type: ActionType
    args: Dict[str, Any] = field(default_factory=dict)
    safety: Optional[SafetyDecision] = None


@dataclass
class ActionPlan:
    # A plan is a sequence of actions derived from a single user command.
    original_command: str
    actions: List[Action] = field(default_factory=list)
    needs_confirmation: bool = False
    confirmation_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "original_command": self.original_command,
            "actions": [
                {
                    "type": a.type,
                    "args": a.args,
                    "safety": None
                    if not a.safety
                    else {
                        "risk": a.safety.risk,
                        "reason": a.safety.reason,
                        "requires_confirmation": a.safety.requires_confirmation,
                    },
                }
                for a in self.actions
            ],
            "needs_confirmation": self.needs_confirmation,
            "confirmation_reason": self.confirmation_reason,
        }


# -----------------------------
# Helpers: Lightweight NL parsing
# -----------------------------

_URL_RE = re.compile(r"(https?://[^\s]+)", re.IGNORECASE)
_DOMAIN_RE = re.compile(r"\b([a-z0-9-]+\.)+[a-z]{2,}\b", re.IGNORECASE)

# Hindi/Hinglish verbs and phrases
_SCROLL_DOWN_RE = re.compile(r"\b(scroll|neeche|niche|down)\b", re.IGNORECASE)
_SCROLL_UP_RE = re.compile(r"\b(upar|up|scroll up)\b", re.IGNORECASE)
_NEW_TAB_RE = re.compile(
    r"\b(new tab|dusri|doosri|another tab|naya tab)\b", re.IGNORECASE
)
_CLOSE_TAB_RE = re.compile(r"\b(close tab|tab band|band karo)\b", re.IGNORECASE)
_SWITCH_TAB_RE = re.compile(
    r"\b(switch|tab badlo|tab change|dusra tab)\b", re.IGNORECASE
)
_CLICK_RE = re.compile(r"\b(click|dabao|press|open this|ispe)\b", re.IGNORECASE)
_TYPE_RE = re.compile(r"\b(type|likho|fill|bhar do|enter)\b", re.IGNORECASE)
_COPY_RE = re.compile(r"\b(copy|copy karo|utaro)\b", re.IGNORECASE)
_PASTE_RE = re.compile(r"\b(paste|chipkao|paste karo)\b", re.IGNORECASE)
_READ_RE = re.compile(r"\b(read|padho|padh do|read karo)\b", re.IGNORECASE)
_SUMMARY_RE = re.compile(
    r"\b(summary|summarize|short summary|saransh|summary batao)\b", re.IGNORECASE
)
_BACK_RE = re.compile(r"\b(back|peeche|pichhe)\b", re.IGNORECASE)
_FORWARD_RE = re.compile(r"\b(forward|aage)\b", re.IGNORECASE)
_REFRESH_RE = re.compile(r"\b(refresh|reload)\b", re.IGNORECASE)
_SEARCH_RE = re.compile(r"\b(search|google pe|google par)\b", re.IGNORECASE)
_UPLOAD_RE = re.compile(r"\b(upload|attach|choose file)\b", re.IGNORECASE)
_DOWNLOAD_RE = re.compile(r"\b(download|save file)\b", re.IGNORECASE)


def _extract_urlish(text: str) -> Optional[str]:
    if not text:
        return None
    m = _URL_RE.search(text)
    if m:
        return m.group(1)
    # Allow "google.com" style
    m2 = _DOMAIN_RE.search(text)
    if m2:
        dom = m2.group(0)
        if not dom.lower().startswith(("http://", "https://")):
            return "https://" + dom
        return dom
    return None


def _looks_like_open_command(cmd: str) -> bool:
    """
    Detect navigation intent like:
      - 'google.com kholo'
      - 'open amazon'
      - 'visit flipkart.com'
      - 'dusri website kholo'
    """
    c = (cmd or "").strip().lower()
    if not c:
        return False
    return bool(
        re.search(r"\b(open|kholo|khol do|visit|go to|navigate)\b", c, re.IGNORECASE)
    )


def _extract_google_query(cmd: str) -> Optional[str]:
    """
    Extract query for commands like:
      - 'google pe flying dark day search karo'
      - 'search iphone 15'
      - 'google par iphone 15'
    """
    c = (cmd or "").strip()
    if not c:
        return None

    # quoted query has highest priority
    m = re.search(r"['\"]([^'\"]+)['\"]", c)
    if m:
        return m.group(1).strip() or None

    # Remove obvious filler words and keep the rest as query
    c2 = re.sub(r"\bgoogle\b", "", c, flags=re.IGNORECASE)
    c2 = re.sub(r"\b(pe|par)\b", "", c2, flags=re.IGNORECASE)
    c2 = re.sub(r"\b(search|dhoondo|dhundo|find)\b", "", c2, flags=re.IGNORECASE)
    c2 = re.sub(r"\b(karo|kar do|karna|please)\b", "", c2, flags=re.IGNORECASE)
    c2 = c2.strip()

    # If user wrote a URL, that's not a query
    if _extract_urlish(c2):
        return None

    # remove leading noise like "me" "mein" "in"
    c2 = re.sub(r"^\b(me|mein|in)\b", "", c2, flags=re.IGNORECASE).strip()

    # If still too short, ignore
    return c2 or None


def _clean_command(text: str) -> str:
    return (text or "").strip()


def _split_steps(command: str) -> List[str]:
    """
    Split a single user command into multiple steps using natural connectors.
    Examples:
      - "youtube kholo and 2 page scroll karo and play 1 video"
      - "youtube kholo, neeche scroll karo, phir pehla video chalao"
    """
    c = (command or "").strip()
    if not c:
        return []
    # normalize separators
    c = re.sub(r"\b(phir|fir|then|after that)\b", " and ", c, flags=re.IGNORECASE)
    c = re.sub(r"\b(aur|and)\b", " and ", c, flags=re.IGNORECASE)
    c = c.replace(";", " and ").replace(",", " and ")
    parts = [p.strip() for p in c.split(" and ") if p.strip()]
    return parts


def _parse_int_from_text(text: str) -> Optional[int]:
    m = re.search(r"\b(\d+)\b", text or "")
    if not m:
        return None
    try:
        return int(m.group(1))
    except Exception:
        return None


def _extract_common_destination_key(cmd: str) -> Optional[str]:
    """
    Detect common destinations by keyword (Hindi/Hinglish/English).
    Returns a key in COMMON_LINKS or None.
    """
    c = (cmd or "").strip().lower()
    if not c:
        return None
    # quick direct hits
    for k in COMMON_LINKS.keys():
        if re.search(rf"\b{re.escape(k)}\b", c, re.IGNORECASE):
            return k
    # aliases
    if re.search(r"\byou\s*tube\b", c, re.IGNORECASE):
        return "youtube"
    if re.search(r"\bgmail\b", c, re.IGNORECASE):
        return "gmail"
    if re.search(r"\bgoogle\b", c, re.IGNORECASE):
        return "google"
    return None


def _looks_like_play_first_video(cmd: str) -> bool:
    """
    Detect intent like:
      - "play 1 video"
      - "pehla video chalao"
      - "first video play karo"
    """
    c = (cmd or "").strip().lower()
    if not c:
        return False
    if re.search(r"\b(first|pehla|1st)\b", c, re.IGNORECASE) and re.search(
        r"\b(video|gaana|song)\b", c, re.IGNORECASE
    ):
        return True
    if re.search(r"\bplay\b", c, re.IGNORECASE) and re.search(
        r"\bvideo\b", c, re.IGNORECASE
    ):
        # default to first video if user didn't specify which
        return True
    return False


# -----------------------------
# DOM Intelligence (in-page JS)
# -----------------------------

# We use injected JS snippets to:
# - enumerate visible interactive elements
# - score candidates by semantic signals
# - extract visible text / headings
# - perform safe clicks / highlight
#
# Keeping JS as strings avoids adding more dependencies.

_JS_COLLECT_CANDIDATES = r"""
() => {
  function isVisible(el) {
    if (!el) return false;
    const style = window.getComputedStyle(el);
    if (style.visibility === 'hidden' || style.display === 'none') return false;
    const rect = el.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 2) return false;
    // within viewport at least partially
    const vw = Math.max(document.documentElement.clientWidth, window.innerWidth || 0);
    const vh = Math.max(document.documentElement.clientHeight, window.innerHeight || 0);
    const inViewport = rect.bottom >= 0 && rect.right >= 0 && rect.top <= vh && rect.left <= vw;
    return inViewport;
  }

  function getText(el) {
    if (!el) return '';
    const aria = el.getAttribute('aria-label') || '';
    const alt = el.getAttribute('alt') || '';
    const title = el.getAttribute('title') || '';
    const placeholder = el.getAttribute('placeholder') || '';
    const text = (el.innerText || '').trim();
    const value = (el.value || '').toString().trim();
    const name = (aria || alt || title || placeholder || '').trim();
    return { aria, alt, title, placeholder, text, value, name: name || text };
  }

  function roleOf(el) {
    const tag = (el.tagName || '').toLowerCase();
    const type = (el.getAttribute('type') || '').toLowerCase();
    const role = (el.getAttribute('role') || '').toLowerCase();

    if (role) return role;
    if (tag === 'a') return 'link';
    if (tag === 'button') return 'button';
    if (tag === 'input') {
      if (type === 'submit' || type === 'button' || type === 'reset') return 'button';
      if (type === 'checkbox') return 'checkbox';
      if (type === 'radio') return 'radio';
      if (type === 'file') return 'file';
      return 'textbox';
    }
    if (tag === 'textarea') return 'textbox';
    if (tag === 'select') return 'combobox';
    if (tag === 'option') return 'option';
    return tag || 'element';
  }

  function cssPath(el) {
    // Best-effort selector; not guaranteed unique, but helps for later.
    if (!el || !el.tagName) return '';
    const parts = [];
    let cur = el;
    while (cur && cur.nodeType === 1 && parts.length < 6) {
      let sel = cur.tagName.toLowerCase();
      const id = cur.getAttribute('id');
      if (id && /^[A-Za-z][-A-Za-z0-9_:.]*$/.test(id)) {
        sel += '#' + CSS.escape(id);
        parts.unshift(sel);
        break;
      } else {
        const cls = (cur.getAttribute('class') || '').trim().split(/\s+/).filter(Boolean).slice(0,2);
        if (cls.length) sel += '.' + cls.map(c => CSS.escape(c)).join('.');
        // nth-of-type for stability
        const parent = cur.parentElement;
        if (parent) {
          const same = Array.from(parent.children).filter(c => c.tagName === cur.tagName);
          if (same.length > 1) {
            const idx = same.indexOf(cur) + 1;
            sel += `:nth-of-type(${idx})`;
          }
        }
      }
      parts.unshift(sel);
      cur = cur.parentElement;
    }
    return parts.join(' > ');
  }

  const selectors = [
    'button',
    'a[href]',
    'input',
    'textarea',
    'select',
    '[role="button"]',
    '[role="link"]',
    '[role="textbox"]',
    '[role="tab"]',
    '[contenteditable="true"]'
  ];

  const nodes = Array.from(document.querySelectorAll(selectors.join(',')));

  const seen = new Set();
  const out = [];
  for (const el of nodes) {
    if (!isVisible(el)) continue;

    const rect = el.getBoundingClientRect();
    const tag = (el.tagName || '').toLowerCase();
    const role = roleOf(el);
    const t = getText(el);

    // Skip disabled controls
    if (el.disabled) continue;

    const sel = cssPath(el);
    if (!sel) continue;
    if (seen.has(sel)) continue;
    seen.add(sel);

    out.push({
      selector: sel,
      role,
      tag,
      name: t.name || '',
      text: t.text || '',
      ariaLabel: t.aria || '',
      placeholder: t.placeholder || '',
      value: t.value || '',
      bbox: { x: rect.x, y: rect.y, width: rect.width, height: rect.height }
    });
  }

  return out;
}
"""

_JS_VISIBLE_TEXT = r"""
() => {
  function isVisible(el) {
    if (!el) return false;
    const style = window.getComputedStyle(el);
    if (style.visibility === 'hidden' || style.display === 'none') return false;
    const rect = el.getBoundingClientRect();
    if (rect.width < 2 || rect.height < 2) return false;
    const vw = Math.max(document.documentElement.clientWidth, window.innerWidth || 0);
    const vh = Math.max(document.documentElement.clientHeight, window.innerHeight || 0);
    const inViewport = rect.bottom >= 0 && rect.right >= 0 && rect.top <= vh && rect.left <= vw;
    return inViewport;
  }

  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT);
  const chunks = [];
  let node = walker.currentNode;

  function clean(s) { return (s || '').replace(/\s+/g,' ').trim(); }

  while (node) {
    const tag = (node.tagName || '').toLowerCase();
    if (['script','style','noscript'].includes(tag)) { node = walker.nextNode(); continue; }
    if (!isVisible(node)) { node = walker.nextNode(); continue; }

    // take headings and paragraphs and list items primarily
    if (['h1','h2','h3','h4','h5','h6','p','li','article','section','main'].includes(tag)) {
      const text = clean(node.innerText || '');
      if (text && text.length >= 20) {
        chunks.push({ tag, text: text.slice(0, 2000) });
      }
    }
    node = walker.nextNode();
  }

  // de-duplicate by text hash
  const seen = new Set();
  const uniq = [];
  for (const c of chunks) {
    const h = c.tag + '|' + c.text.slice(0,120);
    if (seen.has(h)) continue;
    seen.add(h);
    uniq.push(c);
  }

  return uniq.slice(0, 80);
}
"""

_JS_HIGHLIGHT_ELEMENTS = r"""
(selectors) => {
  // selectors: string[] css selectors
  const previous = document.querySelectorAll('[data-jarvis-highlight="1"]');
  previous.forEach(el => {
    el.style.outline = '';
    el.style.outlineOffset = '';
    el.removeAttribute('data-jarvis-highlight');
  });

  const results = [];
  for (const sel of selectors || []) {
    try {
      const el = document.querySelector(sel);
      if (!el) continue;
      el.style.outline = '3px solid #ff4d4f';
      el.style.outlineOffset = '2px';
      el.setAttribute('data-jarvis-highlight','1');
      const rect = el.getBoundingClientRect();
      results.push({ selector: sel, bbox: { x: rect.x, y: rect.y, width: rect.width, height: rect.height } });
    } catch (e) {}
  }
  return results;
}
"""

_JS_SCROLL_TO_SELECTOR = r"""
(selector) => {
  const el = document.querySelector(selector);
  if (!el) return false;
  el.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' });
  return true;
}
"""


# -----------------------------
# Browser Controller
# -----------------------------


class BrowserController:
    def __init__(self, config: Optional[BrowserControllerConfig] = None):
        self.config = config or BrowserControllerConfig()
        self._pw: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._ctx: Optional[BrowserContext] = None
        self._page: Optional[Page] = None

        self.memory = MemoryState()
        self._last_download: Optional[Dict[str, Any]] = None

    # ---- Lifecycle ----

    def start(self) -> None:
        """
        Start (or attach to) Chrome and create a context + page.
        """
        if self._pw:
            return

        self._pw = sync_playwright().start()

        if self.config.attach_cdp_url:
            # Attach to existing Chrome instance
            self._browser = self._pw.chromium.connect_over_cdp(
                self.config.attach_cdp_url
            )
            # CDP returns a browser with existing contexts; use first or create new.
            contexts = self._browser.contexts
            if contexts:
                self._ctx = contexts[0]
            else:
                self._ctx = self._browser.new_context(
                    viewport=self.config.viewport,
                    locale=self.config.locale,
                    user_agent=self.config.user_agent,
                    accept_downloads=self.config.accept_downloads,
                )
        else:
            launch_args = [
                "--disable-blink-features=AutomationControlled",
                "--start-maximized",
            ]
            if self.config.user_data_dir:
                # Persistent context is more human-like; it creates its own "browser" object.
                self._ctx = self._pw.chromium.launch_persistent_context(
                    user_data_dir=self.config.user_data_dir,
                    headless=self.config.headless,
                    slow_mo=self.config.slow_mo_ms,
                    viewport=self.config.viewport,
                    locale=self.config.locale,
                    user_agent=self.config.user_agent,
                    accept_downloads=self.config.accept_downloads,
                    downloads_path=self.config.downloads_path,
                    args=launch_args,
                )
                self._browser = None
            else:
                self._browser = self._pw.chromium.launch(
                    headless=self.config.headless,
                    slow_mo=self.config.slow_mo_ms,
                    args=launch_args,
                )
                self._ctx = self._browser.new_context(
                    viewport=self.config.viewport,
                    locale=self.config.locale,
                    user_agent=self.config.user_agent,
                    accept_downloads=self.config.accept_downloads,
                )
                if self.config.downloads_path:
                    # There is no context-level downloads_path in non-persistent contexts in older APIs;
                    # but Playwright python supports it at context creation in recent versions.
                    # We'll keep it best-effort via constructor above.
                    pass

        if not self._ctx:
            raise BrowserControlError("Failed to create browser context.")

        self._ctx.set_default_timeout(self.config.default_timeout_ms)
        self._ctx.set_default_navigation_timeout(self.config.navigation_timeout_ms)

        # Reuse an existing page if any
        pages = self._ctx.pages
        self._page = pages[0] if pages else self._ctx.new_page()

        # Wire download listener
        self._ctx.on("download", self._on_download)

        self._sync_memory_from_page()

    def stop(self) -> None:
        """
        Stop controller and close browser/context if created by us.
        """
        try:
            if self._ctx:
                self._ctx.close()
        finally:
            self._ctx = None
            self._page = None
            if self._browser:
                try:
                    self._browser.close()
                finally:
                    self._browser = None
            if self._pw:
                try:
                    self._pw.stop()
                finally:
                    self._pw = None

    def page(self) -> Page:
        if not self._page:
            raise BrowserNotStarted("BrowserController is not started. Call start().")
        return self._page

    def context(self) -> BrowserContext:
        if not self._ctx:
            raise BrowserNotStarted("BrowserController is not started. Call start().")
        return self._ctx

    # ---- Memory / download ----

    def _sync_memory_from_page(self) -> None:
        try:
            p = self._page
            if not p:
                return
            self.memory.last_url = p.url
            self.memory.last_title = p.title()
        except Exception:
            # best-effort
            pass

    def _on_download(self, download: Download) -> None:
        # We store download metadata; saving is up to caller or auto-save if path configured
        try:
            info = {
                "url": download.url,
                "suggested_filename": download.suggested_filename,
            }
            self._last_download = info
        except Exception:
            self._last_download = {"url": None, "suggested_filename": None}

    # -----------------------------
    # Tab control
    # -----------------------------

    def list_tabs(self) -> List[Dict[str, Any]]:
        ctx = self.context()
        tabs = []
        for i, p in enumerate(ctx.pages):
            try:
                tabs.append({"index": i, "url": p.url, "title": p.title()})
            except Exception:
                tabs.append({"index": i, "url": None, "title": None})
        self.memory.last_opened_tabs = [t.get("url") or "" for t in tabs]
        return tabs

    def switch_tab(self, index: int) -> None:
        ctx = self.context()
        pages = ctx.pages
        if index < 0 or index >= len(pages):
            raise BrowserControlError(
                f"Tab index out of range: {index} (tabs={len(pages)})"
            )
        self._page = pages[index]
        self._page.bring_to_front()
        self.memory.last_active_tab_index = index
        self._sync_memory_from_page()
        self.memory.last_action = "switch_tab"

    def close_tab(self, index: Optional[int] = None) -> None:
        ctx = self.context()
        pages = ctx.pages
        if not pages:
            raise BrowserControlError("No tabs to close.")
        idx = self.memory.last_active_tab_index if index is None else index
        if idx < 0 or idx >= len(pages):
            raise BrowserControlError(
                f"Tab index out of range: {idx} (tabs={len(pages)})"
            )
        pages[idx].close()
        # Select a remaining tab
        pages2 = ctx.pages
        if pages2:
            new_idx = min(idx, len(pages2) - 1)
            self.switch_tab(new_idx)
        else:
            self._page = None
        self.memory.last_action = "close_tab"

    def open_new_tab(
        self, url: Optional[str] = None, bring_to_front: bool = True
    ) -> None:
        ctx = self.context()
        p = ctx.new_page()
        if url:
            p.goto(url, wait_until="domcontentloaded")
        if bring_to_front:
            p.bring_to_front()
            self._page = p
            self.memory.last_active_tab_index = ctx.pages.index(p)
        self._sync_memory_from_page()
        self.memory.last_action = "open_new_tab"

    # -----------------------------
    # Navigation
    # -----------------------------

    def navigate(self, url: str) -> None:
        p = self.page()
        p.goto(url, wait_until="domcontentloaded")
        # best-effort: wait a little for interactive elements to be ready
        try:
            p.wait_for_load_state("networkidle", timeout=5_000)
        except Exception:
            pass
        self._sync_memory_from_page()
        self.memory.last_action = "navigate"

    # -----------------------------
    # Google search (robust)
    # -----------------------------
    def google_search(self, query: str, *, new_tab: bool = False) -> Dict[str, Any]:
        """
        Reliable Google search workflow:
          - navigate/open google
          - handle consent (best-effort)
          - focus correct search input
          - type query + Enter
        """
        q = (query or "").strip()
        if not q:
            raise BrowserControlError("google_search requires a non-empty query.")

        if new_tab:
            self.open_new_tab("https://www.google.com/")
        else:
            self.navigate("https://www.google.com/")

        p = self.page()

        # Consent dialogs vary; best-effort click on common visible text
        try:
            for txt in [
                "I agree",
                "Accept all",
                "Accept",
                "Agree",
                "मैं सहमत हूँ",
                "सभी स्वीकार करें",
                "स्वीकार करें",
            ]:
                loc = p.get_by_text(txt, exact=False).first
                if loc and loc.is_visible():
                    try:
                        loc.click(timeout=1_500)
                        break
                    except Exception:
                        pass
        except Exception:
            pass

        # Focus search box (Google uses name="q")
        search_loc = None
        try:
            l = p.locator('textarea[name="q"]').first
            if l.count() and l.is_visible():
                search_loc = l
        except Exception:
            search_loc = None

        if search_loc is None:
            try:
                l = p.locator('input[name="q"]').first
                if l.count() and l.is_visible():
                    search_loc = l
            except Exception:
                search_loc = None

        if search_loc is None:
            try:
                l = p.get_by_placeholder("Search", exact=False).first
                if l.count() and l.is_visible():
                    search_loc = l
            except Exception:
                search_loc = None

        if search_loc is None:
            raise ElementNotFound("Could not locate Google search input (name=q).")

        try:
            search_loc.click()
            search_loc.press("Control+A")
            search_loc.press("Backspace")
            search_loc.type(q, delay=25)
            search_loc.press("Enter")
        except Exception as e:
            raise BrowserControlError(f"Failed to perform Google search: {e}") from e

        try:
            p.wait_for_load_state("domcontentloaded", timeout=10_000)
        except Exception:
            pass

        self.memory.last_action = "google_search"
        self._sync_memory_from_page()
        return {"searched": q, "url": p.url}

    def play_youtube_first_video(self) -> Dict[str, Any]:
        """
        Click the first visible YouTube video card/link on the current page.
        Works on YouTube home feed and search results pages.
        """
        p = self.page()

        # Ensure we're on YouTube (best-effort)
        if "youtube.com" not in (p.url or ""):
            self.navigate("https://www.youtube.com/")

        # Wait for anchors to exist
        try:
            p.wait_for_load_state("domcontentloaded", timeout=10_000)
        except Exception:
            pass

    def play_youtube_by_query(
        self,
        query_or_url: str,
        *,
        new_tab: bool = False,
        max_results: int = 5,
        region_code: str = "IN",
        relevance_language: str = "en",
        safe_search: str = "moderate",
    ) -> Dict[str, Any]:
        """
        Resolve a query into an exact YouTube watch URL via YouTube Data API (fast),
        then open it in Chrome (reliable).

        - If query_or_url is already a YouTube URL, it will be opened as-is (or normalized).
        - If API fails, raises a BrowserControlError with details.

        Requires env var: YOUTUBE_API_KEY
        """
        s = (query_or_url or "").strip()
        if not s:
            raise BrowserControlError(
                "play_youtube_by_query requires a non-empty query_or_url."
            )

        try:
            watch_url, chosen, candidates = resolve_watch_url(
                s,
                max_results=max_results,
                region_code=region_code,
                relevance_language=relevance_language,
                safe_search=safe_search,
            )
        except YouTubeAPIError as e:
            raise BrowserControlError(f"YouTube API resolve failed: {e}") from e

        if new_tab:
            self.open_new_tab(watch_url, bring_to_front=True)
        else:
            self.navigate(watch_url)

        self.memory.last_action = "play_youtube_by_query"
        self._sync_memory_from_page()

        return {
            "opened": watch_url,
            "chosen": None
            if not chosen
            else {
                "video_id": chosen.video_id,
                "title": chosen.title,
                "channel_title": chosen.channel_title,
                "published_at": chosen.published_at,
            },
            "candidates": [
                {
                    "video_id": v.video_id,
                    "title": v.title,
                    "channel_title": v.channel_title,
                    "published_at": v.published_at,
                    "watch_url": v.watch_url,
                }
                for v in (candidates or [])
            ],
        }

        # Prefer rich grid items
        candidates = []
        try:
            raw = p.evaluate(
                """
+                () => {
+                  function isVisible(el) {
+                    if (!el) return false;
+                    const style = window.getComputedStyle(el);
+                    if (style.visibility === 'hidden' || style.display === 'none') return false;
+                    const rect = el.getBoundingClientRect();
+                    if (rect.width < 2 || rect.height < 2) return false;
+                    const vw = Math.max(document.documentElement.clientWidth, window.innerWidth || 0);
+                    const vh = Math.max(document.documentElement.clientHeight, window.innerHeight || 0);
+                    const inViewport = rect.bottom >= 0 && rect.right >= 0 && rect.top <= vh && rect.left <= vw;
+                    return inViewport;
+                  }
+
+                  const out = [];
+                  const links = Array.from(document.querySelectorAll('a#video-title, a.yt-simple-endpoint[aria-label]'));
+                  for (const a of links) {
+                    if (!isVisible(a)) continue;
+                    const href = a.getAttribute('href') || '';
+                    if (!href.includes('/watch')) continue;
+                    const title = (a.getAttribute('title') || a.textContent || '').replace(/\\s+/g,' ').trim();
+                    if (!title) continue;
+                    const rect = a.getBoundingClientRect();
+                    out.push({
+                      selector: (() => {
+                        // build a short selector; YouTube titles usually have id=video-title
+                        if (a.id === 'video-title') return 'a#video-title';
+                        return 'a.yt-simple-endpoint';
+                      })(),
+                      href,
+                      title,
+                      bbox: { x: rect.x, y: rect.y, width: rect.width, height: rect.height }
+                    });
+                    if (out.length >= 10) break;
+                  }
+                  return out;
+                }
+                """
            )
            for item in raw or []:
                candidates.append(item)
        except Exception:
            candidates = []

        if not candidates:
            raise ElementNotFound("No visible YouTube video links found to play.")

        # Click the first candidate in view
        first = candidates[0]
        try:
            loc = p.locator(first.get("selector", "a#video-title")).first
            loc.scroll_into_view_if_needed(timeout=self.config.default_timeout_ms)
            loc.click(timeout=self.config.default_timeout_ms)
        except Exception:
            # fallback: click by href
            href = first.get("href")
            if href:
                try:
                    p.locator(f'a[href="{href}"]').first.click(timeout=5_000)
                except Exception as e:
                    raise BrowserControlError(
                        f"Failed to click first video: {e}"
                    ) from e
            else:
                raise BrowserControlError("Failed to click first video.")

        self.memory.last_action = "play_youtube_first_video"
        self._sync_memory_from_page()
        return {"played": first.get("title"), "url": p.url}

    def go_back(self) -> None:
        p = self.page()
        p.go_back(wait_until="domcontentloaded")
        self._sync_memory_from_page()
        self.memory.last_action = "go_back"

    def go_forward(self) -> None:
        p = self.page()
        p.go_forward(wait_until="domcontentloaded")
        self._sync_memory_from_page()
        self.memory.last_action = "go_forward"

    def refresh(self) -> None:
        p = self.page()
        p.reload(wait_until="domcontentloaded")
        self._sync_memory_from_page()
        self.memory.last_action = "refresh"

    # -----------------------------
    # Scrolling
    # -----------------------------

    def scroll(
        self, direction: Literal["down", "up"] = "down", amount: Optional[int] = None
    ) -> None:
        p = self.page()
        amt = amount if amount is not None else (800 if direction == "down" else -800)
        if direction == "up":
            amt = -abs(amt)
        else:
            amt = abs(amt)
        p.evaluate("amt => window.scrollBy(0, amt)", amt)
        self.memory.last_action = f"scroll_{direction}"

    def scroll_pages(
        self, pages: int, direction: Literal["down", "up"] = "down", amount: int = 850
    ) -> None:
        """
        Scroll N "pages" (approx one viewport height per page).
        """
        n = max(1, int(pages or 1))
        for _ in range(n):
            self.scroll(direction=direction, amount=amount)
            time.sleep(0.15)
        self.memory.last_action = f"scroll_pages_{direction}"

    def scroll_to_text(self, text_query: str) -> None:
        """
        Scroll to the first visible-ish element containing text_query (best-effort).
        """
        p = self.page()
        q = (text_query or "").strip()
        if not q:
            raise BrowserControlError("text_query is required.")
        # Find element by text using Playwright text selector (uses rendered text)
        locator = p.get_by_text(q, exact=False).first
        try:
            locator.scroll_into_view_if_needed(timeout=self.config.default_timeout_ms)
            self.memory.last_action = "scroll_to_text"
            self.memory.last_target_text = q
        except PlaywrightTimeoutError as e:
            raise ElementNotFound(f"Could not find text to scroll to: {q}") from e

    def scroll_to_selector(self, selector: str) -> None:
        p = self.page()
        ok = p.evaluate(_JS_SCROLL_TO_SELECTOR, selector)
        if not ok:
            raise ElementNotFound(f"Could not scroll to selector: {selector}")
        self.memory.last_action = "scroll_to_selector"
        self.memory.last_target_selector = selector

    # -----------------------------
    # DOM candidate finding & selection
    # -----------------------------

    def collect_candidates(self) -> List[ElementCandidate]:
        p = self.page()
        raw = p.evaluate(_JS_COLLECT_CANDIDATES)
        out: List[ElementCandidate] = []
        for item in raw or []:
            selector = item.get("selector") or ""
            role = item.get("role") or "element"
            tag = item.get("tag") or "element"
            name = item.get("name") or ""
            text = item.get("text") or ""
            bbox = item.get("bbox")
            out.append(
                ElementCandidate(
                    selector=selector,
                    role=role,
                    name=name,
                    text=text,
                    tag=tag,
                    score=0.0,
                    bbox=bbox,
                )
            )
        return out

    def _score_candidate(self, c: ElementCandidate, query: str) -> float:
        """
        Score a candidate against a query using simple heuristics.
        Higher score means better match.
        """
        q = (query or "").strip().lower()
        if not q:
            return 0.0

        name = (c.name or "").strip().lower()
        text = (c.text or "").strip().lower()
        blob = f"{name} {text}".strip()

        score = 0.0
        # exact/contains matches
        if blob == q:
            score += 10.0
        if q in name:
            score += 6.0
        if q in text:
            score += 4.0
        if q in blob:
            score += 3.0

        # token overlap
        q_tokens = [t for t in re.split(r"\s+", q) if t]
        if q_tokens:
            hits = sum(1 for t in q_tokens if t in blob)
            score += min(3.0, hits * 0.8)

        # prefer interactive roles
        if c.role in (
            "button",
            "link",
            "textbox",
            "combobox",
            "checkbox",
            "radio",
            "tab",
        ):
            score += 1.5

        # prefer larger clickable area slightly
        if c.bbox:
            area = float(c.bbox.get("width", 0)) * float(c.bbox.get("height", 0))
            score += min(1.0, math.log1p(max(0.0, area)) / 10.0)

        return score

    def find_target(
        self,
        query: str,
        *,
        roles: Optional[List[str]] = None,
        max_results: int = 5,
        min_score: float = 2.0,
    ) -> List[ElementCandidate]:
        """
        Find visible candidates matching a query.
        """
        candidates = self.collect_candidates()
        scored: List[ElementCandidate] = []
        for c in candidates:
            if roles and c.role not in roles:
                continue
            s = self._score_candidate(c, query)
            if s <= 0:
                continue
            c2 = ElementCandidate(
                selector=c.selector,
                role=c.role,
                name=c.name,
                text=c.text,
                tag=c.tag,
                score=s,
                bbox=c.bbox,
            )
            scored.append(c2)

        scored.sort(key=lambda x: x.score, reverse=True)
        scored = [c for c in scored if c.score >= min_score]
        return scored[:max_results]

    def highlight_candidates(
        self, candidates: List[ElementCandidate]
    ) -> List[Dict[str, Any]]:
        p = self.page()
        selectors = [c.selector for c in candidates]
        return p.evaluate(_JS_HIGHLIGHT_ELEMENTS, selectors)

    def _locator_from_candidate(self, c: ElementCandidate):
        p = self.page()
        try:
            return p.locator(c.selector).first
        except Exception as e:
            raise BrowserControlError(
                f"Failed to create locator for selector: {c.selector}"
            ) from e

    # -----------------------------
    # Safety checks
    # -----------------------------

    def assess_risk_for_click(self, candidate: ElementCandidate) -> SafetyDecision:
        """
        Decide whether a click is risky based on text/role and config patterns.

        IMPORTANT POLICY:
        - We require confirmation ONLY for:
          1) Payments / checkout / purchase flows
          2) Deletions / destructive removals
        """
        txt = f"{candidate.name} {candidate.text}".strip().lower()

        # Base
        risk: RiskLevel = "low"
        reason = "Non-sensitive action."
        requires = False

        patterns = [
            re.compile(p, re.IGNORECASE) for p in self.config.risky_text_patterns
        ]
        if any(p.search(txt) for p in patterns):
            risk = "high"
            reason = f"Element text suggests a payment/deletion action: '{(candidate.name or candidate.text)[:80]}'"
            requires = True

        # NOTE: Previously we treated generic "submit" / "continue" as risky.
        # That created too many confirmations. Per requirement, we do NOT require
        # confirmation for submit/continue unless the button text matches payment/deletion patterns.

        return SafetyDecision(risk=risk, reason=reason, requires_confirmation=requires)

    # -----------------------------
    # Core actions
    # -----------------------------

    def click(
        self,
        query: str,
        *,
        allow_ambiguous: bool = False,
        confirmed: bool = False,
        highlight: bool = True,
    ) -> Dict[str, Any]:
        """
        Click a visible element matching query.

        - If multiple strong matches exist, raises AmbiguousTarget unless allow_ambiguous=True.
        - If risky, raises SafetyConfirmationRequired unless confirmed=True.
        """
        matches = self.find_target(
            query, roles=["button", "link", "tab", "checkbox", "radio"]
        )
        if not matches:
            # Fall back: any role
            matches = self.find_target(query)
        if not matches:
            raise ElementNotFound(f"No visible element found matching: {query}")

        top = matches[0]
        # Ambiguity check
        if (
            len(matches) >= 2
            and (matches[1].score >= top.score - 0.5)
            and not allow_ambiguous
        ):
            if highlight:
                self.highlight_candidates(matches[:3])
            raise AmbiguousTarget(
                "Multiple matching elements found. Please clarify which one to click:\n"
                + "\n".join([f"- {m.short()}" for m in matches[:3]])
            )

        safety = self.assess_risk_for_click(top)
        if safety.requires_confirmation and not confirmed:
            plan = ActionPlan(
                original_command=f"click: {query}",
                actions=[Action(type="click", args={"query": query}, safety=safety)],
                needs_confirmation=True,
                confirmation_reason=safety.reason,
            )
            raise SafetyConfirmationRequired(
                f"Confirmation required before clicking (risk={safety.risk}): {safety.reason}",
                pending_plan=plan,
            )

        if highlight:
            self.highlight_candidates([top])

        loc = self._locator_from_candidate(top)
        try:
            loc.scroll_into_view_if_needed()
            loc.click()
        except PlaywrightTimeoutError as e:
            raise ElementNotFound(f"Element became unavailable: {top.short()}") from e
        except PlaywrightError as e:
            raise BrowserControlError(f"Click failed: {top.short()}") from e

        self.memory.last_target_selector = top.selector
        self.memory.last_target_text = (top.name or top.text or query).strip()
        self.memory.last_action = "click"
        self._sync_memory_from_page()

        return {
            "clicked": top.short(),
            "selector": top.selector,
            "risk": safety.risk,
            "risk_reason": safety.reason,
        }

    def type_text(
        self,
        target_query: str,
        text: str,
        *,
        clear_first: bool = True,
        press_enter: bool = False,
    ) -> Dict[str, Any]:
        """
        Focus an input/textarea/contenteditable and type text.
        """
        p = self.page()

        matches = self.find_target(target_query, roles=["textbox", "combobox", "file"])
        # also allow placeholder/name matching among inputs generally
        if not matches:
            matches = self.find_target(target_query)

        if not matches:
            raise ElementNotFound(f"No visible input found matching: {target_query}")

        top = matches[0]
        # prioritize textbox-like
        if top.role not in ("textbox", "combobox") and len(matches) > 1:
            for m in matches:
                if m.role in ("textbox", "combobox"):
                    top = m
                    break

        self.highlight_candidates([top])
        loc = self._locator_from_candidate(top)

        try:
            loc.scroll_into_view_if_needed()
            loc.click()
            if clear_first:
                # select all then delete
                loc.press("Control+A")
                loc.press("Backspace")
            loc.type(text, delay=20)
            if press_enter:
                loc.press("Enter")
        except PlaywrightTimeoutError as e:
            raise ElementNotFound(f"Target input unavailable: {top.short()}") from e
        except PlaywrightError as e:
            raise BrowserControlError(f"Typing failed: {top.short()}") from e

        self.memory.last_target_selector = top.selector
        self.memory.last_target_text = (top.name or top.text or target_query).strip()
        self.memory.last_filled_fields[self.memory.last_target_text or target_query] = (
            text
        )
        self.memory.last_action = "type"
        self._sync_memory_from_page()

        return {"typed_into": top.short(), "text": text}

    def fill_form(self, fields: Dict[str, str]) -> Dict[str, Any]:
        """
        Fill multiple fields by semantic label query -> value.
        This is a best-effort routine: for each field label query, find a textbox and type value.
        """
        results = {"filled": [], "failed": []}
        for k, v in (fields or {}).items():
            try:
                r = self.type_text(k, v, clear_first=True, press_enter=False)
                results["filled"].append(r)
            except Exception as e:
                results["failed"].append({"field": k, "error": str(e)})
        self.memory.last_action = "fill_form"
        return results

    def select_dropdown(self, dropdown_query: str, option_text: str) -> Dict[str, Any]:
        """
        Select an option from a visible <select> element by its label/name.
        """
        p = self.page()
        matches = self.find_target(dropdown_query, roles=["combobox"])
        if not matches:
            raise ElementNotFound(
                f"No visible dropdown found matching: {dropdown_query}"
            )

        top = matches[0]
        self.highlight_candidates([top])
        loc = self._locator_from_candidate(top)

        try:
            loc.scroll_into_view_if_needed()
            # For real <select>, Playwright select_option works.
            # For custom dropdowns, we fall back to click + click option by text.
            tag = top.tag.lower()
            if tag == "select":
                loc.select_option(label=option_text)
            else:
                loc.click()
                # click visible option by text
                opt = p.get_by_text(option_text, exact=False).first
                opt.click()
        except PlaywrightTimeoutError as e:
            raise ElementNotFound(
                f"Dropdown/option unavailable: {top.short()} -> {option_text}"
            ) from e
        except PlaywrightError as e:
            raise BrowserControlError(
                f"Dropdown select failed: {top.short()} -> {option_text}"
            ) from e

        self.memory.last_action = "select_dropdown"
        self.memory.last_target_selector = top.selector
        self.memory.last_target_text = dropdown_query
        return {"dropdown": top.short(), "selected": option_text}

    # -----------------------------
    # Copy / paste / read
    # -----------------------------

    def read_visible_content(self) -> List[Dict[str, str]]:
        """
        Extract visible textual chunks (headings/paragraphs/list items).
        Returns list of {tag, text}.
        """
        p = self.page()
        chunks = p.evaluate(_JS_VISIBLE_TEXT)
        self.memory.last_action = "read_page"
        self._sync_memory_from_page()
        return chunks or []

    def copy_text(self, text_query: str) -> Dict[str, Any]:
        """
        Copy the first matching visible text chunk that contains text_query.
        We keep it in memory. We also attempt to set browser clipboard where possible.
        """
        chunks = self.read_visible_content()
        q = (text_query or "").strip().lower()
        if not q:
            raise BrowserControlError("text_query is required for copy_text.")

        chosen = None
        for c in chunks:
            t = c.get("text") or ""
            if q in t.lower():
                chosen = t
                break

        if not chosen:
            # fallback: try element by text and read its innerText
            p = self.page()
            try:
                loc = p.get_by_text(text_query, exact=False).first
                loc.scroll_into_view_if_needed()
                chosen = loc.inner_text(timeout=self.config.default_timeout_ms)
            except Exception:
                chosen = None

        if not chosen:
            raise ElementNotFound(f"Could not find text to copy matching: {text_query}")

        chosen = chosen.strip()
        self.memory.last_copied_text = chosen
        self.memory.last_action = "copy_text"

        # Try to write to clipboard in the page context (works if permissions allow)
        try:
            self.page().evaluate(
                """async (t) => {
                  try { await navigator.clipboard.writeText(t); return true; }
                  catch (e) { return false; }
                }""",
                chosen,
            )
        except Exception:
            pass

        return {"copied_text": chosen[:2000], "length": len(chosen)}

    def paste_text(
        self,
        target_query: str,
        text: Optional[str] = None,
        *,
        press_enter: bool = False,
    ) -> Dict[str, Any]:
        """
        Paste text into a textbox.
        If text is None, uses last_copied_text (Jarvis memory).

        IMPORTANT:
        - We do NOT rely on OS/browser clipboard permissions.
        - We simply type the payload into the target input (human-like).
        """
        payload = text if text is not None else self.memory.last_copied_text
        if not payload:
            raise BrowserControlError(
                "No text available to paste. Copy something first (e.g., 'is paragraph ko copy karo ...')."
            )
        r = self.type_text(
            target_query, payload, clear_first=False, press_enter=press_enter
        )
        self.memory.last_action = "paste_text"
        return r

    # -----------------------------
    # Downloads / uploads
    # -----------------------------

    def last_download_info(self) -> Optional[Dict[str, Any]]:
        return self._last_download

    def upload_file(self, target_query: str, file_path: str) -> Dict[str, Any]:
        """
        Upload a file by targeting an <input type=file> or a visible "Upload/Choose file" control.
        For custom upload buttons, we try click then set input files.
        """
        p = self.page()

        # 1) Try to find a visible file input
        matches = self.find_target(target_query, roles=["file"])
        file_input = None
        if matches:
            file_input = matches[0]
        else:
            # Try any visible input[type=file] directly
            try:
                loc = p.locator('input[type="file"]').filter(has_text="").first
                if loc.count() >= 0:
                    # Ensure visible-ish
                    if loc.is_visible():
                        file_input = ElementCandidate(
                            selector='input[type="file"]',
                            role="file",
                            name="file input",
                            text="",
                            tag="input",
                            score=10.0,
                            bbox=None,
                        )
            except Exception:
                file_input = None

        if file_input:
            loc = p.locator(file_input.selector).first
            try:
                loc.set_input_files(file_path)
            except PlaywrightError as e:
                raise BrowserControlError(
                    f"Failed to set file on input: {file_input.short()}"
                ) from e
            self.memory.last_action = "upload_file"
            return {"uploaded_to": file_input.short(), "file_path": file_path}

        # 2) Try clicking an upload button then selecting the input
        btn_matches = self.find_target(target_query, roles=["button", "link"])
        if not btn_matches:
            raise ElementNotFound(f"No upload control found matching: {target_query}")

        btn = btn_matches[0]
        self.highlight_candidates([btn])

        try:
            self._locator_from_candidate(btn).click()
            time.sleep(0.2)
            loc2 = p.locator('input[type="file"]').first
            if not loc2.is_visible():
                # still can set files even if hidden in many cases
                pass
            loc2.set_input_files(file_path)
        except PlaywrightError as e:
            raise BrowserControlError("Upload flow failed.") from e

        self.memory.last_action = "upload_file"
        return {"uploaded_via": btn.short(), "file_path": file_path}

    # -----------------------------
    # Read mode extras (summary/highlights)
    # -----------------------------

    def summarize_visible_content(self, max_chars: int = 1800) -> str:
        """
        This function does NOT call any LLM. It returns a compact extract suitable for summarization.
        Your orchestrator/LLM should take this text and produce a summary.
        """
        chunks = self.read_visible_content()
        combined = "\n".join(
            [f"[{c.get('tag', '')}] {c.get('text', '')}" for c in chunks]
        )
        combined = combined.strip()
        if len(combined) > max_chars:
            combined = combined[:max_chars] + "…"
        self.memory.last_action = "summarize_page"
        return combined

    def highlight_key_points(self, queries: List[str]) -> Dict[str, Any]:
        """
        Highlight elements that match the provided text queries.
        """
        p = self.page()
        selectors: List[str] = []

        # Best-effort: locate by text, then compute a CSS path-ish selector via JS
        js_get_selector_for_text = r"""
        (q) => {
          function cssPath(el) {
            if (!el || !el.tagName) return '';
            const parts = [];
            let cur = el;
            while (cur && cur.nodeType === 1 && parts.length < 6) {
              let sel = cur.tagName.toLowerCase();
              const id = cur.getAttribute('id');
              if (id && /^[A-Za-z][-A-Za-z0-9_:.]*$/.test(id)) {
                sel += '#' + CSS.escape(id);
                parts.unshift(sel);
                break;
              } else {
                const cls = (cur.getAttribute('class') || '').trim().split(/\s+/).filter(Boolean).slice(0,2);
                if (cls.length) sel += '.' + cls.map(c => CSS.escape(c)).join('.');
                const parent = cur.parentElement;
                if (parent) {
                  const same = Array.from(parent.children).filter(c => c.tagName === cur.tagName);
                  if (same.length > 1) {
                    const idx = same.indexOf(cur) + 1;
                    sel += `:nth-of-type(${idx})`;
                  }
                }
              }
              parts.unshift(sel);
              cur = cur.parentElement;
            }
            return parts.join(' > ');
          }

          const el = Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6,p,li,span,div'))
            .find(e => {
              const t = (e.innerText || '').replace(/\s+/g,' ').trim().toLowerCase();
              return t && t.includes((q||'').toLowerCase());
            });
          if (!el) return '';
          return cssPath(el);
        }
        """
        for q in queries or []:
            try:
                sel = p.evaluate(js_get_selector_for_text, q)
                if sel:
                    selectors.append(sel)
            except Exception:
                continue

        highlighted = p.evaluate(_JS_HIGHLIGHT_ELEMENTS, selectors[:10])
        self.memory.last_action = "highlight_points"
        return {"highlighted": highlighted or [], "queries": queries}

    # -----------------------------
    # Command -> Plan (starter router)
    # -----------------------------

    def plan_from_command(self, command: str) -> ActionPlan:
        """
        Convert a natural language command into an ActionPlan.

        This is intentionally lightweight and rule-based.
        In production, your LLM agent should produce structured actions that call the primitives.
        """
        cmd = _clean_command(command)
        plan = ActionPlan(original_command=cmd, actions=[])

        if not cmd:
            return plan

        # 1) Multi-step chaining: "and/aur/," => multiple sub-commands
        steps = _split_steps(cmd)
        if len(steps) > 1:
            for s in steps:
                sub = self.plan_from_command(s)
                plan.actions.extend(sub.actions)
            return plan

        url = _extract_urlish(cmd)

        # 2) Common destination expansion (youtube/google/gmail/etc.)
        dest = _extract_common_destination_key(cmd)
        if dest and _looks_like_open_command(cmd):
            plan.actions.append(
                Action(type="navigate", args={"url": COMMON_LINKS[dest]})
            )
            return plan
        # handle simple "youtube kholo" even without explicit open verb
        if dest and re.search(r"\b(kholo|open|visit|jao|chalo)\b", cmd, re.IGNORECASE):
            plan.actions.append(
                Action(type="navigate", args={"url": COMMON_LINKS[dest]})
            )
            return plan

        # 3) Navigation / open site by URL/domain
        if url and _looks_like_open_command(cmd):
            if _NEW_TAB_RE.search(cmd) or re.search(
                r"\b(dusri website|doosri website|new tab)\b", cmd, re.IGNORECASE
            ):
                plan.actions.append(Action(type="open_new_tab", args={"url": url}))
            else:
                plan.actions.append(Action(type="navigate", args={"url": url}))
            return plan

        # 4) Google search (robust)
        if _SEARCH_RE.search(cmd) or re.search(r"\bgoogle\b", cmd, re.IGNORECASE):
            q = _extract_google_query(cmd)
            if q:
                plan.actions.append(
                    Action(type="google_search", args={"query": q, "new_tab": False})
                )
            else:
                plan.actions.append(
                    Action(type="navigate", args={"url": "https://www.google.com/"})
                )
            return plan

        # 5) YouTube: play by query via API (fast) OR play first visible video
        # If user mentions YouTube + a query/search intent, use API resolve and open exact watch URL.
        if re.search(r"\byoutube\b", cmd, re.IGNORECASE) and re.search(
            r"\b(search|dhoondo|dhundo|find|play|chalao|chala do)\b", cmd, re.IGNORECASE
        ):
            # Extract a query by removing boilerplate words
            q = re.sub(r"\byoutube\b", "", cmd, flags=re.IGNORECASE)
            q = re.sub(r"\b(pe|par)\b", "", q, flags=re.IGNORECASE)
            q = re.sub(r"\b(search|dhoondo|dhundo|find)\b", "", q, flags=re.IGNORECASE)
            q = re.sub(r"\b(play|chalao|chala do)\b", "", q, flags=re.IGNORECASE)
            q = re.sub(r"\b(karo|kar do|please)\b", "", q, flags=re.IGNORECASE).strip()
            if q:
                plan.actions.append(
                    Action(type="play_youtube_by_query", args={"query_or_url": q})
                )
                return plan

        # Otherwise: play first visible video (after scrolling)
        if _looks_like_play_first_video(cmd):
            plan.actions.append(Action(type="play_youtube_first_video", args={}))
            return plan

        # Tabs
        if _CLOSE_TAB_RE.search(cmd):
            plan.actions.append(Action(type="close_tab", args={}))
            return plan
        if _SWITCH_TAB_RE.search(cmd):
            m = re.search(r"\b(\d+)\b", cmd)
            if m:
                plan.actions.append(
                    Action(type="switch_tab", args={"index": int(m.group(1))})
                )
            else:
                plan.actions.append(
                    Action(
                        type="switch_tab",
                        args={"index": self.memory.last_active_tab_index + 1},
                    )
                )
            return plan
        if _NEW_TAB_RE.search(cmd) and re.search(r"\b(tab)\b", cmd, re.IGNORECASE):
            plan.actions.append(Action(type="open_new_tab", args={"url": None}))
            return plan

        # Scroll (support "2 page scroll" / "do page scroll")
        if _SCROLL_DOWN_RE.search(cmd):
            n = _parse_int_from_text(cmd)
            if n is not None and n > 1:
                plan.actions.append(
                    Action(type="scroll_pages", args={"direction": "down", "pages": n})
                )
            else:
                # also support Hindi word "do" (2)
                if re.search(r"\bdo\s+page\b", cmd, re.IGNORECASE):
                    plan.actions.append(
                        Action(
                            type="scroll_pages", args={"direction": "down", "pages": 2}
                        )
                    )
                else:
                    plan.actions.append(
                        Action(type="scroll", args={"direction": "down"})
                    )
            return plan
        if _SCROLL_UP_RE.search(cmd):
            n = _parse_int_from_text(cmd)
            if n is not None and n > 1:
                plan.actions.append(
                    Action(type="scroll_pages", args={"direction": "up", "pages": n})
                )
            else:
                plan.actions.append(Action(type="scroll", args={"direction": "up"}))
            return plan

        # Back/forward/refresh
        if _BACK_RE.search(cmd):
            plan.actions.append(Action(type="go_back", args={}))
            return plan
        if _FORWARD_RE.search(cmd):
            plan.actions.append(Action(type="go_forward", args={}))
            return plan
        if _REFRESH_RE.search(cmd):
            plan.actions.append(Action(type="refresh", args={}))
            return plan

        # Read / summary
        if _SUMMARY_RE.search(cmd):
            plan.actions.append(Action(type="summarize_page", args={}))
            return plan
        if _READ_RE.search(cmd):
            plan.actions.append(Action(type="read_page", args={}))
            return plan

        # Copy/paste
        if _COPY_RE.search(cmd):
            q = re.sub(_COPY_RE, "", cmd).strip()
            if not q:
                q = "this"
            plan.actions.append(Action(type="copy_text", args={"text_query": q}))
            return plan
        if _PASTE_RE.search(cmd):
            q = re.sub(_PASTE_RE, "", cmd).strip()
            if not q:
                q = "search"
            plan.actions.append(
                Action(type="paste_text", args={"target": q, "text": None})
            )
            return plan

        # Upload/Download (download is usually via click)
        if _UPLOAD_RE.search(cmd):
            plan.actions.append(
                Action(type="upload_file", args={"target": "upload", "file_path": None})
            )
            return plan
        if _DOWNLOAD_RE.search(cmd):
            plan.actions.append(Action(type="download", args={}))
            return plan

        # Click heuristic
        if _CLICK_RE.search(cmd):
            q = re.sub(_CLICK_RE, "", cmd).strip()
            if not q:
                q = "continue"
            plan.actions.append(Action(type="click", args={"query": q}))
            return plan

        # Type/fill heuristic
        if _TYPE_RE.search(cmd):
            parts = re.split(r"\b(me|mein|in|into|par|pe)\b", cmd, flags=re.IGNORECASE)
            if len(parts) >= 3:
                target = parts[0]
                rest = parts[-1]
            else:
                target = "search"
                rest = re.sub(_TYPE_RE, "", cmd)
            m = re.search(r"['\"]([^'\"]+)['\"]", cmd)
            text = m.group(1) if m else re.sub(_TYPE_RE, "", rest).strip()
            plan.actions.append(
                Action(
                    type="type",
                    args={"target": target.strip(), "text": text, "press_enter": False},
                )
            )
            return plan

        if re.search(r"\b(content|kya hai|what is on this page)\b", cmd, re.IGNORECASE):
            plan.actions.append(Action(type="read_page", args={}))
            return plan

        return plan

    # -----------------------------
    # Execute plan
    # -----------------------------

    def execute_plan(
        self, plan: ActionPlan, *, confirmed: bool = False
    ) -> Dict[str, Any]:
        """
        Execute an ActionPlan and return results.
        If plan needs confirmation and confirmed=False, raises SafetyConfirmationRequired.
        """
        if plan.needs_confirmation and not confirmed:
            raise SafetyConfirmationRequired(
                plan.confirmation_reason or "Confirmation required.", pending_plan=plan
            )

        results: List[Dict[str, Any]] = []
        for action in plan.actions:
            if action.safety and action.safety.requires_confirmation and not confirmed:
                raise SafetyConfirmationRequired(
                    f"Confirmation required (risk={action.safety.risk}): {action.safety.reason}",
                    pending_plan=plan,
                )
            results.append(self._execute_action(action, confirmed=confirmed))
        return {"ok": True, "results": results, "memory": self.memory.to_dict()}

    def _execute_action(self, action: Action, *, confirmed: bool) -> Dict[str, Any]:
        t = action.type
        a = action.args or {}

        if t == "navigate":
            self.navigate(a["url"])
            return {"action": "navigate", "url": a["url"]}

        if t == "open_new_tab":
            self.open_new_tab(a.get("url"))
            return {"action": "open_new_tab", "url": a.get("url")}

        if t == "close_tab":
            self.close_tab(a.get("index"))
            return {"action": "close_tab"}

        if t == "switch_tab":
            self.switch_tab(int(a["index"]))
            return {"action": "switch_tab", "index": int(a["index"])}

        if t == "scroll":
            self.scroll(direction=a.get("direction", "down"), amount=a.get("amount"))
            return {"action": "scroll", "direction": a.get("direction", "down")}

        if t == "scroll_pages":
            self.scroll_pages(
                pages=int(a.get("pages", 1)),
                direction=a.get("direction", "down"),
                amount=int(a.get("amount", 850)),
            )
            return {
                "action": "scroll_pages",
                "direction": a.get("direction", "down"),
                "pages": int(a.get("pages", 1)),
            }

        if t == "click":
            return {"action": "click", **self.click(a["query"], confirmed=confirmed)}

        if t == "type":
            return {
                "action": "type",
                **self.type_text(
                    a.get("target", "search"),
                    a.get("text", ""),
                    press_enter=bool(a.get("press_enter")),
                ),
            }

        if t == "fill_form":
            return {"action": "fill_form", **self.fill_form(a.get("fields") or {})}

        if t == "select_dropdown":
            return {
                "action": "select_dropdown",
                **self.select_dropdown(a["dropdown_query"], a["option_text"]),
            }

        if t == "copy_text":
            return {"action": "copy_text", **self.copy_text(a.get("text_query", ""))}

        if t == "paste_text":
            return {
                "action": "paste_text",
                **self.paste_text(a.get("target", "search"), a.get("text")),
            }

        if t == "read_page":
            return {"action": "read_page", "chunks": self.read_visible_content()}

        if t == "summarize_page":
            return {
                "action": "summarize_page",
                "extract": self.summarize_visible_content(),
            }

        if t == "google_search":
            return {
                "action": "google_search",
                **self.google_search(
                    a.get("query", ""),
                    new_tab=bool(a.get("new_tab", False)),
                ),
            }

        if t == "play_youtube_first_video":
            return {
                "action": "play_youtube_first_video",
                **self.play_youtube_first_video(),
            }

        if t == "play_youtube_by_query":
            return {
                "action": "play_youtube_by_query",
                **self.play_youtube_by_query(
                    a.get("query_or_url", ""),
                    new_tab=bool(a.get("new_tab", False)),
                    max_results=int(a.get("max_results", 5) or 5),
                    region_code=str(a.get("region_code", "IN") or "IN"),
                    relevance_language=str(a.get("relevance_language", "en") or "en"),
                    safe_search=str(a.get("safe_search", "moderate") or "moderate"),
                ),
            }

        if t == "highlight_points":
            return {
                "action": "highlight_points",
                **self.highlight_key_points(a.get("queries") or []),
            }

        if t == "upload_file":
            fp = a.get("file_path")
            if not fp:
                raise BrowserControlError("upload_file requires 'file_path' in args.")
            return {
                "action": "upload_file",
                **self.upload_file(a.get("target", "upload"), fp),
            }

        if t == "go_back":
            self.go_back()
            return {"action": "go_back"}

        if t == "go_forward":
            self.go_forward()
            return {"action": "go_forward"}

        if t == "refresh":
            self.refresh()
            return {"action": "refresh"}

        if t == "download":
            # Download is usually triggered by clicking a link/button. We provide last download info.
            return {"action": "download", "last_download": self.last_download_info()}

        raise BrowserControlError(f"Unsupported action type: {t}")


# -----------------------------
# Convenience: one-shot command execution
# -----------------------------


def run_command(
    controller: BrowserController, command: str, *, confirmed: bool = False
) -> Dict[str, Any]:
    """
    Helper to plan + execute a command in one call.

    If a risky action is detected, this raises SafetyConfirmationRequired.
    Caller should catch it, show the reason, and re-call with confirmed=True.
    """
    plan = controller.plan_from_command(command)
    # Mark plan as needing confirmation if any action needs it (currently mostly click)
    for a in plan.actions:
        if a.type == "click":
            # We can pre-assess risk by finding candidates; best-effort.
            try:
                matches = controller.find_target(
                    a.args.get("query", ""), roles=["button", "link", "tab"]
                )
                if matches:
                    safety = controller.assess_risk_for_click(matches[0])
                    a.safety = safety
                    if safety.requires_confirmation:
                        plan.needs_confirmation = True
                        plan.confirmation_reason = safety.reason
            except Exception:
                # If we can't assess, keep it non-blocking here; click() will enforce later.
                pass

    return controller.execute_plan(plan, confirmed=confirmed)
