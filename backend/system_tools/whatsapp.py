from __future__ import annotations

import os
import re
import time
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional


class WhatsAppAutomationError(RuntimeError):
    pass


@dataclass(frozen=True)
class WhatsAppSendResult:
    ok: bool
    chat: str
    is_group: Optional[bool]
    message_preview: str
    sent: bool
    message: str
    timestamp: int
    debug: Optional[Dict[str, Any]] = None


def _require_windows() -> None:
    if os.name != "nt":
        raise WhatsAppAutomationError(
            "WhatsApp Desktop automation is only supported on Windows 10/11."
        )


def _safe_preview(text: str, max_len: int = 180) -> str:
    t = (text or "").strip()
    if len(t) <= max_len:
        return t
    return t[: max_len - 3].rstrip() + "..."


def _require_pywinauto() -> None:
    try:
        import pywinauto  # noqa: F401
    except Exception as e:  # pragma: no cover
        raise WhatsAppAutomationError(
            "WhatsApp automation requires 'pywinauto'. Install it via pip and restart."
        ) from e


def _connect_whatsapp_app(timeout_s: float = 20.0):
    """
    Connect to WhatsApp Desktop window using UIA backend.

    Tries multiple window titles because WhatsApp may show:
      - "WhatsApp"
      - "WhatsApp - <something>"
      - localized titles
    """
    _require_pywinauto()
    from pywinauto import Desktop  # type: ignore

    deadline = time.time() + float(timeout_s)
    last_err: Optional[Exception] = None

    # Common title patterns
    patterns = [
        r"^WhatsApp$",
        r"^WhatsApp\b.*",
        r".*\bWhatsApp\b.*",
    ]

    while time.time() < deadline:
        try:
            d = Desktop(backend="uia")
            for pat in patterns:
                try:
                    w = d.window(title_re=pat)
                    if w.exists(timeout=0.5):
                        w.set_focus()
                        return w
                except Exception as e:
                    last_err = e
                    continue
        except Exception as e:
            last_err = e

        time.sleep(0.4)

    raise WhatsAppAutomationError(
        "Could not find WhatsApp Desktop window. "
        "Make sure WhatsApp is installed, running, and you are logged in."
    ) from last_err


def _ensure_whatsapp_running() -> None:
    """
    Best-effort attempt to start WhatsApp if not already running.
    Uses Start menu app execution alias if available.

    If it fails, we rely on user to open WhatsApp manually.
    """
    _require_windows()
    try:
        import subprocess

        # Try common execution alias
        subprocess.run(["cmd", "/c", "start", "", "whatsapp:"], check=False)
        time.sleep(1.0)
    except Exception:
        # ignore; connection step will raise a clearer error
        pass


def _find_search_box(window) -> Optional[Any]:
    """
    Find the search box used to locate chats.

    WhatsApp Desktop UI changes frequently; we use multiple heuristics:
      - Edit control near top-left
      - element with placeholder/label containing 'Search'
      - search icon + sibling edit
    """
    # pywinauto UIA wrappers support descendants() and child_window() queries.
    # We'll attempt a few typical patterns.
    candidates = []

    try:
        # Look for an Edit with "Search" in name/automation id
        candidates.append(
            window.child_window(control_type="Edit", title_re=".*Search.*")
        )
    except Exception:
        pass

    try:
        # Some builds use 'Search input textbox' naming
        candidates.append(
            window.child_window(control_type="Edit", title_re=".*search.*")
        )
    except Exception:
        pass

    try:
        # Brute: first visible Edit in the window (often search or message box)
        edits = window.descendants(control_type="Edit")
        for e in edits[:8]:
            candidates.append(e)
    except Exception:
        pass

    for c in candidates:
        try:
            if c and c.exists() and c.is_visible():
                return c
        except Exception:
            continue

    return None


def _find_message_box(window) -> Optional[Any]:
    """
    Find the message input box in the active chat.

    Heuristics:
      - Edit control near bottom
      - control with name containing 'Type a message'
      - last visible Edit in window
    """
    candidates = []

    try:
        candidates.append(
            window.child_window(control_type="Edit", title_re=".*Type a message.*")
        )
    except Exception:
        pass

    try:
        candidates.append(
            window.child_window(control_type="Edit", title_re=".*message.*")
        )
    except Exception:
        pass

    try:
        edits = window.descendants(control_type="Edit")
        # Message box tends to be near the end of traversal
        for e in reversed(edits[-12:]):
            candidates.append(e)
    except Exception:
        pass

    for c in candidates:
        try:
            if c and c.exists() and c.is_visible() and c.is_enabled():
                return c
        except Exception:
            continue

    return None


def _press_enter(control) -> None:
    """
    Send Enter to the given control using pywinauto keyboard.
    """
    try:
        from pywinauto.keyboard import send_keys  # type: ignore

        control.set_focus()
        # {ENTER} is pywinauto syntax
        send_keys("{ENTER}")
    except Exception as e:
        raise WhatsAppAutomationError(f"Failed to press Enter: {e}") from e


def _type_text(control, text: str) -> None:
    """
    Type text into the given control.
    Prefer type_keys with with_spaces=True; fallback to set_edit_text.
    """
    t = text or ""
    try:
        control.set_focus()
    except Exception:
        pass

    # Try UIA set_edit_text (can work for Edit controls)
    try:
        # Some wrappers expose set_edit_text
        if hasattr(control, "set_edit_text"):
            control.set_edit_text(t)
            return
    except Exception:
        pass

    # Fallback: type_keys
    try:
        control.type_keys(t, with_spaces=True, set_foreground=True)
        return
    except Exception:
        pass

    # Last resort: global send_keys
    try:
        from pywinauto.keyboard import send_keys  # type: ignore

        send_keys(t, with_spaces=True)
    except Exception as e:
        raise WhatsAppAutomationError(f"Failed to type text: {e}") from e


def _click_first_chat_result(window, chat_name: str) -> None:
    """
    After typing into search, select the first matching chat result.

    Heuristics:
      - look for ListItem with title matching chat_name (partial match)
      - otherwise click first ListItem in results list
    """
    # Give UI time to update results
    time.sleep(0.6)

    chat_name_norm = (chat_name or "").strip().lower()
    if not chat_name_norm:
        raise WhatsAppAutomationError("chat name is required")

    # Try direct match on ListItem name
    try:
        items = window.descendants(control_type="ListItem")
    except Exception:
        items = []

    # Prefer items whose window_text/title contains the chat name
    best = None
    for it in items:
        try:
            t = (it.window_text() or "").strip().lower()
            if not t:
                continue
            if chat_name_norm in t:
                best = it
                break
        except Exception:
            continue

    # If not found, just take the first visible list item
    if best is None:
        for it in items:
            try:
                if it.is_visible() and it.is_enabled():
                    best = it
                    break
            except Exception:
                continue

    if best is None:
        raise WhatsAppAutomationError(
            f"Could not find any chat results after searching for '{chat_name}'."
        )

    try:
        best.click_input()
    except Exception as e:
        raise WhatsAppAutomationError(f"Failed to click chat result: {e}") from e

    # Let chat open
    time.sleep(0.6)


def _detect_group_best_effort(window) -> Optional[bool]:
    """
    Best-effort group detection.
    WhatsApp does not expose a stable group marker via UIA.
    We try heuristics based on header text (may include member count).
    Returns None if unknown.
    """
    try:
        texts = window.descendants(control_type="Text")
    except Exception:
        return None

    # Look for patterns like "participants" or "members"
    for tx in texts[:80]:
        try:
            t = (tx.window_text() or "").strip().lower()
            if not t:
                continue
            if "participants" in t or "members" in t:
                return True
        except Exception:
            continue

    return None


def send_whatsapp_message_desktop(
    *,
    chat: str,
    message: str,
    ensure_running: bool = True,
    timeout_s: float = 30.0,
) -> WhatsAppSendResult:
    """
    Send a WhatsApp message to an individual or group chat using WhatsApp Desktop UI automation.

    Requirements:
      - WhatsApp Desktop installed (Microsoft Store version or classic).
      - User is logged in.
      - pywinauto installed: pip install pywinauto

    Notes / Limitations:
      - UI automation is inherently fragile; WhatsApp UI changes can break selectors.
      - Chat selection uses the search box and picks the best matching result.
      - This does not verify delivery; it verifies that the "send" action was triggered.

    Args:
      chat: chat name as shown in WhatsApp (contact or group name).
      message: message text to send.
      ensure_running: try to launch WhatsApp if not running.
      timeout_s: time to wait for WhatsApp window.

    Returns:
      WhatsAppSendResult
    """
    _require_windows()
    _require_pywinauto()

    c = (chat or "").strip()
    msg = (message or "").strip()
    if not c:
        raise WhatsAppAutomationError("'chat' is required.")
    if not msg:
        raise WhatsAppAutomationError("'message' is required.")

    if ensure_running:
        _ensure_whatsapp_running()

    ts = int(time.time())
    debug: Dict[str, Any] = {"chat": c, "timeout_s": timeout_s}

    window = _connect_whatsapp_app(timeout_s=float(timeout_s))
    debug["window_text"] = None
    try:
        debug["window_text"] = window.window_text()
    except Exception:
        pass

    # Find search box and search chat
    search = _find_search_box(window)
    if not search:
        raise WhatsAppAutomationError(
            "Could not locate WhatsApp search box. The UI may have changed."
        )

    try:
        # Focus and clear search box
        search.set_focus()
        try:
            # Clear existing text: Ctrl+A then Backspace
            from pywinauto.keyboard import send_keys  # type: ignore

            send_keys("^a{BACKSPACE}")
        except Exception:
            # fallback: try set_edit_text empty
            try:
                if hasattr(search, "set_edit_text"):
                    search.set_edit_text("")
            except Exception:
                pass

        _type_text(search, c)
        time.sleep(0.25)
        _press_enter(search)
    except Exception as e:
        raise WhatsAppAutomationError(f"Failed to search chat '{c}': {e}") from e

    # Click the chat result (more reliable than relying on Enter alone)
    _click_first_chat_result(window, c)

    # Find message box and send
    msg_box = _find_message_box(window)
    if not msg_box:
        raise WhatsAppAutomationError(
            "Could not locate WhatsApp message input box. The UI may have changed."
        )

    try:
        _type_text(msg_box, msg)
        # Send message: Enter
        _press_enter(msg_box)
    except Exception as e:
        raise WhatsAppAutomationError(f"Failed to send message: {e}") from e

    is_group = _detect_group_best_effort(window)

    return WhatsAppSendResult(
        ok=True,
        chat=c,
        is_group=is_group,
        message_preview=_safe_preview(msg),
        sent=True,
        message="Message send triggered via WhatsApp Desktop automation.",
        timestamp=ts,
        debug=debug,
    )


def send_whatsapp_message_desktop_payload(**kwargs: Any) -> Dict[str, Any]:
    """
    JSON-serializable wrapper.
    """
    res = send_whatsapp_message_desktop(**kwargs)
    return asdict(res)


# --------------- Optional utilities ---------------


def normalize_chat_name(name: str) -> str:
    """
    Normalizes a chat name for matching (lowercase, collapse whitespace).
    This is a helper you can use in higher-level routing.
    """
    s = (name or "").strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s
