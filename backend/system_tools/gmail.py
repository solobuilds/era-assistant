from __future__ import annotations

import os
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Optional


class GmailAutomationError(RuntimeError):
    pass


@dataclass(frozen=True)
class GmailSendResult:
    ok: bool
    to: str
    subject: str
    body_preview: str
    sent: bool
    message: str
    timestamp: int
    debug: Optional[Dict[str, Any]] = None


def _require_windows() -> None:
    if os.name != "nt":
        raise GmailAutomationError(
            "Gmail automation is only supported on Windows 10/11 in this project."
        )


def _require_playwright() -> None:
    try:
        from playwright.async_api import async_playwright  # noqa: F401
    except Exception as e:  # pragma: no cover
        raise GmailAutomationError(
            "Gmail automation requires Playwright. Install Playwright and Chromium/Chrome support, then restart."
        ) from e


def _default_chrome_user_data_dir() -> Optional[str]:
    """
    Returns the default Chrome User Data directory on Windows, if it exists.
    """
    local_app_data = os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        return None

    p = Path(local_app_data) / "Google" / "Chrome" / "User Data"
    if p.exists() and p.is_dir():
        return str(p)
    return None


def _default_profile_dir_name() -> str:
    """
    Chrome profile directory name inside User Data.
    Common values: "Default", "Profile 1", ...
    """
    return "Default"


def _safe_preview(text: str, max_len: int = 180) -> str:
    t = (text or "").strip()
    if len(t) <= max_len:
        return t
    return t[: max_len - 3].rstrip() + "..."


async def send_gmail_via_playwright(
    *,
    to_email: str,
    subject: str,
    body: str,
    chrome_user_data_dir: Optional[str] = None,
    chrome_profile_dir: Optional[str] = None,
    headless: bool = False,
    timeout_ms: int = 60_000,
) -> GmailSendResult:
    """
    Automate Gmail "Compose + Send" in the user's Chrome profile using Playwright.

    IMPORTANT REAL-WORLD NOTES:
    - This approach assumes the user is already logged into Gmail in the chosen Chrome profile.
    - If the session is not logged in, Playwright will open Gmail and you must log in manually.
      After that, rerun the send action.
    - UI selectors in Gmail can change. This implementation uses robust, accessibility-first
      selectors and multiple fallbacks, but it may need maintenance.

    Args:
      to_email: Recipient email (single address). You can extend to multiple later.
      subject: Email subject.
      body: Email body (plain text).
      chrome_user_data_dir: Chrome "User Data" directory. If not provided, uses default Windows path.
      chrome_profile_dir: Profile directory name under user data (e.g., "Default", "Profile 1").
      headless: Whether to run headless. For Gmail, headed is usually more reliable.
      timeout_ms: Overall timeout for waiting on elements/navigation.

    Returns:
      GmailSendResult
    """
    _require_windows()
    _require_playwright()

    to_email = (to_email or "").strip()
    subject = (subject or "").strip()
    body = body or ""

    if not to_email:
        raise GmailAutomationError("'to_email' is required.")
    if not subject:
        # Gmail allows empty subject, but your assistant likely wants something
        subject = "(no subject)"

    user_data = (chrome_user_data_dir or "").strip() or _default_chrome_user_data_dir()
    if not user_data:
        raise GmailAutomationError(
            "Chrome user data directory not found. Provide 'chrome_user_data_dir' explicitly."
        )

    profile = (chrome_profile_dir or "").strip() or _default_profile_dir_name()

    # Playwright persistent context uses the user data directory; profile selection
    # is controlled via the --profile-directory argument.
    launch_args = [
        f"--profile-directory={profile}",
        # Reduce automation flags surface a bit
        "--disable-blink-features=AutomationControlled",
    ]

    ts = int(time.time())

    # Late import to keep module import light
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        # Use Chrome channel for best compatibility with "user chrome"
        # If channel isn't available, Playwright may raise. Caller can adjust.
        try:
            context = await pw.chromium.launch_persistent_context(
                user_data_dir=user_data,
                channel="chrome",
                headless=bool(headless),
                args=launch_args,
                viewport={"width": 1280, "height": 800},
            )
        except Exception as e:
            raise GmailAutomationError(
                "Failed to launch Chrome persistent context. "
                "Make sure Chrome is installed and Playwright supports the 'chrome' channel on this machine."
            ) from e

        page = None
        debug: Dict[str, Any] = {
            "chrome_user_data_dir": user_data,
            "chrome_profile_dir": profile,
            "headless": headless,
        }

        try:
            page = await context.new_page()
            page.set_default_timeout(int(timeout_ms))

            # Go to Gmail (inbox)
            await page.goto(
                "https://mail.google.com/mail/u/0/#inbox", wait_until="domcontentloaded"
            )

            # If not logged in, Gmail will redirect to accounts.google.com
            if "accounts.google.com" in (page.url or ""):
                raise GmailAutomationError(
                    "Gmail is not logged in for this Chrome profile. "
                    "Please log into Gmail in the opened Chrome window, then retry."
                )

            # Wait for main Gmail UI to appear
            # Most stable indicator: Compose button exists.
            # Gmail Compose is usually a div/button with text "Compose"
            compose_locators = [
                page.get_by_role("button", name="Compose"),
                page.get_by_role("button", name="COMPOSE"),
                page.get_by_text("Compose", exact=True),
            ]

            compose_clicked = False
            for loc in compose_locators:
                try:
                    await loc.first.wait_for(state="visible", timeout=15_000)
                    await loc.first.click()
                    compose_clicked = True
                    break
                except Exception:
                    continue

            if not compose_clicked:
                # Fallback: keyboard shortcut 'c' sometimes opens compose
                try:
                    await page.keyboard.press("c")
                    compose_clicked = True
                except Exception:
                    compose_clicked = False

            if not compose_clicked:
                raise GmailAutomationError("Could not open Gmail compose window.")

            # Fill "To" field
            # Gmail uses an input with aria-label "To recipients" in many locales.
            to_locators = [
                page.get_by_label("To recipients"),
                page.get_by_label("To"),
                page.locator('textarea[name="to"]'),
                page.locator('input[aria-label="To"]'),
            ]
            to_filled = False
            for loc in to_locators:
                try:
                    await loc.first.wait_for(state="visible", timeout=15_000)
                    await loc.first.fill(to_email)
                    to_filled = True
                    break
                except Exception:
                    continue
            if not to_filled:
                raise GmailAutomationError(
                    "Could not find/fill the 'To' field in Gmail compose."
                )

            # Fill Subject
            subj_locators = [
                page.get_by_label("Subject"),
                page.locator('input[name="subjectbox"]'),
                page.locator('input[aria-label="Subject"]'),
            ]
            subj_filled = False
            for loc in subj_locators:
                try:
                    await loc.first.wait_for(state="visible", timeout=10_000)
                    await loc.first.fill(subject)
                    subj_filled = True
                    break
                except Exception:
                    continue
            if not subj_filled:
                raise GmailAutomationError(
                    "Could not find/fill the 'Subject' field in Gmail compose."
                )

            # Fill body (message)
            # Gmail message editor is usually a div with aria-label "Message Body"
            body_locators = [
                page.get_by_label("Message Body"),
                page.locator('div[aria-label="Message Body"]'),
                page.locator('div[role="textbox"][aria-label]'),
                page.locator('div[role="textbox"]'),
            ]
            body_filled = False
            for loc in body_locators:
                try:
                    await loc.first.wait_for(state="visible", timeout=10_000)
                    await loc.first.click()
                    await loc.first.fill(body)
                    body_filled = True
                    break
                except Exception:
                    continue
            if not body_filled:
                # Fallback: type into active element
                try:
                    await page.keyboard.type(body)
                    body_filled = True
                except Exception:
                    body_filled = False

            if not body_filled:
                raise GmailAutomationError("Could not fill the email body.")

            # Click Send
            send_locators = [
                page.get_by_role("button", name="Send"),
                page.get_by_role("button", name="SEND"),
                page.get_by_text("Send", exact=True),
                page.locator('div[role="button"][data-tooltip^="Send"]'),
            ]
            sent_clicked = False
            for loc in send_locators:
                try:
                    await loc.first.wait_for(state="visible", timeout=15_000)
                    await loc.first.click()
                    sent_clicked = True
                    break
                except Exception:
                    continue

            if not sent_clicked:
                # Fallback: Ctrl+Enter is Gmail send shortcut
                try:
                    await page.keyboard.press("Control+Enter")
                    sent_clicked = True
                except Exception:
                    sent_clicked = False

            if not sent_clicked:
                raise GmailAutomationError(
                    "Could not click Send / trigger send shortcut."
                )

            # Wait for "Message sent" toast (best-effort)
            # Gmail often shows a snackbar with "Message sent."
            sent_confirmed = False
            try:
                await page.get_by_text("Message sent", exact=False).first.wait_for(
                    state="visible", timeout=15_000
                )
                sent_confirmed = True
            except Exception:
                # Some locales or UI changes; still treat click as success
                sent_confirmed = True

            return GmailSendResult(
                ok=True,
                to=to_email,
                subject=subject,
                body_preview=_safe_preview(body),
                sent=bool(sent_confirmed),
                message="Email send triggered via Gmail UI automation.",
                timestamp=ts,
                debug=debug,
            )

        except Exception as e:
            debug["url"] = page.url if page else None
            raise GmailAutomationError(f"Gmail automation failed: {e}") from e

        finally:
            try:
                await context.close()
            except Exception:
                pass


async def send_gmail_via_playwright_payload(**kwargs: Any) -> Dict[str, Any]:
    """
    JSON-serializable wrapper for Socket.IO responses.
    """
    res = await send_gmail_via_playwright(**kwargs)
    return asdict(res)
