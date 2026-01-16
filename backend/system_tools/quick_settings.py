from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Optional


class QuickSettingsError(RuntimeError):
    pass


@dataclass(frozen=True)
class QuickSettingsResult:
    ok: bool
    action: str
    message: str


def _require_windows() -> None:
    if os.name != "nt":
        raise QuickSettingsError(
            "Windows Quick Settings control is only supported on Windows 10/11."
        )


def _send_keys(combo: str) -> None:
    """
    Send a key combo using the `keyboard` package.

    combo examples:
      - 'windows+a'  (Quick Settings / Action Center)
      - 'windows+i'  (Settings)
      - 'windows+k'  (Cast/Connect)
      - 'windows+b'  (Focus system tray)
      - 'windows+v'  (Clipboard)
      - 'windows+shift+s' (Snipping tool overlay)
    """
    try:
        import keyboard  # type: ignore
    except Exception as e:
        raise QuickSettingsError(
            "Quick settings control requires the 'keyboard' package. Install it via pip and restart."
        ) from e

    try:
        keyboard.send(combo)
    except Exception as e:
        raise QuickSettingsError(f"Failed to send key combo '{combo}': {e}") from e


def _press(key: str) -> None:
    """
    Press a single key (e.g. 'tab', 'enter', 'space', 'right', 'left', 'up', 'down').
    """
    try:
        import keyboard  # type: ignore
    except Exception as e:
        raise QuickSettingsError(
            "Quick settings control requires the 'keyboard' package. Install it via pip and restart."
        ) from e

    try:
        keyboard.send(key)
    except Exception as e:
        raise QuickSettingsError(f"Failed to press key '{key}': {e}") from e


def open_quick_settings() -> QuickSettingsResult:
    """
    Windows 11: Opens Quick Settings (Win+A).
    Windows 10: Opens Action Center (Win+A), which includes quick actions.

    Notes:
    - This only opens the panel; toggling specific tiles is handled by best-effort helpers.
    """
    _require_windows()
    _send_keys("windows+a")
    return QuickSettingsResult(
        True, "open_quick_settings", "Opened Quick Settings (Win+A)."
    )


def open_action_center() -> QuickSettingsResult:
    """
    Alias for Win+A (Windows 10/11).
    """
    return open_quick_settings()


def open_notification_center() -> QuickSettingsResult:
    """
    Windows 11: Notification Center (Win+N).
    Windows 10: Win+N behavior varies; typically does nothing. We still attempt it.
    """
    _require_windows()
    _send_keys("windows+n")
    return QuickSettingsResult(
        True, "open_notification_center", "Opened Notification Center (Win+N)."
    )


def open_settings() -> QuickSettingsResult:
    """
    Open Windows Settings (Win+I).
    """
    _require_windows()
    _send_keys("windows+i")
    return QuickSettingsResult(True, "open_settings", "Opened Settings (Win+I).")


def open_connect_cast_panel() -> QuickSettingsResult:
    """
    Open Connect/Cast panel (Win+K).
    """
    _require_windows()
    _send_keys("windows+k")
    return QuickSettingsResult(
        True, "open_connect_cast_panel", "Opened Connect/Cast panel (Win+K)."
    )


def open_clipboard_history() -> QuickSettingsResult:
    """
    Open Clipboard history (Win+V).
    """
    _require_windows()
    _send_keys("windows+v")
    return QuickSettingsResult(
        True, "open_clipboard_history", "Opened Clipboard history (Win+V)."
    )


def open_emoji_panel() -> QuickSettingsResult:
    """
    Open emoji panel (Win+.).
    """
    _require_windows()
    _send_keys("windows+.")
    return QuickSettingsResult(True, "open_emoji_panel", "Opened emoji panel (Win+.).")


def open_snipping_overlay() -> QuickSettingsResult:
    """
    Open snipping overlay (Win+Shift+S).
    """
    _require_windows()
    _send_keys("windows+shift+s")
    return QuickSettingsResult(
        True, "open_snipping_overlay", "Opened snipping overlay (Win+Shift+S)."
    )


def focus_system_tray() -> QuickSettingsResult:
    """
    Focus system tray (Win+B), then user can arrow/tab.
    """
    _require_windows()
    _send_keys("windows+b")
    return QuickSettingsResult(
        True, "focus_system_tray", "Focused system tray (Win+B)."
    )


def _focus_quick_actions_grid_best_effort() -> None:
    """
    Try to focus the quick actions grid inside Quick Settings using Tab.
    Best-effort only.
    """
    # Open QS / Action Center
    _send_keys("windows+a")
    time.sleep(0.30)

    # Tab a few times to reach the actions grid (layout dependent)
    for _ in range(7):
        _press("tab")
        time.sleep(0.05)


def toggle_night_light_best_effort() -> QuickSettingsResult:
    """
    Best-effort Night Light toggle via Quick Settings UI navigation.

    This is NOT reliable across Windows versions/languages/layouts.
    Prefer implementing via Windows APIs later if you need deterministic behavior.
    """
    _require_windows()

    _focus_quick_actions_grid_best_effort()

    # Heuristic navigation (Night light often appears somewhere in the grid)
    # Move left to a boundary, then scan right a bit and toggle.
    for _ in range(8):
        _press("left")
        time.sleep(0.03)

    # Scan several tiles and attempt toggle
    for _ in range(10):
        _press("enter")
        time.sleep(0.08)
        _press("space")
        time.sleep(0.08)
        _press("right")
        time.sleep(0.05)

    return QuickSettingsResult(
        True,
        "toggle_night_light_best_effort",
        "Attempted to toggle Night Light (best-effort via Quick Settings navigation).",
    )


def toggle_wifi_best_effort() -> QuickSettingsResult:
    """
    Best-effort Wi‑Fi toggle via Quick Settings UI navigation.

    Caveats:
    - Unreliable across Windows versions/languages/layouts.
    - Wi‑Fi may be nested under a chevron/sub-panel.
    """
    _require_windows()

    _focus_quick_actions_grid_best_effort()

    for _ in range(8):
        _press("left")
        time.sleep(0.03)

    for _ in range(10):
        _press("enter")
        time.sleep(0.08)
        _press("space")
        time.sleep(0.08)
        _press("right")
        time.sleep(0.05)

    return QuickSettingsResult(
        True,
        "toggle_wifi_best_effort",
        "Attempted to toggle Wi‑Fi (best-effort via Quick Settings navigation).",
    )


def toggle_hotspot_best_effort() -> QuickSettingsResult:
    """
    Best-effort Mobile Hotspot toggle via Quick Settings UI navigation.

    Caveats:
    - Unreliable across Windows versions/languages/layouts.
    - Tile ordering varies.
    """
    _require_windows()

    _focus_quick_actions_grid_best_effort()

    # Hotspot is often a few tiles away; scan across more aggressively.
    for _ in range(12):
        _press("left")
        time.sleep(0.03)

    for _ in range(14):
        _press("enter")
        time.sleep(0.08)
        _press("space")
        time.sleep(0.08)
        _press("right")
        time.sleep(0.05)

    return QuickSettingsResult(
        True,
        "toggle_hotspot_best_effort",
        "Attempted to toggle Mobile Hotspot (best-effort via Quick Settings navigation).",
    )


def run_action(action: str) -> QuickSettingsResult:
    """
    Dispatch helper for server/tool layer.

    action values (case-insensitive):
      - quick_settings | action_center
      - notification_center
      - settings
      - connect
      - clipboard
      - emoji
      - snip
      - tray
      - night_light (best-effort)
      - wifi_toggle (best-effort)
      - hotspot_toggle (best-effort)
    """
    a = (action or "").strip().lower()
    if not a:
        raise QuickSettingsError("action is required")

    if a in ("quick_settings", "quicksettings", "action_center", "actioncenter"):
        return open_quick_settings()
    if a in ("notification_center", "notificationcenter", "notifications"):
        return open_notification_center()
    if a in ("settings",):
        return open_settings()
    if a in ("connect", "cast", "connect_cast", "wireless_display"):
        return open_connect_cast_panel()
    if a in ("clipboard", "clipboard_history"):
        return open_clipboard_history()
    if a in ("emoji", "emojis"):
        return open_emoji_panel()
    if a in ("snip", "snipping", "snipping_tool", "screenshot_overlay"):
        return open_snipping_overlay()
    if a in ("tray", "system_tray", "systray"):
        return focus_system_tray()
    if a in ("night_light", "nightlight", "night_mode", "nightmode"):
        return toggle_night_light_best_effort()
    if a in ("wifi", "wifi_toggle", "toggle_wifi", "turn_off_wifi", "turn_on_wifi"):
        return toggle_wifi_best_effort()
    if a in ("hotspot", "hotspot_toggle", "mobile_hotspot", "mobilehotspot"):
        return toggle_hotspot_best_effort()

    raise QuickSettingsError(
        "Unknown action. Supported: quick_settings, notification_center, settings, "
        "connect, clipboard, emoji, snip, tray, night_light, wifi_toggle, hotspot_toggle"
    )
