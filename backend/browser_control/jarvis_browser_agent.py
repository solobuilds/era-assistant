"""
JarvisBrowserAgent

A thin wrapper around `BrowserController` that integrates with your existing "WebAgent flow"
and provides:
- A stable, reusable browser session (Playwright sync) for real-time assistant control
- Natural-language command execution (Hindi/Hinglish/English) via BrowserController router
- Safety confirmation support (payments/deletions only; policy enforced in BrowserController)
- Optional UI update callback with screenshot + logs (compatible with your frontend updates)

CRITICAL THREADING NOTE
----------------------
Playwright **sync** API uses greenlets under the hood and is **not thread-safe** across calls.
If you call sync Playwright from different threads (even if each call uses `to_thread`),
you will hit errors like:

  "Cannot switch to a different thread ... Expected: <greenlet ...>"

To prevent this, this agent runs **all Playwright sync operations on one dedicated worker
thread** and serializes commands through a queue.

Usage example
-------------
    from backend.browser_control.jarvis_browser_agent import JarvisBrowserAgent
    from backend.browser_control.browsercontrol import SafetyConfirmationRequired

    agent = JarvisBrowserAgent()
    agent.start()

    try:
        res = agent.handle_command("Checkout pe click karo")
    except SafetyConfirmationRequired:
        res = agent.handle_command("haan")

    agent.stop()

"""

from __future__ import annotations

import base64
import queue
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Tuple

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from .browsercontrol import (
    ActionPlan,
    BrowserControlError,
    BrowserController,
    BrowserControllerConfig,
    SafetyConfirmationRequired,
)

UpdateCallback = Callable[[Optional[str], str], Any]
# callback signature matches your existing WebAgent UI hook style:
#   update_callback(image_b64: Optional[str], log_text: str) -> Any


@dataclass
class JarvisBrowserAgentConfig:
    """
    Wrapper config. Most browser settings live in BrowserControllerConfig.
    """

    screenshot_format: str = "png"  # "png" recommended
    screenshot_full_page: bool = False
    screenshot_quality: Optional[int] = None  # only for jpeg, ignored for png
    after_action_sleep_s: float = 0.2  # tiny pause to let UI settle for screenshots

    # Worker startup behavior
    worker_start_timeout_s: float = 60.0  # Playwright/Chrome can be slow on first boot


class _WorkerRequest:
    def __init__(
        self,
        fn_name: str,
        args: Tuple[Any, ...],
        kwargs: Dict[str, Any],
        done_event: threading.Event,
    ):
        self.fn_name = fn_name
        self.args = args
        self.kwargs = kwargs
        self.done_event = done_event
        self.result: Any = None
        self.error: Optional[BaseException] = None


class JarvisBrowserAgent:
    """
    High-level agent that:
    - owns a BrowserController instance
    - runs ALL Playwright sync operations on a dedicated single worker thread
    - stores a pending ActionPlan when confirmation is required
    - provides convenient methods to execute NL commands and stream UI updates
    - supports "confirm/haan" and "cancel/nahi" commands to resolve pending risky actions
      without repeating the original command
    """

    def __init__(
        self,
        *,
        browser_config: Optional[BrowserControllerConfig] = None,
        agent_config: Optional[JarvisBrowserAgentConfig] = None,
    ):
        self.browser = BrowserController(browser_config or BrowserControllerConfig())
        self.cfg = agent_config or JarvisBrowserAgentConfig()

        self._pending_plan: Optional[ActionPlan] = None
        self._pending_reason: Optional[str] = None
        self._last_command: Optional[str] = None

        # Dedicated worker thread to keep Playwright sync greenlets on one thread.
        self._worker_thread: Optional[threading.Thread] = None
        self._worker_queue: "queue.Queue[_WorkerRequest]" = queue.Queue()
        self._worker_stop = threading.Event()
        self._worker_started = threading.Event()
        self._worker_start_error: Optional[str] = None

    # -----------------------------
    # Lifecycle (thread-safe)
    # -----------------------------

    def start(self) -> None:
        """
        Starts the dedicated worker thread and initializes Playwright sync browser inside it.
        Safe to call multiple times.
        """
        if self._worker_thread and self._worker_thread.is_alive():
            return

        self._worker_stop.clear()
        self._worker_started.clear()
        self._worker_start_error = None

        self._worker_thread = threading.Thread(
            target=self._worker_main, name="jarvis-browser-worker", daemon=True
        )
        self._worker_thread.start()

        # Wait until worker has initialized the browser (Playwright/Chrome can be slow on first boot)
        timeout_s = float(getattr(self.cfg, "worker_start_timeout_s", 60.0) or 60.0)
        if not self._worker_started.wait(timeout=timeout_s):
            extra = (
                f" Last startup error: {self._worker_start_error}"
                if self._worker_start_error
                else ""
            )
            raise BrowserControlError(
                f"Browser worker failed to start within {timeout_s:.1f}s.{extra}"
            )

        # Worker signaled started; if it actually failed, surface the error.
        if self._worker_start_error:
            raise BrowserControlError(
                f"Browser worker failed to start: {self._worker_start_error}"
            )

    def stop(self) -> None:
        """
        Stops the dedicated worker thread and closes Playwright browser inside it.
        """
        if not self._worker_thread:
            return

        # Ask worker to stop
        self._worker_stop.set()

        # Unblock queue
        try:
            req = _WorkerRequest(
                fn_name="__stop__",
                args=(),
                kwargs={},
                done_event=threading.Event(),
            )
            self._worker_queue.put_nowait(req)
        except Exception:
            pass

        self._worker_thread.join(timeout=10.0)
        self._worker_thread = None

    # -----------------------------
    # Public helpers
    # -----------------------------

    def pending_confirmation(self) -> Optional[Dict[str, Any]]:
        """
        Returns pending confirmation info if any.
        """
        if not self._pending_plan:
            return None
        return {
            "needs_confirmation": True,
            "reason": self._pending_reason or self._pending_plan.confirmation_reason,
            "plan": self._pending_plan.to_dict(),
            "original_command": self._pending_plan.original_command,
        }

    def confirm_last(
        self, update_callback: Optional[UpdateCallback] = None
    ) -> Dict[str, Any]:
        """
        Execute the last pending plan after user confirmation.
        NOTE: This is executed on the dedicated worker thread.
        """
        if not self._pending_plan:
            raise BrowserControlError("No pending action to confirm.")
        plan = self._pending_plan
        self._pending_plan = None
        self._pending_reason = None

        if update_callback:
            update_callback(None, "Confirmed. Executing the pending browser action...")

        result = self._call_worker(
            "execute_plan", plan, confirmed=True, update_callback=update_callback
        )
        return result

    def cancel_last(
        self, update_callback: Optional[UpdateCallback] = None
    ) -> Dict[str, Any]:
        """
        Cancel the pending plan.
        """
        if not self._pending_plan:
            return {"ok": True, "cancelled": False, "message": "No pending action."}
        self._pending_plan = None
        self._pending_reason = None

        if update_callback:
            update_callback(None, "Cancelled the pending action.")
            # screenshot best-effort
            try:
                self._call_worker(
                    "send_screenshot_update", update_callback, "Cancelled."
                )
            except Exception:
                pass

        return {"ok": True, "cancelled": True}

    # -----------------------------
    # Main entry: NL command -> actions
    # -----------------------------

    def handle_command(
        self,
        command: str,
        *,
        confirmed: bool = False,
        update_callback: Optional[UpdateCallback] = None,
    ) -> Dict[str, Any]:
        """
        Thread-safe entrypoint. All Playwright sync work is executed on the worker thread.

        Special commands (when a plan is pending):
        - confirm / haan / yes / proceed  -> executes pending plan
        - cancel / nahi / no / stop       -> cancels pending plan
        """
        self.start()

        self._last_command = (command or "").strip()
        if not self._last_command:
            return {"ok": False, "error": "Empty command."}

        cmd_norm = self._normalize_confirmation_command(self._last_command)

        # If there's a pending plan, allow confirm/cancel without repeating the original command.
        if self._pending_plan and not confirmed:
            if cmd_norm == "confirm":
                return self.confirm_last(update_callback=update_callback)
            if cmd_norm == "cancel":
                return self.cancel_last(update_callback=update_callback)
            raise SafetyConfirmationRequired(
                "There is a pending sensitive action. Say 'confirm/haan' to proceed or 'cancel/nahi' to cancel.",
                pending_plan=self._pending_plan,
            )

        if update_callback:
            update_callback(None, f"Command: {self._last_command}")

        # Plan is deterministic and does not require Playwright. We can do it on the caller thread.
        plan = self.browser.plan_from_command(self._last_command)

        # nothing to do
        if not plan.actions:
            if update_callback:
                try:
                    self._call_worker(
                        "send_screenshot_update",
                        update_callback,
                        "No actionable browser instruction detected.",
                    )
                except Exception:
                    update_callback(None, "No actionable browser instruction detected.")
            return {
                "ok": True,
                "results": [],
                "message": "No actionable browser instruction detected. Please be more specific.",
                "memory": self.browser.memory.to_dict(),
            }

        try:
            result = self._call_worker(
                "execute_plan",
                plan,
                confirmed=confirmed,
                update_callback=update_callback,
            )
            return result

        except SafetyConfirmationRequired as e:
            # store pending and re-raise with reason
            self._pending_plan = e.pending_plan or plan
            self._pending_reason = str(e)

            if update_callback:
                update_callback(
                    None, f"Safety confirmation required: {self._pending_reason}"
                )
                try:
                    self._call_worker(
                        "send_screenshot_update",
                        update_callback,
                        "Awaiting confirmation.",
                    )
                except Exception:
                    pass

            raise

        except (BrowserControlError, PlaywrightTimeoutError) as e:
            if update_callback:
                update_callback(None, f"Browser action failed: {e}")
                try:
                    self._call_worker(
                        "send_screenshot_update", update_callback, "Action failed."
                    )
                except Exception:
                    pass
            return {
                "ok": False,
                "error": str(e),
                "memory": self.browser.memory.to_dict(),
            }

        except Exception as e:
            if update_callback:
                update_callback(None, f"Browser action failed: {e}")
            return {"ok": False, "error": str(e)}

    # -----------------------------
    # Worker internals
    # -----------------------------

    def _worker_main(self) -> None:
        """
        Dedicated thread loop. Owns Playwright sync objects (browser/context/page).
        """
        try:
            self.browser.start()
        except Exception as e:
            # Signal start failure with details so caller can display a useful message
            self._worker_start_error = str(e)
            self._worker_started.set()
            return

        self._worker_started.set()

        while not self._worker_stop.is_set():
            try:
                req = self._worker_queue.get(timeout=0.2)
            except queue.Empty:
                continue

            if req.fn_name == "__stop__":
                break

            try:
                # Dispatch to worker-callable methods.
                # Public request name "send_screenshot_update" maps to "_worker_send_screenshot_update".
                # Allow alias names for worker callables.
                # Convention: request "foo" -> method "_worker_foo"
                # Here we also support "send_screenshot_update" -> "_worker_send_screenshot_update"
                fn = getattr(self, f"_worker_{req.fn_name}")
                req.result = fn(*req.args, **req.kwargs)
            except BaseException as e:
                req.error = e
            finally:
                req.done_event.set()

        # Cleanup
        try:
            self.browser.stop()
        except Exception:
            pass

    def _call_worker(self, fn_name: str, *args: Any, **kwargs: Any) -> Any:
        """
        Send a request to the worker and block until it completes.
        """
        if not self._worker_thread or not self._worker_thread.is_alive():
            raise BrowserControlError("Browser worker is not running. Call start().")

        done = threading.Event()
        req = _WorkerRequest(fn_name=fn_name, args=args, kwargs=kwargs, done_event=done)
        self._worker_queue.put(req)

        # Wait for completion
        if not done.wait(timeout=60.0):
            raise BrowserControlError("Browser action timed out.")

        if req.error:
            raise req.error
        return req.result

    # -----------------------------
    # Worker-callable methods (run ONLY on worker thread)
    # -----------------------------

    def _worker_execute_plan(
        self,
        plan: ActionPlan,
        *,
        confirmed: bool,
        update_callback: Optional[UpdateCallback] = None,
    ) -> Dict[str, Any]:
        """
        Execute plan on worker thread; safe for Playwright sync.
        """
        result = self.browser.execute_plan(plan, confirmed=confirmed)

        # Optional UI settle + screenshot
        if self.cfg.after_action_sleep_s > 0:
            time.sleep(self.cfg.after_action_sleep_s)

        if update_callback:
            self._worker_send_screenshot_update(update_callback, "Action executed.")

        return result

    # Worker-callable alias for screenshot updates
    def _worker_send_screenshot_update(
        self, update_callback: UpdateCallback, log_text: str
    ) -> None:
        """
        Takes a screenshot and sends it to update_callback as base64.
        Must run on worker thread (owns Playwright objects).
        """
        try:
            p = self.browser.page()
            fmt = (self.cfg.screenshot_format or "png").lower()
            if fmt not in ("png", "jpeg"):
                fmt = "png"

            kwargs: Dict[str, Any] = {
                "type": fmt,
                "full_page": bool(self.cfg.screenshot_full_page),
            }
            if fmt == "jpeg" and self.cfg.screenshot_quality is not None:
                kwargs["quality"] = int(self.cfg.screenshot_quality)

            img_bytes = p.screenshot(**kwargs)
            img_b64 = base64.b64encode(img_bytes).decode("utf-8")
            update_callback(img_b64, log_text)
        except Exception:
            # UI updates are best-effort; don't fail main action
            update_callback(None, log_text)

    # -----------------------------
    # Confirmation normalization
    # -----------------------------

    def _normalize_confirmation_command(self, command: str) -> Optional[str]:
        """
        Normalize short confirmation/cancellation utterances.

        Returns:
          - "confirm" for confirm-like commands
          - "cancel" for cancel-like commands
          - None if not a confirmation/cancel utterance
        """
        c = (command or "").strip().lower()

        # common filler words
        c = c.replace(".", " ").replace(",", " ").replace("!", " ").replace("?", " ")
        c = " ".join([t for t in c.split() if t])

        confirm_set = {
            "confirm",
            "haan",
            "han",
            "ha",
            "yes",
            "y",
            "ok",
            "okay",
            "proceed",
            "continue",
            "do it",
            "kar do",
            "kardo",
            "aage badho",
        }
        cancel_set = {
            "cancel",
            "nahi",
            "nahin",
            "na",
            "no",
            "n",
            "stop",
            "mat karo",
            "mat kr",
            "mat",
            "chhodo",
            " छोड़ो ",
        }

        if c in confirm_set:
            return "confirm"
        if c in cancel_set:
            return "cancel"
        return None
