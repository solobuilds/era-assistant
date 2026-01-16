from __future__ import annotations

import os
import time
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional


class InternetSpeedError(RuntimeError):
    pass


@dataclass(frozen=True)
class SpeedTestResult:
    ok: bool
    ping_ms: Optional[float]
    download_mbps: Optional[float]
    upload_mbps: Optional[float]
    server: Optional[Dict[str, Any]]
    client: Optional[Dict[str, Any]]
    timestamp: int
    message: str


def _require_windows() -> None:
    # Your app is Windows-only per requirements; keep explicit checks for clarity.
    if os.name != "nt":
        raise InternetSpeedError(
            "Internet speed test is only supported on Windows 10/11."
        )


def _speedtest_available() -> bool:
    try:
        import speedtest  # type: ignore  # noqa: F401

        return True
    except Exception:
        return False


def run_speed_test(
    *,
    timeout_s: int = 15,
    secure: bool = True,
    preferred_server_id: Optional[int] = None,
) -> SpeedTestResult:
    """
    Run an internet speed test using the `speedtest` (speedtest-cli) Python module.

    Dependencies:
      - pip install speedtest-cli

    Args:
      timeout_s: socket timeout in seconds.
      secure: use HTTPS when fetching config/servers where supported.
      preferred_server_id: if provided, tries to use that server id.

    Returns:
      SpeedTestResult with ping/download/upload and server/client metadata.

    Notes:
      - This can take several seconds.
      - Results vary depending on network conditions and selected server.
    """
    _require_windows()

    if not _speedtest_available():
        raise InternetSpeedError(
            "Speed test requires the 'speedtest-cli' Python package. Install it with: pip install speedtest-cli"
        )

    import speedtest  # type: ignore

    ts = int(time.time())

    try:
        st = speedtest.Speedtest(secure=bool(secure), timeout=int(timeout_s))

        # Fetch servers and pick best (or preferred)
        st.get_servers()
        if preferred_server_id is not None:
            # speedtest-cli supports server selection via list of ids
            st.get_best_server()
            # Attempt to force a specific server if present
            # Not all versions expose a clean API; fallback to best if forcing fails.
            try:
                servers = st.servers.get(int(preferred_server_id), [])
                if servers:
                    st.best = servers[0]
            except Exception:
                pass
        else:
            st.get_best_server()

        ping_ms: Optional[float] = None
        try:
            # best["latency"] is in ms
            ping_ms = float(st.best.get("latency")) if st.best else None
        except Exception:
            ping_ms = None

        # Run download/upload in bits per second
        download_bps = float(st.download())  # bits/s
        upload_bps = float(st.upload())  # bits/s

        download_mbps = round(download_bps / 1_000_000.0, 2)
        upload_mbps = round(upload_bps / 1_000_000.0, 2)

        server_meta = None
        try:
            if st.best:
                # Keep only common useful keys to avoid huge payloads
                server_meta = {
                    "id": st.best.get("id"),
                    "name": st.best.get("name"),
                    "sponsor": st.best.get("sponsor"),
                    "country": st.best.get("country"),
                    "cc": st.best.get("cc"),
                    "host": st.best.get("host"),
                    "latency_ms": st.best.get("latency"),
                    "d": st.best.get("d"),  # distance
                }
        except Exception:
            server_meta = None

        client_meta = None
        try:
            cfg = st.results.client
            if cfg:
                client_meta = {
                    "ip": cfg.get("ip"),
                    "isp": cfg.get("isp"),
                    "isprating": cfg.get("isprating"),
                    "country": cfg.get("country"),
                    "lat": cfg.get("lat"),
                    "lon": cfg.get("lon"),
                }
        except Exception:
            client_meta = None

        return SpeedTestResult(
            ok=True,
            ping_ms=ping_ms,
            download_mbps=download_mbps,
            upload_mbps=upload_mbps,
            server=server_meta,
            client=client_meta,
            timestamp=ts,
            message="Speed test complete.",
        )

    except Exception as e:
        raise InternetSpeedError(f"Speed test failed: {e}") from e


def run_speed_test_payload(
    *,
    timeout_s: int = 15,
    secure: bool = True,
    preferred_server_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Convenience: returns a JSON-serializable dict (for Socket.IO responses).
    """
    res = run_speed_test(
        timeout_s=timeout_s, secure=secure, preferred_server_id=preferred_server_id
    )
    return asdict(res)
