"""
browser_control package

This package provides Jarvis-style, human-like browser control for Chrome using Playwright.

Key exports:
- BrowserController: low-level primitives (tabs, navigate, scroll, click, type, copy/paste, read)
- JarvisBrowserAgent: high-level wrapper with safety confirmation + UI update callback helpers
- SafetyConfirmationRequired: raised when an action requires explicit user confirmation
"""

from .browsercontrol import (
    Action,
    ActionPlan,
    AmbiguousTarget,
    BrowserControlError,
    BrowserController,
    BrowserControllerConfig,
    ElementNotFound,
    SafetyConfirmationRequired,
)
from .jarvis_browser_agent import JarvisBrowserAgent, JarvisBrowserAgentConfig

__all__ = [
    "Action",
    "ActionPlan",
    "BrowserControlError",
    "BrowserController",
    "BrowserControllerConfig",
    "SafetyConfirmationRequired",
    "ElementNotFound",
    "AmbiguousTarget",
    "JarvisBrowserAgent",
    "JarvisBrowserAgentConfig",
]
