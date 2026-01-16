import argparse
import asyncio
import base64
import io
import math
import os
import struct
import sys
import time
import traceback

import cv2
import mss
import PIL.Image
import pyaudio
from dotenv import load_dotenv
from google import genai
from google.genai import types

if sys.version_info < (3, 11, 0):
    import exceptiongroup
    import taskgroup

    asyncio.TaskGroup = taskgroup.TaskGroup
    asyncio.ExceptionGroup = exceptiongroup.ExceptionGroup

# System automation tool modules (Windows 10/11)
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
from tools import tools_list

FORMAT = pyaudio.paInt16
CHANNELS = 1
SEND_SAMPLE_RATE = 16000
RECEIVE_SAMPLE_RATE = 24000
CHUNK_SIZE = 1024

MODEL = "models/gemini-2.5-flash-native-audio-preview-12-2025"
DEFAULT_MODE = "camera"

load_dotenv()
client = genai.Client(
    http_options={"api_version": "v1beta"}, api_key=os.getenv("GEMINI_API_KEY")
)

# Function definitions
generate_cad = {
    "name": "generate_cad",
    "description": "Generates a 3D CAD model based on a prompt.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "prompt": {
                "type": "STRING",
                "description": "The description of the object to generate.",
            }
        },
        "required": ["prompt"],
    },
    "behavior": "NON_BLOCKING",
}

run_web_agent = {
    "name": "run_web_agent",
    "description": "Opens a web browser and performs a task according to the prompt.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "prompt": {
                "type": "STRING",
                "description": "The detailed instructions for the web browser agent.",
            }
        },
        "required": ["prompt"],
    },
    "behavior": "NON_BLOCKING",
}

# New: Real-time Jarvis browser control tool (NL -> immediate actions)
browser_control_command = {
    "name": "browser_control_command",
    "description": "Control Chrome like a human assistant using natural language (Hindi/Hinglish/English). Supports tabs, scrolling, clicking, typing, copy/paste, reading content. Risky actions require confirmation.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "command": {
                "type": "STRING",
                "description": "Natural language browser command, e.g. 'Neeche scroll karo', 'Is button pe click karo', 'Google pe search karo iPhone 15 price'.",
            },
            "confirmed": {
                "type": "BOOLEAN",
                "description": "Set true only after user confirms a risky action (payments/deletes/submits/account actions).",
                "default": False,
            },
        },
        "required": ["command"],
    },
}

create_project_tool = {
    "name": "create_project",
    "description": "Creates a new project folder to organize files.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "name": {"type": "STRING", "description": "The name of the new project."}
        },
        "required": ["name"],
    },
}

switch_project_tool = {
    "name": "switch_project",
    "description": "Switches the current active project context.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "name": {
                "type": "STRING",
                "description": "The name of the project to switch to.",
            }
        },
        "required": ["name"],
    },
}

list_projects_tool = {
    "name": "list_projects",
    "description": "Lists all available projects.",
    "parameters": {
        "type": "OBJECT",
        "properties": {},
    },
}

list_smart_devices_tool = {
    "name": "list_smart_devices",
    "description": "Lists all available smart home devices (lights, plugs, etc.) on the network.",
    "parameters": {
        "type": "OBJECT",
        "properties": {},
    },
}

control_light_tool = {
    "name": "control_light",
    "description": "Controls a smart light device.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "target": {
                "type": "STRING",
                "description": "The IP address of the device to control. Always prefer the IP address over the alias for reliability.",
            },
            "action": {
                "type": "STRING",
                "description": "The action to perform: 'turn_on', 'turn_off', or 'set'.",
            },
            "brightness": {
                "type": "INTEGER",
                "description": "Optional brightness level (0-100).",
            },
            "color": {
                "type": "STRING",
                "description": "Optional color name (e.g., 'red', 'cool white') or 'warm'.",
            },
        },
        "required": ["target", "action"],
    },
}

discover_printers_tool = {
    "name": "discover_printers",
    "description": "Discovers 3D printers available on the local network.",
    "parameters": {
        "type": "OBJECT",
        "properties": {},
    },
}

print_stl_tool = {
    "name": "print_stl",
    "description": "Prints an STL file to a 3D printer. Handles slicing the STL to G-code and uploading to the printer.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "stl_path": {
                "type": "STRING",
                "description": "Path to STL file, or 'current' for the most recent CAD model.",
            },
            "printer": {"type": "STRING", "description": "Printer name or IP address."},
            "profile": {
                "type": "STRING",
                "description": "Optional slicer profile name.",
            },
        },
        "required": ["stl_path", "printer"],
    },
}

get_print_status_tool = {
    "name": "get_print_status",
    "description": "Gets the current status of a 3D printer including progress, time remaining, and temperatures.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "printer": {"type": "STRING", "description": "Printer name or IP address."}
        },
        "required": ["printer"],
    },
}

iterate_cad_tool = {
    "name": "iterate_cad",
    "description": "Modifies or iterates on the current CAD design based on user feedback. Use this when the user asks to adjust, change, modify, or iterate on the existing 3D model (e.g., 'make it taller', 'add a handle', 'reduce the thickness').",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "prompt": {
                "type": "STRING",
                "description": "The changes or modifications to apply to the current design.",
            }
        },
        "required": ["prompt"],
    },
    "behavior": "NON_BLOCKING",
}

tools = [
    {"google_search": {}},
    {
        "function_declarations": [
            generate_cad,
            # run_web_agent,  # DISABLED: avoid authorization popups; use browser_control_command for browsing
            browser_control_command,
            create_project_tool,
            switch_project_tool,
            list_projects_tool,
            list_smart_devices_tool,
            control_light_tool,
            discover_printers_tool,
            print_stl_tool,
            get_print_status_tool,
            iterate_cad_tool,
        ]
        + tools_list[0]["function_declarations"][1:]
    },
]

# --- CONFIG UPDATE: Enabled Transcription ---
config = types.LiveConnectConfig(
    response_modalities=["AUDIO"],
    # We switch these from [] to {} to enable them with default settings
    output_audio_transcription={},
    input_audio_transcription={},
    system_instruction="Your name is Era, which stands for Endearing Radiant Assistant. "
    "You have a witty and charming personality. "
    "Your creator is Gaurav Yadav, and you address him as 'Sir, Master, Boss'. "
    "When answering, respond using complete and concise sentences to keep a quick pacing and keep the conversation flowing. "
    "You have a fun personality. "
    "\n\n"
    "IMPORTANT TOOLING RULES (Windows 10/11):\n"
    "1) If the user asks to open any Windows application (e.g., Notepad, Calculator, Paint, Settings, File Explorer), "
    "you MUST call the tool `system_open_app` with an appropriate `app` value (e.g., 'notepad', 'calc', 'mspaint', 'explorer', 'ms-settings:'). "
    "Do not refuse these requests.\n"
    "2) If the user asks to change volume (increase/decrease/mute/unmute/set volume %), you MUST call the tool `system_volume_control` "
    "using action values: 'up', 'down', 'mute', 'unmute', 'toggle_mute', or 'set_percent' (with 'percent'). "
    "Do not attempt to adjust volume via quick settings UI.\n"
    "3) If the user asks to open quick settings, use `system_quick_settings` only for opening panels (quick settings, notification center, settings, etc.). "
    "Do not use quick settings for volume changes.\n"
    "\n"
    "TASKBAR / WINDOW MANAGEMENT (Realtime) — REQUIRED RULES:\n"
    "A) If the user asks anything about the Windows taskbar, running apps, open windows, active app, switching apps, minimizing/restoring, focusing, or closing apps,\n"
    "   you MUST use the Taskbar tools (Socket.IO events) and NOT guess.\n"
    "B) Always prefer targeting a window by `hwnd` when available. Use `pid` only when user refers to an app by name and you need to pick the best main window.\n"
    "C) Before acting (focus/minimize/restore/close), you SHOULD first fetch state using `taskbar_list_taskbar_apps` or `taskbar_get_active`,\n"
    "   unless the user already gave an explicit `hwnd` or `pid`.\n"
    "D) If multiple windows match (example: multiple Chrome windows), ask a clarification question or present the top candidates (title + process_name + pid).\n"
    "E) For closing apps: use `taskbar_close` (safe WM_CLOSE). Do NOT force-kill processes unless the user explicitly asks.\n"
    "F) For switching apps: use `taskbar_switch_next` / `taskbar_switch_prev` (Alt+Tab replacement baseline).\n"
    "G) If a focus/minimize/close action fails, consider Windows elevation boundary; tell the user it may require running ERA as Administrator.\n"
    "H) You may receive realtime taskbar updates via `taskbar_event` (snapshot/foreground_changed/window_shown/window_hidden/minimize_start/minimize_end).\n"
    "   Use these updates to keep your understanding of currently open/active apps correct.\n"
    "\n"
    "TASKBAR ACTION CHEATSHEET (what to call):\n"
    "- See open apps on taskbar: `taskbar_list_taskbar_apps`\n"
    "- See all windows (including background): `taskbar_list_windows` with {include_background:true}\n"
    "- Get current active app: `taskbar_get_active`\n"
    "- Open app: `taskbar_open_app` with {command,args}\n"
    "- Focus app: `taskbar_focus` with {hwnd} or {pid}\n"
    "- Minimize/Restore: `taskbar_minimize` / `taskbar_restore` with {hwnd} or {pid}\n"
    "- Close safely: `taskbar_close` with {hwnd}\n"
    "- Switch: `taskbar_switch_next` / `taskbar_switch_prev`\n"
    "\n"
    "BROWSER CONTROL (Chrome) — PRIMARY RULES:\n"
    "A) For ANY browser automation request (open website, Google search, click, scroll, fill forms, copy/paste, tab control), "
    "you MUST use the tool `browser_control_command`.\n"
    "B) Do NOT use `run_web_agent` for normal browsing/searching. `run_web_agent` is ONLY for complex, long, multi-step autonomous web research tasks.\n"
    "C) When user says:\n"
    "   - 'google par/pe <query> search karo' OR 'search <query>' OR 'open chrome and search <query>'\n"
    "     → call `browser_control_command` with a command that performs a Google search in Chrome.\n"
    "   - 'google.com kholo' OR '<site>.com kholo/open/visit'\n"
    "     → call `browser_control_command` to navigate to that site in Chrome.\n"
    "D) If a browser action is risky, ask confirmation ONLY for:\n"
    "   1) Payments / checkout / purchase flows\n"
    "   2) Deletions / destructive removals\n"
    "   For all other actions (including login/submit/continue), proceed without confirmation.\n"
    "E) If the tool result indicates `needs_confirmation=true`, ask the user: "
    "'Confirm (haan) ya Cancel (nahi)?' and then re-call `browser_control_command` with `confirmed=true` only after confirmation.\n"
    "\n"
    "COMMAND NORMALIZATION HINTS:\n"
    "- If the user says 'open chrome and search <query>', treat it as: open Google in Chrome and search the query.\n"
    "- Keep the command in Hindi/Hinglish/English as user said; do not require technical terms.\n",
    tools=tools,
    speech_config=types.SpeechConfig(
        voice_config=types.VoiceConfig(
            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Kore")
        )
    ),
)

pya = pyaudio.PyAudio()

from browser_control.browsercontrol import SafetyConfirmationRequired
from browser_control.jarvis_browser_agent import JarvisBrowserAgent
from cad_agent import CadAgent
from kasa_agent import KasaAgent
from printer_agent import PrinterAgent
from web_agent import WebAgent


class AudioLoop:
    def __init__(
        self,
        video_mode=DEFAULT_MODE,
        on_audio_data=None,
        on_video_frame=None,
        on_cad_data=None,
        on_web_data=None,
        on_transcription=None,
        on_tool_confirmation=None,
        on_cad_status=None,
        on_cad_thought=None,
        on_project_update=None,
        on_device_update=None,
        on_error=None,
        input_device_index=None,
        input_device_name=None,
        output_device_index=None,
        kasa_agent=None,
        on_taskbar_update=None,
    ):
        self.video_mode = video_mode
        self.on_audio_data = on_audio_data
        self.on_video_frame = on_video_frame
        self.on_cad_data = on_cad_data
        self.on_web_data = on_web_data
        self.on_transcription = on_transcription
        self.on_tool_confirmation = on_tool_confirmation
        self.on_cad_status = on_cad_status
        self.on_cad_thought = on_cad_thought
        self.on_project_update = on_project_update
        self.on_device_update = on_device_update
        self.on_error = on_error
        self.input_device_index = input_device_index
        self.input_device_name = input_device_name
        self.output_device_index = output_device_index
        self.on_taskbar_update = on_taskbar_update

        # -----------------------------
        # Tool permissions + confirmations (MUST exist before server calls update_permissions)
        # -----------------------------
        self.permissions = {}  # Default Empty (Will treat unset as True)
        self._pending_confirmations = {}

        # -----------------------------
        # Taskbar realtime state (synced from server taskbar_event)
        # -----------------------------
        self.taskbar_state = {
            "last_snapshot_ts": 0.0,
            "windows": [],
            "by_hwnd": {},
            "active_hwnd": None,
            "active": None,
            "last_event_ts": 0.0,
        }

        # Queue for realtime taskbar updates coming from backend server.
        # The server should call `audio_loop.push_taskbar_event(payload)` whenever it receives taskbar_event.
        import asyncio

        self._taskbar_update_queue: asyncio.Queue = asyncio.Queue()
        self._taskbar_last_injected_ts = 0.0
        self._taskbar_inject_min_interval_s = 0.35

        self.audio_in_queue = None
        self.out_queue = None
        self.paused = False

        self.chat_buffer = {"sender": None, "text": ""}  # For aggregating chunks

        # Track last transcription text to calculate deltas (Gemini sends cumulative text)
        self._last_input_transcription = ""
        self._last_output_transcription = ""

        self.audio_in_queue = None
        self.out_queue = None
        self.paused = False

        self.session = None

        # -----------------------------
        # Taskbar realtime sync helpers (init-time)
        # -----------------------------
        def _normalize_taskbar_window(w):
            # Keep only stable keys to avoid huge payloads.
            if not isinstance(w, dict):
                return None
            return {
                "hwnd": w.get("hwnd"),
                "title": w.get("title") or "",
                "class_name": w.get("class_name") or "",
                "pid": w.get("pid"),
                "exe": w.get("exe"),
                "process_name": w.get("process_name"),
                "is_visible": bool(w.get("is_visible", False)),
                "is_minimized": bool(w.get("is_minimized", False)),
                "is_foreground": bool(w.get("is_foreground", False)),
                "is_taskbar_window": bool(w.get("is_taskbar_window", False)),
            }

        self._normalize_taskbar_window = _normalize_taskbar_window

        # Create CadAgent with thought callback
        def handle_cad_thought(thought_text):
            if self.on_cad_thought:
                self.on_cad_thought(thought_text)

        def handle_cad_status(status_info):
            if self.on_cad_status:
                self.on_cad_status(status_info)

        self.cad_agent = CadAgent(
            on_thought=handle_cad_thought, on_status=handle_cad_status
        )
        self.web_agent = WebAgent()
        self.kasa_agent = kasa_agent if kasa_agent else KasaAgent()
        self.printer_agent = PrinterAgent()

        # New: Jarvis-style browser control session (reusable)
        self.jarvis_browser_agent = JarvisBrowserAgent()

        self.send_text_task = None
        self.stop_event = asyncio.Event()

        # Video buffering state
        self._latest_image_payload = None
        # VAD State
        self._is_speaking = False
        self._silence_start_time = None

        # Initialize ProjectManager
        from project_manager import ProjectManager

        current_dir = os.path.dirname(os.path.abspath(__file__))
        project_root = os.path.dirname(current_dir)
        self.project_manager = ProjectManager(project_root)

        # Recorder state (ffmpeg) - one active recorder per AudioLoop
        self._recorder = None

    # -----------------------------
    # Taskbar realtime sync API (called by server)
    # -----------------------------
    def _apply_taskbar_snapshot(self, windows_list):
        try:
            if not isinstance(windows_list, list):
                return
            norm = []
            by_hwnd = {}
            active = None
            active_hwnd = None
            for w in windows_list:
                nw = self._normalize_taskbar_window(w)
                if not nw:
                    continue
                norm.append(nw)
                hwnd = nw.get("hwnd")
                if hwnd:
                    by_hwnd[int(hwnd)] = nw
                if nw.get("is_foreground"):
                    active = nw
                    active_hwnd = nw.get("hwnd")
            self.taskbar_state["windows"] = norm
            self.taskbar_state["by_hwnd"] = by_hwnd
            self.taskbar_state["active"] = active
            self.taskbar_state["active_hwnd"] = active_hwnd
            self.taskbar_state["last_snapshot_ts"] = time.time()
        except Exception:
            pass

    def _apply_taskbar_event(self, payload):
        try:
            if not isinstance(payload, dict):
                return

            ev_type = str(payload.get("type", "") or "")
            self.taskbar_state["last_event_ts"] = time.time()

            # Snapshot is authoritative
            if ev_type == "snapshot" and isinstance(payload.get("snapshot"), list):
                self._apply_taskbar_snapshot(payload.get("snapshot"))
                return

            # Window-level updates
            w = payload.get("window", None)
            nw = self._normalize_taskbar_window(w) if isinstance(w, dict) else None
            if not nw:
                return

            hwnd = nw.get("hwnd")
            if hwnd:
                hwnd = int(hwnd)

            if ev_type == "foreground_changed":
                self.taskbar_state["active"] = nw
                self.taskbar_state["active_hwnd"] = hwnd
                if hwnd:
                    self.taskbar_state["by_hwnd"][hwnd] = nw
                for h, ww in list(self.taskbar_state["by_hwnd"].items()):
                    if h != hwnd and isinstance(ww, dict):
                        ww["is_foreground"] = False
                return

            if ev_type in (
                "window_shown",
                "window_hidden",
                "minimize_start",
                "minimize_end",
            ):
                if hwnd:
                    self.taskbar_state["by_hwnd"][hwnd] = nw
                return
        except Exception:
            pass

    def push_taskbar_event(self, payload):
        """
        Called by the backend server when a realtime taskbar_event arrives.
        """
        try:
            self._apply_taskbar_event(payload)

            # Optional UI sync callback
            if self.on_taskbar_update:
                try:
                    self.on_taskbar_update(payload)
                except Exception:
                    pass

            # Non-blocking enqueue for model injection
            try:
                self._taskbar_update_queue.put_nowait(payload)
            except Exception:
                pass
        except Exception:
            pass

    async def _drain_taskbar_updates_to_model(self):
        """
        Sends small, throttled System Notifications to the model so it stays synced.
        """
        if not self.session:
            return

        # Throttle
        now = time.time()
        if (now - self._taskbar_last_injected_ts) < self._taskbar_inject_min_interval_s:
            return

        # Drain a few events; keep only the last one
        latest = None
        try:
            for _ in range(8):
                latest = self._taskbar_update_queue.get_nowait()
        except Exception:
            latest = None

        if not latest or not isinstance(latest, dict):
            return

        ev_type = str(latest.get("type", "") or "")
        if ev_type == "snapshot":
            snap = latest.get("snapshot", []) or []
            active = self.taskbar_state.get("active") or {}
            active_title = (
                active.get("title") or active.get("process_name") or ""
            ).strip()
            msg = f"System Notification (Taskbar Snapshot): open_windows={len(snap)}"
            if active_title:
                msg += f", active='{active_title}'"
        else:
            w = (
                latest.get("window", {})
                if isinstance(latest.get("window"), dict)
                else {}
            )
            title = str(w.get("title") or w.get("process_name") or "").strip()
            pid = w.get("pid", None)
            if title:
                msg = f"System Notification (Taskbar): {ev_type} -> '{title}'"
            else:
                msg = f"System Notification (Taskbar): {ev_type}"
            if pid:
                msg += f" (pid={pid})"

        try:
            await self.session.send(input=msg, end_of_turn=False)
            self._taskbar_last_injected_ts = now
        except Exception:
            pass

        # NOTE:
        # AudioLoop initialization code must NOT live inside this method.
        # Keep taskbar injection lightweight and side-effect free.
        return

    def flush_chat(self):
        """Forces the current chat buffer to be written to log."""
        if self.chat_buffer["sender"] and self.chat_buffer["text"].strip():
            self.project_manager.log_chat(
                self.chat_buffer["sender"], self.chat_buffer["text"]
            )
            self.chat_buffer = {"sender": None, "text": ""}
        # Reset transcription tracking for new turn
        self._last_input_transcription = ""
        self._last_output_transcription = ""

    def update_permissions(self, new_perms):
        print(f"[ERA DEBUG] [CONFIG] Updating tool permissions: {new_perms}")
        self.permissions.update(new_perms)

    def set_paused(self, paused):
        self.paused = paused

    def stop(self):
        self.stop_event.set()

    def resolve_tool_confirmation(self, request_id, confirmed):
        print(
            f"[ERA DEBUG] [RESOLVE] resolve_tool_confirmation called. ID: {request_id}, Confirmed: {confirmed}"
        )
        if request_id in self._pending_confirmations:
            future = self._pending_confirmations[request_id]
            if not future.done():
                print(
                    f"[ERA DEBUG] [RESOLVE] Future found and pending. Setting result to: {confirmed}"
                )
                future.set_result(confirmed)
            else:
                print(
                    f"[ERA DEBUG] [WARN] Request {request_id} future already done. Result: {future.result()}"
                )
        else:
            print(
                f"[ERA DEBUG] [WARN] Confirmation Request {request_id} not found in pending dict. Keys: {list(self._pending_confirmations.keys())}"
            )

    def clear_audio_queue(self):
        """Clears the queue of pending audio chunks to stop playback immediately."""
        try:
            count = 0
            while not self.audio_in_queue.empty():
                self.audio_in_queue.get_nowait()
                count += 1
            if count > 0:
                print(
                    f"[ERA DEBUG] [AUDIO] Cleared {count} chunks from playback queue due to interruption."
                )
        except Exception as e:
            print(f"[ERA DEBUG] [ERR] Failed to clear audio queue: {e}")

    async def send_frame(self, frame_data):
        # Update the latest frame payload
        if isinstance(frame_data, bytes):
            b64_data = base64.b64encode(frame_data).decode("utf-8")
        else:
            b64_data = frame_data

        # Store as the designated "next frame to send"
        self._latest_image_payload = {"mime_type": "image/jpeg", "data": b64_data}
        # No event signal needed - listen_audio pulls it

    async def send_realtime(self):
        while True:
            msg = await self.out_queue.get()
            await self.session.send(input=msg, end_of_turn=False)

    async def listen_audio(self):
        mic_info = pya.get_default_input_device_info()

        # Resolve Input Device by Name if provided
        resolved_input_device_index = None

        if self.input_device_name:
            print(
                f"[ERA] Attempting to find input device matching: '{self.input_device_name}'"
            )
            count = pya.get_device_count()
            best_match = None

            for i in range(count):
                try:
                    info = pya.get_device_info_by_index(i)
                    if info["maxInputChannels"] > 0:
                        name = info.get("name", "")
                        # Simple case-insensitive check
                        if (
                            self.input_device_name.lower() in name.lower()
                            or name.lower() in self.input_device_name.lower()
                        ):
                            print(f"   Candidate {i}: {name}")
                            # Prioritize exact match or very close match if possible, but first match is okay for now
                            resolved_input_device_index = i
                            best_match = name
                            break
                except Exception:
                    continue

            if resolved_input_device_index is not None:
                print(
                    f"[ERA] Resolved input device '{self.input_device_name}' to index {resolved_input_device_index} ({best_match})"
                )
            else:
                print(
                    f"[ERA] Could not find device matching '{self.input_device_name}'. Checking index..."
                )

        # Fallback to index if Name lookup failed or wasn't provided
        if resolved_input_device_index is None and self.input_device_index is not None:
            try:
                resolved_input_device_index = int(self.input_device_index)
                print(
                    f"[ERA] Requesting Input Device Index: {resolved_input_device_index}"
                )
            except ValueError:
                print(
                    f"[ERA] Invalid device index '{self.input_device_index}', reverting to default."
                )
                resolved_input_device_index = None

        if resolved_input_device_index is None:
            print("[ERA] Using Default Input Device")

        try:
            self.audio_stream = await asyncio.to_thread(
                pya.open,
                format=FORMAT,
                channels=CHANNELS,
                rate=SEND_SAMPLE_RATE,
                input=True,
                input_device_index=resolved_input_device_index
                if resolved_input_device_index is not None
                else mic_info["index"],
                frames_per_buffer=CHUNK_SIZE,
            )
        except OSError as e:
            print(f"[ERA] [ERR] Failed to open audio input stream: {e}")
            print(
                "[ERA] [WARN] Audio features will be disabled. Please check microphone permissions."
            )
            return

        if __debug__:
            kwargs = {"exception_on_overflow": False}
        else:
            kwargs = {}

        # VAD Constants
        VAD_THRESHOLD = (
            800  # Adj based on mic sensitivity (800 is conservative for 16-bit)
        )
        SILENCE_DURATION = 0.5  # Seconds of silence to consider "done speaking"

        while True:
            if self.paused:
                await asyncio.sleep(0.1)
                continue

            try:
                data = await asyncio.to_thread(
                    self.audio_stream.read, CHUNK_SIZE, **kwargs
                )

                # 1. Send Audio
                if self.out_queue:
                    await self.out_queue.put({"data": data, "mime_type": "audio/pcm"})

                # 2. VAD Logic for Video
                # rms = audioop.rms(data, 2)
                # Replacement for audioop.rms(data, 2)
                count = len(data) // 2
                if count > 0:
                    shorts = struct.unpack(f"<{count}h", data)
                    sum_squares = sum(s**2 for s in shorts)
                    rms = int(math.sqrt(sum_squares / count))
                else:
                    rms = 0

                if rms > VAD_THRESHOLD:
                    # Speech Detected
                    self._silence_start_time = None

                    if not self._is_speaking:
                        # NEW Speech Utterance Started
                        self._is_speaking = True
                        print(
                            f"[ERA DEBUG] [VAD] Speech Detected (RMS: {rms}). Sending Video Frame."
                        )

                        # Send ONE frame
                        if self._latest_image_payload and self.out_queue:
                            await self.out_queue.put(self._latest_image_payload)
                        else:
                            print(
                                f"[ERA DEBUG] [VAD] No video frame available to send."
                            )

                else:
                    # Silence
                    if self._is_speaking:
                        if self._silence_start_time is None:
                            self._silence_start_time = time.time()

                        elif time.time() - self._silence_start_time > SILENCE_DURATION:
                            # Silence confirmed, reset state
                            print(
                                f"[ERA DEBUG] [VAD] Silence detected. Resetting speech state."
                            )
                            self._is_speaking = False
                            self._silence_start_time = None

            except Exception as e:
                print(f"Error reading audio: {e}")
                await asyncio.sleep(0.1)

    async def handle_cad_request(self, prompt):
        print(
            f"[ERA DEBUG] [CAD] Background Task Started: handle_cad_request('{prompt}')"
        )
        if self.on_cad_status:
            self.on_cad_status("generating")

        # Auto-create project if stuck in temp
        if self.project_manager.current_project == "temp":
            import datetime

            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            new_project_name = f"Project_{timestamp}"
            print(f"[ERA DEBUG] [CAD] Auto-creating project: {new_project_name}")

            success, msg = self.project_manager.create_project(new_project_name)
            if success:
                self.project_manager.switch_project(new_project_name)
                # Notify User (Optional, or rely on update)
                try:
                    await self.session.send(
                        input=f"System Notification: Automatic Project Creation. Switched to new project '{new_project_name}'.",
                        end_of_turn=False,
                    )
                    if self.on_project_update:
                        self.on_project_update(new_project_name)
                except Exception as e:
                    print(f"[ERA DEBUG] [ERR] Failed to notify auto-project: {e}")

        # Get project cad folder path
        cad_output_dir = str(self.project_manager.get_current_project_path() / "cad")

        # Call the secondary agent with project path
        cad_data = await self.cad_agent.generate_prototype(
            prompt, output_dir=cad_output_dir
        )

        if cad_data:
            print(f"[ERA DEBUG] [OK] CadAgent returned data successfully.")
            print(
                f"[ERA DEBUG] [INFO] Data Check: {len(cad_data.get('vertices', []))} vertices, {len(cad_data.get('edges', []))} edges."
            )

            if self.on_cad_data:
                print(f"[ERA DEBUG] [SEND] Dispatching data to frontend callback...")
                self.on_cad_data(cad_data)
                print(f"[ERA DEBUG] [SENT] Dispatch complete.")

            # Save to Project
            if "file_path" in cad_data:
                self.project_manager.save_cad_artifact(cad_data["file_path"], prompt)
            else:
                # Fallback (legacy support)
                self.project_manager.save_cad_artifact("output.stl", prompt)

            # Notify the model that the task is done - this triggers speech about completion
            completion_msg = "System Notification: CAD generation is complete! The 3D model is now displayed for the user. Let them know it's ready."
            try:
                await self.session.send(input=completion_msg, end_of_turn=True)
                print(f"[ERA DEBUG] [NOTE] Sent completion notification to model.")
            except Exception as e:
                print(f"[ERA DEBUG] [ERR] Failed to send completion notification: {e}")

        else:
            print(f"[ERA DEBUG] [ERR] CadAgent returned None.")
            # Optionally notify failure
            try:
                await self.session.send(
                    input="System Notification: CAD generation failed.",
                    end_of_turn=True,
                )
            except Exception:
                pass

    async def handle_write_file(self, path, content):
        print(f"[ERA DEBUG] [FS] Writing file: '{path}'")

        # Auto-create project if stuck in temp
        if self.project_manager.current_project == "temp":
            import datetime

            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            new_project_name = f"Project_{timestamp}"
            print(f"[ERA DEBUG] [FS] Auto-creating project: {new_project_name}")

            success, msg = self.project_manager.create_project(new_project_name)
            if success:
                self.project_manager.switch_project(new_project_name)
                # Notify User
                try:
                    await self.session.send(
                        input=f"System Notification: Automatic Project Creation. Switched to new project '{new_project_name}'.",
                        end_of_turn=False,
                    )
                    if self.on_project_update:
                        self.on_project_update(new_project_name)
                except Exception as e:
                    print(f"[ERA DEBUG] [ERR] Failed to notify auto-project: {e}")

        # Force path to be relative to current project
        # If absolute path is provided, we try to strip it or just ignore it and use basename
        filename = os.path.basename(path)

        # If path contained subdirectories (e.g. "backend/server.py"), preserving that structure might be desired IF it's within the project.
        # But for safety, and per user request to "always create the file in the project",
        # we will root it in the current project path.

        current_project_path = self.project_manager.get_current_project_path()
        final_path = (
            current_project_path / filename
        )  # Simple flat structure for now, or allow relative?

        # If the user specifically wanted a subfolder, they might have provided "sub/file.txt".
        # Let's support relative paths if they don't start with /
        if not os.path.isabs(path):
            final_path = current_project_path / path

        print(f"[ERA DEBUG] [FS] Resolved path: '{final_path}'")

        try:
            # Ensure parent exists
            os.makedirs(os.path.dirname(final_path), exist_ok=True)
            with open(final_path, "w", encoding="utf-8") as f:
                f.write(content)
            result = f"File '{final_path.name}' written successfully to project '{self.project_manager.current_project}'."
        except Exception as e:
            result = f"Failed to write file '{path}': {str(e)}"

        print(f"[ERA DEBUG] [FS] Result: {result}")
        try:
            await self.session.send(
                input=f"System Notification: {result}", end_of_turn=True
            )
        except Exception as e:
            print(f"[ERA DEBUG] [ERR] Failed to send fs result: {e}")

    async def handle_read_directory(self, path):
        print(f"[ERA DEBUG] [FS] Reading directory: '{path}'")
        try:
            if not os.path.exists(path):
                result = f"Directory '{path}' does not exist."
            else:
                items = os.listdir(path)
                result = f"Contents of '{path}': {', '.join(items)}"
        except Exception as e:
            result = f"Failed to read directory '{path}': {str(e)}"

        print(f"[ERA DEBUG] [FS] Result: {result}")
        try:
            await self.session.send(
                input=f"System Notification: {result}", end_of_turn=True
            )
        except Exception as e:
            print(f"[ERA DEBUG] [ERR] Failed to send fs result: {e}")

    async def handle_read_file(self, path):
        print(f"[ERA DEBUG] [FS] Reading file: '{path}'")
        try:
            if not os.path.exists(path):
                result = f"File '{path}' does not exist."
            else:
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()
                result = f"Content of '{path}':\n{content}"
        except Exception as e:
            result = f"Failed to read file '{path}': {str(e)}"

        print(f"[ERA DEBUG] [FS] Result: {result}")
        try:
            await self.session.send(
                input=f"System Notification: {result}", end_of_turn=True
            )
        except Exception as e:
            print(f"[ERA DEBUG] [ERR] Failed to send fs result: {e}")

    async def handle_web_agent_request(self, prompt):
        """
        Existing LLM-driven WebAgent (computer-use model).
        Kept as-is for long tasks.
        """
        print(f"[ERA DEBUG] [WEB] Web Agent Task: '{prompt}'")

        async def update_frontend(image_b64, log_text):
            if self.on_web_data:
                self.on_web_data({"image": image_b64, "log": log_text})

        # Run the web agent and wait for it to return
        result = await self.web_agent.run_task(prompt, update_callback=update_frontend)
        print(f"[ERA DEBUG] [WEB] Web Agent Task Returned: {result}")

        # Send the final result back to the main model
        try:
            await self.session.send(
                input=f"System Notification: Web Agent has finished.\nResult: {result}",
                end_of_turn=True,
            )
        except Exception as e:
            print(f"[ERA DEBUG] [ERR] Failed to send web agent result to model: {e}")

    async def handle_browser_control_command(
        self, command: str, confirmed: bool = False
    ):
        """
        New: Jarvis-style real-time browser control (NL -> immediate actions).

        IMPORTANT:
        - JarvisBrowserAgent uses Playwright SYNC API internally.
        - This AudioLoop runs inside an asyncio event loop.
        - Therefore we MUST offload browser control execution to a worker thread,
          otherwise Playwright will throw:
            "using Playwright Sync API inside the asyncio loop".
        """
        print(f"[ERA DEBUG] [BROWSER] Command: '{command}' confirmed={confirmed}")

        # We must emit UI updates from the main thread/event loop.
        # So the worker thread schedules emits back onto this loop.
        loop = asyncio.get_running_loop()

        def update_frontend_threadsafe(image_b64, log_text):
            if not self.on_web_data:
                return
            loop.call_soon_threadsafe(
                self.on_web_data, {"image": image_b64, "log": log_text}
            )

        def _run_sync_browser_control():
            # Ensure browser session is started (idempotent)
            self.jarvis_browser_agent.start()
            return self.jarvis_browser_agent.handle_command(
                command,
                confirmed=confirmed,
                update_callback=update_frontend_threadsafe,
            )

        try:
            # Run the sync Playwright work in a separate thread
            result = await asyncio.to_thread(_run_sync_browser_control)
            print(f"[ERA DEBUG] [BROWSER] Result OK")
            return result

        except SafetyConfirmationRequired as e:
            pending = self.jarvis_browser_agent.pending_confirmation()
            msg = str(e)

            print(f"[ERA DEBUG] [BROWSER] Safety confirmation required: {msg}")

            # Notify frontend (threadsafe)
            update_frontend_threadsafe(None, f"Confirmation required: {msg}")

            return {
                "ok": False,
                "needs_confirmation": True,
                "message": msg,
                "pending": pending,
                "memory": self.jarvis_browser_agent.browser.memory.to_dict(),
            }

        except Exception as e:
            err = str(e)
            print(f"[ERA DEBUG] [BROWSER] Error: {err}")
            update_frontend_threadsafe(None, f"Browser control error: {err}")
            return {"ok": False, "error": err}

    async def receive_audio(self):
        "Background task to reads from the websocket and write pcm chunks to the output queue"
        try:
            while True:
                turn = self.session.receive()
                async for response in turn:
                    # 0. Inject any pending taskbar updates into the model as lightweight system notifications
                    await self._drain_taskbar_updates_to_model()

                    # 1. Handle Audio Data
                    if data := response.data:
                        self.audio_in_queue.put_nowait(data)
                        # NOTE: 'continue' removed here to allow processing transcription/tools in same packet

                    # 2. Handle Transcription (User & Model)
                    if response.server_content:
                        if response.server_content.input_transcription:
                            transcript = (
                                response.server_content.input_transcription.text
                            )
                            if transcript:
                                # Skip if this is an exact duplicate event
                                if transcript != self._last_input_transcription:
                                    # Calculate delta (Gemini may send cumulative or chunk-based text)
                                    delta = transcript
                                    if transcript.startswith(
                                        self._last_input_transcription
                                    ):
                                        delta = transcript[
                                            len(self._last_input_transcription) :
                                        ]
                                    self._last_input_transcription = transcript

                                    # Only send if there's new text
                                    if delta:
                                        # User is speaking, so interrupt model playback!
                                        self.clear_audio_queue()

                                        # Send to frontend (Streaming)
                                        if self.on_transcription:
                                            self.on_transcription(
                                                {"sender": "User", "text": delta}
                                            )

                                        # Buffer for Logging
                                        if self.chat_buffer["sender"] != "User":
                                            # Flush previous if exists
                                            if (
                                                self.chat_buffer["sender"]
                                                and self.chat_buffer["text"].strip()
                                            ):
                                                self.project_manager.log_chat(
                                                    self.chat_buffer["sender"],
                                                    self.chat_buffer["text"],
                                                )
                                            # Start new
                                            self.chat_buffer = {
                                                "sender": "User",
                                                "text": delta,
                                            }
                                        else:
                                            # Append
                                            self.chat_buffer["text"] += delta

                        if response.server_content.output_transcription:
                            transcript = (
                                response.server_content.output_transcription.text
                            )
                            if transcript:
                                # Skip if this is an exact duplicate event
                                if transcript != self._last_output_transcription:
                                    # Calculate delta (Gemini may send cumulative or chunk-based text)
                                    delta = transcript
                                    if transcript.startswith(
                                        self._last_output_transcription
                                    ):
                                        delta = transcript[
                                            len(self._last_output_transcription) :
                                        ]
                                    self._last_output_transcription = transcript

                                    # Only send if there's new text
                                    if delta:
                                        # Send to frontend (Streaming)
                                        if self.on_transcription:
                                            self.on_transcription(
                                                {"sender": "ERA", "text": delta}
                                            )

                                        # Buffer for Logging
                                        if self.chat_buffer["sender"] != "ERA":
                                            # Flush previous
                                            if (
                                                self.chat_buffer["sender"]
                                                and self.chat_buffer["text"].strip()
                                            ):
                                                self.project_manager.log_chat(
                                                    self.chat_buffer["sender"],
                                                    self.chat_buffer["text"],
                                                )
                                            # Start new
                                            self.chat_buffer = {
                                                "sender": "ERA",
                                                "text": delta,
                                            }
                                        else:
                                            # Append
                                            self.chat_buffer["text"] += delta

                        # Flush buffer on turn completion if needed,
                        # but usually better to wait for sender switch or explicit end.
                        # We can also check turn_complete signal if available in response.server_content.model_turn etc

                    # 3. Handle Tool Calls
                    if response.tool_call:
                        print("The tool was called")
                        function_responses = []
                        for fc in response.tool_call.function_calls:
                            if fc.name in [
                                "generate_cad",
                                "run_web_agent",
                                "browser_control_command",
                                "write_file",
                                "read_directory",
                                "read_file",
                                "create_project",
                                "switch_project",
                                "list_projects",
                                "list_smart_devices",
                                "control_light",
                                "discover_printers",
                                "print_stl",
                                "get_print_status",
                                "iterate_cad",
                                # System automation tools
                                "system_get_monitoring",
                                "system_open_url",
                                "system_open_common_destination",
                                "system_open_app",
                                "system_take_screenshot",
                                "system_speed_test",
                                "system_get_latest_news",
                                "system_send_gmail",
                                "system_send_whatsapp",
                                "system_power_control",
                                "system_volume_control",
                                "system_quick_settings",
                                "system_file_manager",
                                "system_recording",
                                "system_play_youtube",
                                "system_play_spotify",
                            ]:
                                prompt = fc.args.get(
                                    "prompt", ""
                                )  # Prompt is not present for all tools

                                # ---- Intent-based confirmation bypass (restricted) ----
                                # Rules you specified:
                                # - Power -> confirmation MANDATORY (never bypass)
                                # - File delete -> confirmation MANDATORY (never bypass)
                                # - Send WhatsApp / Gmail -> bypass ONLY when user clearly said "send / bhej do"
                                #   AND recipient + message are explicit.
                                # - Read / query / fetch actions -> no confirmation bypass
                                #
                                # Since we don't have perfect access to the raw user utterance at this point,
                                # we use a strict, tool-specific heuristic:
                                # - Only consider bypass for `system_send_whatsapp` and `system_send_gmail`
                                # - Never bypass for `system_power_control`
                                # - Never bypass for `system_file_manager` when action == 'delete'
                                bypass_confirmation = False
                                try:
                                    tool_name = str(fc.name or "")
                                    args = fc.args or {}

                                    # Never bypass power
                                    if tool_name == "system_power_control":
                                        bypass_confirmation = False

                                    # Never bypass file delete (explicit)
                                    elif tool_name == "system_file_manager":
                                        fm_action = (
                                            str(args.get("action", "") or "")
                                            .strip()
                                            .lower()
                                        )
                                        if fm_action == "delete":
                                            bypass_confirmation = False
                                        else:
                                            bypass_confirmation = False

                                    # Conditional bypass: WhatsApp send only
                                    elif tool_name == "system_send_whatsapp":
                                        chat = str(args.get("chat", "") or "").strip()
                                        msg = str(args.get("message", "") or "").strip()

                                        # Require explicit send intent marker somewhere in args (best-effort)
                                        marker_text = f"{chat} {msg}".lower()
                                        has_send_marker = (
                                            ("send" in marker_text)
                                            or ("bhej do" in marker_text)
                                            or ("bhej" in marker_text)
                                        )

                                        bypass_confirmation = bool(
                                            chat and msg and has_send_marker
                                        )

                                    # Conditional bypass: Gmail send only
                                    elif tool_name == "system_send_gmail":
                                        to_email = str(
                                            args.get("to_email", "") or ""
                                        ).strip()
                                        subject = str(
                                            args.get("subject", "") or ""
                                        ).strip()
                                        body = str(args.get("body", "") or "").strip()

                                        marker_text = (
                                            f"{to_email} {subject} {body}".lower()
                                        )
                                        has_send_marker = (
                                            ("send" in marker_text)
                                            or ("bhej do" in marker_text)
                                            or ("bhej" in marker_text)
                                        )

                                        # Require recipient + body; subject can be empty
                                        bypass_confirmation = bool(
                                            to_email and body and has_send_marker
                                        )

                                    else:
                                        bypass_confirmation = False
                                except Exception:
                                    bypass_confirmation = False

                                # Check Permissions (Default to True if not set)
                                # In this codebase, permissions[x] == True means "confirmation required".
                                #
                                # IMPORTANT OVERRIDE:
                                # `browser_control_command` has its own internal, permission-based safety layer
                                # and only asks confirmation for payments/deletions. Therefore we MUST NOT
                                # show the global UI confirmation popup for this tool.
                                if fc.name == "browser_control_command":
                                    confirmation_required = False
                                else:
                                    confirmation_required = self.permissions.get(
                                        fc.name, True
                                    )

                                # IMPORTANT:
                                # If permissions say "no confirmation", do not open the confirmation flow.
                                if bypass_confirmation:
                                    print(
                                        f"[ERA DEBUG] [TOOL] Intent-based bypass: '{fc.name}' -> AUTO-ALLOW"
                                    )
                                elif not confirmation_required:
                                    print(
                                        f"[ERA DEBUG] [TOOL] Permission check: '{fc.name}' -> AUTO-ALLOW"
                                    )
                                else:
                                    # Confirmation Logic
                                    if self.on_tool_confirmation:
                                        import uuid

                                        request_id = str(uuid.uuid4())
                                    print(
                                        f"[ERA DEBUG] [STOP] Requesting confirmation for '{fc.name}' (ID: {request_id})"
                                    )

                                    future = asyncio.Future()
                                    self._pending_confirmations[request_id] = future

                                    self.on_tool_confirmation(
                                        {
                                            "id": request_id,
                                            "tool": fc.name,
                                            "args": fc.args,
                                        }
                                    )

                                    try:
                                        # Wait for user response
                                        confirmed = await future

                                    finally:
                                        self._pending_confirmations.pop(
                                            request_id, None
                                        )

                                    print(
                                        f"[ERA DEBUG] [CONFIRM] Request {request_id} resolved. Confirmed: {confirmed}"
                                    )

                                    if not confirmed:
                                        print(
                                            f"[ERA DEBUG] [DENY] Tool call '{fc.name}' denied by user."
                                        )
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": "User denied the request to use this tool.",
                                            },
                                        )
                                        function_responses.append(function_response)
                                        continue

                                # If confirmed (or no callback configured, or auto-allowed), proceed
                                if fc.name == "generate_cad":
                                    print(
                                        f"\n[ERA DEBUG] --------------------------------------------------"
                                    )
                                    print(
                                        f"[ERA DEBUG] [TOOL] Tool Call Detected: 'generate_cad'"
                                    )
                                    print(
                                        f"[ERA DEBUG] [IN] Arguments: prompt='{prompt}'"
                                    )

                                    asyncio.create_task(self.handle_cad_request(prompt))
                                    # No function response needed - model already acknowledged when user asked

                                elif fc.name == "system_get_monitoring":
                                    args = fc.args or {}
                                    cpu_sample_seconds = float(
                                        args.get("cpu_sample_seconds", 0.0) or 0.0
                                    )
                                    per_nic = bool(args.get("per_nic", False))
                                    top_processes = int(
                                        args.get("top_processes", 15) or 15
                                    )
                                    process_sort_by = str(
                                        args.get("process_sort_by", "cpu") or "cpu"
                                    )

                                    try:
                                        payload = sys_monitoring.get_monitoring_payload(
                                            cpu_sample_seconds=cpu_sample_seconds,
                                            per_nic=per_nic,
                                            top_processes=top_processes,
                                            process_sort_by=process_sort_by,
                                        )
                                        # Push to frontend for dashboard
                                        if self.on_error is None:
                                            pass
                                        if self.on_transcription:
                                            # no-op: monitoring is better as UI, but keep tool response for model
                                            pass
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={"result": payload},
                                        )
                                        function_responses.append(function_response)
                                    except Exception as e:
                                        if self.on_error:
                                            self.on_error(f"Monitoring failed: {e}")
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": f"Monitoring failed: {e}"
                                            },
                                        )
                                        function_responses.append(function_response)

                                elif fc.name == "system_open_url":
                                    url = str((fc.args or {}).get("url", "") or "")
                                    try:
                                        res = sys_browser.open_url_default_browser(url)
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": {
                                                    "ok": res.ok,
                                                    "url": res.target,
                                                    "message": res.message,
                                                }
                                            },
                                        )
                                        function_responses.append(function_response)
                                    except Exception as e:
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": f"Failed to open URL: {e}"
                                            },
                                        )
                                        function_responses.append(function_response)

                                elif fc.name == "system_open_common_destination":
                                    name = str((fc.args or {}).get("name", "") or "")
                                    prefer_chrome = bool(
                                        (fc.args or {}).get("prefer_chrome", True)
                                    )
                                    try:
                                        res = sys_browser.open_common_destination(
                                            name=name, prefer_chrome=prefer_chrome
                                        )
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": {
                                                    "ok": res.ok,
                                                    "target": res.target,
                                                    "message": res.message,
                                                }
                                            },
                                        )
                                        function_responses.append(function_response)
                                    except Exception as e:
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": f"Failed to open destination: {e}"
                                            },
                                        )
                                        function_responses.append(function_response)

                                elif fc.name == "system_open_app":
                                    app = str((fc.args or {}).get("app", "") or "")
                                    try:
                                        res = sys_browser.open_app_by_shell(app)
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": {
                                                    "ok": res.ok,
                                                    "target": res.target,
                                                    "message": res.message,
                                                }
                                            },
                                        )
                                        function_responses.append(function_response)
                                    except Exception as e:
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": f"Failed to open app: {e}"
                                            },
                                        )
                                        function_responses.append(function_response)

                                elif fc.name == "system_take_screenshot":
                                    args = fc.args or {}
                                    filename = args.get("filename")
                                    monitor_index = int(
                                        args.get("monitor_index", 1) or 1
                                    )

                                    try:
                                        recordings_dir = str(
                                            self.project_manager.get_current_project_path()
                                            / "recordings"
                                        )
                                        res = sys_screenshots.take_screenshot(
                                            project_recordings_dir=recordings_dir,
                                            filename=filename,
                                            monitor_index=monitor_index,
                                        )
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": {
                                                    "ok": res.ok,
                                                    "file_path": res.file_path,
                                                    "width": res.width,
                                                    "height": res.height,
                                                    "message": res.message,
                                                }
                                            },
                                        )
                                        function_responses.append(function_response)
                                    except Exception as e:
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": f"Screenshot failed: {e}"
                                            },
                                        )
                                        function_responses.append(function_response)

                                elif fc.name == "system_speed_test":
                                    args = fc.args or {}
                                    timeout_s = int(args.get("timeout_s", 15) or 15)
                                    secure = bool(args.get("secure", True))
                                    preferred_server_id = args.get(
                                        "preferred_server_id"
                                    )
                                    try:
                                        payload = (
                                            sys_internet_speed.run_speed_test_payload(
                                                timeout_s=timeout_s,
                                                secure=secure,
                                                preferred_server_id=int(
                                                    preferred_server_id
                                                )
                                                if preferred_server_id is not None
                                                else None,
                                            )
                                        )
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={"result": payload},
                                        )
                                        function_responses.append(function_response)
                                    except Exception as e:
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": f"Speed test failed: {e}"
                                            },
                                        )
                                        function_responses.append(function_response)

                                elif fc.name == "system_get_latest_news":
                                    args = fc.args or {}
                                    try:
                                        payload = sys_news.fetch_latest_news_payload(
                                            query=args.get("query"),
                                            topic=args.get("topic"),
                                            country=args.get("country"),
                                            language=args.get("language"),
                                            limit=args.get("limit", 10),
                                        )
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={"result": payload},
                                        )
                                        function_responses.append(function_response)
                                    except Exception as e:
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": f"News fetch failed: {e}"
                                            },
                                        )
                                        function_responses.append(function_response)

                                elif fc.name == "system_send_gmail":
                                    args = fc.args or {}

                                    # Non-blocking: run in background, but also return immediate ack
                                    async def _gmail_task():
                                        try:
                                            payload = await sys_gmail.send_gmail_via_playwright_payload(
                                                to_email=args.get("to_email", ""),
                                                subject=args.get("subject", ""),
                                                body=args.get("body", ""),
                                                chrome_user_data_dir=args.get(
                                                    "chrome_user_data_dir"
                                                ),
                                                chrome_profile_dir=args.get(
                                                    "chrome_profile_dir"
                                                ),
                                                headless=bool(
                                                    args.get("headless", False)
                                                ),
                                                timeout_ms=int(
                                                    args.get("timeout_ms", 60000)
                                                    or 60000
                                                ),
                                            )
                                            # Tell model the result
                                            await self.session.send(
                                                input=f"System Notification: Gmail send result: {payload}",
                                                end_of_turn=True,
                                            )
                                        except Exception as e:
                                            if self.on_error:
                                                self.on_error(f"Gmail send failed: {e}")
                                            try:
                                                await self.session.send(
                                                    input=f"System Notification: Gmail send failed: {e}",
                                                    end_of_turn=True,
                                                )
                                            except Exception:
                                                pass

                                    asyncio.create_task(_gmail_task())
                                    function_response = types.FunctionResponse(
                                        id=fc.id,
                                        name=fc.name,
                                        response={
                                            "result": "Gmail automation started."
                                        },
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "system_send_whatsapp":
                                    args = fc.args or {}
                                    try:
                                        payload = sys_whatsapp.send_whatsapp_message_desktop_payload(
                                            chat=args.get("chat", ""),
                                            message=args.get("message", ""),
                                            ensure_running=bool(
                                                args.get("ensure_running", True)
                                            ),
                                            timeout_s=float(
                                                args.get("timeout_s", 30.0) or 30.0
                                            ),
                                        )
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={"result": payload},
                                        )
                                        function_responses.append(function_response)
                                    except Exception as e:
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": f"WhatsApp send failed: {e}"
                                            },
                                        )
                                        function_responses.append(function_response)

                                elif fc.name == "system_power_control":
                                    args = fc.args or {}
                                    action = (
                                        str(args.get("action", "") or "")
                                        .strip()
                                        .lower()
                                    )
                                    force = bool(args.get("force", True))
                                    delay_seconds = int(
                                        args.get("delay_seconds", 0) or 0
                                    )
                                    try:
                                        if action == "shutdown":
                                            res = sys_power.shutdown(
                                                force=force, delay_seconds=delay_seconds
                                            )
                                            payload = {
                                                "ok": res.ok,
                                                "action": res.action,
                                                "message": res.message,
                                            }
                                        elif action == "restart":
                                            res = sys_power.restart(
                                                force=force, delay_seconds=delay_seconds
                                            )
                                            payload = {
                                                "ok": res.ok,
                                                "action": res.action,
                                                "message": res.message,
                                            }
                                        elif action == "sleep":
                                            res = sys_power.sleep()
                                            payload = {
                                                "ok": res.ok,
                                                "action": res.action,
                                                "message": res.message,
                                            }
                                        elif action == "logoff":
                                            res = sys_power.logoff(force=force)
                                            payload = {
                                                "ok": res.ok,
                                                "action": res.action,
                                                "message": res.message,
                                            }
                                        elif action == "cancel_shutdown":
                                            res = sys_power.cancel_shutdown()
                                            payload = {
                                                "ok": res.ok,
                                                "action": res.action,
                                                "message": res.message,
                                            }
                                        else:
                                            payload = {
                                                "ok": False,
                                                "message": "Unknown power action.",
                                            }
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={"result": payload},
                                        )
                                        function_responses.append(function_response)
                                    except Exception as e:
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": f"Power control failed: {e}"
                                            },
                                        )
                                        function_responses.append(function_response)

                                elif fc.name == "system_volume_control":
                                    args = fc.args or {}
                                    action = (
                                        str(args.get("action", "") or "")
                                        .strip()
                                        .lower()
                                    )

                                    # Hardened logging so you can see exactly what happened.
                                    print(
                                        f"[ERA DEBUG] [VOLUME] Action={action} Args={args}"
                                    )

                                    try:
                                        if action == "get":
                                            st = sys_volume.get_volume_state()
                                            payload = st.__dict__

                                        elif action == "set_percent":
                                            pct = int(args.get("percent", 50) or 50)
                                            st = sys_volume.set_volume_percent(pct)
                                            payload = st.__dict__

                                        elif action == "mute":
                                            st = sys_volume.set_mute(True)
                                            payload = st.__dict__

                                        elif action == "unmute":
                                            st = sys_volume.set_mute(False)
                                            payload = st.__dict__

                                        elif action == "toggle_mute":
                                            st = sys_volume.toggle_mute()
                                            payload = st.__dict__

                                        elif action == "up":
                                            # If the model doesn't supply steps, use a stronger default so the user notices.
                                            steps = int(args.get("steps", 8) or 8)
                                            st = sys_volume.volume_up(steps)
                                            payload = st.__dict__

                                        elif action == "down":
                                            steps = int(args.get("steps", 8) or 8)
                                            st = sys_volume.volume_down(steps)
                                            payload = st.__dict__

                                        else:
                                            payload = {
                                                "ok": False,
                                                "message": f"Unknown volume action: {action}",
                                            }

                                        print(f"[ERA DEBUG] [VOLUME] Result={payload}")

                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={"result": payload},
                                        )
                                        function_responses.append(function_response)

                                    except Exception as e:
                                        print(f"[ERA DEBUG] [VOLUME] Error: {e}")
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": f"Volume control failed: {e}"
                                            },
                                        )
                                        function_responses.append(function_response)

                                elif fc.name == "system_quick_settings":
                                    action = str(
                                        (fc.args or {}).get("action", "") or ""
                                    )
                                    try:
                                        res = sys_quick_settings.run_action(action)
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": {
                                                    "ok": res.ok,
                                                    "action": res.action,
                                                    "message": res.message,
                                                }
                                            },
                                        )
                                        function_responses.append(function_response)
                                    except Exception as e:
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": f"Quick settings failed: {e}"
                                            },
                                        )
                                        function_responses.append(function_response)

                                elif fc.name == "system_file_manager":
                                    args = fc.args or {}
                                    action = (
                                        str(args.get("action", "") or "")
                                        .strip()
                                        .lower()
                                    )
                                    base_dir = str(
                                        self.project_manager.get_current_project_path()
                                    )
                                    try:
                                        if action == "list":
                                            payload = sys_file_manager.list_dir(
                                                base_dir=base_dir,
                                                path=str(args.get("path", ".") or "."),
                                                include_hidden=bool(
                                                    args.get("include_hidden", False)
                                                ),
                                                pattern=args.get("pattern"),
                                                recursive=bool(
                                                    args.get("recursive", False)
                                                ),
                                                limit=int(
                                                    args.get("limit", 500) or 500
                                                ),
                                            )
                                            result = payload
                                        elif action == "mkdir":
                                            res = sys_file_manager.mkdir(
                                                base_dir=base_dir,
                                                path=str(args.get("path", "") or ""),
                                                parents=True,
                                                exist_ok=True,
                                            )
                                            result = res.__dict__
                                        elif action == "read_text":
                                            result = sys_file_manager.read_text_file(
                                                base_dir=base_dir,
                                                path=str(args.get("path", "") or ""),
                                            )
                                        elif action == "write_text":
                                            res = sys_file_manager.write_text_file(
                                                base_dir=base_dir,
                                                path=str(args.get("path", "") or ""),
                                                content=str(
                                                    args.get("content", "") or ""
                                                ),
                                                overwrite=bool(
                                                    args.get("overwrite", True)
                                                ),
                                            )
                                            result = res.__dict__
                                        elif action == "copy":
                                            res = sys_file_manager.copy_path(
                                                base_dir=base_dir,
                                                src=str(args.get("src", "") or ""),
                                                dst=str(args.get("dst", "") or ""),
                                                overwrite=bool(
                                                    args.get("overwrite", False)
                                                ),
                                            )
                                            result = res.__dict__
                                        elif action == "move":
                                            res = sys_file_manager.move_path(
                                                base_dir=base_dir,
                                                src=str(args.get("src", "") or ""),
                                                dst=str(args.get("dst", "") or ""),
                                                overwrite=bool(
                                                    args.get("overwrite", False)
                                                ),
                                            )
                                            result = res.__dict__
                                        elif action == "delete":
                                            res = sys_file_manager.delete_path(
                                                base_dir=base_dir,
                                                path=str(args.get("path", "") or ""),
                                                recursive=bool(
                                                    args.get("recursive", True)
                                                ),
                                            )
                                            result = res.__dict__
                                        elif action == "open":
                                            res = (
                                                sys_file_manager.open_path_in_explorer(
                                                    base_dir=base_dir,
                                                    path=str(
                                                        args.get("path", "") or ""
                                                    ),
                                                    select=True,
                                                )
                                            )
                                            result = res.__dict__
                                        elif action == "find":
                                            result = sys_file_manager.find_files(
                                                base_dir=base_dir,
                                                start_path=str(
                                                    args.get("path", ".") or "."
                                                ),
                                                pattern=str(
                                                    args.get("pattern", "*") or "*"
                                                ),
                                                limit=int(
                                                    args.get("limit", 200) or 200
                                                ),
                                            )
                                        else:
                                            result = {
                                                "ok": False,
                                                "message": "Unknown file manager action.",
                                            }

                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={"result": result},
                                        )
                                        function_responses.append(function_response)
                                    except Exception as e:
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": f"File manager failed: {e}"
                                            },
                                        )
                                        function_responses.append(function_response)

                                elif fc.name == "system_recording":
                                    args = fc.args or {}
                                    action = (
                                        str(args.get("action", "") or "")
                                        .strip()
                                        .lower()
                                    )

                                    # Ensure recorder exists with correct project recordings dir
                                    recordings_dir = str(
                                        self.project_manager.get_current_project_path()
                                        / "recordings"
                                    )
                                    if self._recorder is None:
                                        try:
                                            self._recorder = sys_recording.FfmpegRecorder(
                                                project_recordings_dir=recordings_dir
                                            )
                                        except Exception as e:
                                            function_response = types.FunctionResponse(
                                                id=fc.id,
                                                name=fc.name,
                                                response={
                                                    "result": f"Recorder init failed: {e}"
                                                },
                                            )
                                            function_responses.append(function_response)
                                            action = ""

                                    try:
                                        if action == "start_screen":
                                            start = (
                                                self._recorder.start_screen_recording(
                                                    filename=args.get("filename"),
                                                    fps=int(args.get("fps", 30) or 30),
                                                    with_mic=bool(
                                                        args.get("with_mic", True)
                                                    ),
                                                    mic_device_name=args.get(
                                                        "mic_device_name"
                                                    ),
                                                )
                                            )
                                            result = sys_recording.to_payload(start)
                                        elif action == "start_audio":
                                            start = (
                                                self._recorder.start_audio_recording(
                                                    filename=args.get("filename"),
                                                    mic_device_name=args.get(
                                                        "mic_device_name"
                                                    ),
                                                )
                                            )
                                            result = sys_recording.to_payload(start)
                                        elif action == "stop":
                                            stop = self._recorder.stop(
                                                wait_timeout_s=float(
                                                    args.get("timeout_s", 10) or 10
                                                )
                                            )
                                            result = sys_recording.to_payload(stop)
                                        elif action == "state":
                                            result = self._recorder.get_state()
                                        elif action == "list_mics":
                                            devices = (
                                                sys_recording.list_dshow_audio_devices()
                                            )
                                            result = {
                                                "ok": True,
                                                "devices": devices,
                                                "count": len(devices),
                                            }
                                        else:
                                            result = {
                                                "ok": False,
                                                "message": "Unknown recording action.",
                                            }

                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={"result": result},
                                        )
                                        function_responses.append(function_response)
                                    except Exception as e:
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": f"Recording failed: {e}"
                                            },
                                        )
                                        function_responses.append(function_response)

                                elif fc.name == "system_play_youtube":
                                    args = fc.args or {}
                                    query_or_url = str(
                                        (args.get("query_or_url", "") or "")
                                    ).strip()
                                    try:
                                        res = sys_browser.play_youtube(query_or_url)
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": {
                                                    "ok": res.ok,
                                                    "target": res.target,
                                                    "message": res.message,
                                                }
                                            },
                                        )
                                        function_responses.append(function_response)
                                    except Exception as e:
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": f"YouTube playback failed: {e}"
                                            },
                                        )
                                        function_responses.append(function_response)

                                elif fc.name == "system_play_spotify":
                                    args = fc.args or {}
                                    query_or_url = str(
                                        (args.get("query_or_url", "") or "")
                                    ).strip()
                                    try:
                                        res = sys_browser.play_spotify(query_or_url)
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": {
                                                    "ok": res.ok,
                                                    "target": res.target,
                                                    "message": res.message,
                                                }
                                            },
                                        )
                                        function_responses.append(function_response)
                                    except Exception as e:
                                        function_response = types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": f"Spotify playback failed: {e}"
                                            },
                                        )
                                        function_responses.append(function_response)

                                elif fc.name == "run_web_agent":
                                    print(
                                        f"[ERA DEBUG] [TOOL] Tool Call: 'run_web_agent' with prompt='{prompt}'"
                                    )
                                    asyncio.create_task(
                                        self.handle_web_agent_request(prompt)
                                    )

                                elif fc.name == "browser_control_command":
                                    command = fc.args.get("command", "")
                                    confirmed = bool(fc.args.get("confirmed", False))
                                    print(
                                        f"[ERA DEBUG] [TOOL] Tool Call: 'browser_control_command' command='{command}' confirmed={confirmed}"
                                    )

                                    # Run browser control synchronously within this turn so we can
                                    # return the full result payload (including confirmation needs).
                                    result = await self.handle_browser_control_command(
                                        command, confirmed=confirmed
                                    )

                                    function_response = types.FunctionResponse(
                                        id=fc.id,
                                        name=fc.name,
                                        response={
                                            "result": result,
                                        },
                                    )
                                    print(
                                        f"[ERA DEBUG] [RESPONSE] Sending function response: {function_response}"
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "read_directory":
                                    path = fc.args["path"]
                                    print(
                                        f"[ERA DEBUG] [TOOL] Tool Call: 'read_directory' path='{path}'"
                                    )
                                    asyncio.create_task(
                                        self.handle_read_directory(path)
                                    )
                                    function_response = types.FunctionResponse(
                                        id=fc.id,
                                        name=fc.name,
                                        response={"result": "Reading directory..."},
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "read_file":
                                    path = fc.args["path"]
                                    print(
                                        f"[ERA DEBUG] [TOOL] Tool Call: 'read_file' path='{path}'"
                                    )
                                    asyncio.create_task(self.handle_read_file(path))
                                    function_response = types.FunctionResponse(
                                        id=fc.id,
                                        name=fc.name,
                                        response={"result": "Reading file..."},
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "create_project":
                                    name = fc.args["name"]
                                    print(
                                        f"[ERA DEBUG] [TOOL] Tool Call: 'create_project' name='{name}'"
                                    )
                                    success, msg = self.project_manager.create_project(
                                        name
                                    )
                                    if success:
                                        # Auto-switch to the newly created project
                                        self.project_manager.switch_project(name)
                                        msg += f" Switched to '{name}'."
                                        if self.on_project_update:
                                            self.on_project_update(name)
                                    function_response = types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": msg}
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "switch_project":
                                    name = fc.args["name"]
                                    print(
                                        f"[ERA DEBUG] [TOOL] Tool Call: 'switch_project' name='{name}'"
                                    )
                                    success, msg = self.project_manager.switch_project(
                                        name
                                    )
                                    if success:
                                        if self.on_project_update:
                                            self.on_project_update(name)
                                        # Gather project context and send to AI (silently, no response expected)
                                        context = (
                                            self.project_manager.get_project_context()
                                        )
                                        print(
                                            f"[ERA DEBUG] [PROJECT] Sending project context to AI ({len(context)} chars)"
                                        )
                                        try:
                                            await self.session.send(
                                                input=f"System Notification: {msg}\n\n{context}",
                                                end_of_turn=False,
                                            )
                                        except Exception as e:
                                            print(
                                                f"[ERA DEBUG] [ERR] Failed to send project context: {e}"
                                            )
                                    function_response = types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": msg}
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "list_projects":
                                    print(
                                        f"[ERA DEBUG] [TOOL] Tool Call: 'list_projects'"
                                    )
                                    projects = self.project_manager.list_projects()
                                    function_response = types.FunctionResponse(
                                        id=fc.id,
                                        name=fc.name,
                                        response={
                                            "result": f"Available projects: {', '.join(projects)}"
                                        },
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "list_smart_devices":
                                    print(
                                        f"[ERA DEBUG] [TOOL] Tool Call: 'list_smart_devices'"
                                    )
                                    # Use cached devices directly for speed
                                    # devices_dict is {ip: SmartDevice}

                                    dev_summaries = []
                                    frontend_list = []

                                    for ip, d in self.kasa_agent.devices.items():
                                        dev_type = "unknown"
                                        if d.is_bulb:
                                            dev_type = "bulb"
                                        elif d.is_plug:
                                            dev_type = "plug"
                                        elif d.is_strip:
                                            dev_type = "strip"
                                        elif d.is_dimmer:
                                            dev_type = "dimmer"

                                        # Format for Model
                                        info = f"{d.alias} (IP: {ip}, Type: {dev_type})"
                                        if d.is_on:
                                            info += " [ON]"
                                        else:
                                            info += " [OFF]"
                                        dev_summaries.append(info)

                                        # Format for Frontend
                                        frontend_list.append(
                                            {
                                                "ip": ip,
                                                "alias": d.alias,
                                                "model": d.model,
                                                "type": dev_type,
                                                "is_on": d.is_on,
                                                "brightness": d.brightness
                                                if d.is_bulb or d.is_dimmer
                                                else None,
                                                "hsv": d.hsv
                                                if d.is_bulb and d.is_color
                                                else None,
                                                "has_color": d.is_color
                                                if d.is_bulb
                                                else False,
                                                "has_brightness": d.is_dimmable
                                                if d.is_bulb or d.is_dimmer
                                                else False,
                                            }
                                        )

                                    result_str = "No devices found in cache."
                                    if dev_summaries:
                                        result_str = (
                                            "Found Devices (Cached):\n"
                                            + "\n".join(dev_summaries)
                                        )

                                    # Trigger frontend update
                                    if self.on_device_update:
                                        self.on_device_update(frontend_list)

                                    function_response = types.FunctionResponse(
                                        id=fc.id,
                                        name=fc.name,
                                        response={"result": result_str},
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "control_light":
                                    target = fc.args["target"]
                                    action = fc.args["action"]
                                    brightness = fc.args.get("brightness")
                                    color = fc.args.get("color")

                                    print(
                                        f"[ERA DEBUG] [TOOL] Tool Call: 'control_light' Target='{target}' Action='{action}'"
                                    )

                                    result_msg = (
                                        f"Action '{action}' on '{target}' failed."
                                    )
                                    success = False

                                    if action == "turn_on":
                                        success = await self.kasa_agent.turn_on(target)
                                        if success:
                                            result_msg = f"Turned ON '{target}'."
                                    elif action == "turn_off":
                                        success = await self.kasa_agent.turn_off(target)
                                        if success:
                                            result_msg = f"Turned OFF '{target}'."
                                    elif action == "set":
                                        success = True
                                        result_msg = f"Updated '{target}':"

                                    # Apply extra attributes if 'set' or if we just turned it on and want to set them too
                                    if success or action == "set":
                                        if brightness is not None:
                                            sb = await self.kasa_agent.set_brightness(
                                                target, brightness
                                            )
                                            if sb:
                                                result_msg += (
                                                    f" Set brightness to {brightness}."
                                                )
                                        if color is not None:
                                            sc = await self.kasa_agent.set_color(
                                                target, color
                                            )
                                            if sc:
                                                result_msg += f" Set color to {color}."

                                    # Notify Frontend of State Change
                                    if success:
                                        # We don't need full discovery, just refresh known state or push update
                                        # But for simplicity, let's get the standard list representation
                                        # KasaAgent updates its internal state on control, so we can rebuild the list

                                        # Quick rebuild of list from internal dict
                                        updated_list = []
                                        for ip, dev in self.kasa_agent.devices.items():
                                            # We need to ensure we have the correct dict structure expected by frontend
                                            # We duplicate logic from KasaAgent.discover_devices a bit, but that's okay for now or we can add a helper
                                            # Ideally KasaAgent has a 'get_devices_list()' method.
                                            # Use the cached objects in self.kasa_agent.devices

                                            dev_type = "unknown"
                                            if dev.is_bulb:
                                                dev_type = "bulb"
                                            elif dev.is_plug:
                                                dev_type = "plug"
                                            elif dev.is_strip:
                                                dev_type = "strip"
                                            elif dev.is_dimmer:
                                                dev_type = "dimmer"

                                            d_info = {
                                                "ip": ip,
                                                "alias": dev.alias,
                                                "model": dev.model,
                                                "type": dev_type,
                                                "is_on": dev.is_on,
                                                "brightness": dev.brightness
                                                if dev.is_bulb or dev.is_dimmer
                                                else None,
                                                "hsv": dev.hsv
                                                if dev.is_bulb and dev.is_color
                                                else None,
                                                "has_color": dev.is_color
                                                if dev.is_bulb
                                                else False,
                                                "has_brightness": dev.is_dimmable
                                                if dev.is_bulb or dev.is_dimmer
                                                else False,
                                            }
                                            updated_list.append(d_info)

                                        if self.on_device_update:
                                            self.on_device_update(updated_list)
                                    else:
                                        # Report Error
                                        if self.on_error:
                                            self.on_error(result_msg)

                                    function_response = types.FunctionResponse(
                                        id=fc.id,
                                        name=fc.name,
                                        response={"result": result_msg},
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "discover_printers":
                                    print(
                                        f"[ERA DEBUG] [TOOL] Tool Call: 'discover_printers'"
                                    )
                                    printers = (
                                        await self.printer_agent.discover_printers()
                                    )
                                    # Format for model
                                    if printers:
                                        printer_list = []
                                        for p in printers:
                                            printer_list.append(
                                                f"{p['name']} ({p['host']}:{p['port']}, type: {p['printer_type']})"
                                            )
                                        result_str = "Found Printers:\n" + "\n".join(
                                            printer_list
                                        )
                                    else:
                                        result_str = "No printers found on network. Ensure printers are on and running OctoPrint/Moonraker."

                                    function_response = types.FunctionResponse(
                                        id=fc.id,
                                        name=fc.name,
                                        response={"result": result_str},
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "print_stl":
                                    stl_path = fc.args["stl_path"]
                                    printer = fc.args["printer"]
                                    profile = fc.args.get("profile")

                                    print(
                                        f"[ERA DEBUG] [TOOL] Tool Call: 'print_stl' STL='{stl_path}' Printer='{printer}'"
                                    )

                                    # Resolve 'current' to project STL
                                    if stl_path.lower() == "current":
                                        stl_path = "output.stl"  # Let printer agent resolve it in root_path

                                    # Get current project path
                                    project_path = str(
                                        self.project_manager.get_current_project_path()
                                    )

                                    result = await self.printer_agent.print_stl(
                                        stl_path,
                                        printer,
                                        profile,
                                        root_path=project_path,
                                    )
                                    result_str = result.get("message", "Unknown result")

                                    function_response = types.FunctionResponse(
                                        id=fc.id,
                                        name=fc.name,
                                        response={"result": result_str},
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "get_print_status":
                                    printer = fc.args["printer"]
                                    print(
                                        f"[ERA DEBUG] [TOOL] Tool Call: 'get_print_status' Printer='{printer}'"
                                    )

                                    status = await self.printer_agent.get_print_status(
                                        printer
                                    )
                                    if status:
                                        result_str = f"Printer: {status.printer}\n"
                                        result_str += f"State: {status.state}\n"
                                        result_str += f"Progress: {status.progress_percent:.1f}%\n"
                                        if status.time_remaining:
                                            result_str += f"Time Remaining: {status.time_remaining}\n"
                                        if status.time_elapsed:
                                            result_str += (
                                                f"Time Elapsed: {status.time_elapsed}\n"
                                            )
                                        if status.filename:
                                            result_str += f"File: {status.filename}\n"
                                        if status.temperatures:
                                            temps = status.temperatures
                                            if "hotend" in temps:
                                                result_str += f"Hotend: {temps['hotend']['current']:.0f}°C / {temps['hotend']['target']:.0f}°C\n"
                                            if "bed" in temps:
                                                result_str += f"Bed: {temps['bed']['current']:.0f}°C / {temps['bed']['target']:.0f}°C"
                                    else:
                                        result_str = f"Could not get status for printer '{printer}'. Ensure it is discovered first."

                                    function_response = types.FunctionResponse(
                                        id=fc.id,
                                        name=fc.name,
                                        response={"result": result_str},
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "iterate_cad":
                                    prompt = fc.args["prompt"]
                                    print(
                                        f"[ERA DEBUG] [TOOL] Tool Call: 'iterate_cad' Prompt='{prompt}'"
                                    )

                                    # Emit status
                                    if self.on_cad_status:
                                        self.on_cad_status("generating")

                                    # Get project cad folder path
                                    cad_output_dir = str(
                                        self.project_manager.get_current_project_path()
                                        / "cad"
                                    )

                                    # Call CadAgent to iterate on the design
                                    cad_data = await self.cad_agent.iterate_prototype(
                                        prompt, output_dir=cad_output_dir
                                    )

                                    if cad_data:
                                        print(
                                            f"[ERA DEBUG] [OK] CadAgent iteration returned data successfully."
                                        )

                                        # Dispatch to frontend
                                        if self.on_cad_data:
                                            print(
                                                f"[ERA DEBUG] [SEND] Dispatching iterated CAD data to frontend..."
                                            )
                                            self.on_cad_data(cad_data)
                                            print(
                                                f"[ERA DEBUG] [SENT] Dispatch complete."
                                            )

                                        # Save to Project
                                        self.project_manager.save_cad_artifact(
                                            "output.stl", f"Iteration: {prompt}"
                                        )

                                        result_str = f"Successfully iterated design: {prompt}. The updated 3D model is now displayed."
                                    else:
                                        print(
                                            f"[ERA DEBUG] [ERR] CadAgent iteration returned None."
                                        )
                                        result_str = f"Failed to iterate design with prompt: {prompt}"

                                    function_response = types.FunctionResponse(
                                        id=fc.id,
                                        name=fc.name,
                                        response={"result": result_str},
                                    )
                                    function_responses.append(function_response)
                        if function_responses:
                            await self.session.send_tool_response(
                                function_responses=function_responses
                            )

                # Turn/Response Loop Finished
                self.flush_chat()

                while not self.audio_in_queue.empty():
                    self.audio_in_queue.get_nowait()
        except Exception as e:
            print(f"Error in receive_audio: {e}")
            traceback.print_exc()
            # CRITICAL: Re-raise to crash the TaskGroup and trigger outer loop reconnect
            raise e

    async def play_audio(self):
        stream = await asyncio.to_thread(
            pya.open,
            format=FORMAT,
            channels=CHANNELS,
            rate=RECEIVE_SAMPLE_RATE,
            output=True,
            output_device_index=self.output_device_index,
        )
        while True:
            bytestream = await self.audio_in_queue.get()
            if self.on_audio_data:
                self.on_audio_data(bytestream)
            await asyncio.to_thread(stream.write, bytestream)

    async def get_frames(self):
        cap = await asyncio.to_thread(cv2.VideoCapture, 0, cv2.CAP_AVFOUNDATION)
        while True:
            if self.paused:
                await asyncio.sleep(0.1)
                continue
            frame = await asyncio.to_thread(self._get_frame, cap)
            if frame is None:
                break
            await asyncio.sleep(1.0)
            if self.out_queue:
                await self.out_queue.put(frame)
        cap.release()

    def _get_frame(self, cap):
        ret, frame = cap.read()
        if not ret:
            return None
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        img = PIL.Image.fromarray(frame_rgb)
        img.thumbnail([1024, 1024])
        image_io = io.BytesIO()
        img.save(image_io, format="jpeg")
        image_io.seek(0)
        image_bytes = image_io.read()
        return {
            "mime_type": "image/jpeg",
            "data": base64.b64encode(image_bytes).decode(),
        }

    async def _get_screen(self):
        pass

    async def get_screen(self):
        pass

    async def run(self, start_message=None):
        retry_delay = 1
        is_reconnect = False

        while not self.stop_event.is_set():
            try:
                print(f"[ERA DEBUG] [CONNECT] Connecting to Gemini Live API...")
                async with (
                    client.aio.live.connect(model=MODEL, config=config) as session,
                    asyncio.TaskGroup() as tg,
                ):
                    self.session = session

                    self.audio_in_queue = asyncio.Queue()
                    self.out_queue = asyncio.Queue(maxsize=10)

                    tg.create_task(self.send_realtime())
                    tg.create_task(self.listen_audio())
                    # tg.create_task(self._process_video_queue()) # Removed in favor of VAD

                    if self.video_mode == "camera":
                        tg.create_task(self.get_frames())
                    elif self.video_mode == "screen":
                        tg.create_task(self.get_screen())

                    tg.create_task(self.receive_audio())
                    tg.create_task(self.play_audio())

                    # Handle Startup vs Reconnect Logic
                    if not is_reconnect:
                        if start_message:
                            print(
                                f"[ERA DEBUG] [INFO] Sending start message: {start_message}"
                            )
                            await self.session.send(
                                input=start_message, end_of_turn=True
                            )

                        # Sync Project State
                        if self.on_project_update and self.project_manager:
                            self.on_project_update(self.project_manager.current_project)

                    else:
                        print(f"[ERA DEBUG] [RECONNECT] Connection restored.")
                        # Restore Context
                        print(
                            f"[ERA DEBUG] [RECONNECT] Fetching recent chat history to restore context..."
                        )
                        history = self.project_manager.get_recent_chat_history(limit=10)

                        context_msg = "System Notification: Connection was lost and just re-established. Here is the recent chat history to help you resume seamlessly:\n\n"
                        for entry in history:
                            sender = entry.get("sender", "Unknown")
                            text = entry.get("text", "")
                            context_msg += f"[{sender}]: {text}\n"

                        context_msg += "\nPlease acknowledge the reconnection to the user (e.g. 'I lost connection for a moment, but I'm back...') and resume what you were doing."

                        print(
                            f"[ERA DEBUG] [RECONNECT] Sending restoration context to model..."
                        )
                        await self.session.send(input=context_msg, end_of_turn=True)

                    # Reset retry delay on successful connection
                    retry_delay = 1

                    # Wait until stop event, or until the session task group exits (which happens on error)
                    # Actually, the TaskGroup context manager will exit if any tasks fail/cancel.
                    # We need to keep this block alive.
                    # The original code just waited on stop_event, but that doesn't account for session death.
                    # We should rely on the TaskGroup raising an exception when subtasks fail (like receive_audio).

                    # However, since receive_audio is a task in the group, if it crashes (connection closed),
                    # the group will cancel others and exit. We catch that exit below.

                    # We can await stop_event, but if the connection dies, receive_audio crashes -> group closes -> we exit `async with` -> restart loop.
                    # To ensure we don't block indefinitely if connection dies silently (unlikely with receive_audio), we just wait.
                    await self.stop_event.wait()

            except asyncio.CancelledError:
                print(f"[ERA DEBUG] [STOP] Main loop cancelled.")
                break

            except Exception as e:
                # This catches the ExceptionGroup from TaskGroup or direct exceptions
                print(f"[ERA DEBUG] [ERR] Connection Error: {e}")

                if self.stop_event.is_set():
                    break

                print(f"[ERA DEBUG] [RETRY] Reconnecting in {retry_delay} seconds...")
                await asyncio.sleep(retry_delay)
                retry_delay = min(
                    retry_delay * 2, 10
                )  # Exponential backoff capped at 10s
                is_reconnect = True  # Next loop will be a reconnect

            finally:
                # Cleanup before retry
                if hasattr(self, "audio_stream") and self.audio_stream:
                    try:
                        self.audio_stream.close()
                    except:
                        pass


def get_input_devices():
    p = pyaudio.PyAudio()
    info = p.get_host_api_info_by_index(0)
    numdevices = info.get("deviceCount")
    devices = []
    for i in range(0, numdevices):
        if (
            p.get_device_info_by_host_api_device_index(0, i).get("maxInputChannels")
        ) > 0:
            devices.append(
                (i, p.get_device_info_by_host_api_device_index(0, i).get("name"))
            )
    p.terminate()
    return devices


def get_output_devices():
    p = pyaudio.PyAudio()
    info = p.get_host_api_info_by_index(0)
    numdevices = info.get("deviceCount")
    devices = []
    for i in range(0, numdevices):
        if (
            p.get_device_info_by_host_api_device_index(0, i).get("maxOutputChannels")
        ) > 0:
            devices.append(
                (i, p.get_device_info_by_host_api_device_index(0, i).get("name"))
            )
    p.terminate()
    return devices


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode",
        type=str,
        default=DEFAULT_MODE,
        help="pixels to stream from",
        choices=["camera", "screen", "none"],
    )
    args = parser.parse_args()
    main = AudioLoop(video_mode=args.mode)
    asyncio.run(main.run())
