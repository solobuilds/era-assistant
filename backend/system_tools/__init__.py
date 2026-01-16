"""
Windows system automation toolkit package.

This package is intended to host modular "system tools" used by the backend to:
- monitor system stats
- control power/volume
- take screenshots
- record screen/audio
- open URLs/apps
- run speed tests
- fetch news
- automate Gmail via Chrome
- automate WhatsApp Desktop
- basic file manager operations

Each tool module should expose small, testable functions/classes and raise
meaningful exceptions so the server/UI can report failures cleanly.

Note: Many of these capabilities are Windows-only and may require additional
dependencies (e.g., ffmpeg) and user permissions.
"""

from __future__ import annotations

__all__ = [
    "browser",
    "file_manager",
    "gmail",
    "internet_speed",
    "monitoring",
    "news",
    "power",
    "quick_settings",
    "recording",
    "screenshots",
    "taskbar",
    "volume",
    "whatsapp",
]
