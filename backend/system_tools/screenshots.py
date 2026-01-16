from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

try:
    import mss  # type: ignore
    import mss.tools  # type: ignore
except Exception as e:  # pragma: no cover
    mss = None  # type: ignore
    _MSS_IMPORT_ERROR = e  # type: ignore


class ScreenshotError(RuntimeError):
    pass


@dataclass(frozen=True)
class ScreenshotResult:
    ok: bool
    file_path: str
    width: int
    height: int
    message: str


_INVALID_CHARS = r'<>:"/\\|?*\x00-\x1F'
_INVALID_RE = re.compile(f"[{_INVALID_CHARS}]")
_WS_RE = re.compile(r"\s+")


def _require_windows() -> None:
    if os.name != "nt":
        raise ScreenshotError("Screenshot capture is only supported on Windows 10/11.")


def _require_mss() -> None:
    if mss is None:  # pragma: no cover
        raise ScreenshotError(
            "Screenshot capture requires the 'mss' package, but it is not installed "
            "or failed to import. Install it via pip and restart."
        ) from _MSS_IMPORT_ERROR  # type: ignore[name-defined]


def sanitize_filename(name: str, default: str = "screenshot") -> str:
    """
    Sanitize a user-provided filename for Windows.
    - removes invalid characters
    - trims whitespace
    - collapses spaces
    - prevents reserved trailing dots/spaces
    - if empty after sanitization, uses default
    """
    n = (name or "").strip()
    n = _WS_RE.sub(" ", n)
    n = _INVALID_RE.sub("_", n)
    n = n.rstrip(" .")  # windows doesn't like trailing dot/space

    if not n:
        n = default

    # Avoid extremely long filenames
    if len(n) > 180:
        n = n[:180].rstrip(" .")

    return n


def ensure_extension(filename: str, ext: str = ".png") -> str:
    ext = ext if ext.startswith(".") else f".{ext}"
    if not filename.lower().endswith(ext.lower()):
        return filename + ext
    return filename


def _resolve_output_path(
    project_recordings_dir: str,
    custom_filename: Optional[str],
    subfolder: str = "captures",
    default_prefix: str = "screenshot",
) -> Path:
    """
    Resolve output path based on your requirement:
      base = projects/<ProjectName>/recordings/
      screenshots go into: projects/<ProjectName>/recordings/captures/

    If custom_filename includes folders, we only keep the basename to avoid traversal.
    """
    base = Path(project_recordings_dir).expanduser()

    # Base directory is recordings/ by your requirement
    out_dir = base / subfolder
    out_dir.mkdir(parents=True, exist_ok=True)

    if custom_filename:
        # Prevent path traversal: keep only basename
        cf = os.path.basename(custom_filename.strip())
        cf = sanitize_filename(Path(cf).stem, default=default_prefix)
        cf = ensure_extension(cf, ".png")
        path = out_dir / cf
    else:
        ts = time.strftime("%Y%m%d_%H%M%S")
        cf = f"{default_prefix}_{ts}.png"
        path = out_dir / cf

    # If file exists, add a numeric suffix
    if path.exists():
        stem = path.stem
        suffix = path.suffix
        for i in range(1, 1000):
            candidate = path.with_name(f"{stem}_{i}{suffix}")
            if not candidate.exists():
                path = candidate
                break

    return path


def _get_monitor_rect(monitor_index: int) -> Tuple[int, int, int, int]:
    """
    Returns (left, top, width, height) for a 1-based monitor index.
    monitor_index=0 means "all monitors" in MSS, but for screenshot saving it's usually not desired.
    We treat 1 as primary by MSS conventions.
    """
    _require_mss()
    with mss.mss() as sct:
        monitors = sct.monitors  # index 0 is all, 1..n are individual
        if monitor_index < 0 or monitor_index >= len(monitors):
            raise ScreenshotError(
                f"Invalid monitor_index={monitor_index}. Available: 1..{len(monitors) - 1}"
            )
        m = monitors[monitor_index]
        return int(m["left"]), int(m["top"]), int(m["width"]), int(m["height"])


def take_screenshot(
    project_recordings_dir: str,
    filename: Optional[str] = None,
    monitor_index: int = 1,
) -> ScreenshotResult:
    """
    Take a screenshot and save it under:
      projects/<ProjectName>/recordings/captures/<filename>.png

    Args:
      project_recordings_dir: absolute or relative path to the current project's recordings dir.
      filename: custom filename (with or without .png). Folder parts are ignored for safety.
      monitor_index: 1-based monitor index (1=primary). MSS uses 0 for "all monitors".

    Returns:
      ScreenshotResult with file_path, width, height.
    """
    _require_windows()
    _require_mss()

    out_path = _resolve_output_path(
        project_recordings_dir=project_recordings_dir,
        custom_filename=filename,
        subfolder="captures",
        default_prefix="screenshot",
    )

    try:
        with mss.mss() as sct:
            # Use individual monitor rect
            if monitor_index == 0:
                # Allow full virtual screen capture if explicitly requested
                mon = sct.monitors[0]
            else:
                if monitor_index < 0 or monitor_index >= len(sct.monitors):
                    raise ScreenshotError(
                        f"Invalid monitor_index={monitor_index}. Available: 1..{len(sct.monitors) - 1} (or 0 for all)"
                    )
                mon = sct.monitors[monitor_index]

            shot = sct.grab(mon)
            # Save PNG bytes
            mss.tools.to_png(shot.rgb, shot.size, output=str(out_path))

            width, height = int(shot.width), int(shot.height)
    except ScreenshotError:
        raise
    except Exception as e:
        raise ScreenshotError(f"Failed to capture screenshot: {e}") from e

    return ScreenshotResult(
        ok=True,
        file_path=str(out_path),
        width=width,
        height=height,
        message="Screenshot saved.",
    )


def list_monitors() -> list[dict]:
    """
    Returns a list of monitors as reported by MSS.
    Index 1..n are physical monitors; index 0 is the virtual full desktop.
    """
    _require_windows()
    _require_mss()

    with mss.mss() as sct:
        out = []
        for idx, m in enumerate(sct.monitors):
            out.append(
                {
                    "index": idx,
                    "left": int(m["left"]),
                    "top": int(m["top"]),
                    "width": int(m["width"]),
                    "height": int(m["height"]),
                    "virtual": idx == 0,
                }
            )
        return out
