"""
Windows Taskbar / App window control for ERA.

This module provides:
- Enumerate top-level windows (apps) and classify: foreground/background/minimized.
- Approximate "apps shown in taskbar" by filtering for taskbar-worthy windows.
- Bring window to foreground, minimize/restore, close safely.
- Launch apps.
- Realtime-ish event hooks:
    - WinEvent hooks for foreground/focus changes and object show/hide changes.
    - Polling fallback for creation/destruction changes (because WinEvent hooks for
      create/destroy are not always reliable across all apps, integrity levels, etc).

Notes / Constraints:
- Windows taskbar is not a public API; we infer taskbar items from top-level windows.
- Some windows are cloaked (UWP) or tool windows; we attempt to exclude them.
- Elevation boundary: controlling elevated apps from a non-elevated process may fail.
- This file is designed to be imported by `backend/server.py` and called from socket
  events (not implemented here).

No external dependencies: uses ctypes, psutil (optional), and stdlib only.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import threading
import time
from dataclasses import asdict, dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

# psutil is already used elsewhere in the project; keep optional to avoid hard-fail.
try:
    import psutil  # type: ignore
except Exception:  # pragma: no cover
    psutil = None  # type: ignore


# --------------------------------------------------------------------------------------
# Win32 setup
# --------------------------------------------------------------------------------------

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)

# Common constants
SW_RESTORE = 9
SW_SHOW = 5
SW_MINIMIZE = 6

WM_CLOSE = 0x0010

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000

GA_ROOT = 2
GA_ROOTOWNER = 3

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010

# DWM cloaking (UWP, etc.)
DWMWA_CLOAKED = 14

# WinEvent
WINEVENT_OUTOFCONTEXT = 0x0000
WINEVENT_SKIPOWNPROCESS = 0x0002

EVENT_SYSTEM_FOREGROUND = 0x0003
EVENT_OBJECT_SHOW = 0x8002
EVENT_OBJECT_HIDE = 0x8003
EVENT_OBJECT_NAMECHANGE = 0x800C
EVENT_SYSTEM_MINIMIZESTART = 0x0016
EVENT_SYSTEM_MINIMIZEEND = 0x0017
EVENT_SYSTEM_MOVESIZESTART = 0x000A
EVENT_SYSTEM_MOVESIZEEND = 0x000B

OBJID_WINDOW = 0x00000000


# Helpers
def _check_bool(ok: int, func: Any = None, args: Any = None) -> int:
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())
    return ok


# Function prototypes
EnumWindowsProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

user32.EnumWindows.argtypes = [EnumWindowsProc, wt.LPARAM]
user32.EnumWindows.restype = wt.BOOL

user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindowVisible.restype = wt.BOOL

user32.IsIconic.argtypes = [wt.HWND]
user32.IsIconic.restype = wt.BOOL

user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wt.HWND

user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int

user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int

user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int

user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD

user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.ShowWindow.restype = wt.BOOL

user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.SetForegroundWindow.restype = wt.BOOL

user32.BringWindowToTop.argtypes = [wt.HWND]
user32.BringWindowToTop.restype = wt.BOOL

user32.SetFocus.argtypes = [wt.HWND]
user32.SetFocus.restype = wt.HWND

user32.GetWindow.argtypes = [wt.HWND, ctypes.c_uint]
user32.GetWindow.restype = wt.HWND

user32.GetAncestor.argtypes = [wt.HWND, ctypes.c_uint]
user32.GetAncestor.restype = wt.HWND

user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long

user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostMessageW.restype = wt.BOOL

user32.GetLastActivePopup.argtypes = [wt.HWND]
user32.GetLastActivePopup.restype = wt.HWND

user32.IsWindow.argtypes = [wt.HWND]
user32.IsWindow.restype = wt.BOOL

# DWM
dwmapi.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, wt.LPVOID, wt.DWORD]
# ctypes.wintypes does not define HRESULT on some Python builds; define it ourselves.
HRESULT = ctypes.c_long
dwmapi.DwmGetWindowAttribute.restype = HRESULT

# Win32 common return types (missing on some Python builds)
LRESULT = ctypes.c_ssize_t

# Process info
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE

kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.CloseHandle.restype = wt.BOOL

kernel32.QueryFullProcessImageNameW.argtypes = [
    wt.HANDLE,
    wt.DWORD,
    wt.LPWSTR,
    ctypes.POINTER(wt.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wt.BOOL


# WinEvent hook
WinEventProc = ctypes.WINFUNCTYPE(
    None,
    wt.HANDLE,  # hWinEventHook
    wt.DWORD,  # event
    wt.HWND,  # hwnd
    wt.LONG,  # idObject
    wt.LONG,  # idChild
    wt.DWORD,  # idEventThread
    wt.DWORD,  # dwmsEventTime
)

user32.SetWinEventHook.argtypes = [
    wt.DWORD,
    wt.DWORD,
    wt.HMODULE,
    WinEventProc,
    wt.DWORD,
    wt.DWORD,
    wt.DWORD,
]
user32.SetWinEventHook.restype = wt.HANDLE

user32.UnhookWinEvent.argtypes = [wt.HANDLE]
user32.UnhookWinEvent.restype = wt.BOOL

# Message loop
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
user32.GetMessageW.restype = wt.BOOL

user32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
user32.TranslateMessage.restype = wt.BOOL

user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.restype = LRESULT

user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostThreadMessageW.restype = wt.BOOL


# --------------------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------------------


@dataclass
class WindowInfo:
    hwnd: int
    title: str
    class_name: str
    pid: int
    exe: Optional[str]
    process_name: Optional[str]
    is_visible: bool
    is_minimized: bool
    is_foreground: bool
    is_taskbar_window: bool


@dataclass
class ActionResult:
    ok: bool
    message: str = ""
    hwnd: Optional[int] = None
    pid: Optional[int] = None
    extra: Optional[Dict[str, Any]] = None


# --------------------------------------------------------------------------------------
# Low-level helpers
# --------------------------------------------------------------------------------------


def _hwnd_int(hwnd: wt.HWND) -> int:
    # HWND is a void*; cast to int safely
    return int(ctypes.cast(hwnd, ctypes.c_void_p).value or 0)


def _get_window_text(hwnd: wt.HWND) -> str:
    try:
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value or ""
    except Exception:
        return ""


def _get_class_name(hwnd: wt.HWND) -> str:
    try:
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buf, 256)
        return buf.value or ""
    except Exception:
        return ""


def _get_pid(hwnd: wt.HWND) -> int:
    pid = wt.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def _is_cloaked(hwnd: wt.HWND) -> bool:
    """
    Some modern apps (UWP) can be 'cloaked' and should not appear as taskbar windows.
    """
    cloaked = wt.DWORD(0)
    try:
        hr = dwmapi.DwmGetWindowAttribute(
            hwnd,
            wt.DWORD(DWMWA_CLOAKED),
            ctypes.byref(cloaked),
            wt.DWORD(ctypes.sizeof(cloaked)),
        )
        if hr != 0:
            return False
        return bool(cloaked.value)
    except Exception:
        return False


def _get_exe_path(pid: int) -> Optional[str]:
    """
    Best-effort path to executable.
    """
    if pid <= 0:
        return None

    # Prefer psutil if present
    if psutil is not None:
        try:
            p = psutil.Process(pid)
            return p.exe()
        except Exception:
            pass

    # Fallback to QueryFullProcessImageName
    handle = None
    try:
        handle = kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION, False, wt.DWORD(pid)
        )
        if not handle:
            # try broader access if possible
            handle = kernel32.OpenProcess(
                PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, wt.DWORD(pid)
            )
        if not handle:
            return None

        buf_len = wt.DWORD(32768)
        buf = ctypes.create_unicode_buffer(buf_len.value)
        ok = kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(buf_len))
        if not ok:
            return None
        return buf.value or None
    except Exception:
        return None
    finally:
        if handle:
            try:
                kernel32.CloseHandle(handle)
            except Exception:
                pass


def _get_process_name(pid: int, exe_path: Optional[str]) -> Optional[str]:
    if psutil is not None and pid > 0:
        try:
            return psutil.Process(pid).name()
        except Exception:
            pass
    if exe_path:
        try:
            return os.path.basename(exe_path)
        except Exception:
            return None
    return None


def _is_taskbar_candidate(hwnd: wt.HWND) -> bool:
    """
    Heuristic for "appears on taskbar":
    - Must be visible (or at least not tool window)
    - Must not be cloaked
    - Must be a top-level root window
    - Exclude tool windows unless explicitly appwindow
    - Exclude empty-title windows for many cases (but not all; allow some)
    """
    if not user32.IsWindow(hwnd):
        return False

    if _is_cloaked(hwnd):
        return False

    # Must be root window (avoid owned/child popups)
    root = user32.GetAncestor(hwnd, GA_ROOT)
    if root != hwnd:
        return False

    # Visibility
    if not user32.IsWindowVisible(hwnd):
        return False

    exstyle = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    is_tool = bool(exstyle & WS_EX_TOOLWINDOW)
    is_app = bool(exstyle & WS_EX_APPWINDOW)

    if is_tool and not is_app:
        return False

    title = _get_window_text(hwnd).strip()
    class_name = _get_class_name(hwnd)

    # Filter common shell windows and invisible helpers
    # (Keep conservative: we only exclude obvious ones)
    if class_name in {"Progman", "WorkerW", "Shell_TrayWnd", "DV2ControlHost"}:
        return False

    # Many windows have blank titles while still being taskbar items; don't hard reject.
    # But reject if also looks like a helper window.
    if not title and class_name in {"ApplicationFrameWindow"}:
        # UWP container with no title isn't useful; usually not a taskbar item.
        return False

    return True


def _choose_best_window_for_pid(hwnds: List[wt.HWND]) -> Optional[wt.HWND]:
    """
    If a process has multiple windows, choose the one most likely to be the main window.
    Prefer: taskbar candidate, non-minimized, non-empty title.
    """
    if not hwnds:
        return None

    scored: List[Tuple[int, wt.HWND]] = []
    for h in hwnds:
        score = 0
        if _is_taskbar_candidate(h):
            score += 50
        if not user32.IsIconic(h):
            score += 10
        if _get_window_text(h).strip():
            score += 5
        scored.append((score, h))

    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[0][1]


# --------------------------------------------------------------------------------------
# Public API (enumeration & actions)
# --------------------------------------------------------------------------------------


def list_windows(include_background: bool = True) -> List[WindowInfo]:
    """
    Enumerate top-level windows and return details.

    include_background:
      If False, only return taskbar-worthy windows.
    """
    fg = user32.GetForegroundWindow()
    fg_int = _hwnd_int(fg)

    results: List[WindowInfo] = []
    seen: set[int] = set()

    @EnumWindowsProc
    def _enum_proc(hwnd: wt.HWND, lparam: wt.LPARAM) -> wt.BOOL:
        try:
            hwnd_i = _hwnd_int(hwnd)
            if hwnd_i == 0 or hwnd_i in seen:
                return True
            seen.add(hwnd_i)

            is_visible = bool(user32.IsWindowVisible(hwnd))
            is_min = bool(user32.IsIconic(hwnd))
            is_fg = hwnd_i == fg_int
            title = _get_window_text(hwnd)
            class_name = _get_class_name(hwnd)
            pid = _get_pid(hwnd)
            is_taskbar = _is_taskbar_candidate(hwnd)

            if not include_background and not is_taskbar:
                return True

            exe = _get_exe_path(pid)
            pname = _get_process_name(pid, exe)

            results.append(
                WindowInfo(
                    hwnd=hwnd_i,
                    title=title,
                    class_name=class_name,
                    pid=pid,
                    exe=exe,
                    process_name=pname,
                    is_visible=is_visible,
                    is_minimized=is_min,
                    is_foreground=is_fg,
                    is_taskbar_window=is_taskbar,
                )
            )
        except Exception:
            # Never break enumeration; just skip problematic windows.
            pass
        return True

    user32.EnumWindows(_enum_proc, 0)

    # Stable-ish ordering: foreground first, then taskbar, then by title
    results.sort(
        key=lambda w: (
            0 if w.is_foreground else 1,
            0 if w.is_taskbar_window else 1,
            (w.process_name or "").lower(),
            (w.title or "").lower(),
            w.hwnd,
        )
    )
    return results


def list_taskbar_apps() -> List[WindowInfo]:
    """
    Return only windows likely to appear as taskbar items.
    """
    return list_windows(include_background=False)


def get_active_window() -> Optional[WindowInfo]:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    hwnd_i = _hwnd_int(hwnd)
    if hwnd_i == 0:
        return None

    title = _get_window_text(hwnd)
    class_name = _get_class_name(hwnd)
    pid = _get_pid(hwnd)
    exe = _get_exe_path(pid)
    pname = _get_process_name(pid, exe)
    return WindowInfo(
        hwnd=hwnd_i,
        title=title,
        class_name=class_name,
        pid=pid,
        exe=exe,
        process_name=pname,
        is_visible=bool(user32.IsWindowVisible(hwnd)),
        is_minimized=bool(user32.IsIconic(hwnd)),
        is_foreground=True,
        is_taskbar_window=_is_taskbar_candidate(hwnd),
    )


def open_application(command: str, args: Optional[List[str]] = None) -> ActionResult:
    """
    Launch an application.

    command can be:
      - executable name in PATH: "notepad"
      - full path to exe
      - shell target: "ms-settings:" (works only via `start`/shell in cmd)

    For best coverage, we use `subprocess.Popen` with `shell=True` on Windows.
    """
    if not command or not str(command).strip():
        return ActionResult(ok=False, message="Missing command.")

    cmd = str(command).strip()
    argv = [cmd] + (args or [])
    try:
        # Use shell=True to support shell URIs and file associations.
        subprocess.Popen(" ".join(_quote_windows_arg(a) for a in argv), shell=True)
        return ActionResult(ok=True, message=f"Launched: {cmd}", extra={"command": cmd})
    except Exception as e:
        return ActionResult(ok=False, message=str(e), extra={"command": cmd})


def focus_window(hwnd: int) -> ActionResult:
    """
    Bring a window to the foreground and restore if minimized.
    """
    if not hwnd:
        return ActionResult(ok=False, message="Missing hwnd.")
    h = wt.HWND(hwnd)
    if not user32.IsWindow(h):
        return ActionResult(ok=False, message="Invalid hwnd.", hwnd=hwnd)

    try:
        if user32.IsIconic(h):
            user32.ShowWindow(h, SW_RESTORE)
        else:
            user32.ShowWindow(h, SW_SHOW)

        # Try multiple calls to improve success rate with Windows focus rules.
        user32.BringWindowToTop(h)
        user32.SetForegroundWindow(h)
        user32.SetFocus(h)
        return ActionResult(ok=True, message="Focused window.", hwnd=hwnd)
    except Exception as e:
        return ActionResult(ok=False, message=str(e), hwnd=hwnd)


def minimize_window(hwnd: int) -> ActionResult:
    if not hwnd:
        return ActionResult(ok=False, message="Missing hwnd.")
    h = wt.HWND(hwnd)
    if not user32.IsWindow(h):
        return ActionResult(ok=False, message="Invalid hwnd.", hwnd=hwnd)
    try:
        user32.ShowWindow(h, SW_MINIMIZE)
        return ActionResult(ok=True, message="Minimized window.", hwnd=hwnd)
    except Exception as e:
        return ActionResult(ok=False, message=str(e), hwnd=hwnd)


def restore_window(hwnd: int) -> ActionResult:
    if not hwnd:
        return ActionResult(ok=False, message="Missing hwnd.")
    h = wt.HWND(hwnd)
    if not user32.IsWindow(h):
        return ActionResult(ok=False, message="Invalid hwnd.", hwnd=hwnd)
    try:
        user32.ShowWindow(h, SW_RESTORE)
        return ActionResult(ok=True, message="Restored window.", hwnd=hwnd)
    except Exception as e:
        return ActionResult(ok=False, message=str(e), hwnd=hwnd)


def close_window(hwnd: int, wait_seconds: float = 2.0) -> ActionResult:
    """
    Close a window safely by posting WM_CLOSE.
    Optionally wait for it to disappear.
    """
    if not hwnd:
        return ActionResult(ok=False, message="Missing hwnd.")
    h = wt.HWND(hwnd)
    if not user32.IsWindow(h):
        return ActionResult(ok=False, message="Invalid hwnd.", hwnd=hwnd)

    try:
        ok = bool(user32.PostMessageW(h, WM_CLOSE, 0, 0))
        if not ok:
            return ActionResult(ok=False, message="Failed to send WM_CLOSE.", hwnd=hwnd)

        if wait_seconds and wait_seconds > 0:
            end = time.time() + float(wait_seconds)
            while time.time() < end:
                if not user32.IsWindow(h):
                    break
                time.sleep(0.05)

        return ActionResult(ok=True, message="Close requested.", hwnd=hwnd)
    except Exception as e:
        return ActionResult(ok=False, message=str(e), hwnd=hwnd)


def focus_by_pid(pid: int) -> ActionResult:
    """
    Focus the best window that belongs to pid.
    """
    if not pid or pid <= 0:
        return ActionResult(ok=False, message="Invalid pid.", pid=pid)

    hwnds = []
    for w in list_windows(include_background=True):
        if w.pid == pid:
            hwnds.append(wt.HWND(w.hwnd))

    best = _choose_best_window_for_pid(hwnds)
    if not best:
        return ActionResult(ok=False, message="No windows found for pid.", pid=pid)

    return focus_window(_hwnd_int(best))


def minimize_by_pid(pid: int) -> ActionResult:
    if not pid or pid <= 0:
        return ActionResult(ok=False, message="Invalid pid.", pid=pid)
    hwnds = [w for w in list_windows(include_background=True) if w.pid == pid]
    if not hwnds:
        return ActionResult(ok=False, message="No windows found for pid.", pid=pid)
    # Minimize all windows for that pid (common behavior for grouped taskbar apps)
    for w in hwnds:
        minimize_window(w.hwnd)
    return ActionResult(
        ok=True,
        message="Minimized windows for pid.",
        pid=pid,
        extra={"count": len(hwnds)},
    )


def restore_by_pid(pid: int) -> ActionResult:
    if not pid or pid <= 0:
        return ActionResult(ok=False, message="Invalid pid.", pid=pid)
    hwnds = [w for w in list_windows(include_background=True) if w.pid == pid]
    if not hwnds:
        return ActionResult(ok=False, message="No windows found for pid.", pid=pid)
    for w in hwnds:
        restore_window(w.hwnd)
    return ActionResult(
        ok=True,
        message="Restored windows for pid.",
        pid=pid,
        extra={"count": len(hwnds)},
    )


# --------------------------------------------------------------------------------------
# Smart task switcher (Alt+Tab replacement baseline)
# --------------------------------------------------------------------------------------


def get_switch_list(limit: int = 30) -> List[WindowInfo]:
    """
    Return a list similar to Alt+Tab (approx):
    - Taskbar-worthy, visible windows
    - Prefer non-minimized first, then minimized
    - Exclude blank-title windows unless they have appwindow style
    """
    items = list_taskbar_apps()

    # Alt+Tab typically excludes some windows; keep a simple heuristic.
    filtered: List[WindowInfo] = []
    for w in items:
        title = (w.title or "").strip()
        if not title and w.class_name in {
            "Windows.UI.Core.CoreWindow",
            "ApplicationFrameWindow",
        }:
            continue
        filtered.append(w)

    filtered.sort(
        key=lambda w: (
            0 if w.is_foreground else 1,
            0 if not w.is_minimized else 1,
            (w.process_name or "").lower(),
            (w.title or "").lower(),
            w.hwnd,
        )
    )
    if limit and limit > 0:
        return filtered[: int(limit)]
    return filtered


def switch_to_next() -> ActionResult:
    """
    Focus the next window in the switch list.
    """
    switch_list = get_switch_list(limit=50)
    if not switch_list:
        return ActionResult(ok=False, message="No switchable windows found.")

    active = get_active_window()
    if not active:
        return focus_window(switch_list[0].hwnd)

    # Find active index; focus next
    idx = 0
    for i, w in enumerate(switch_list):
        if w.hwnd == active.hwnd:
            idx = i
            break
    next_idx = (idx + 1) % len(switch_list)
    return focus_window(switch_list[next_idx].hwnd)


def switch_to_previous() -> ActionResult:
    switch_list = get_switch_list(limit=50)
    if not switch_list:
        return ActionResult(ok=False, message="No switchable windows found.")

    active = get_active_window()
    if not active:
        return focus_window(switch_list[0].hwnd)

    idx = 0
    for i, w in enumerate(switch_list):
        if w.hwnd == active.hwnd:
            idx = i
            break
    prev_idx = (idx - 1) % len(switch_list)
    return focus_window(switch_list[prev_idx].hwnd)


# --------------------------------------------------------------------------------------
# Realtime event hooks (WinEvent + polling)
# --------------------------------------------------------------------------------------


@dataclass
class TaskbarEvent:
    """
    Normalized event payload for the ERA UI.
    """

    type: str  # "foreground_changed" | "window_shown" | "window_hidden" | "minimize_start" | "minimize_end" | "snapshot"
    ts: float
    window: Optional[WindowInfo] = None
    snapshot: Optional[List[WindowInfo]] = None


class TaskbarWatcher:
    """
    Watches for taskbar/window changes and emits normalized events.

    Usage:
        watcher = TaskbarWatcher(on_event=callback)
        watcher.start()
        ...
        watcher.stop()

    callback receives `TaskbarEvent`.
    """

    def __init__(
        self,
        on_event: Callable[[Dict[str, Any]], None],
        *,
        poll_seconds: float = 1.0,
        include_background: bool = False,
    ) -> None:
        self._on_event = on_event
        self._poll_seconds = float(poll_seconds)
        self._include_background = bool(include_background)

        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

        # WinEvent hook state (lives in the hook thread)
        self._hook_thread: Optional[threading.Thread] = None
        self._hook_stop = threading.Event()
        self._hook_handles: List[int] = []
        self._we_proc: Optional[Any] = None  # keep callback alive

        # Polling state
        self._last_snapshot_keys: set[Tuple[int, int]] = set()  # (hwnd, pid)
        self._last_fg_hwnd: int = 0

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return

        # Initialize snapshot
        snap = self._snapshot()
        self._last_snapshot_keys = {(w.hwnd, w.pid) for w in snap}
        active = get_active_window()
        self._last_fg_hwnd = active.hwnd if active else 0

        # Emit initial snapshot
        self._emit(TaskbarEvent(type="snapshot", ts=time.time(), snapshot=snap))

        self._stop.clear()
        self._hook_stop.clear()

        self._hook_thread = threading.Thread(
            target=self._run_winevent_loop,
            name="TaskbarWatcher.WinEvent",
            daemon=True,
        )
        self._hook_thread.start()

        self._thread = threading.Thread(
            target=self._run_poll_loop,
            name="TaskbarWatcher.Poll",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._hook_stop.set()

        # Attempt to stop WinEvent loop by posting a message
        if self._hook_thread and self._hook_thread.is_alive():
            # Best-effort: WinEvent loop exits when _hook_stop is set; it checks via timeoutless GetMessage,
            # so we need to wake it. PostThreadMessage with WM_NULL.
            try:
                tid = getattr(self, "_hook_thread_id", None)
                if tid:
                    user32.PostThreadMessageW(wt.DWORD(tid), wt.UINT(0), 0, 0)
            except Exception:
                pass

        # No join to avoid blocking shutdown; caller can join if desired.

    def _emit(self, ev: TaskbarEvent) -> None:
        try:
            payload = {
                "type": ev.type,
                "ts": ev.ts,
                "window": asdict(ev.window) if ev.window else None,
                "snapshot": [asdict(w) for w in ev.snapshot] if ev.snapshot else None,
            }
            self._on_event(payload)
        except Exception:
            # Don't let UI callback errors kill watcher threads.
            pass

    def _snapshot(self) -> List[WindowInfo]:
        return list_windows(include_background=self._include_background)

    def _run_poll_loop(self) -> None:
        """
        Poll for create/destroy changes and as a fallback for foreground changes.
        """
        while not self._stop.is_set():
            try:
                snap = self._snapshot()
                keys = {(w.hwnd, w.pid) for w in snap}

                # Detect open/close
                opened = keys - self._last_snapshot_keys
                closed = self._last_snapshot_keys - keys

                if opened or closed:
                    # Emit a snapshot update (simpler for UI reconciliation)
                    self._emit(
                        TaskbarEvent(type="snapshot", ts=time.time(), snapshot=snap)
                    )

                self._last_snapshot_keys = keys

                # Foreground fallback
                active = get_active_window()
                fg_hwnd = active.hwnd if active else 0
                if fg_hwnd and fg_hwnd != self._last_fg_hwnd:
                    self._last_fg_hwnd = fg_hwnd
                    self._emit(
                        TaskbarEvent(
                            type="foreground_changed", ts=time.time(), window=active
                        )
                    )

            except Exception:
                pass

            time.sleep(self._poll_seconds)

    def _run_winevent_loop(self) -> None:
        """
        Create WinEvent hooks and run a message loop.
        """
        # Store thread id for wake-up
        try:
            self._hook_thread_id = kernel32.GetCurrentThreadId()
        except Exception:
            self._hook_thread_id = None

        # Keep callback alive by assigning to self._we_proc
        @WinEventProc
        def _callback(
            hhook, event, hwnd, idObject, idChild, idEventThread, dwmsEventTime
        ):
            try:
                if self._hook_stop.is_set():
                    return
                if idObject != OBJID_WINDOW:
                    return
                if not hwnd:
                    return

                hwnd_i = _hwnd_int(hwnd)
                if hwnd_i == 0:
                    return

                # Only care about taskbar-worthy windows by default
                if not self._include_background and not _is_taskbar_candidate(hwnd):
                    # Still allow foreground event to pass through, because active window might be non-taskbar in edge cases.
                    if event != EVENT_SYSTEM_FOREGROUND:
                        return

                if event == EVENT_SYSTEM_FOREGROUND:
                    w = get_active_window()
                    if w and w.hwnd and w.hwnd != self._last_fg_hwnd:
                        self._last_fg_hwnd = w.hwnd
                        self._emit(
                            TaskbarEvent(
                                type="foreground_changed", ts=time.time(), window=w
                            )
                        )
                    return

                # For show/hide/minimize events, emit window info
                if event in (
                    EVENT_OBJECT_SHOW,
                    EVENT_OBJECT_HIDE,
                    EVENT_SYSTEM_MINIMIZESTART,
                    EVENT_SYSTEM_MINIMIZEEND,
                    EVENT_OBJECT_NAMECHANGE,
                ):
                    wi = _window_info_from_hwnd(hwnd, assume_foreground=False)
                    if not wi:
                        return

                    if event == EVENT_OBJECT_SHOW:
                        self._emit(
                            TaskbarEvent(type="window_shown", ts=time.time(), window=wi)
                        )
                    elif event == EVENT_OBJECT_HIDE:
                        self._emit(
                            TaskbarEvent(
                                type="window_hidden", ts=time.time(), window=wi
                            )
                        )
                    elif event == EVENT_SYSTEM_MINIMIZESTART:
                        self._emit(
                            TaskbarEvent(
                                type="minimize_start", ts=time.time(), window=wi
                            )
                        )
                    elif event == EVENT_SYSTEM_MINIMIZEEND:
                        self._emit(
                            TaskbarEvent(type="minimize_end", ts=time.time(), window=wi)
                        )
                    elif event == EVENT_OBJECT_NAMECHANGE:
                        # title change -> send snapshot for UI reconcile
                        snap = self._snapshot()
                        self._emit(
                            TaskbarEvent(type="snapshot", ts=time.time(), snapshot=snap)
                        )
            except Exception:
                pass

        self._we_proc = _callback

        # Install hooks (range inclusive)
        # Foreground change
        self._hook_handles = []
        try:
            h1 = user32.SetWinEventHook(
                EVENT_SYSTEM_FOREGROUND,
                EVENT_SYSTEM_FOREGROUND,
                0,
                self._we_proc,
                0,
                0,
                WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS,
            )
            if h1:
                self._hook_handles.append(_handle_int(h1))
        except Exception:
            pass

        # Show/Hide/Namechange/Minimize start/end
        try:
            h2 = user32.SetWinEventHook(
                EVENT_OBJECT_SHOW,
                EVENT_OBJECT_NAMECHANGE,
                0,
                self._we_proc,
                0,
                0,
                WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS,
            )
            if h2:
                self._hook_handles.append(_handle_int(h2))
        except Exception:
            pass

        try:
            h3 = user32.SetWinEventHook(
                EVENT_SYSTEM_MINIMIZESTART,
                EVENT_SYSTEM_MINIMIZEEND,
                0,
                self._we_proc,
                0,
                0,
                WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS,
            )
            if h3:
                self._hook_handles.append(_handle_int(h3))
        except Exception:
            pass

        # Message loop
        msg = wt.MSG()
        while not self._hook_stop.is_set():
            # GetMessage blocks; but it returns 0 on WM_QUIT.
            try:
                r = user32.GetMessageW(ctypes.byref(msg), 0, 0, 0)
                if r == 0:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            except Exception:
                time.sleep(0.05)

        # Unhook
        for h in list(self._hook_handles):
            try:
                user32.UnhookWinEvent(wt.HANDLE(h))
            except Exception:
                pass
        self._hook_handles.clear()


# --------------------------------------------------------------------------------------
# Utilities
# --------------------------------------------------------------------------------------


def _quote_windows_arg(s: str) -> str:
    if s is None:
        return ""
    s = str(s)
    if not s:
        return '""'
    if any(c in s for c in (" ", "\t", '"')):
        s = s.replace('"', '\\"')
        return f'"{s}"'
    return s


def _handle_int(h: wt.HANDLE) -> int:
    return int(ctypes.cast(h, ctypes.c_void_p).value or 0)


def _window_info_from_hwnd(
    hwnd: wt.HWND, assume_foreground: bool = False
) -> Optional[WindowInfo]:
    try:
        if not user32.IsWindow(hwnd):
            return None
        hwnd_i = _hwnd_int(hwnd)
        title = _get_window_text(hwnd)
        class_name = _get_class_name(hwnd)
        pid = _get_pid(hwnd)
        exe = _get_exe_path(pid)
        pname = _get_process_name(pid, exe)
        is_min = bool(user32.IsIconic(hwnd))
        is_vis = bool(user32.IsWindowVisible(hwnd))
        is_fg = bool(assume_foreground) or (
            hwnd_i == _hwnd_int(user32.GetForegroundWindow())
        )
        is_taskbar = _is_taskbar_candidate(hwnd)
        return WindowInfo(
            hwnd=hwnd_i,
            title=title,
            class_name=class_name,
            pid=pid,
            exe=exe,
            process_name=pname,
            is_visible=is_vis,
            is_minimized=is_min,
            is_foreground=is_fg,
            is_taskbar_window=is_taskbar,
        )
    except Exception:
        return None


# --------------------------------------------------------------------------------------
# Intent -> Action mapping (AI intents to OS actions)
# --------------------------------------------------------------------------------------


def apply_intent(intent: Dict[str, Any]) -> ActionResult:
    """
    Convert a structured AI intent into an OS action.

    Expected intent shapes (examples):
      {"action":"list_taskbar"}
      {"action":"active_app"}
      {"action":"open_app","command":"notepad","args":[]}
      {"action":"focus","hwnd":123456}
      {"action":"focus","pid":1234}
      {"action":"minimize","hwnd":123}
      {"action":"restore","hwnd":123}
      {"action":"close","hwnd":123}
      {"action":"switch_next"}
      {"action":"switch_prev"}

    Returns ActionResult. For list operations, data is in `extra`.
    """
    if not isinstance(intent, dict):
        return ActionResult(ok=False, message="Intent must be an object.")

    action = str(intent.get("action", "") or "").strip().lower()
    if not action:
        return ActionResult(ok=False, message="Missing intent.action")

    if action in {"list", "list_windows"}:
        include_bg = bool(intent.get("include_background", True))
        windows = list_windows(include_background=include_bg)
        return ActionResult(
            ok=True, message="ok", extra={"windows": [asdict(w) for w in windows]}
        )

    if action in {"list_taskbar", "taskbar_list"}:
        windows = list_taskbar_apps()
        return ActionResult(
            ok=True, message="ok", extra={"windows": [asdict(w) for w in windows]}
        )

    if action in {"active", "active_app", "foreground"}:
        w = get_active_window()
        return ActionResult(
            ok=True, message="ok", extra={"window": asdict(w) if w else None}
        )

    if action in {"open", "open_app", "launch"}:
        cmd = str(intent.get("command", "") or intent.get("app", "") or "").strip()
        args = intent.get("args", None)
        if args is None:
            args = []
        if not isinstance(args, list):
            return ActionResult(ok=False, message="args must be a list.")
        return open_application(cmd, [str(a) for a in args])

    # Actions that accept hwnd or pid
    hwnd = intent.get("hwnd", None)
    pid = intent.get("pid", None)

    if action in {"focus", "activate"}:
        if hwnd:
            return focus_window(int(hwnd))
        if pid:
            return focus_by_pid(int(pid))
        return ActionResult(ok=False, message="focus requires hwnd or pid.")

    if action == "minimize":
        if hwnd:
            return minimize_window(int(hwnd))
        if pid:
            return minimize_by_pid(int(pid))
        return ActionResult(ok=False, message="minimize requires hwnd or pid.")

    if action in {"restore", "unminimize"}:
        if hwnd:
            return restore_window(int(hwnd))
        if pid:
            return restore_by_pid(int(pid))
        return ActionResult(ok=False, message="restore requires hwnd or pid.")

    if action in {"close", "quit"}:
        if hwnd:
            return close_window(
                int(hwnd), wait_seconds=float(intent.get("wait_seconds", 2.0) or 2.0)
            )
        return ActionResult(ok=False, message="close requires hwnd.")

    if action in {"switch_next", "alt_tab_next"}:
        return switch_to_next()

    if action in {"switch_prev", "alt_tab_prev"}:
        return switch_to_previous()

    return ActionResult(ok=False, message=f"Unknown action: {action}")


# --------------------------------------------------------------------------------------
# Serialization helpers
# --------------------------------------------------------------------------------------


def to_dict_list(windows: List[WindowInfo]) -> List[Dict[str, Any]]:
    return [asdict(w) for w in windows]
