from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import Optional


class PowerControlError(RuntimeError):
    pass


@dataclass(frozen=True)
class PowerResult:
    ok: bool
    action: str
    message: str


def _require_windows() -> None:
    if os.name != "nt":
        raise PowerControlError("Power controls are only supported on Windows.")


def _run(cmd: list[str], timeout_s: float = 10.0) -> subprocess.CompletedProcess[str]:
    """
    Run a Windows command and return CompletedProcess.
    Raises PowerControlError on failure.
    """
    try:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired as e:
        raise PowerControlError(f"Command timed out: {' '.join(cmd)}") from e
    except Exception as e:
        raise PowerControlError(f"Failed to run: {' '.join(cmd)}") from e


def shutdown(force: bool = True, delay_seconds: int = 0) -> PowerResult:
    """
    Shutdown Windows.

    Equivalent to: shutdown /s /t <delay> [/f]
    """
    _require_windows()

    delay_seconds = max(0, int(delay_seconds))
    cmd = ["shutdown", "/s", "/t", str(delay_seconds)]
    if force:
        cmd.append("/f")

    cp = _run(cmd)
    if cp.returncode == 0:
        return PowerResult(True, "shutdown", "Shutdown initiated.")
    msg = (
        cp.stderr or cp.stdout or ""
    ).strip() or f"shutdown failed (code {cp.returncode})"
    raise PowerControlError(msg)


def restart(force: bool = True, delay_seconds: int = 0) -> PowerResult:
    """
    Restart Windows.

    Equivalent to: shutdown /r /t <delay> [/f]
    """
    _require_windows()

    delay_seconds = max(0, int(delay_seconds))
    cmd = ["shutdown", "/r", "/t", str(delay_seconds)]
    if force:
        cmd.append("/f")

    cp = _run(cmd)
    if cp.returncode == 0:
        return PowerResult(True, "restart", "Restart initiated.")
    msg = (
        cp.stderr or cp.stdout or ""
    ).strip() or f"restart failed (code {cp.returncode})"
    raise PowerControlError(msg)


def sleep() -> PowerResult:
    """
    Put Windows to sleep.

    Uses:
      rundll32.exe powrprof.dll,SetSuspendState 0,1,0

    Notes:
    - Some systems require hibernation settings; this triggers suspend on most Windows 10/11 machines.
    - This may require permissions depending on policy.
    """
    _require_windows()

    rundll = shutil.which("rundll32.exe") or "rundll32.exe"
    cmd = [rundll, "powrprof.dll,SetSuspendState", "0,1,0"]

    cp = _run(cmd)
    # Many power-related commands return 0 even if system immediately wakes; treat rc==0 as success.
    if cp.returncode == 0:
        return PowerResult(True, "sleep", "Sleep requested.")
    msg = (
        cp.stderr or cp.stdout or ""
    ).strip() or f"sleep failed (code {cp.returncode})"
    raise PowerControlError(msg)


def cancel_shutdown() -> PowerResult:
    """
    Cancel a pending shutdown/restart (if delay_seconds > 0 was used).
    Equivalent to: shutdown /a
    """
    _require_windows()

    cp = _run(["shutdown", "/a"])
    if cp.returncode == 0:
        return PowerResult(
            True, "cancel_shutdown", "Shutdown/restart canceled (if one was pending)."
        )
    msg = (
        cp.stderr or cp.stdout or ""
    ).strip() or f"cancel failed (code {cp.returncode})"
    raise PowerControlError(msg)


def logoff(force: bool = False) -> PowerResult:
    """
    Log off the current user session.
    Equivalent to: shutdown /l [/f]
    """
    _require_windows()

    cmd = ["shutdown", "/l"]
    if force:
        cmd.append("/f")

    cp = _run(cmd)
    if cp.returncode == 0:
        return PowerResult(True, "logoff", "Logoff initiated.")
    msg = (
        cp.stderr or cp.stdout or ""
    ).strip() or f"logoff failed (code {cp.returncode})"
    raise PowerControlError(msg)
