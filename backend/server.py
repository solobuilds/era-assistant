import asyncio
import os
import sys

# Fix for asyncio subprocess support on Windows
# MUST BE SET BEFORE OTHER IMPORTS
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

# ---- PyInstaller + TLS fix (Windows) ----
# Your crash:
# ssl.SSLError: could not load the shared library (_ssl.c:4057)
# often happens when the packaged app cannot locate CA certs / OpenSSL pieces properly.
# Point requests/aiohttp to certifi bundle inside the app, if available.
try:
    import certifi  # provided via certifi package

    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())
except Exception:
    pass

import asyncio
import json
import sys
import threading
from datetime import datetime
from pathlib import Path

import socketio
import uvicorn
from fastapi import FastAPI

# Ensure we can import ada
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import ada
from authenticator import FaceAuthenticator
from kasa_agent import KasaAgent

# System tools (Windows 10/11)
from system_tools import (
    browser as sys_browser,
)
from system_tools import (
    file_manager as sys_file_manager,
)
from system_tools import (
    gmail as sys_gmail,
)
from system_tools import (
    internet_speed as sys_internet_speed,
)
from system_tools import (
    monitoring as sys_monitoring,
)
from system_tools import (
    news as sys_news,
)
from system_tools import (
    power as sys_power,
)
from system_tools import (
    quick_settings as sys_quick_settings,
)
from system_tools import (
    recording as sys_recording,
)
from system_tools import (
    screenshots as sys_screenshots,
)
from system_tools import (
    taskbar as sys_taskbar,
)
from system_tools import (
    volume as sys_volume,
)
from system_tools import (
    whatsapp as sys_whatsapp,
)

# Create a Socket.IO server
sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")
app = FastAPI()
app_socketio = socketio.ASGIApp(sio, app)

# -----------------------------
# Taskbar realtime watcher state
# -----------------------------
_taskbar_watcher = None

import signal


# --- SHUTDOWN HANDLER ---
def signal_handler(sig, frame):
    print(f"\n[SERVER] Caught signal {sig}. Exiting gracefully...")
    # Clean up audio loop
    if audio_loop:
        try:
            print("[SERVER] Stopping Audio Loop...")
            audio_loop.stop()
        except:
            pass
    # Force kill
    print("[SERVER] Force exiting...")
    os._exit(0)


signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

# Global state
audio_loop = None
loop_task = None
authenticator = None
kasa_agent = KasaAgent()
SETTINGS_FILE = "settings.json"

# System recording (ffmpeg) server-side singleton (per backend process)
_system_recorder = None

DEFAULT_SETTINGS = {
    "face_auth_enabled": False,  # Default OFF as requested
    "tool_permissions": {
        "generate_cad": True,
        "run_web_agent": True,
        "write_file": True,
        "read_directory": True,
        "read_file": True,
        "create_project": True,
        "switch_project": True,
        "list_projects": True,
        # --- System automation tools (Windows 10/11) ---
        # NOTE: In this codebase, tool_permissions[x] == True means "require UI confirmation".
        #
        # Policy requested:
        # - Power + Delete: confirmation mandatory
        # - Send Gmail/WhatsApp: confirmation by default (AI may bypass only on clear "send/bhej do" intent + explicit args)
        # - Safe read/query/fetch/open actions: NO confirmation by default
        "system_get_monitoring": False,
        "system_open_url": False,
        "system_open_common_destination": False,
        "system_open_app": False,
        "system_take_screenshot": False,
        "system_speed_test": False,
        "system_get_latest_news": False,
        "system_send_gmail": False,
        "system_send_whatsapp": False,
        "system_power_control": True,
        "system_volume_control": False,
        "system_quick_settings": False,
        "system_file_manager": True,
        "system_recording": True,
        "system_play_youtube": False,
        "system_play_spotify": False,
    },
    "printers": [],  # List of {host, port, name, type}
    "kasa_devices": [],  # List of {ip, alias, model}
    "camera_flipped": False,  # Invert cursor horizontal direction
}

SETTINGS = DEFAULT_SETTINGS.copy()


def load_settings():
    global SETTINGS
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r") as f:
                loaded = json.load(f)
                # Merge with defaults to ensure new keys exist
                # Deep merge for tool_permissions would be better but shallow merge of top keys + tool_permissions check is okay for now
                for k, v in loaded.items():
                    if k == "tool_permissions" and isinstance(v, dict):
                        SETTINGS["tool_permissions"].update(v)
                    else:
                        SETTINGS[k] = v
            print(f"Loaded settings: {SETTINGS}")
        except Exception as e:
            print(f"Error loading settings: {e}")


def save_settings():
    try:
        with open(SETTINGS_FILE, "w") as f:
            json.dump(SETTINGS, f, indent=4)
        print("Settings saved.")
    except Exception as e:
        print(f"Error saving settings: {e}")


# Load on startup
load_settings()

authenticator = None
kasa_agent = KasaAgent(known_devices=SETTINGS.get("kasa_devices"))
# tool_permissions is now SETTINGS["tool_permissions"]


@app.on_event("startup")
async def startup_event():
    global _taskbar_watcher

    # Start realtime taskbar watcher (best-effort; Windows-only)
    try:
        # Capture the currently running event loop (FastAPI/Uvicorn loop)
        running_loop = asyncio.get_running_loop()

        def _emit_taskbar_event(payload):
            """
            Feed realtime taskbar events to:
              1) ERA UI (Socket.IO 'taskbar_event')
              2) AudioLoop internal state (if AudioLoop is running)
            """
            # Thread-safe emit from watcher threads: schedule onto captured loop
            try:
                asyncio.run_coroutine_threadsafe(
                    sio.emit("taskbar_event", payload),
                    running_loop,
                )
            except Exception:
                # If scheduling fails (shutdown/race), skip quietly
                pass

            # Keep AudioLoop's internal taskbar state fully synced (best-effort)
            try:
                global audio_loop
                if audio_loop and hasattr(audio_loop, "push_taskbar_event"):
                    audio_loop.push_taskbar_event(payload)
            except Exception:
                pass

        _taskbar_watcher = sys_taskbar.TaskbarWatcher(
            on_event=_emit_taskbar_event,
            poll_seconds=0.8,
            include_background=False,
        )
        _taskbar_watcher.start()
        await sio.emit(
            "system_log",
            {
                "scope": "taskbar",
                "message": "Taskbar watcher started",
                "ts": datetime.now().isoformat(),
            },
        )
    except Exception as e:
        await sio.emit(
            "system_log",
            {
                "scope": "taskbar",
                "message": f"Taskbar watcher failed to start: {e}",
                "ts": datetime.now().isoformat(),
            },
        )
    import sys

    print(f"[SERVER DEBUG] Startup Event Triggered")
    print(f"[SERVER DEBUG] Python Version: {sys.version}")
    try:
        loop = asyncio.get_running_loop()
        print(f"[SERVER DEBUG] Running Loop: {type(loop)}")
        policy = asyncio.get_event_loop_policy()
        print(f"[SERVER DEBUG] Current Policy: {type(policy)}")
    except Exception as e:
        print(f"[SERVER DEBUG] Error checking loop: {e}")

    print("[SERVER] Startup: Initializing Kasa Agent...")
    await kasa_agent.initialize()


@app.get("/status")
async def status():
    return {"status": "running", "service": "E.R.A Backend"}


# -----------------------------
# System Tools Socket.IO Events
# (Used by SystemWindow UI)
# -----------------------------


@sio.event
async def system_open_app(sid, data):
    """
    Opens a Windows application via shell.
    Examples:
      - {"app": "notepad"}
      - {"app": "calc"}
      - {"app": "mspaint"}
      - {"app": "explorer"}
      - {"app": "ms-settings:"}
    """
    app = str((data or {}).get("app", "") or "").strip()
    if not app:
        return {"ok": False, "error": "Missing 'app'."}

    try:
        res = sys_browser.open_app_by_shell(app)
        await sio.emit(
            "system_log",
            {
                "scope": "open_app",
                "message": f"Opened app: {app}",
                "ts": datetime.now().isoformat(),
            },
            room=sid,
        )
        return {
            "ok": True,
            "result": {"ok": res.ok, "target": res.target, "message": res.message},
        }
    except Exception as e:
        await sio.emit(
            "system_log",
            {
                "scope": "open_app",
                "message": f"Failed to open app '{app}': {e}",
                "ts": datetime.now().isoformat(),
            },
            room=sid,
        )
        return {"ok": False, "error": str(e)}


@sio.event
async def system_get_monitoring(sid, data=None):
    """
    Returns system monitoring payload:
      CPU/RAM/Disk/Network/Battery + top processes.
    """
    if data is None:
        data = {}
    try:
        payload = sys_monitoring.get_monitoring_payload(
            cpu_sample_seconds=float(data.get("cpu_sample_seconds", 0.0) or 0.0),
            per_nic=bool(data.get("per_nic", False)),
            top_processes=int(data.get("top_processes", 15) or 15),
            process_sort_by=str(data.get("process_sort_by", "cpu") or "cpu"),
        )
        await sio.emit("system_monitoring", payload, room=sid)
        return {"ok": True, "result": payload}
    except Exception as e:
        await sio.emit(
            "system_log",
            {
                "scope": "monitoring",
                "message": f"{e}",
                "ts": datetime.now().isoformat(),
            },
            room=sid,
        )
        return {"ok": False, "error": str(e)}


@sio.event
async def system_open_url(sid, data):
    url = str((data or {}).get("url", "") or "")
    try:
        res = sys_browser.open_url_default_browser(url)
        return {
            "ok": True,
            "result": {"ok": res.ok, "target": res.target, "message": res.message},
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def system_open_common_destination(sid, data):
    name = str((data or {}).get("name", "") or "")
    prefer_chrome = bool((data or {}).get("prefer_chrome", True))
    try:
        res = sys_browser.open_common_destination(
            name=name, prefer_chrome=prefer_chrome
        )
        return {
            "ok": True,
            "result": {"ok": res.ok, "target": res.target, "message": res.message},
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


# -----------------------------
# Taskbar / Window Control Events
# -----------------------------


@sio.event
async def taskbar_list_windows(sid, data=None):
    """
    Returns all top-level windows (optionally include background/helper windows).
    data: { "include_background": true|false }
    """
    if data is None:
        data = {}
    include_bg = bool(data.get("include_background", True))
    try:
        windows = sys_taskbar.list_windows(include_background=include_bg)
        payload = {"ok": True, "result": {"windows": sys_taskbar.to_dict_list(windows)}}
        await sio.emit("taskbar_snapshot", payload["result"], room=sid)
        return payload
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def taskbar_list_taskbar_apps(sid, data=None):
    """
    Returns windows likely shown in taskbar.
    """
    try:
        windows = sys_taskbar.list_taskbar_apps()
        payload = {"ok": True, "result": {"windows": sys_taskbar.to_dict_list(windows)}}
        await sio.emit("taskbar_snapshot", payload["result"], room=sid)
        return payload
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def taskbar_get_active(sid, data=None):
    """
    Returns the currently active (foreground) window.
    """
    try:
        w = sys_taskbar.get_active_window()
        result = {"window": (w.__dict__ if w else None)}
        await sio.emit("taskbar_active", result, room=sid)
        return {"ok": True, "result": result}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def taskbar_open_app(sid, data):
    """
    Launch app:
      { "command": "notepad", "args": [] }
    """
    cmd = str(
        (data or {}).get("command", "") or (data or {}).get("app", "") or ""
    ).strip()
    args = (data or {}).get("args", []) or []
    if not isinstance(args, list):
        return {"ok": False, "error": "args must be a list"}
    try:
        res = sys_taskbar.open_application(cmd, [str(a) for a in args])
        return {"ok": True, "result": res.__dict__}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def taskbar_focus(sid, data):
    """
    Focus window by hwnd or pid:
      { "hwnd": 123 } OR { "pid": 456 }
    """
    hwnd = (data or {}).get("hwnd", None)
    pid = (data or {}).get("pid", None)
    try:
        if hwnd:
            res = sys_taskbar.focus_window(int(hwnd))
        elif pid:
            res = sys_taskbar.focus_by_pid(int(pid))
        else:
            return {"ok": False, "error": "Missing hwnd or pid"}
        return {"ok": True, "result": res.__dict__}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def taskbar_minimize(sid, data):
    hwnd = (data or {}).get("hwnd", None)
    pid = (data or {}).get("pid", None)
    try:
        if hwnd:
            res = sys_taskbar.minimize_window(int(hwnd))
        elif pid:
            res = sys_taskbar.minimize_by_pid(int(pid))
        else:
            return {"ok": False, "error": "Missing hwnd or pid"}
        return {"ok": True, "result": res.__dict__}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def taskbar_restore(sid, data):
    hwnd = (data or {}).get("hwnd", None)
    pid = (data or {}).get("pid", None)
    try:
        if hwnd:
            res = sys_taskbar.restore_window(int(hwnd))
        elif pid:
            res = sys_taskbar.restore_by_pid(int(pid))
        else:
            return {"ok": False, "error": "Missing hwnd or pid"}
        return {"ok": True, "result": res.__dict__}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def taskbar_close(sid, data):
    hwnd = (data or {}).get("hwnd", None)
    wait_seconds = float((data or {}).get("wait_seconds", 2.0) or 2.0)
    if not hwnd:
        return {"ok": False, "error": "Missing hwnd"}
    try:
        res = sys_taskbar.close_window(int(hwnd), wait_seconds=wait_seconds)
        return {"ok": True, "result": res.__dict__}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def taskbar_switch_next(sid, data=None):
    try:
        res = sys_taskbar.switch_to_next()
        return {"ok": True, "result": res.__dict__}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def taskbar_switch_prev(sid, data=None):
    try:
        res = sys_taskbar.switch_to_previous()
        return {"ok": True, "result": res.__dict__}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def taskbar_apply_intent(sid, data):
    """
    Accept structured AI intent and execute OS action.
    Example:
      { "intent": { "action": "focus", "hwnd": 123 } }
    """
    intent = (data or {}).get("intent", None)
    if not isinstance(intent, dict):
        return {"ok": False, "error": "Missing/invalid intent object"}
    try:
        res = sys_taskbar.apply_intent(intent)
        return {"ok": True, "result": res.__dict__}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def system_play_youtube(sid, data):
    q = str((data or {}).get("query_or_url", "") or "")
    try:
        res = sys_browser.play_youtube(q)
        return {
            "ok": True,
            "result": {"ok": res.ok, "target": res.target, "message": res.message},
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def system_play_spotify(sid, data):
    q = str((data or {}).get("query_or_url", "") or "")
    try:
        res = sys_browser.play_spotify(q)
        return {
            "ok": True,
            "result": {"ok": res.ok, "target": res.target, "message": res.message},
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def system_take_screenshot(sid, data=None):
    if data is None:
        data = {}
    if not audio_loop or not getattr(audio_loop, "project_manager", None):
        return {"ok": False, "error": "Audio loop / project manager not available."}

    try:
        recordings_dir = str(
            audio_loop.project_manager.get_current_project_path() / "recordings"
        )
        res = sys_screenshots.take_screenshot(
            project_recordings_dir=recordings_dir,
            filename=data.get("filename"),
            monitor_index=int(data.get("monitor_index", 1) or 1),
        )
        payload = {
            "ok": res.ok,
            "file_path": res.file_path,
            "width": res.width,
            "height": res.height,
            "message": res.message,
        }
        await sio.emit(
            "system_log",
            {
                "scope": "screenshot",
                "message": f"Saved: {res.file_path}",
                "ts": datetime.now().isoformat(),
            },
            room=sid,
        )
        return {"ok": True, "result": payload}
    except Exception as e:
        await sio.emit(
            "system_log",
            {
                "scope": "screenshot",
                "message": f"{e}",
                "ts": datetime.now().isoformat(),
            },
            room=sid,
        )
        return {"ok": False, "error": str(e)}


@sio.event
async def system_speed_test(sid, data=None):
    if data is None:
        data = {}
    try:
        payload = sys_internet_speed.run_speed_test_payload(
            timeout_s=int(data.get("timeout_s", 15) or 15),
            secure=bool(data.get("secure", True)),
            preferred_server_id=int(data["preferred_server_id"])
            if data.get("preferred_server_id") is not None
            else None,
        )
        return {"ok": True, "result": payload}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def system_get_latest_news(sid, data=None):
    if data is None:
        data = {}
    try:
        payload = sys_news.fetch_latest_news_payload(
            query=data.get("query"),
            topic=data.get("topic"),
            country=data.get("country"),
            language=data.get("language"),
            limit=int(data.get("limit", 10) or 10),
            endpoint=str(data.get("endpoint", "top-headlines") or "top-headlines"),
        )
        return {"ok": True, "result": payload}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def system_send_gmail(sid, data):
    """
    Gmail send via Chrome UI automation (Playwright).
    This is async and may take time; we return immediate ACK and also emit logs.
    """
    data = data or {}

    async def _task():
        try:
            payload = await sys_gmail.send_gmail_via_playwright_payload(
                to_email=str(data.get("to_email", "") or ""),
                subject=str(data.get("subject", "") or ""),
                body=str(data.get("body", "") or ""),
                chrome_user_data_dir=data.get("chrome_user_data_dir"),
                chrome_profile_dir=data.get("chrome_profile_dir"),
                headless=bool(data.get("headless", False)),
                timeout_ms=int(data.get("timeout_ms", 60000) or 60000),
            )
            await sio.emit(
                "system_log",
                {
                    "scope": "gmail",
                    "message": "Gmail send completed.",
                    "ts": datetime.now().isoformat(),
                },
                room=sid,
            )
            await sio.emit(
                "system_log",
                {
                    "scope": "gmail",
                    "message": str(payload),
                    "ts": datetime.now().isoformat(),
                },
                room=sid,
            )
        except Exception as e:
            await sio.emit(
                "system_log",
                {
                    "scope": "gmail",
                    "message": f"Gmail send failed: {e}",
                    "ts": datetime.now().isoformat(),
                },
                room=sid,
            )

    asyncio.create_task(_task())
    return {"ok": True, "result": {"message": "Gmail automation started."}}


@sio.event
async def system_send_whatsapp(sid, data):
    data = data or {}
    try:
        payload = sys_whatsapp.send_whatsapp_message_desktop_payload(
            chat=str(data.get("chat", "") or ""),
            message=str(data.get("message", "") or ""),
            ensure_running=bool(data.get("ensure_running", True)),
            timeout_s=float(data.get("timeout_s", 30.0) or 30.0),
        )
        await sio.emit(
            "system_log",
            {
                "scope": "whatsapp",
                "message": "WhatsApp send triggered.",
                "ts": datetime.now().isoformat(),
            },
            room=sid,
        )
        return {"ok": True, "result": payload}
    except Exception as e:
        await sio.emit(
            "system_log",
            {
                "scope": "whatsapp",
                "message": f"WhatsApp send failed: {e}",
                "ts": datetime.now().isoformat(),
            },
            room=sid,
        )
        return {"ok": False, "error": str(e)}


@sio.event
async def system_power_control(sid, data):
    """
    Power control MUST remain confirmation-mandatory by your policy.
    This event simply exposes execution; UI confirmation is handled by existing tool confirmation flow for AI tools,
    but direct UI button presses will call this. Keep buttons behind UI confirmation in frontend if needed.
    """
    data = data or {}
    action = str(data.get("action", "") or "").strip().lower()
    force = bool(data.get("force", True))
    delay_seconds = int(data.get("delay_seconds", 0) or 0)
    try:
        if action == "shutdown":
            res = sys_power.shutdown(force=force, delay_seconds=delay_seconds)
            return {"ok": True, "result": res.__dict__}
        if action == "restart":
            res = sys_power.restart(force=force, delay_seconds=delay_seconds)
            return {"ok": True, "result": res.__dict__}
        if action == "sleep":
            res = sys_power.sleep()
            return {"ok": True, "result": res.__dict__}
        if action == "logoff":
            res = sys_power.logoff(force=force)
            return {"ok": True, "result": res.__dict__}
        if action == "cancel_shutdown":
            res = sys_power.cancel_shutdown()
            return {"ok": True, "result": res.__dict__}
        return {"ok": False, "error": "Unknown action."}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def system_volume_control(sid, data):
    data = data or {}
    action = str(data.get("action", "") or "").strip().lower()
    try:
        if action == "get":
            st = sys_volume.get_volume_state()
            return {"ok": True, "result": st.__dict__}
        if action == "set_percent":
            st = sys_volume.set_volume_percent(int(data.get("percent", 50) or 50))
            return {"ok": True, "result": st.__dict__}
        if action == "mute":
            st = sys_volume.set_mute(True)
            return {"ok": True, "result": st.__dict__}
        if action == "unmute":
            st = sys_volume.set_mute(False)
            return {"ok": True, "result": st.__dict__}
        if action == "toggle_mute":
            st = sys_volume.toggle_mute()
            return {"ok": True, "result": st.__dict__}
        if action == "up":
            st = sys_volume.volume_up(int(data.get("steps", 5) or 5))
            return {"ok": True, "result": st.__dict__}
        if action == "down":
            st = sys_volume.volume_down(int(data.get("steps", 5) or 5))
            return {"ok": True, "result": st.__dict__}
        return {"ok": False, "error": "Unknown action."}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def system_quick_settings(sid, data):
    data = data or {}
    try:
        res = sys_quick_settings.run_action(str(data.get("action", "") or ""))
        return {
            "ok": True,
            "result": {"ok": res.ok, "action": res.action, "message": res.message},
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def system_file_manager(sid, data):
    """
    File manager operations are restricted to the current project path.
    Delete MUST remain confirmation-mandatory by your policy (frontend should confirm before calling delete).
    """
    data = data or {}
    if not audio_loop or not getattr(audio_loop, "project_manager", None):
        return {"ok": False, "error": "Audio loop / project manager not available."}

    base_dir = str(audio_loop.project_manager.get_current_project_path())
    action = str(data.get("action", "") or "").strip().lower()

    try:
        if action == "list":
            result = sys_file_manager.list_dir(
                base_dir=base_dir,
                path=str(data.get("path", ".") or "."),
                include_hidden=bool(data.get("include_hidden", False)),
                pattern=data.get("pattern"),
                recursive=bool(data.get("recursive", False)),
                limit=int(data.get("limit", 500) or 500),
            )
            return {"ok": True, "result": result}

        if action == "mkdir":
            res = sys_file_manager.mkdir(
                base_dir=base_dir, path=str(data.get("path", "") or "")
            )
            return {"ok": True, "result": res.__dict__}

        if action == "read_text":
            result = sys_file_manager.read_text_file(
                base_dir=base_dir, path=str(data.get("path", "") or "")
            )
            return {"ok": True, "result": result}

        if action == "write_text":
            res = sys_file_manager.write_text_file(
                base_dir=base_dir,
                path=str(data.get("path", "") or ""),
                content=str(data.get("content", "") or ""),
                overwrite=bool(data.get("overwrite", True)),
            )
            return {"ok": True, "result": res.__dict__}

        if action == "copy":
            res = sys_file_manager.copy_path(
                base_dir=base_dir,
                src=str(data.get("src", "") or ""),
                dst=str(data.get("dst", "") or ""),
                overwrite=bool(data.get("overwrite", False)),
            )
            return {"ok": True, "result": res.__dict__}

        if action == "move":
            res = sys_file_manager.move_path(
                base_dir=base_dir,
                src=str(data.get("src", "") or ""),
                dst=str(data.get("dst", "") or ""),
                overwrite=bool(data.get("overwrite", False)),
            )
            return {"ok": True, "result": res.__dict__}

        if action == "open":
            res = sys_file_manager.open_path_in_explorer(
                base_dir=base_dir,
                path=str(data.get("path", "") or ""),
                select=True,
            )
            return {"ok": True, "result": res.__dict__}

        if action == "find":
            result = sys_file_manager.find_files(
                base_dir=base_dir,
                start_path=str(data.get("path", ".") or "."),
                pattern=str(data.get("pattern", "*") or "*"),
                limit=int(data.get("limit", 200) or 200),
            )
            return {"ok": True, "result": result}

        if action == "delete":
            res = sys_file_manager.delete_path(
                base_dir=base_dir,
                path=str(data.get("path", "") or ""),
                recursive=bool(data.get("recursive", True)),
            )
            return {"ok": True, "result": res.__dict__}

        return {"ok": False, "error": "Unknown action."}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@sio.event
async def system_recording(sid, data):
    """
    Recording controls (ffmpeg).
    Outputs under: projects/<ProjectName>/recordings/
    """
    global _system_recorder
    data = data or {}

    if not audio_loop or not getattr(audio_loop, "project_manager", None):
        return {"ok": False, "error": "Audio loop / project manager not available."}

    recordings_dir = str(
        audio_loop.project_manager.get_current_project_path() / "recordings"
    )

    if _system_recorder is None:
        try:
            _system_recorder = sys_recording.FfmpegRecorder(
                project_recordings_dir=recordings_dir
            )
        except Exception as e:
            return {"ok": False, "error": f"Recorder init failed: {e}"}
    else:
        # If project changed, re-init recorder for correct output directory (best-effort)
        try:
            if (
                getattr(_system_recorder, "project_recordings_dir", "")
                != recordings_dir
                and not _system_recorder.is_recording
            ):
                _system_recorder = sys_recording.FfmpegRecorder(
                    project_recordings_dir=recordings_dir
                )
        except Exception:
            pass

    action = str(data.get("action", "") or "").strip().lower()

    try:
        if action == "state":
            payload = _system_recorder.get_state()
            await sio.emit("system_recording_state", payload, room=sid)
            return {"ok": True, "result": payload}

        if action == "list_mics":
            devices = sys_recording.list_dshow_audio_devices()
            payload = {"ok": True, "devices": devices, "count": len(devices)}
            await sio.emit("system_mic_devices", payload, room=sid)
            return {"ok": True, "result": payload}

        if action == "start_screen":
            start = _system_recorder.start_screen_recording(
                filename=data.get("filename"),
                fps=int(data.get("fps", 30) or 30),
                with_mic=bool(data.get("with_mic", True)),
                mic_device_name=data.get("mic_device_name"),
            )
            payload = sys_recording.to_payload(start)
            await sio.emit("system_recording_state", payload, room=sid)
            await sio.emit(
                "system_log",
                {
                    "scope": "recording",
                    "message": f"Started screen recording: {payload.get('file_path')}",
                    "ts": datetime.now().isoformat(),
                },
                room=sid,
            )
            return {"ok": True, "result": payload}

        if action == "start_audio":
            start = _system_recorder.start_audio_recording(
                filename=data.get("filename"),
                mic_device_name=data.get("mic_device_name"),
            )
            payload = sys_recording.to_payload(start)
            await sio.emit("system_recording_state", payload, room=sid)
            await sio.emit(
                "system_log",
                {
                    "scope": "recording",
                    "message": f"Started voice recording: {payload.get('file_path')}",
                    "ts": datetime.now().isoformat(),
                },
                room=sid,
            )
            return {"ok": True, "result": payload}

        if action == "stop":
            stop = _system_recorder.stop(
                wait_timeout_s=float(data.get("timeout_s", 10) or 10)
            )
            payload = sys_recording.to_payload(stop)
            await sio.emit("system_recording_state", payload, room=sid)
            await sio.emit(
                "system_log",
                {
                    "scope": "recording",
                    "message": f"Stopped recording: {payload.get('file_path')}",
                    "ts": datetime.now().isoformat(),
                },
                room=sid,
            )
            return {"ok": True, "result": payload}

        return {"ok": False, "error": "Unknown action."}
    except Exception as e:
        await sio.emit(
            "system_log",
            {
                "scope": "recording",
                "message": f"Recording error: {e}",
                "ts": datetime.now().isoformat(),
            },
            room=sid,
        )
        return {"ok": False, "error": str(e)}


@sio.event
async def connect(sid, environ):
    print(f"Client connected: {sid}")
    await sio.emit("status", {"msg": "Connected to E.R.A Backend"}, room=sid)

    global authenticator

    # Callback for Auth Status
    async def on_auth_status(is_auth):
        print(f"[SERVER] Auth status change: {is_auth}")
        await sio.emit("auth_status", {"authenticated": is_auth})

        # Auto-start AudioLoop as soon as auth becomes true
        if is_auth:
            try:
                await start_audio(sid, {"muted": True})
            except Exception as e:
                print(f"[SERVER] Auto-start audio on auth status failed: {e}")

    # Callback for Auth Camera Frames
    async def on_auth_frame(frame_b64):
        await sio.emit("auth_frame", {"image": frame_b64})

    # Initialize Authenticator if not already done
    if authenticator is None:
        authenticator = FaceAuthenticator(
            reference_image_path="reference.jpg",
            on_status_change=on_auth_status,
            on_frame=on_auth_frame,
        )

    # Check if already authenticated or needs to start
    if authenticator.authenticated:
        await sio.emit("auth_status", {"authenticated": True})
        # Auto-start AudioLoop immediately for this connection
        try:
            await start_audio(sid, {"muted": True})
        except Exception as e:
            print(f"[SERVER] Auto-start audio on connect failed: {e}")
    else:
        # Check Settings for Auth
        if SETTINGS.get("face_auth_enabled", False):
            await sio.emit("auth_status", {"authenticated": False})
            # Start the auth loop in background
            asyncio.create_task(authenticator.start_authentication_loop())
        else:
            # Bypass Auth
            print("Face Auth Disabled. Auto-authenticating.")
            # We don't change authenticator state to true to avoid confusion if re-enabled?
            # Or we should just tell client it's auth'd.
            await sio.emit("auth_status", {"authenticated": True})
            # Auto-start AudioLoop immediately for this connection
            try:
                await start_audio(sid, {"muted": True})
            except Exception as e:
                print(f"[SERVER] Auto-start audio on connect failed: {e}")


@sio.event
async def disconnect(sid):
    print(f"Client disconnected: {sid}")


@sio.event
async def start_audio(sid, data=None):
    global audio_loop, loop_task

    # Optional: Block if not authenticated
    # Only block if auth is ENABLED and not authenticated
    if SETTINGS.get("face_auth_enabled", False):
        if authenticator and not authenticator.authenticated:
            print("Blocked start_audio: Not authenticated.")
            await sio.emit("error", {"msg": "Authentication Required"})
            return

    print("Starting Audio Loop...")

    device_index = None
    device_name = None
    if data:
        if "device_index" in data:
            device_index = data["device_index"]
        if "device_name" in data:
            device_name = data["device_name"]

    print(f"Using input device: Name='{device_name}', Index={device_index}")

    if audio_loop:
        if loop_task and (loop_task.done() or loop_task.cancelled()):
            print(
                "Audio loop task appeared finished/cancelled. Clearing and restarting..."
            )
            audio_loop = None
            loop_task = None
        else:
            print("Audio loop already running. Re-connecting client to session.")
            await sio.emit("status", {"msg": "E.R.A Already Running"})
            return

    # Callback to send audio data to frontend
    def on_audio_data(data_bytes):
        # We need to schedule this on the event loop
        # This is high frequency, so we might want to downsample or batch if it's too much
        asyncio.create_task(sio.emit("audio_data", {"data": list(data_bytes)}))

    # Callback to send CAL data to frontend
    def on_cad_data(data):
        info = (
            f"{len(data.get('vertices', []))} vertices"
            if "vertices" in data
            else f"{len(data.get('data', ''))} bytes (STL)"
        )
        print(f"Sending CAD data to frontend: {info}")
        asyncio.create_task(sio.emit("cad_data", data))

    # Callback to send Browser data to frontend
    def on_web_data(data):
        print(
            f"Sending Browser data to frontend: {len(data.get('log', ''))} chars logs"
        )
        asyncio.create_task(sio.emit("browser_frame", data))

    # Callback to send Transcription data to frontend
    def on_transcription(data):
        # data = {"sender": "User"|"ERA", "text": "..."}
        asyncio.create_task(sio.emit("transcription", data))

    # Callback to send Confirmation Request to frontend
    def on_tool_confirmation(data):
        # data = {"id": "uuid", "tool": "tool_name", "args": {...}}
        print(f"Requesting confirmation for tool: {data.get('tool')}")
        asyncio.create_task(sio.emit("tool_confirmation_request", data))

    # Callback to send CAD status to frontend
    def on_cad_status(status):
        # status can be:
        # - a string like "generating" (from ada.py handle_cad_request)
        # - a dict with {status, attempt, max_attempts, error} (from CadAgent)
        if isinstance(status, dict):
            print(
                f"Sending CAD Status: {status.get('status')} (attempt {status.get('attempt')}/{status.get('max_attempts')})"
            )
            asyncio.create_task(sio.emit("cad_status", status))
        else:
            # Legacy: simple string
            print(f"Sending CAD Status: {status}")
            asyncio.create_task(sio.emit("cad_status", {"status": status}))

    # Callback to send CAD thoughts to frontend (streaming)
    def on_cad_thought(thought_text):
        asyncio.create_task(sio.emit("cad_thought", {"text": thought_text}))

    # Callback to send Project Update to frontend
    def on_project_update(project_name):
        print(f"Sending Project Update: {project_name}")
        asyncio.create_task(sio.emit("project_update", {"project": project_name}))

    # Callback to send Device Update to frontend
    def on_device_update(devices):
        # devices is a list of dicts
        print(f"Sending Kasa Device Update: {len(devices)} devices")
        asyncio.create_task(sio.emit("kasa_devices", devices))

    # Callback to send Error to frontend
    def on_error(msg):
        print(f"Sending Error to frontend: {msg}")
        asyncio.create_task(sio.emit("error", {"msg": msg}))

    # Initialize ERA
    try:
        print(f"Initializing AudioLoop with device_index={device_index}")
        audio_loop = ada.AudioLoop(
            video_mode="none",
            on_audio_data=on_audio_data,
            on_cad_data=on_cad_data,
            on_web_data=on_web_data,
            on_transcription=on_transcription,
            on_tool_confirmation=on_tool_confirmation,
            on_cad_status=on_cad_status,
            on_cad_thought=on_cad_thought,
            on_project_update=on_project_update,
            on_device_update=on_device_update,
            on_error=on_error,
            on_taskbar_update=lambda payload: asyncio.create_task(
                sio.emit("taskbar_event", payload)
            ),
            input_device_index=device_index,
            input_device_name=device_name,
            kasa_agent=kasa_agent,
        )
        print("AudioLoop initialized successfully.")

        # Apply current permissions
        audio_loop.update_permissions(SETTINGS["tool_permissions"])

        # Check initial mute state
        if data and data.get("muted", False):
            print("Starting with Audio Paused")
            audio_loop.set_paused(True)

        print("Creating asyncio task for AudioLoop.run()")
        loop_task = asyncio.create_task(audio_loop.run())

        # Add a done callback to catch silent failures in the loop
        def handle_loop_exit(task):
            try:
                task.result()
            except asyncio.CancelledError:
                print("Audio Loop Cancelled")
            except Exception as e:
                print(f"Audio Loop Crashed: {e}")
                # You could emit 'error' here if you have context

        loop_task.add_done_callback(handle_loop_exit)

        print("Emitting 'E.R.A Started'")
        await sio.emit("status", {"msg": "E.R.A Started"})

        # Load saved printers
        saved_printers = SETTINGS.get("printers", [])
        if saved_printers and audio_loop.printer_agent:
            print(f"[SERVER] Loading {len(saved_printers)} saved printers...")
            for p in saved_printers:
                audio_loop.printer_agent.add_printer_manually(
                    name=p.get("name", p["host"]),
                    host=p["host"],
                    port=p.get("port", 80),
                    printer_type=p.get("type", "moonraker"),
                    camera_url=p.get("camera_url"),
                )

        # Start Printer Monitor
        asyncio.create_task(monitor_printers_loop())

    except Exception as e:
        print(f"CRITICAL ERROR STARTING ERA: {e}")
        import traceback

        traceback.print_exc()
        await sio.emit("error", {"msg": f"Failed to start: {str(e)}"})
        audio_loop = None  # Ensure we can try again


async def monitor_printers_loop():
    """Background task to query printer status periodically."""
    print("[SERVER] Starting Printer Monitor Loop")
    while audio_loop and audio_loop.printer_agent:
        try:
            agent = audio_loop.printer_agent
            if not agent.printers:
                await asyncio.sleep(5)
                continue

            tasks = []
            for host, printer in agent.printers.items():
                if printer.printer_type.value != "unknown":
                    tasks.append(agent.get_print_status(host))

            if tasks:
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for res in results:
                    if isinstance(res, Exception):
                        pass  # Ignore errors for now
                    elif res:
                        # res is PrintStatus object
                        await sio.emit("print_status_update", res.to_dict())

        except asyncio.CancelledError:
            print("[SERVER] Printer Monitor Cancelled")
            break
        except Exception as e:
            print(f"[SERVER] Monitor Loop Error: {e}")

        await asyncio.sleep(2)  # Update every 2 seconds for responsiveness


@sio.event
async def stop_audio(sid):
    global audio_loop
    if audio_loop:
        audio_loop.stop()
        print("Stopping Audio Loop")
        audio_loop = None
        await sio.emit("status", {"msg": "E.R.A Stopped"})


@sio.event
async def pause_audio(sid):
    global audio_loop
    if audio_loop:
        audio_loop.set_paused(True)
        print("Pausing Audio")
        await sio.emit("status", {"msg": "Audio Paused"})


@sio.event
async def resume_audio(sid):
    global audio_loop
    if audio_loop:
        audio_loop.set_paused(False)
        print("Resuming Audio")
        await sio.emit("status", {"msg": "Audio Resumed"})


@sio.event
async def confirm_tool(sid, data):
    # data: { "id": "...", "confirmed": True/False }
    request_id = data.get("id")
    confirmed = data.get("confirmed", False)

    print(
        f"[SERVER DEBUG] Received confirmation response for {request_id}: {confirmed}"
    )

    if audio_loop:
        audio_loop.resolve_tool_confirmation(request_id, confirmed)
    else:
        print("Audio loop not active, cannot resolve confirmation.")


@sio.event
async def shutdown(sid, data=None):
    """Gracefully shutdown the server when the application closes."""
    global audio_loop, loop_task, authenticator, _taskbar_watcher

    print("[SERVER] ========================================")
    print("[SERVER] SHUTDOWN SIGNAL RECEIVED FROM FRONTEND")
    print("[SERVER] ========================================")

    # Stop taskbar watcher (if running)
    if _taskbar_watcher:
        try:
            print("[SERVER] Stopping Taskbar Watcher...")
            _taskbar_watcher.stop()
        except Exception as e:
            print(f"[SERVER] Failed to stop Taskbar Watcher: {e}")
        finally:
            _taskbar_watcher = None

    # Stop audio loop
    if audio_loop:
        print("[SERVER] Stopping Audio Loop...")
        audio_loop.stop()
        audio_loop = None

    # Cancel the loop task if running
    if loop_task and not loop_task.done():
        print("[SERVER] Cancelling loop task...")
        loop_task.cancel()
        loop_task = None

    # Stop authenticator if running
    if authenticator:
        print("[SERVER] Stopping Authenticator...")
        authenticator.stop()

    print("[SERVER] Graceful shutdown complete. Terminating process...")

    # Force exit immediately - os._exit bypasses cleanup but ensures termination
    os._exit(0)


@sio.event
async def user_input(sid, data):
    text = data.get("text")
    print(f"[SERVER DEBUG] User input received: '{text}'")

    if not audio_loop:
        print("[SERVER DEBUG] [Error] Audio loop is None. Cannot send text.")
        return

    if not audio_loop.session:
        print("[SERVER DEBUG] [Error] Session is None. Cannot send text.")
        return

    if text:
        print(f"[SERVER DEBUG] Sending message to model: '{text}'")

        # Log User Input to Project History
        if audio_loop and audio_loop.project_manager:
            audio_loop.project_manager.log_chat("User", text)

        # Use the same 'send' method that worked for audio, as 'send_realtime_input' and 'send_client_content' seem unstable in this env
        # INJECT VIDEO FRAME IF AVAILABLE (VAD-style logic for Text Input)
        if audio_loop and audio_loop._latest_image_payload:
            print(f"[SERVER DEBUG] Piggybacking video frame with text input.")
            try:
                # Send frame first
                await audio_loop.session.send(
                    input=audio_loop._latest_image_payload, end_of_turn=False
                )
            except Exception as e:
                print(f"[SERVER DEBUG] Failed to send piggyback frame: {e}")

        await audio_loop.session.send(input=text, end_of_turn=True)
        print(f"[SERVER DEBUG] Message sent to model successfully.")


import json
from datetime import datetime
from pathlib import Path

# ... (imports)


@sio.event
async def video_frame(sid, data):
    # data should contain 'image' which is binary (blob) or base64 encoded
    image_data = data.get("image")
    if image_data and audio_loop:
        # We don't await this because we don't want to block the socket handler
        # But send_frame is async, so we create a task
        asyncio.create_task(audio_loop.send_frame(image_data))


@sio.event
async def save_memory(sid, data):
    try:
        messages = data.get("messages", [])
        if not messages:
            print("No messages to save.")
            return

        # Ensure directory exists
        memory_dir = Path("long_term_memory")
        memory_dir.mkdir(exist_ok=True)

        # Generate filename
        # Use provided filename if available, else timestamp
        provided_name = data.get("filename")

        if provided_name:
            # Simple sanitization
            if not provided_name.endswith(".txt"):
                provided_name += ".txt"
            # Prevent directory traversal
            filename = memory_dir / Path(provided_name).name
        else:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = memory_dir / f"memory_{timestamp}.txt"

        # Write to file
        with open(filename, "w", encoding="utf-8") as f:
            for msg in messages:
                sender = msg.get("sender", "Unknown")
                text = msg.get("text", "")
        print(f"Conversation saved to {filename}")
        await sio.emit("status", {"msg": "Memory Saved Successfully"})

    except Exception as e:
        print(f"Error saving memory: {e}")
        await sio.emit("error", {"msg": f"Failed to save memory: {str(e)}"})


@sio.event
async def upload_memory(sid, data):
    print(f"Received memory upload request")
    try:
        memory_text = data.get("memory", "")
        if not memory_text:
            print("No memory data provided.")
            return

        if not audio_loop:
            print("[SERVER DEBUG] [Error] Audio loop is None. Cannot load memory.")
            await sio.emit("error", {"msg": "System not ready (Audio Loop inactive)"})
            return

        if not audio_loop.session:
            print("[SERVER DEBUG] [Error] Session is None. Cannot load memory.")
            await sio.emit("error", {"msg": "System not ready (No active session)"})
            return

        # Send to model
        print("Sending memory context to model...")
        context_msg = f"System Notification: The user has uploaded a long-term memory file. Please load the following context into your understanding. The format is a text log of previous conversations:\n\n{memory_text}"

        await audio_loop.session.send(input=context_msg, end_of_turn=True)
        print("Memory context sent successfully.")
        await sio.emit("status", {"msg": "Memory Loaded into Context"})

    except Exception as e:
        print(f"Error uploading memory: {e}")
        await sio.emit("error", {"msg": f"Failed to upload memory: {str(e)}"})


@sio.event
async def discover_kasa(sid):
    print(f"Received discover_kasa request")
    try:
        devices = await kasa_agent.discover_devices()
        await sio.emit("kasa_devices", devices)
        await sio.emit("status", {"msg": f"Found {len(devices)} Kasa devices"})

        # Save to settings
        # devices is a list of full device info dicts. minimizing for storage.
        saved_devices = []
        for d in devices:
            saved_devices.append(
                {"ip": d["ip"], "alias": d["alias"], "model": d["model"]}
            )

        # Merge with existing to preserve any manual overrides?
        # For now, just overwrite with latest scan result + previously known if we want to be fancy,
        # but user asked for "Any new devices that are scanned are added there".
        # A simple full persistence of current state is safest.
        SETTINGS["kasa_devices"] = saved_devices
        save_settings()
        print(f"[SERVER] Saved {len(saved_devices)} Kasa devices to settings.")

    except Exception as e:
        print(f"Error discovering kasa: {e}")
        await sio.emit("error", {"msg": f"Kasa Discovery Failed: {str(e)}"})


@sio.event
async def iterate_cad(sid, data):
    # data: { prompt: "make it bigger" }
    prompt = data.get("prompt")
    print(f"Received iterate_cad request: '{prompt}'")

    if not audio_loop or not audio_loop.cad_agent:
        await sio.emit("error", {"msg": "CAD Agent not available"})
        return

    try:
        # Notify user work has started
        await sio.emit("status", {"msg": "Iterating design..."})
        await sio.emit("cad_status", {"status": "generating"})

        # Call the agent with project path
        cad_output_dir = str(
            audio_loop.project_manager.get_current_project_path() / "cad"
        )
        result = await audio_loop.cad_agent.iterate_prototype(
            prompt, output_dir=cad_output_dir
        )

        if result:
            info = f"{len(result.get('data', ''))} bytes (STL)"
            print(f"Sending updated CAD data: {info}")
            await sio.emit("cad_data", result)
            # Save to Project
            if "file_path" in result:
                saved_path = audio_loop.project_manager.save_cad_artifact(
                    result["file_path"], prompt
                )
                if saved_path:
                    print(f"[SERVER] Saved iterated CAD to {saved_path}")

            await sio.emit("status", {"msg": "Design updated"})
        else:
            await sio.emit("error", {"msg": "Failed to update design"})

    except Exception as e:
        print(f"Error iterating CAD: {e}")
        await sio.emit("error", {"msg": f"Iteration Error: {str(e)}"})


@sio.event
async def generate_cad(sid, data):
    # data: { prompt: "make a cube" }
    prompt = data.get("prompt")
    print(f"Received generate_cad request: '{prompt}'")

    if not audio_loop or not audio_loop.cad_agent:
        await sio.emit("error", {"msg": "CAD Agent not available"})
        return

    try:
        await sio.emit("status", {"msg": "Generating new design..."})
        await sio.emit("cad_status", {"status": "generating"})

        # Use generate_prototype based on prompt with project path
        cad_output_dir = str(
            audio_loop.project_manager.get_current_project_path() / "cad"
        )
        result = await audio_loop.cad_agent.generate_prototype(
            prompt, output_dir=cad_output_dir
        )

        if result:
            info = f"{len(result.get('data', ''))} bytes (STL)"
            print(f"Sending newly generated CAD data: {info}")
            await sio.emit("cad_data", result)

            # Save to Project
            if "file_path" in result:
                saved_path = audio_loop.project_manager.save_cad_artifact(
                    result["file_path"], prompt
                )
                if saved_path:
                    print(f"[SERVER] Saved generated CAD to {saved_path}")

            await sio.emit("status", {"msg": "Design generated"})
        else:
            await sio.emit("error", {"msg": "Failed to generate design"})

    except Exception as e:
        print(f"Error generating CAD: {e}")
        await sio.emit("error", {"msg": f"Generation Error: {str(e)}"})


@sio.event
async def prompt_web_agent(sid, data):
    """
    DISABLED: Legacy WebAgent prompt handler.

    We are not using the WebAgent browser stream UI for now.
    Keep the event name to avoid frontend breakage, but route the prompt
    into the new Jarvis browser control path instead.
    """
    prompt = (data.get("prompt") or "").strip()
    print(
        f"[SERVER] Received browser control prompt (legacy prompt_web_agent): '{prompt}'"
    )

    if not audio_loop or not getattr(audio_loop, "jarvis_browser_agent", None):
        await sio.emit("error", {"msg": "Browser Control not available"})
        return

    try:
        await sio.emit("status", {"msg": "Browser Control running..."})

        # IMPORTANT: Jarvis browser control uses Playwright Sync internally.
        # Running it directly inside this asyncio handler would cause:
        #   "Playwright Sync API inside the asyncio loop"
        # So we run it in a worker thread.
        import asyncio

        # Capture the currently running event loop (safe in async context)
        loop = asyncio.get_running_loop()

        def _run_sync():
            # This callback will emit live frames/logs to the frontend
            def update_frontend(image_b64, log_text):
                # schedule socket emit back onto the main loop thread-safely
                asyncio.run_coroutine_threadsafe(
                    sio.emit(
                        "browser_frame", {"image": image_b64, "log": log_text}, to=sid
                    ),
                    loop,
                )

            # Execute command
            return audio_loop.jarvis_browser_agent.handle_command(
                prompt,
                confirmed=False,
                update_callback=update_frontend,
            )

        result = await asyncio.to_thread(_run_sync)

        # If confirmation is required, inform frontend explicitly (no auto-confirm).
        if isinstance(result, dict) and result.get("needs_confirmation"):
            await sio.emit(
                "status",
                {
                    "msg": "Confirmation required (payment/deletion). Say 'confirm' or 'cancel'."
                },
            )

        await sio.emit("status", {"msg": "Browser Control finished"})
        # Also send result as a final log line
        await sio.emit(
            "browser_frame", {"image": None, "log": f"Result: {result}"}, to=sid
        )

    except Exception as e:
        print(f"[SERVER] Error running Browser Control via prompt_web_agent: {e}")
        await sio.emit("error", {"msg": f"Browser Control Error: {str(e)}"})


@sio.event
async def discover_printers(sid):
    print("Received discover_printers request")

    # If audio_loop isn't ready yet, return saved printers from settings
    if not audio_loop or not audio_loop.printer_agent:
        saved_printers = SETTINGS.get("printers", [])
        if saved_printers:
            # Convert saved printers to the expected format
            printer_list = []
            for p in saved_printers:
                printer_list.append(
                    {
                        "name": p.get("name", p["host"]),
                        "host": p["host"],
                        "port": p.get("port", 80),
                        "printer_type": p.get("type", "unknown"),
                        "camera_url": p.get("camera_url"),
                    }
                )
            print(
                f"[SERVER] Returning {len(printer_list)} saved printers (audio_loop not ready)"
            )
            await sio.emit("printer_list", printer_list)
            return
        else:
            await sio.emit("printer_list", [])
            await sio.emit(
                "status", {"msg": "Connect to E.R.A to enable printer discovery"}
            )
            return

    try:
        printers = await audio_loop.printer_agent.discover_printers()
        await sio.emit("printer_list", printers)
        await sio.emit("status", {"msg": f"Found {len(printers)} printers"})
    except Exception as e:
        print(f"Error discovering printers: {e}")
        await sio.emit("error", {"msg": f"Printer Discovery Failed: {str(e)}"})


@sio.event
async def add_printer(sid, data):
    # data: { host: "192.168.1.50", name: "My Printer", type: "moonraker" }
    raw_host = data.get("host")
    name = data.get("name") or raw_host
    ptype = data.get("type", "moonraker")

    # Parse port if present
    if ":" in raw_host:
        host, port_str = raw_host.split(":")
        port = int(port_str)
    else:
        host = raw_host
        port = 80

    print(f"Received add_printer request: {host}:{port} ({ptype})")

    if not audio_loop or not audio_loop.printer_agent:
        await sio.emit("error", {"msg": "Printer Agent not available"})
        return

    try:
        # Add manually
        camera_url = data.get("camera_url")
        printer = audio_loop.printer_agent.add_printer_manually(
            name, host, port=port, printer_type=ptype, camera_url=camera_url
        )

        # Save to settings
        new_printer_config = {
            "name": name,
            "host": host,
            "port": port,
            "type": ptype,
            "camera_url": camera_url,
        }

        # Check if already exists to avoid duplicates
        exists = False
        for p in SETTINGS.get("printers", []):
            if p["host"] == host and p["port"] == port:
                exists = True
                break

        if not exists:
            if "printers" not in SETTINGS:
                SETTINGS["printers"] = []
            SETTINGS["printers"].append(new_printer_config)
            save_settings()
            print(f"[SERVER] Saved printer {name} to settings.")

        # Probe to confirm/correct type
        print(f"Probing {host} to confirm type...")
        # Try port 7125 (Moonraker) and 4408 (Fluidd/K1)
        ports_to_try = [80, 7125, 4408]

        actual_type = "unknown"
        for port in ports_to_try:
            found_type = await audio_loop.printer_agent._probe_printer_type(host, port)
            if found_type.value != "unknown":
                actual_type = found_type
                # Update port if different
                if port != 80:
                    printer.port = port
                break

        if actual_type != "unknown" and actual_type != printer.printer_type:
            printer.printer_type = actual_type
            print(f"Corrected type to {actual_type.value} on port {printer.port}")

        # Refresh list for everyone
        printers = [p.to_dict() for p in audio_loop.printer_agent.printers.values()]
        await sio.emit("printer_list", printers)
        await sio.emit("status", {"msg": f"Added printer: {name}"})

    except Exception as e:
        print(f"Error adding printer: {e}")
        await sio.emit("error", {"msg": f"Failed to add printer: {str(e)}"})


@sio.event
async def print_stl(sid, data):
    print(f"Received print_stl request: {data}")
    # data: { stl_path: "path/to.stl" | "current", printer: "name_or_ip", profile: "optional" }

    if not audio_loop or not audio_loop.printer_agent:
        await sio.emit("error", {"msg": "Printer Agent not available"})
        return

    try:
        stl_path = data.get("stl_path", "current")
        printer_name = data.get("printer")
        profile = data.get("profile")

        if not printer_name:
            await sio.emit("error", {"msg": "No printer specified"})
            return

        await sio.emit("status", {"msg": f"Preparing print for {printer_name}..."})

        # Get current project path for resolution
        current_project_path = None
        if audio_loop and audio_loop.project_manager:
            current_project_path = str(
                audio_loop.project_manager.get_current_project_path()
            )
            print(f"[SERVER DEBUG] Using project path: {current_project_path}")

        # Resolve STL path before slicing so we can preview it
        resolved_stl = audio_loop.printer_agent._resolve_file_path(
            stl_path, current_project_path
        )

        if resolved_stl and os.path.exists(resolved_stl):
            # Open the STL in the CAD module for preview
            try:
                import base64

                with open(resolved_stl, "rb") as f:
                    stl_data = f.read()
                stl_b64 = base64.b64encode(stl_data).decode("utf-8")
                stl_filename = os.path.basename(resolved_stl)

                print(f"[SERVER] Opening STL in CAD module: {stl_filename}")
                await sio.emit(
                    "cad_data",
                    {"format": "stl", "data": stl_b64, "filename": stl_filename},
                )
            except Exception as e:
                print(f"[SERVER] Warning: Could not preview STL: {e}")

        # Progress Callback
        async def on_slicing_progress(percent, message):
            await sio.emit(
                "slicing_progress",
                {"printer": printer_name, "percent": percent, "message": message},
            )
            if percent < 100:
                await sio.emit("status", {"msg": f"Slicing: {percent}%"})

        result = await audio_loop.printer_agent.print_stl(
            stl_path,
            printer_name,
            profile,
            progress_callback=on_slicing_progress,
            root_path=current_project_path,
        )

        await sio.emit("print_result", result)
        await sio.emit(
            "status", {"msg": f"Print Job: {result.get('status', 'unknown')}"}
        )

    except Exception as e:
        print(f"Error printing STL: {e}")
        await sio.emit("error", {"msg": f"Print Failed: {str(e)}"})


@sio.event
async def get_slicer_profiles(sid):
    """Get available OrcaSlicer profiles for manual selection."""
    print("Received get_slicer_profiles request")
    if not audio_loop or not audio_loop.printer_agent:
        await sio.emit("error", {"msg": "Printer Agent not available"})
        return

    try:
        profiles = audio_loop.printer_agent.get_available_profiles()
        await sio.emit("slicer_profiles", profiles)
    except Exception as e:
        print(f"Error getting slicer profiles: {e}")
        await sio.emit("error", {"msg": f"Failed to get profiles: {str(e)}"})


@sio.event
async def control_kasa(sid, data):
    # data: { ip, action: "on"|"off"|"brightness"|"color", value: ... }
    ip = data.get("ip")
    action = data.get("action")
    print(f"Kasa Control: {ip} -> {action}")

    try:
        success = False
        if action == "on":
            success = await kasa_agent.turn_on(ip)
        elif action == "off":
            success = await kasa_agent.turn_off(ip)
        elif action == "brightness":
            val = data.get("value")
            success = await kasa_agent.set_brightness(ip, val)
        elif action == "color":
            # value is {h, s, v} - convert to tuple for set_color
            h = data.get("value", {}).get("h", 0)
            s = data.get("value", {}).get("s", 100)
            v = data.get("value", {}).get("v", 100)
            success = await kasa_agent.set_color(ip, (h, s, v))

        if success:
            await sio.emit(
                "kasa_update",
                {
                    "ip": ip,
                    "is_on": True
                    if action == "on"
                    else (False if action == "off" else None),
                    "brightness": data.get("value") if action == "brightness" else None,
                },
            )

        else:
            await sio.emit("error", {"msg": f"Failed to control device {ip}"})

    except Exception as e:
        print(f"Error controlling kasa: {e}")
        await sio.emit("error", {"msg": f"Kasa Control Error: {str(e)}"})


@sio.event
async def get_settings(sid):
    await sio.emit("settings", SETTINGS)


@sio.event
async def update_settings(sid, data):
    # Generic update
    print(f"Updating settings: {data}")

    # Handle specific keys if needed
    if "tool_permissions" in data:
        SETTINGS["tool_permissions"].update(data["tool_permissions"])
        if audio_loop:
            audio_loop.update_permissions(SETTINGS["tool_permissions"])

    if "face_auth_enabled" in data:
        SETTINGS["face_auth_enabled"] = data["face_auth_enabled"]
        # If turned OFF, maybe emit auth status true?
        if not data["face_auth_enabled"]:
            await sio.emit("auth_status", {"authenticated": True})
            # Stop auth loop if running?
            if authenticator:
                authenticator.stop()

    if "camera_flipped" in data:
        SETTINGS["camera_flipped"] = data["camera_flipped"]
        print(f"[SERVER] Camera flip set to: {data['camera_flipped']}")

    save_settings()
    # Broadcast new full settings
    await sio.emit("settings", SETTINGS)


# Deprecated/Mapped for compatibility if frontend still uses specific events
@sio.event
async def get_tool_permissions(sid):
    await sio.emit("tool_permissions", SETTINGS["tool_permissions"])


@sio.event
async def update_tool_permissions(sid, data):
    print(f"Updating permissions (legacy event): {data}")
    SETTINGS["tool_permissions"].update(data)
    save_settings()

    if audio_loop:
        audio_loop.update_permissions(SETTINGS["tool_permissions"])
    # Broadcast update to all
    await sio.emit("tool_permissions", SETTINGS["tool_permissions"])


if __name__ == "__main__":
    uvicorn.run(
        app_socketio,
        host="127.0.0.1",
        port=8000,
        reload=False,  # Reload enabled causes spawn of worker which might miss the event loop policy patch
        loop="asyncio",
        reload_excludes=["temp_cad_gen.py", "output.stl", "*.stl"],
    )
