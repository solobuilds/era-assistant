generate_cad_prototype_tool = {
    "name": "generate_cad_prototype",
    "description": "Generates a 3D wireframe prototype based on a user's description. Use this when the user asks to 'visualize', 'prototype', 'create a wireframe', or 'design' something in 3D.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "prompt": {
                "type": "STRING",
                "description": "The user's description of the object to prototype.",
            }
        },
        "required": ["prompt"],
    },
}

# -----------------------------
# Taskbar / Window Management Tools (Windows 10/11)
# -----------------------------
taskbar_list_windows_tool = {
    "name": "taskbar_list_windows",
    "description": "Lists all top-level windows. Use this to detect all running applications and their window state (foreground/background/minimized).",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "include_background": {
                "type": "BOOLEAN",
                "description": "If true, include background/helper windows. If false, return taskbar-worthy windows only.",
            }
        },
        "required": [],
    },
}

taskbar_list_taskbar_apps_tool = {
    "name": "taskbar_list_taskbar_apps",
    "description": "Lists applications/windows currently shown in the Windows taskbar (best-effort heuristic).",
    "parameters": {
        "type": "OBJECT",
        "properties": {},
        "required": [],
    },
}

taskbar_get_active_tool = {
    "name": "taskbar_get_active",
    "description": "Gets the currently active (foreground) application/window.",
    "parameters": {
        "type": "OBJECT",
        "properties": {},
        "required": [],
    },
}

taskbar_open_app_tool = {
    "name": "taskbar_open_app",
    "description": "Opens/launches a Windows application by command (e.g., notepad, calc, mspaint, explorer) with optional args.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "command": {
                "type": "STRING",
                "description": "Command/executable or shell target to launch (e.g., 'notepad', 'calc', 'ms-settings:').",
            },
            "args": {
                "type": "ARRAY",
                "description": "Optional list of command-line arguments.",
                "items": {"type": "STRING"},
            },
        },
        "required": ["command"],
    },
}

taskbar_focus_tool = {
    "name": "taskbar_focus",
    "description": "Brings an application/window to the foreground (focus). Prefer targeting by hwnd when available; pid is supported as fallback.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "hwnd": {"type": "INTEGER", "description": "Window handle to focus."},
            "pid": {
                "type": "INTEGER",
                "description": "Process id to focus (best main window will be chosen).",
            },
        },
        "required": [],
    },
}

taskbar_minimize_tool = {
    "name": "taskbar_minimize",
    "description": "Minimizes a window (by hwnd) or all windows of an app (by pid).",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "hwnd": {"type": "INTEGER", "description": "Window handle to minimize."},
            "pid": {
                "type": "INTEGER",
                "description": "Process id to minimize (minimizes all windows for that pid).",
            },
        },
        "required": [],
    },
}

taskbar_restore_tool = {
    "name": "taskbar_restore",
    "description": "Restores (un-minimizes) a window (by hwnd) or all windows of an app (by pid).",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "hwnd": {"type": "INTEGER", "description": "Window handle to restore."},
            "pid": {
                "type": "INTEGER",
                "description": "Process id to restore (restores all windows for that pid).",
            },
        },
        "required": [],
    },
}

taskbar_close_tool = {
    "name": "taskbar_close",
    "description": "Closes a window safely by requesting it to close (WM_CLOSE). Do not force-kill processes unless explicitly asked.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "hwnd": {"type": "INTEGER", "description": "Window handle to close."},
            "wait_seconds": {
                "type": "NUMBER",
                "description": "Optional seconds to wait for the window to disappear (default ~2).",
            },
        },
        "required": ["hwnd"],
    },
}

taskbar_switch_next_tool = {
    "name": "taskbar_switch_next",
    "description": "Smart task switching: focus the next app/window in the switch list (Alt+Tab replacement baseline).",
    "parameters": {
        "type": "OBJECT",
        "properties": {},
        "required": [],
    },
}

taskbar_switch_prev_tool = {
    "name": "taskbar_switch_prev",
    "description": "Smart task switching: focus the previous app/window in the switch list (Alt+Tab replacement baseline).",
    "parameters": {
        "type": "OBJECT",
        "properties": {},
        "required": [],
    },
}


# -----------------------------
# System Automation Tools (Windows 10/11)
# -----------------------------
system_get_monitoring_tool = {
    "name": "system_get_monitoring",
    "description": "Gets system monitoring stats (CPU/RAM/Disk/Network/Battery + top processes).",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "cpu_sample_seconds": {
                "type": "NUMBER",
                "description": "Optional CPU sample interval in seconds. 0 for non-blocking.",
            },
            "per_nic": {
                "type": "BOOLEAN",
                "description": "If true, return per-network-interface counters as well.",
            },
            "top_processes": {
                "type": "INTEGER",
                "description": "How many processes to include in the snapshot (1..50).",
            },
            "process_sort_by": {
                "type": "STRING",
                "description": "Sort processes by 'cpu' or 'mem' or 'name'.",
            },
        },
        "required": [],
    },
}

system_open_url_tool = {
    "name": "system_open_url",
    "description": "Opens a website URL in the user's default browser.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "url": {
                "type": "STRING",
                "description": "The URL to open (e.g., https://google.com).",
            }
        },
        "required": ["url"],
    },
}

system_open_common_destination_tool = {
    "name": "system_open_common_destination",
    "description": "Opens common destinations like Gmail, Canva, Google Slides, GitHub, LinkedIn, YouTube, Spotify, etc.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "name": {
                "type": "STRING",
                "description": "Destination key such as 'gmail', 'canva', 'google_slides', 'github', 'linkedin', 'youtube', 'spotify'.",
            },
            "prefer_chrome": {
                "type": "BOOLEAN",
                "description": "If true, opens in Chrome when possible; otherwise uses default browser.",
            },
        },
        "required": ["name"],
    },
}

system_open_app_tool = {
    "name": "system_open_app",
    "description": "Opens a Windows application via shell (e.g., notepad, calc, mspaint) or URI scheme (e.g., ms-settings:).",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "app": {
                "type": "STRING",
                "description": "Application identifier or command, e.g. 'notepad', 'calc', 'mspaint', 'explorer', 'ms-settings:'.",
            }
        },
        "required": ["app"],
    },
}

system_play_youtube_tool = {
    "name": "system_play_youtube",
    "description": "Plays a YouTube song/video by opening YouTube search or a direct URL in the browser.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "query_or_url": {
                "type": "STRING",
                "description": "A YouTube URL or a search query (e.g., 'Arijit Singh Kesariya').",
            }
        },
        "required": ["query_or_url"],
    },
}

system_play_spotify_tool = {
    "name": "system_play_spotify",
    "description": "Plays a Spotify track by opening Spotify Web search or a direct URL in the browser.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "query_or_url": {
                "type": "STRING",
                "description": "A Spotify URL or a search query (e.g., 'Blinding Lights').",
            }
        },
        "required": ["query_or_url"],
    },
}

system_take_screenshot_tool = {
    "name": "system_take_screenshot",
    "description": "Takes a screenshot and saves it with a custom filename under the current project's recordings/captures folder.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "filename": {
                "type": "STRING",
                "description": "Custom filename (with or without .png). If omitted, uses timestamp name.",
            },
            "monitor_index": {
                "type": "INTEGER",
                "description": "Monitor index (1=primary). Use 0 to capture all monitors (virtual desktop).",
            },
        },
        "required": [],
    },
}

system_speed_test_tool = {
    "name": "system_speed_test",
    "description": "Runs an internet speed test and returns ping/download/upload.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "timeout_s": {
                "type": "INTEGER",
                "description": "Timeout in seconds (default 15).",
            },
            "secure": {
                "type": "BOOLEAN",
                "description": "Use HTTPS for config/servers where supported.",
            },
            "preferred_server_id": {
                "type": "INTEGER",
                "description": "Optional server id to prefer (if supported).",
            },
        },
        "required": [],
    },
}

system_get_latest_news_tool = {
    "name": "system_get_latest_news",
    "description": "Fetches latest news via NewsAPI.org v2 (requires NEWSAPI_KEY in environment).",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "query": {
                "type": "STRING",
                "description": "Search query/topic for news. For endpoint='everything', this is required.",
            },
            "topic": {
                "type": "STRING",
                "description": "Alias for query.",
            },
            "country": {
                "type": "STRING",
                "description": "Optional 2-letter country code (top-headlines only), e.g. 'us', 'in'.",
            },
            "language": {
                "type": "STRING",
                "description": "Optional 2-letter language code, e.g. 'en', 'hi'.",
            },
            "limit": {
                "type": "INTEGER",
                "description": "Number of articles (1..100).",
            },
            "endpoint": {
                "type": "STRING",
                "description": "NewsAPI endpoint: 'top-headlines' (default) or 'everything'.",
            },
        },
        "required": [],
    },
}

system_send_gmail_tool = {
    "name": "system_send_gmail",
    "description": "Sends an email by opening Gmail in the user's Chrome and automating compose+send (Playwright).",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "to_email": {"type": "STRING", "description": "Recipient email address."},
            "subject": {"type": "STRING", "description": "Email subject."},
            "body": {"type": "STRING", "description": "Email body (plain text)."},
            "chrome_user_data_dir": {
                "type": "STRING",
                "description": "Optional Chrome User Data directory. If omitted, uses default Windows path.",
            },
            "chrome_profile_dir": {
                "type": "STRING",
                "description": "Optional Chrome profile directory name (e.g., 'Default', 'Profile 1').",
            },
            "headless": {
                "type": "BOOLEAN",
                "description": "Run Chrome headless (not recommended for Gmail; default false).",
            },
            "timeout_ms": {
                "type": "INTEGER",
                "description": "Timeout for UI waits (default 60000).",
            },
        },
        "required": ["to_email", "subject", "body"],
    },
}

system_send_whatsapp_tool = {
    "name": "system_send_whatsapp",
    "description": "Sends a WhatsApp message using WhatsApp Desktop app automation (pywinauto UIA).",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "chat": {
                "type": "STRING",
                "description": "Chat name as shown in WhatsApp (contact or group).",
            },
            "message": {"type": "STRING", "description": "Message text to send."},
            "ensure_running": {
                "type": "BOOLEAN",
                "description": "Try to start WhatsApp if it's not running (best-effort).",
            },
            "timeout_s": {
                "type": "NUMBER",
                "description": "Seconds to wait for WhatsApp window (default 30).",
            },
        },
        "required": ["chat", "message"],
    },
}

system_power_control_tool = {
    "name": "system_power_control",
    "description": "Controls system power actions (shutdown, restart, sleep, logoff, cancel_shutdown).",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "One of: shutdown, restart, sleep, logoff, cancel_shutdown",
            },
            "force": {
                "type": "BOOLEAN",
                "description": "Force close apps for shutdown/restart/logoff.",
            },
            "delay_seconds": {
                "type": "INTEGER",
                "description": "Delay seconds for shutdown/restart (default 0).",
            },
        },
        "required": ["action"],
    },
}

system_volume_control_tool = {
    "name": "system_volume_control",
    "description": "Controls system volume (get/set/mute/toggle/up/down).",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "One of: get, set_percent, mute, unmute, toggle_mute, up, down",
            },
            "percent": {
                "type": "INTEGER",
                "description": "Volume percent (0..100) when action=set_percent.",
            },
            "steps": {
                "type": "INTEGER",
                "description": "Steps for up/down (default 5).",
            },
        },
        "required": ["action"],
    },
}

system_quick_settings_tool = {
    "name": "system_quick_settings",
    "description": "Controls Windows Quick Settings / system panels using keyboard shortcuts (best-effort).",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "One of: quick_settings, notification_center, settings, connect, clipboard, emoji, snip, tray, night_light",
            }
        },
        "required": ["action"],
    },
}

system_file_manager_tool = {
    "name": "system_file_manager",
    "description": "Controls file manager operations within the current project directory (list/mkdir/read/write/copy/move/delete/open/find).",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "One of: list, mkdir, read_text, write_text, copy, move, delete, open, find",
            },
            "path": {
                "type": "STRING",
                "description": "Primary path (relative to current project).",
            },
            "src": {
                "type": "STRING",
                "description": "Source path for copy/move (relative to project).",
            },
            "dst": {
                "type": "STRING",
                "description": "Destination path for copy/move (relative to project).",
            },
            "content": {"type": "STRING", "description": "Content for write_text."},
            "pattern": {
                "type": "STRING",
                "description": "Pattern for list/find (e.g., *.png).",
            },
            "include_hidden": {
                "type": "BOOLEAN",
                "description": "If true, include hidden files/folders in list results.",
            },
            "recursive": {
                "type": "BOOLEAN",
                "description": "Recursive for list/delete where applicable.",
            },
            "limit": {"type": "INTEGER", "description": "Limit results for list/find."},
            "overwrite": {
                "type": "BOOLEAN",
                "description": "Overwrite for copy/move/write.",
            },
        },
        "required": ["action"],
    },
}

system_recording_tool = {
    "name": "system_recording",
    "description": "Controls screen recording (with voice) and voice-only recording using ffmpeg. Start/stop and list devices.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "One of: start_screen, start_audio, stop, state, list_mics",
            },
            "filename": {
                "type": "STRING",
                "description": "Optional output filename (no folders).",
            },
            "with_mic": {
                "type": "BOOLEAN",
                "description": "For start_screen: include microphone audio (default true).",
            },
            "mic_device_name": {
                "type": "STRING",
                "description": "Optional microphone DirectShow device name.",
            },
            "fps": {
                "type": "INTEGER",
                "description": "For start_screen: capture fps (default 30).",
            },
            "timeout_s": {
                "type": "NUMBER",
                "description": "Stop wait timeout seconds (default 10).",
            },
        },
        "required": ["action"],
    },
}


write_file_tool = {
    "name": "write_file",
    "description": "Writes content to a file at the specified path. Overwrites if exists.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "path": {
                "type": "STRING",
                "description": "The path of the file to write to.",
            },
            "content": {
                "type": "STRING",
                "description": "The content to write to the file.",
            },
        },
        "required": ["path", "content"],
    },
}

read_directory_tool = {
    "name": "read_directory",
    "description": "Lists the contents of a directory.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "path": {
                "type": "STRING",
                "description": "The path of the directory to list.",
            }
        },
        "required": ["path"],
    },
}

read_file_tool = {
    "name": "read_file",
    "description": "Reads the content of a file.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "path": {"type": "STRING", "description": "The path of the file to read."}
        },
        "required": ["path"],
    },
}

tools_list = [
    {
        "function_declarations": [
            generate_cad_prototype_tool,
            system_get_monitoring_tool,
            system_open_url_tool,
            system_open_common_destination_tool,
            system_open_app_tool,
            system_play_youtube_tool,
            system_play_spotify_tool,
            system_take_screenshot_tool,
            system_speed_test_tool,
            system_get_latest_news_tool,
            system_send_gmail_tool,
            system_send_whatsapp_tool,
            system_power_control_tool,
            system_volume_control_tool,
            system_quick_settings_tool,
            system_file_manager_tool,
            system_recording_tool,
            # Taskbar / Window management
            taskbar_list_windows_tool,
            taskbar_list_taskbar_apps_tool,
            taskbar_get_active_tool,
            taskbar_open_app_tool,
            taskbar_focus_tool,
            taskbar_minimize_tool,
            taskbar_restore_tool,
            taskbar_close_tool,
            taskbar_switch_next_tool,
            taskbar_switch_prev_tool,
            write_file_tool,
            read_directory_tool,
            read_file_tool,
        ]
    }
]
