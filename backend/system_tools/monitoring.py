from __future__ import annotations

import os
import platform
import time
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

try:
    import psutil  # type: ignore
except Exception as e:  # pragma: no cover
    psutil = None  # type: ignore
    _PSUTIL_IMPORT_ERROR = e  # type: ignore


@dataclass(frozen=True)
class CpuInfo:
    logical_cores: int
    physical_cores: Optional[int]
    freq_mhz_current: Optional[float]
    freq_mhz_min: Optional[float]
    freq_mhz_max: Optional[float]
    percent_total: float
    percent_per_core: List[float]


@dataclass(frozen=True)
class MemoryInfo:
    total_bytes: int
    available_bytes: int
    used_bytes: int
    percent: float


@dataclass(frozen=True)
class SwapInfo:
    total_bytes: int
    used_bytes: int
    free_bytes: int
    percent: float


@dataclass(frozen=True)
class DiskPartition:
    device: str
    mountpoint: str
    fstype: str
    opts: str


@dataclass(frozen=True)
class DiskUsage:
    mountpoint: str
    total_bytes: int
    used_bytes: int
    free_bytes: int
    percent: float


@dataclass(frozen=True)
class NetworkIO:
    bytes_sent: int
    bytes_recv: int
    packets_sent: int
    packets_recv: int
    errin: int
    errout: int
    dropin: int
    dropout: int


@dataclass(frozen=True)
class BatteryInfo:
    percent: float
    secsleft: Optional[int]
    power_plugged: bool


@dataclass(frozen=True)
class ProcessInfo:
    pid: int
    name: str
    username: Optional[str]
    status: Optional[str]
    create_time: Optional[float]
    cpu_percent: Optional[float]
    memory_rss_bytes: Optional[int]
    memory_percent: Optional[float]
    exe: Optional[str]


def _require_psutil() -> None:
    if psutil is None:  # pragma: no cover
        raise RuntimeError(
            "psutil is required for monitoring but is not installed or failed to import. "
            "Install it via pip and restart."
        ) from _PSUTIL_IMPORT_ERROR  # type: ignore[name-defined]


def _safe_call(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def get_system_overview() -> Dict[str, Any]:
    """
    Lightweight system metadata for display/logging.
    """
    return {
        "os": platform.system(),
        "os_release": platform.release(),
        "os_version": platform.version(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "python": platform.python_version(),
        "hostname": platform.node(),
        "boot_time": _safe_call(
            lambda: int(psutil.boot_time()) if psutil else None, None
        ),
        "timestamp": int(time.time()),
        "is_windows": os.name == "nt",
    }


def get_cpu_info(sample_seconds: float = 0.0) -> CpuInfo:
    """
    Returns CPU usage. If sample_seconds > 0, blocks for that interval to compute usage.
    """
    _require_psutil()

    logical = psutil.cpu_count(logical=True) or 0
    physical = _safe_call(lambda: psutil.cpu_count(logical=False), None)

    # cpu_percent(None) returns last computed, so we use interval=sample_seconds for fresh value.
    percent_total = psutil.cpu_percent(interval=sample_seconds)
    percent_per_core = psutil.cpu_percent(interval=None, percpu=True)  # already updated

    freq = _safe_call(psutil.cpu_freq, None)
    if freq:
        cur, mn, mx = float(freq.current), float(freq.min), float(freq.max)
    else:
        cur = mn = mx = None

    return CpuInfo(
        logical_cores=int(logical),
        physical_cores=int(physical) if isinstance(physical, int) else None,
        freq_mhz_current=cur,
        freq_mhz_min=mn,
        freq_mhz_max=mx,
        percent_total=float(percent_total),
        percent_per_core=[float(x) for x in (percent_per_core or [])],
    )


def get_memory_info() -> MemoryInfo:
    _require_psutil()
    vm = psutil.virtual_memory()
    return MemoryInfo(
        total_bytes=int(vm.total),
        available_bytes=int(vm.available),
        used_bytes=int(vm.used),
        percent=float(vm.percent),
    )


def get_swap_info() -> SwapInfo:
    _require_psutil()
    sm = psutil.swap_memory()
    return SwapInfo(
        total_bytes=int(sm.total),
        used_bytes=int(sm.used),
        free_bytes=int(sm.free),
        percent=float(sm.percent),
    )


def get_disk_partitions(all_devices: bool = False) -> List[DiskPartition]:
    """
    Returns mounted partitions. On Windows, psutil returns drive letters like C:\\
    """
    _require_psutil()
    parts = psutil.disk_partitions(all=all_devices)
    out: List[DiskPartition] = []
    for p in parts:
        out.append(
            DiskPartition(
                device=str(p.device),
                mountpoint=str(p.mountpoint),
                fstype=str(p.fstype),
                opts=str(getattr(p, "opts", "")),
            )
        )
    return out


def get_disk_usage(mountpoint: str) -> DiskUsage:
    _require_psutil()
    du = psutil.disk_usage(mountpoint)
    return DiskUsage(
        mountpoint=str(mountpoint),
        total_bytes=int(du.total),
        used_bytes=int(du.used),
        free_bytes=int(du.free),
        percent=float(du.percent),
    )


def get_network_io(per_nic: bool = False) -> Dict[str, NetworkIO]:
    """
    Returns aggregate network I/O counters.
    If per_nic=True, keys are interface names; otherwise key is 'total'.
    """
    _require_psutil()
    if per_nic:
        counters = psutil.net_io_counters(pernic=True)
        return {
            name: NetworkIO(
                bytes_sent=int(c.bytes_sent),
                bytes_recv=int(c.bytes_recv),
                packets_sent=int(c.packets_sent),
                packets_recv=int(c.packets_recv),
                errin=int(getattr(c, "errin", 0)),
                errout=int(getattr(c, "errout", 0)),
                dropin=int(getattr(c, "dropin", 0)),
                dropout=int(getattr(c, "dropout", 0)),
            )
            for name, c in counters.items()
        }

    c = psutil.net_io_counters(pernic=False)
    return {
        "total": NetworkIO(
            bytes_sent=int(c.bytes_sent),
            bytes_recv=int(c.bytes_recv),
            packets_sent=int(c.packets_sent),
            packets_recv=int(c.packets_recv),
            errin=int(getattr(c, "errin", 0)),
            errout=int(getattr(c, "errout", 0)),
            dropin=int(getattr(c, "dropin", 0)),
            dropout=int(getattr(c, "dropout", 0)),
        )
    }


def get_battery_info() -> Optional[BatteryInfo]:
    """
    Returns battery information if available (laptops), else None.
    """
    _require_psutil()
    batt = _safe_call(psutil.sensors_battery, None)
    if not batt:
        return None

    secsleft = getattr(batt, "secsleft", None)
    try:
        secsleft_int = int(secsleft) if secsleft is not None else None
    except Exception:
        secsleft_int = None

    return BatteryInfo(
        percent=float(getattr(batt, "percent", 0.0)),
        secsleft=secsleft_int,
        power_plugged=bool(getattr(batt, "power_plugged", False)),
    )


def get_process_snapshot(
    limit: int = 25,
    sort_by: str = "cpu",
    include_exe: bool = False,
) -> List[ProcessInfo]:
    """
    Returns a top-N process snapshot.

    sort_by:
      - 'cpu'  -> highest CPU percent
      - 'mem'  -> highest RSS bytes
      - 'name' -> alphabetical

    Notes:
    - cpu_percent requires an initialization call to compute deltas. We do a non-blocking
      prime call and then sample very briefly.
    """
    _require_psutil()

    sort_by = (sort_by or "cpu").lower().strip()
    limit = max(1, min(int(limit), 200))

    # Prime cpu_percent so values are meaningful on next call.
    for p in psutil.process_iter(attrs=["pid"]):
        _safe_call(lambda p=p: p.cpu_percent(interval=None), None)

    time.sleep(0.15)

    procs: List[ProcessInfo] = []
    attrs = [
        "pid",
        "name",
        "username",
        "status",
        "create_time",
        "memory_info",
        "memory_percent",
    ]
    if include_exe:
        attrs.append("exe")

    for p in psutil.process_iter(attrs=attrs):
        try:
            info = p.info
            mem_info = info.get("memory_info")
            rss = (
                int(mem_info.rss)
                if mem_info and getattr(mem_info, "rss", None) is not None
                else None
            )

            cpu = _safe_call(lambda p=p: float(p.cpu_percent(interval=None)), None)

            procs.append(
                ProcessInfo(
                    pid=int(info.get("pid", 0)),
                    name=str(info.get("name") or ""),
                    username=info.get("username"),
                    status=info.get("status"),
                    create_time=float(info.get("create_time"))
                    if info.get("create_time")
                    else None,
                    cpu_percent=cpu,
                    memory_rss_bytes=rss,
                    memory_percent=float(info.get("memory_percent"))
                    if info.get("memory_percent") is not None
                    else None,
                    exe=str(info.get("exe"))
                    if include_exe and info.get("exe")
                    else None,
                )
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        except Exception:
            continue

    if sort_by == "mem":
        procs.sort(key=lambda x: (x.memory_rss_bytes or 0), reverse=True)
    elif sort_by == "name":
        procs.sort(key=lambda x: (x.name or "").lower())
    else:  # cpu default
        procs.sort(key=lambda x: (x.cpu_percent or 0.0), reverse=True)

    return procs[:limit]


def get_monitoring_payload(
    cpu_sample_seconds: float = 0.0,
    per_nic: bool = False,
    top_processes: int = 15,
    process_sort_by: str = "cpu",
) -> Dict[str, Any]:
    """
    Convenience payload you can emit to the frontend:
    - overview + cpu/mem/swap/disk/network/battery + process snapshot
    """
    overview = get_system_overview()
    cpu = get_cpu_info(sample_seconds=cpu_sample_seconds)
    mem = get_memory_info()
    swap = get_swap_info()
    parts = get_disk_partitions(all_devices=False)
    disk_usages = []
    for p in parts:
        du = _safe_call(lambda mp=p.mountpoint: get_disk_usage(mp), None)
        if du:
            disk_usages.append(du)

    net = get_network_io(per_nic=per_nic)
    batt = get_battery_info()
    procs = get_process_snapshot(
        limit=top_processes, sort_by=process_sort_by, include_exe=False
    )

    return {
        "overview": overview,
        "cpu": asdict(cpu),
        "memory": asdict(mem),
        "swap": asdict(swap),
        "disks": [asdict(x) for x in disk_usages],
        "network": {k: asdict(v) for k, v in net.items()},
        "battery": asdict(batt) if batt else None,
        "top_processes": [asdict(p) for p in procs],
        "timestamp": int(time.time()),
    }
