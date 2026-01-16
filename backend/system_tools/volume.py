from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Optional


class VolumeControlError(RuntimeError):
    pass


@dataclass(frozen=True)
class VolumeState:
    ok: bool
    volume_percent: Optional[int]  # 0..100 if known
    muted: Optional[bool]
    message: str


def _require_windows() -> None:
    if os.name != "nt":
        raise VolumeControlError("Volume control is only supported on Windows 10/11.")


def _log(msg: str) -> None:
    # Keep logging simple (stdout) so it works in packaged builds too.
    print(f"[VOLUME] {msg}")


# -----------------------------
# Fallback key sender (keyboard -> pyautogui)
# -----------------------------
def _send_key_fallback(key: str) -> None:
    """
    Send a media key using:
      1) `keyboard` package
      2) `pyautogui` package (if keyboard is blocked by permissions/AV/policies)

    Supported keys:
      - 'volume_up'
      - 'volume_down'
      - 'volume_mute'
    """
    # 1) Try `keyboard` first (fastest)
    try:
        import keyboard  # type: ignore

        keyboard.send(key)
        return
    except Exception as e:
        _log(f"keyboard.send('{key}') failed: {e}. Trying pyautogui...")

    # 2) Try `pyautogui` (often works when keyboard is blocked)
    try:
        import pyautogui  # type: ignore

        mapping = {
            "volume_up": "volumeup",
            "volume_down": "volumedown",
            "volume_mute": "volumemute",
        }
        mapped = mapping.get(key)
        if not mapped:
            raise VolumeControlError(f"Unsupported media key for fallback: {key}")

        pyautogui.press(mapped)
        return
    except Exception as e:
        raise VolumeControlError(
            f"Failed to send media key '{key}' via keyboard and pyautogui: {e}"
        ) from e


# -----------------------------
# Primary implementation: pycaw
# -----------------------------
def _pycaw_available() -> bool:
    try:
        import comtypes  # noqa: F401
        from comtypes import CLSCTX_ALL  # noqa: F401
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume  # noqa: F401

        return True
    except Exception as e:
        _log(f"pycaw not available: {e}")
        return False


def _get_endpoint():
    """
    Returns an IAudioEndpointVolume COM interface.

    Some pycaw versions return an object from AudioUtilities.GetSpeakers() that does not
    expose .Activate directly (your error: "'AudioDevice' object has no attribute 'Activate'").

    In those cases we must access the underlying IMMDevice via .device, then call Activate.
    """
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

    speakers = AudioUtilities.GetSpeakers()

    # pycaw compatibility: sometimes `speakers` has `.Activate`, sometimes it wraps IMMDevice in `.device`
    imm_device = getattr(speakers, "device", speakers)

    if not hasattr(imm_device, "Activate"):
        raise VolumeControlError(
            "pycaw speakers device does not support Activate() on this installation."
        )

    interface = imm_device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    endpoint = interface.QueryInterface(IAudioEndpointVolume)
    return endpoint


def _clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else 1.0 if x > 1.0 else x


def _percent_to_scalar(pct: int) -> float:
    return _clamp01(float(pct) / 100.0)


def _scalar_to_percent(s: float) -> int:
    return int(round(_clamp01(float(s)) * 100.0))


def get_volume_state() -> VolumeState:
    """
    Best-effort read of current master volume and mute state.
    """
    _require_windows()

    if not _pycaw_available():
        _log("get_volume_state: pycaw unavailable; returning unknown state.")
        return VolumeState(
            ok=False,
            volume_percent=None,
            muted=None,
            message="pycaw not available; cannot read volume state.",
        )

    try:
        ep = _get_endpoint()
        scalar = float(ep.GetMasterVolumeLevelScalar())
        muted = bool(ep.GetMute())
        return VolumeState(
            ok=True,
            volume_percent=_scalar_to_percent(scalar),
            muted=muted,
            message="Volume state read.",
        )
    except Exception as e:
        _log(f"get_volume_state failed via pycaw: {e}")
        raise VolumeControlError(f"Failed to read volume state via pycaw: {e}") from e


def set_volume_percent(percent: int) -> VolumeState:
    """
    Set master volume to a specific percent (0..100).

    IMPORTANT (Windows reality):
    - On some machines, `pycaw` cannot activate the endpoint (your case).
    - Reading the current percent may also fail.
    - So fallback must NOT depend on reading current volume state.

    Fallback strategy (deterministic, state-free):
    - First slam volume down to near-min with many `volume_down` keypresses
    - Then raise to target percent with `volume_up` keypresses
    - Assumes ~2% per step (approx; varies by system)
    """
    _require_windows()

    p = int(percent)
    if p < 0 or p > 100:
        raise VolumeControlError("percent must be in range 0..100")

    def _set_by_keypresses(target_percent: int) -> VolumeState:
        _log(f"set_volume_percent fallback (state-free) -> {target_percent}%")
        # Ensure unmuted-ish behavior is user-controlled; we don't force mute/unmute here.
        # 1) Slam down (near 0)
        for _ in range(60):
            _send_media_key("volume_down")
            time.sleep(0.005)
        # 2) Step up toward target
        steps_up = max(0, min(60, int(round(target_percent / 2.0))))
        for _ in range(steps_up):
            _send_media_key("volume_up")
            time.sleep(0.005)

        return VolumeState(
            ok=True,
            volume_percent=None,
            muted=None,
            message=f"Set volume toward {target_percent}% via media-key fallback (approx).",
        )

    # Try pycaw first (exact)
    if _pycaw_available():
        try:
            ep = _get_endpoint()
            ep.SetMasterVolumeLevelScalar(_percent_to_scalar(p), None)
            scalar = float(ep.GetMasterVolumeLevelScalar())
            muted = bool(ep.GetMute())
            return VolumeState(
                ok=True,
                volume_percent=_scalar_to_percent(scalar),
                muted=muted,
                message=f"Volume set to {p}%.",
            )
        except Exception as e:
            _log(f"set_volume_percent failed via pycaw: {e}. Using keypress fallback.")
            return _set_by_keypresses(p)

    # No pycaw at all → fallback
    return _set_by_keypresses(p)


def set_mute(mute: bool) -> VolumeState:
    """
    Mute/unmute master audio.

    If pycaw isn't available (or fails), we fall back to media-key toggle.
    """
    _require_windows()

    if not _pycaw_available():
        _log("set_mute: pycaw unavailable; using toggle fallback.")
        # If we can read state, only toggle when needed
        st = get_volume_state()
        if st.ok and st.muted is not None:
            if st.muted != bool(mute):
                toggle_mute()
                time.sleep(0.05)
                # We may not be able to re-read without pycaw; return best-effort
                return VolumeState(
                    ok=True,
                    volume_percent=None,
                    muted=bool(mute),
                    message="Mute set (fallback toggle).",
                )
            return st
        toggle_mute()
        return VolumeState(
            ok=True,
            volume_percent=None,
            muted=bool(mute) if mute is not None else None,
            message="Mute toggled (fallback).",
        )

    try:
        ep = _get_endpoint()
        ep.SetMute(1 if mute else 0, None)
        scalar = float(ep.GetMasterVolumeLevelScalar())
        muted = bool(ep.GetMute())
        return VolumeState(
            ok=True,
            volume_percent=_scalar_to_percent(scalar),
            muted=muted,
            message="Muted." if mute else "Unmuted.",
        )
    except Exception as e:
        _log(f"set_mute failed via pycaw: {e}; attempting toggle fallback.")
        try:
            # Best-effort: toggle and assume desired state achieved
            toggle_mute()
            return VolumeState(
                ok=True,
                volume_percent=None,
                muted=bool(mute),
                message="Mute set (fallback toggle after pycaw failure).",
            )
        except Exception as e2:
            raise VolumeControlError(
                f"Failed to set mute via pycaw and fallback: {e2}"
            ) from e2


def toggle_mute() -> VolumeState:
    """
    Toggle mute state.
    """
    _require_windows()

    if _pycaw_available():
        try:
            ep = _get_endpoint()
            current = bool(ep.GetMute())
            ep.SetMute(0 if current else 1, None)
            scalar = float(ep.GetMasterVolumeLevelScalar())
            muted = bool(ep.GetMute())
            return VolumeState(
                ok=True,
                volume_percent=_scalar_to_percent(scalar),
                muted=muted,
                message="Mute toggled.",
            )
        except Exception as e:
            raise VolumeControlError(f"Failed to toggle mute via pycaw: {e}") from e

    # fallback: media key
    _send_media_key("volume_mute")
    return VolumeState(
        ok=True,
        volume_percent=None,
        muted=None,
        message="Mute toggled (media key fallback).",
    )


def volume_up(steps: int = 5) -> VolumeState:
    """
    Increase volume by steps (best-effort).
    - With pycaw: increments scalar.
    - Fallback: sends media key multiple times.
    """
    _require_windows()

    steps_i = max(1, int(steps))

    if _pycaw_available():
        try:
            ep = _get_endpoint()
            cur = float(ep.GetMasterVolumeLevelScalar())
            inc = 0.02 * steps_i  # ~2% per step
            ep.SetMasterVolumeLevelScalar(_clamp01(cur + inc), None)
            return get_volume_state()
        except Exception as e:
            _log(f"volume_up: pycaw failed: {e}. Falling back to media keys.")
            for _ in range(steps_i):
                _send_media_key("volume_up")
                time.sleep(0.01)
            return VolumeState(
                ok=True,
                volume_percent=None,
                muted=None,
                message=f"Volume up x{steps_i} (fallback after pycaw failure).",
            )

    for _ in range(steps_i):
        _send_media_key("volume_up")
        time.sleep(0.01)

    return VolumeState(
        ok=True,
        volume_percent=None,
        muted=None,
        message=f"Volume up x{steps_i} (media key fallback).",
    )


def volume_down(steps: int = 5) -> VolumeState:
    """
    Decrease volume by steps (best-effort).
    """
    _require_windows()

    steps_i = max(1, int(steps))

    if _pycaw_available():
        try:
            ep = _get_endpoint()
            cur = float(ep.GetMasterVolumeLevelScalar())
            dec = 0.02 * steps_i  # ~2% per step
            ep.SetMasterVolumeLevelScalar(_clamp01(cur - dec), None)
            return get_volume_state()
        except Exception as e:
            _log(f"volume_down: pycaw failed: {e}. Falling back to media keys.")
            for _ in range(steps_i):
                _send_media_key("volume_down")
                time.sleep(0.01)
            return VolumeState(
                ok=True,
                volume_percent=None,
                muted=None,
                message=f"Volume down x{steps_i} (fallback after pycaw failure).",
            )

    for _ in range(steps_i):
        _send_media_key("volume_down")
        time.sleep(0.01)

    return VolumeState(
        ok=True,
        volume_percent=None,
        muted=None,
        message=f"Volume down x{steps_i} (media key fallback).",
    )


# -----------------------------
# Fallback: media keys via keyboard
# -----------------------------
def _send_media_key(key: str) -> None:
    """
    Best-effort send a media key on Windows.
    Tries `keyboard` first, then `pyautogui` if `keyboard` is blocked.

    Keys:
      - 'volume_up'
      - 'volume_down'
      - 'volume_mute'
    """
    _send_key_fallback(key)
