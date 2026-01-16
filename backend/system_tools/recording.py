from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


class RecordingError(RuntimeError):
    pass


@dataclass(frozen=True)
class RecordingStartResult:
    ok: bool
    kind: str  # "screen" | "audio"
    file_path: str
    ffmpeg_path: str
    pid: int
    command: List[str]
    message: str
    timestamp: int


@dataclass(frozen=True)
class RecordingStopResult:
    ok: bool
    kind: str
    file_path: str
    pid: int
    exit_code: Optional[int]
    stderr_tail: Optional[str]
    duration_seconds: Optional[float]
    message: str
    timestamp: int


def _require_windows() -> None:
    if os.name != "nt":
        raise RecordingError("Recording is only supported on Windows 10/11.")


def _find_ffmpeg(explicit_path: Optional[str] = None) -> str:
    """
    Resolve ffmpeg path.

    Order:
      1) explicit_path parameter (if exists)
      2) bundled repo path: <repo_root>/ffmpeg/ffmpeg.exe
      3) env FFMPEG_PATH
      4) PATH lookup
      5) common local project locations (best-effort)

    Raises RecordingError if not found.
    """
    if explicit_path:
        p = Path(explicit_path).expanduser()
        if p.exists():
            return str(p)

    # Preferred: bundled ffmpeg at repo_root/ffmpeg/ffmpeg.exe
    # recording.py lives at: <repo_root>/backend/system_tools/recording.py
    try:
        repo_root = Path(__file__).resolve().parents[2]
        bundled = repo_root / "ffmpeg" / "ffmpeg.exe"
        if bundled.exists():
            return str(bundled)
    except Exception:
        pass

    env = (os.environ.get("FFMPEG_PATH") or "").strip()
    if env:
        p = Path(env).expanduser()
        if p.exists():
            return str(p)

    which = shutil.which("ffmpeg")
    if which:
        return which

    # Best-effort local guesses (do not assume they exist)
    guesses = [
        Path.cwd() / "ffmpeg.exe",
        Path.cwd() / "bin" / "ffmpeg.exe",
        Path.cwd() / "tools" / "ffmpeg.exe",
    ]
    for g in guesses:
        if g.exists():
            return str(g)

    raise RecordingError(
        "ffmpeg not found. Expected bundled ffmpeg at '<repo_root>/ffmpeg/ffmpeg.exe', "
        "or install ffmpeg and ensure it's on PATH, or set FFMPEG_PATH."
    )


_INVALID_CHARS = r'<>:"/\\|?*\x00-\x1F'
_INVALID_RE = re.compile(f"[{_INVALID_CHARS}]")
_WS_RE = re.compile(r"\s+")


def sanitize_filename(name: str, default: str) -> str:
    n = (name or "").strip()
    n = _WS_RE.sub(" ", n)
    n = _INVALID_RE.sub("_", n)
    n = n.rstrip(" .")
    if not n:
        n = default
    if len(n) > 180:
        n = n[:180].rstrip(" .")
    return n


def ensure_extension(filename: str, ext: str) -> str:
    ext = ext if ext.startswith(".") else f".{ext}"
    if not filename.lower().endswith(ext.lower()):
        return filename + ext
    return filename


def _resolve_output_path(
    project_recordings_dir: str,
    custom_filename: Optional[str],
    subfolder: str,
    default_prefix: str,
    ext: str,
) -> Path:
    """
    You requested outputs under:
      projects/<ProjectName>/recordings/

    We place:
      - screen recordings: recordings/screen/
      - voice recordings:  recordings/voice/
    """
    base = Path(project_recordings_dir).expanduser()
    out_dir = base / subfolder
    out_dir.mkdir(parents=True, exist_ok=True)

    if custom_filename:
        cf = os.path.basename(custom_filename.strip())
        cf = sanitize_filename(Path(cf).stem, default=default_prefix)
        cf = ensure_extension(cf, ext)
        path = out_dir / cf
    else:
        ts = time.strftime("%Y%m%d_%H%M%S")
        path = out_dir / f"{default_prefix}_{ts}{ext}"

    if path.exists():
        stem = path.stem
        suffix = path.suffix
        for i in range(1, 1000):
            cand = path.with_name(f"{stem}_{i}{suffix}")
            if not cand.exists():
                path = cand
                break

    return path


class FfmpegRecorder:
    """
    Simple ffmpeg recorder wrapper.

    Usage:
      r = FfmpegRecorder(project_recordings_dir=..., ffmpeg_path=None)
      start = r.start_screen_recording(filename="demo", with_mic=True)
      ...
      stop = r.stop()

    Notes:
    - This uses ffmpeg subprocess and stops it by sending 'q' to stdin.
    - ffmpeg + gdigrab captures the full desktop (virtual screen) by default.
    - Microphone capture uses dshow; device name selection is best-effort.
    """

    def __init__(
        self,
        project_recordings_dir: str,
        ffmpeg_path: Optional[str] = None,
    ) -> None:
        _require_windows()
        self.project_recordings_dir = str(Path(project_recordings_dir).expanduser())
        self.ffmpeg_path = _find_ffmpeg(ffmpeg_path)

        self._proc: Optional[subprocess.Popen[str]] = None
        self._kind: Optional[str] = None
        self._file_path: Optional[str] = None
        self._started_at: Optional[float] = None
        self._last_cmd: Optional[List[str]] = None

    @property
    def is_recording(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _ensure_not_running(self) -> None:
        if self.is_recording:
            raise RecordingError("A recording is already in progress. Stop it first.")

    def _spawn(self, cmd: List[str]) -> subprocess.Popen[str]:
        try:
            # text=True so we can write "q\n" to stdin reliably
            return subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
        except Exception as e:
            raise RecordingError(f"Failed to start ffmpeg: {e}") from e

    def _tail_stderr(self, max_chars: int = 2500) -> Optional[str]:
        if not self._proc or not self._proc.stderr:
            return None
        try:
            # Read remaining stderr without blocking forever
            data = self._proc.stderr.read()  # after process exit, should be finite
            if not data:
                return None
            data = data.strip()
            if len(data) <= max_chars:
                return data
            return data[-max_chars:]
        except Exception:
            return None

    def start_screen_recording(
        self,
        *,
        filename: Optional[str] = None,
        fps: int = 30,
        with_mic: bool = True,
        mic_device_name: Optional[str] = None,
        audio_bitrate: str = "160k",
        video_bitrate: str = "6M",
        crf: int = 23,
        preset: str = "veryfast",
        resolution: Optional[str] = None,
    ) -> RecordingStartResult:
        """
        Start a screen recording (desktop). Optionally include microphone audio.

        Args:
          filename: custom filename (no folders; .mp4 added if missing)
          fps: capture fps
          with_mic: include microphone audio
          mic_device_name: DirectShow device name (e.g., "Microphone (Realtek...)")
          audio_bitrate: e.g. "160k"
          video_bitrate: e.g. "6M" (used if using CBR style; we mostly rely on CRF)
          crf: H.264 quality (lower=better, larger file); 18-28 typical
          preset: x264 preset
          resolution: optional override, e.g. "1920x1080" (otherwise capture native)
        """
        _require_windows()
        self._ensure_not_running()

        out_path = _resolve_output_path(
            project_recordings_dir=self.project_recordings_dir,
            custom_filename=filename,
            subfolder="screen",
            default_prefix="screen",
            ext=".mp4",
        )

        fps_i = max(5, min(int(fps), 120))
        crf_i = max(0, min(int(crf), 51))
        preset_s = (preset or "veryfast").strip()

        cmd: List[str] = [
            self.ffmpeg_path,
            "-y",
            "-hide_banner",
            "-loglevel",
            "warning",
            # allow sending "q" to stop cleanly
            "-nostdin",
        ]

        # Important: we need stdin for 'q'. But -nostdin disables reading stdin.
        # So we do NOT pass -nostdin. Keep interactive stdin enabled.
        cmd = [
            self.ffmpeg_path,
            "-y",
            "-hide_banner",
            "-loglevel",
            "warning",
        ]

        # Screen input (gdigrab)
        # Use -framerate for input capture fps.
        cmd += [
            "-f",
            "gdigrab",
            "-framerate",
            str(fps_i),
        ]

        if resolution:
            cmd += ["-video_size", str(resolution).strip()]

        # Capture the full desktop
        cmd += [
            "-i",
            "desktop",
        ]

        # Audio input (mic) if requested
        if with_mic:
            # If device name isn't provided, "audio=default" sometimes works on some ffmpeg builds,
            # but on Windows dshow typically needs an explicit device. We'll try "audio=default"
            # as a first attempt because device enumeration is out of scope here.
            audio_source = (
                f"audio={mic_device_name.strip()}"
                if mic_device_name and mic_device_name.strip()
                else "audio=default"
            )
            cmd += [
                "-f",
                "dshow",
                "-i",
                audio_source,
            ]

        # Encoding
        # Video: H.264 (libx264) in mp4 container.
        # Audio: AAC.
        cmd += [
            "-c:v",
            "libx264",
            "-preset",
            preset_s,
            "-crf",
            str(crf_i),
            "-pix_fmt",
            "yuv420p",
        ]

        if with_mic:
            cmd += [
                "-c:a",
                "aac",
                "-b:a",
                str(audio_bitrate),
            ]
        else:
            cmd += ["-an"]

        # Some users like constant bitrate; we keep a hint option via video_bitrate
        if video_bitrate:
            vb = str(video_bitrate).strip()
            if vb:
                # This can help avoid extremely low bitrate on some screens
                cmd += ["-b:v", vb]

        cmd += [str(out_path)]

        proc = self._spawn(cmd)

        # If ffmpeg immediately exits, capture stderr for better error.
        time.sleep(0.25)
        if proc.poll() is not None:
            stderr = None
            try:
                stderr = proc.stderr.read().strip() if proc.stderr else None
            except Exception:
                stderr = None
            raise RecordingError(
                f"ffmpeg exited immediately (code {proc.returncode}). "
                f"{stderr[:800] if stderr else ''}".strip()
            )

        self._proc = proc
        self._kind = "screen"
        self._file_path = str(out_path)
        self._started_at = time.time()
        self._last_cmd = cmd

        return RecordingStartResult(
            ok=True,
            kind="screen",
            file_path=str(out_path),
            ffmpeg_path=self.ffmpeg_path,
            pid=int(proc.pid),
            command=cmd,
            message="Screen recording started.",
            timestamp=int(time.time()),
        )

    def start_audio_recording(
        self,
        *,
        filename: Optional[str] = None,
        mic_device_name: Optional[str] = None,
        audio_bitrate: str = "160k",
    ) -> RecordingStartResult:
        """
        Start an audio-only recording from microphone using ffmpeg + dshow.

        Output format: .m4a (AAC)
        """
        _require_windows()
        self._ensure_not_running()

        out_path = _resolve_output_path(
            project_recordings_dir=self.project_recordings_dir,
            custom_filename=filename,
            subfolder="voice",
            default_prefix="voice",
            ext=".m4a",
        )

        audio_source = (
            f"audio={mic_device_name.strip()}"
            if mic_device_name and mic_device_name.strip()
            else "audio=default"
        )

        cmd: List[str] = [
            self.ffmpeg_path,
            "-y",
            "-hide_banner",
            "-loglevel",
            "warning",
            "-f",
            "dshow",
            "-i",
            audio_source,
            "-c:a",
            "aac",
            "-b:a",
            str(audio_bitrate),
            str(out_path),
        ]

        proc = self._spawn(cmd)

        time.sleep(0.25)
        if proc.poll() is not None:
            stderr = None
            try:
                stderr = proc.stderr.read().strip() if proc.stderr else None
            except Exception:
                stderr = None
            raise RecordingError(
                f"ffmpeg exited immediately (code {proc.returncode}). "
                f"{stderr[:800] if stderr else ''}".strip()
            )

        self._proc = proc
        self._kind = "audio"
        self._file_path = str(out_path)
        self._started_at = time.time()
        self._last_cmd = cmd

        return RecordingStartResult(
            ok=True,
            kind="audio",
            file_path=str(out_path),
            ffmpeg_path=self.ffmpeg_path,
            pid=int(proc.pid),
            command=cmd,
            message="Audio recording started.",
            timestamp=int(time.time()),
        )

    def stop(self, *, wait_timeout_s: float = 10.0) -> RecordingStopResult:
        """
        Stop the active recording by sending 'q' to ffmpeg stdin (graceful stop).

        If stdin isn't available or that fails, we terminate the process.
        """
        _require_windows()

        if not self._proc or self._proc.poll() is not None:
            raise RecordingError("No active recording to stop.")

        proc = self._proc
        kind = self._kind or "unknown"
        file_path = self._file_path or ""
        started = self._started_at

        # Try graceful stop via stdin "q"
        try:
            if proc.stdin:
                try:
                    proc.stdin.write("q\n")
                    proc.stdin.flush()
                except Exception:
                    pass
        except Exception:
            pass

        exit_code: Optional[int] = None
        try:
            exit_code = proc.wait(timeout=float(wait_timeout_s))
        except subprocess.TimeoutExpired:
            # Force terminate
            try:
                proc.terminate()
            except Exception:
                pass
            try:
                exit_code = proc.wait(timeout=3.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
                try:
                    exit_code = proc.wait(timeout=3.0)
                except Exception:
                    exit_code = None

        stderr_tail = self._tail_stderr()

        self._proc = None
        self._kind = None
        self._file_path = None
        self._last_cmd = None
        self._started_at = None

        dur = None
        if started:
            try:
                dur = max(0.0, time.time() - float(started))
            except Exception:
                dur = None

        return RecordingStopResult(
            ok=True,
            kind=kind,
            file_path=file_path,
            pid=int(proc.pid),
            exit_code=exit_code,
            stderr_tail=stderr_tail,
            duration_seconds=dur,
            message="Recording stopped.",
            timestamp=int(time.time()),
        )

    def get_state(self) -> Dict[str, Any]:
        """
        Return current recorder state (JSON-serializable).
        """
        return {
            "ok": True,
            "is_recording": self.is_recording,
            "kind": self._kind,
            "file_path": self._file_path,
            "pid": int(self._proc.pid) if self._proc else None,
            "ffmpeg_path": self.ffmpeg_path,
            "started_at": self._started_at,
            "last_command": self._last_cmd,
        }


def list_dshow_audio_devices(ffmpeg_path: Optional[str] = None) -> List[str]:
    """
    Best-effort enumeration of DirectShow audio devices.

    Uses:
      ffmpeg -list_devices true -f dshow -i dummy

    Returns:
      list of audio device names (strings). May be empty if parsing fails.
    """
    _require_windows()
    ff = _find_ffmpeg(ffmpeg_path)

    # ffmpeg prints devices to stderr.
    cmd = [ff, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"]

    try:
        cp = subprocess.run(
            cmd, capture_output=True, text=True, timeout=12.0, check=False
        )
    except Exception as e:
        raise RecordingError(f"Failed to list dshow devices: {e}") from e

    text = (cp.stderr or "") + "\n" + (cp.stdout or "")
    if not text.strip():
        return []

    # Parse blocks like:
    # [dshow @ ...] DirectShow audio devices
    # [dshow @ ...]  "Microphone (Realtek(R) Audio)"
    devices: List[str] = []
    in_audio = False
    for line in text.splitlines():
        s = line.strip()
        if "DirectShow audio devices" in s:
            in_audio = True
            continue
        if "DirectShow video devices" in s:
            in_audio = False
            continue
        if in_audio:
            m = re.search(r'"([^"]+)"', s)
            if m:
                devices.append(m.group(1))

    # Deduplicate preserving order
    seen = set()
    out: List[str] = []
    for d in devices:
        if d not in seen:
            seen.add(d)
            out.append(d)
    return out


def list_gdigrab_sources() -> List[str]:
    """
    Placeholder helper: gdigrab supports 'desktop' and 'title=<window title>'.

    We only use 'desktop' in this implementation.
    """
    _require_windows()
    return ["desktop"]


def to_payload(obj: Any) -> Dict[str, Any]:
    """
    Convenience serializer for dataclasses in this module.
    """
    try:
        return asdict(obj)
    except Exception:
        # best-effort
        return {"ok": False, "message": "Failed to serialize payload."}
