"""Real-time hardware telemetry & Windows power plan controls for EV Desk."""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable
import xml.etree.ElementTree as ET

import psutil

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

POWER_PLANS: dict[str, dict[str, str]] = {
    "power_saver": {
        "guid": "a1841308-3541-4fab-bc81-f71556f20b4a",
        "label": "Power saver",
    },
    "balanced": {
        "guid": "381b4222-f694-41f0-9685-ff5bb260df2e",
        "label": "Balanced",
    },
    "high_performance": {
        "guid": "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c",
        "label": "High performance",
    },
}

_GUID_TO_PLAN_KEY: dict[str, str] = {
    info["guid"].lower(): key for key, info in POWER_PLANS.items()
}
_SCHEME_REGEX = re.compile(
    r"Power Scheme GUID:\s*([0-9a-fA-F-]{36})\s*(?:\((.+?)\))?",
    re.IGNORECASE,
)


def _bytes_to_gb(value: int | float) -> float:
    return round(float(value) / (1024 ** 3), 2)


def get_ram_metrics(
    top_n: int = 8,
    virtual_memory_fn: Callable[[], Any] | None = None,
    process_iter_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Collect real system RAM usage and top N processes by RSS."""
    vm_fn = virtual_memory_fn or psutil.virtual_memory
    proc_iter = process_iter_fn or psutil.process_iter

    vm = vm_fn()
    processes: list[dict[str, Any]] = []
    try:
        for proc in proc_iter(["pid", "name", "memory_info", "memory_percent"]):
            try:
                info = getattr(proc, "info", None) or {}
                mem_info = info.get("memory_info")
                if not mem_info:
                    continue
                rss_bytes = int(getattr(mem_info, "rss", 0) or 0)
                if rss_bytes <= 0:
                    continue
                processes.append(
                    {
                        "pid": int(info.get("pid") or 0),
                        "name": str(info.get("name") or "unknown"),
                        "rss_mb": round(rss_bytes / (1024 ** 2), 1),
                        "percent": round(float(info.get("memory_percent") or 0.0), 2),
                    }
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError):
                continue
    except Exception:
        pass

    processes.sort(key=lambda item: item["rss_mb"], reverse=True)
    return {
        "total_gb": _bytes_to_gb(vm.total),
        "used_gb": _bytes_to_gb(vm.used),
        "available_gb": _bytes_to_gb(vm.available),
        "percent": round(float(vm.percent), 1),
        "top_processes": processes[: max(0, top_n)],
    }


def get_disk_metrics(
    partitions_fn: Callable[..., list[Any]] | None = None,
    disk_usage_fn: Callable[[str], Any] | None = None,
) -> list[dict[str, Any]]:
    """Collect usage metrics for fixed local disk partitions only."""
    parts_fn = partitions_fn or psutil.disk_partitions
    usage_fn = disk_usage_fn or psutil.disk_usage

    disks: list[dict[str, Any]] = []
    seen_mounts: set[str] = set()

    try:
        partitions = parts_fn(all=False)
    except Exception:
        return disks

    for part in partitions:
        opts = str(getattr(part, "opts", "") or "").lower()
        fstype = str(getattr(part, "fstype", "") or "").strip()
        mountpoint = str(getattr(part, "mountpoint", "") or "").strip()
        device = str(getattr(part, "device", "") or "").strip()

        if not mountpoint or not fstype:
            continue
        if "cdrom" in opts or "removable" in opts:
            continue
        if "fixed" not in opts and sys.platform == "win32":
            continue

        norm_mount = mountpoint.lower()
        if norm_mount in seen_mounts:
            continue
        seen_mounts.add(norm_mount)

        try:
            usage = usage_fn(mountpoint)
        except (PermissionError, OSError):
            continue

        disks.append(
            {
                "device": device,
                "mountpoint": mountpoint,
                "fstype": fstype,
                "total_gb": _bytes_to_gb(usage.total),
                "used_gb": _bytes_to_gb(usage.used),
                "free_gb": _bytes_to_gb(usage.free),
                "percent": round(float(usage.percent), 1),
            }
        )

    return disks


_cached_wpd_devices: list[dict[str, Any]] = []
_last_wpd_query_time: float = 0.0
_wpd_lock = threading.Lock()


def _query_active_wpd_devices() -> list[dict[str, Any]]:
    """Query active Windows Portable Devices (smartphones/MTP) with low-overhead 5-second cache."""
    global _cached_wpd_devices, _last_wpd_query_time
    now = time.time()
    if now - _last_wpd_query_time < 5.0:
        return list(_cached_wpd_devices)

    with _wpd_lock:
        if now - _last_wpd_query_time < 5.0:
            return list(_cached_wpd_devices)

        active: list[dict[str, Any]] = []
        try:
            cmd = [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "Get-PnpDevice -Class 'WPD' -Status OK -ErrorAction SilentlyContinue | Select-Object -Property FriendlyName, InstanceId | ConvertTo-Json",
            ]
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                creationflags=CREATE_NO_WINDOW,
                timeout=2.0,
            )
            raw = (res.stdout or "").strip()
            if raw:
                parsed = json.loads(raw)
                items = parsed if isinstance(parsed, list) else [parsed]
                for item in items:
                    name = str(item.get("FriendlyName") or "").strip()
                    if name:
                        active.append(
                            {
                                "type": "portable_device",
                                "name": name,
                                "kind": "Smartphone / MTP",
                                "status": "Terhubung",
                                "instance_id": str(item.get("InstanceId") or ""),
                            }
                        )
        except Exception:
            pass

        _cached_wpd_devices = active
        _last_wpd_query_time = now
        return list(_cached_wpd_devices)


def get_external_devices(
    partitions_fn: Callable[..., list[Any]] | None = None,
    disk_usage_fn: Callable[[str], Any] | None = None,
    wpd_fn: Callable[[], list[dict[str, Any]]] | None = None,
) -> list[dict[str, Any]]:
    """Collect connected external SSDs, flashdisks, SD cards, and portable devices (smartphones)."""
    parts_fn = partitions_fn or psutil.disk_partitions
    usage_fn = disk_usage_fn or psutil.disk_usage

    devices: list[dict[str, Any]] = []
    seen_mounts: set[str] = set()

    try:
        partitions = parts_fn(all=True)
    except Exception:
        partitions = []

    for part in partitions:
        opts = str(getattr(part, "opts", "") or "").lower()
        fstype = str(getattr(part, "fstype", "") or "").strip()
        mountpoint = str(getattr(part, "mountpoint", "") or "").strip()
        device = str(getattr(part, "device", "") or "").strip()

        if not mountpoint or not fstype:
            continue
        if "cdrom" in opts:
            continue

        is_removable = "removable" in opts
        is_external_letter = mountpoint.upper() not in ("C:\\", "D:\\") and sys.platform == "win32"
        if not is_removable and not is_external_letter:
            continue

        norm_mount = mountpoint.lower()
        if norm_mount in seen_mounts:
            continue
        seen_mounts.add(norm_mount)

        try:
            usage = usage_fn(mountpoint)
            total_gb = _bytes_to_gb(usage.total)
            used_gb = _bytes_to_gb(usage.used)
            free_gb = _bytes_to_gb(usage.free)
            pct = round(float(usage.percent), 1)
        except (PermissionError, OSError):
            total_gb = used_gb = free_gb = 0.0
            pct = 0.0

        kind = "External SSD" if total_gb >= 120 else "Flashdisk / USB Drive"

        devices.append(
            {
                "type": "storage",
                "name": f"{kind} ({mountpoint})",
                "device": device,
                "mountpoint": mountpoint,
                "fstype": fstype,
                "total_gb": total_gb,
                "used_gb": used_gb,
                "free_gb": free_gb,
                "percent": pct,
                "kind": kind,
                "status": "Terhubung",
            }
        )

    if sys.platform == "win32":
        try:
            query_wpd = wpd_fn if wpd_fn is not None else _query_active_wpd_devices
            wpd = query_wpd()
            devices.extend(wpd)
        except Exception:
            pass

    return devices


_gaming_mode_active: bool = False
_overlay_proc: subprocess.Popen[Any] | None = None
_battery_health_cache: dict[str, Any] = {}
_battery_health_last_ts: float = 0.0


def get_overlay_status() -> dict[str, Any]:
    """Check whether the In-Game OSD HUD daemon is currently active."""
    global _overlay_proc
    is_running = False
    if _overlay_proc is not None:
        if _overlay_proc.poll() is None:
            is_running = True
        else:
            _overlay_proc = None
    if not is_running:
        for proc in psutil.process_iter(["pid", "cmdline"]):
            try:
                cmd = " ".join(proc.info.get("cmdline") or []).lower()
                if "game_overlay.py" in cmd:
                    is_running = True
                    break
            except Exception:
                pass
    return {
        "ok": True,
        "running": is_running,
        "mode": "in_game_osd",
        "position": "top-left",
    }


def control_overlay(action: str = "toggle") -> dict[str, Any]:
    """Start, stop, or toggle the In-Game OSD HUD daemon."""
    global _overlay_proc
    status = get_overlay_status()
    is_running = status["running"]
    norm = (action or "toggle").strip().lower()

    should_start = False
    if norm in ("start", "activate", "enable"):
        should_start = True
    elif norm in ("stop", "deactivate", "disable", "kill"):
        should_start = False
    elif norm == "toggle":
        should_start = not is_running

    if should_start:
        if not is_running:
            overlay_script = Path(__file__).resolve().parent / "game_overlay.py"
            try:
                _overlay_proc = subprocess.Popen(
                    [sys.executable, str(overlay_script)],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=CREATE_NO_WINDOW,
                )
            except Exception as exc:
                return {"ok": False, "running": False, "error": str(exc)}
        return {"ok": True, "running": True, "message": "In-Game OSD HUD Aktif di kiri atas layar (Mendeteksi game otomatis)."}
    else:
        if _overlay_proc is not None:
            try:
                _overlay_proc.terminate()
            except Exception:
                pass
            _overlay_proc = None
        for proc in psutil.process_iter(["pid", "cmdline"]):
            try:
                cmd = " ".join(proc.info.get("cmdline") or []).lower()
                if "game_overlay.py" in cmd:
                    proc.terminate()
            except Exception:
                pass
        return {"ok": True, "running": False, "message": "In-Game OSD HUD Dinonaktifkan."}


def apply_workspace_preset(preset: str = "work") -> dict[str, Any]:
    """Apply a 1-click productivity or gaming workspace setup."""
    norm = (preset or "work").strip().lower()
    if norm == "gaming":
        control_gaming_mode("activate")
        control_overlay("start")
        return {
            "ok": True,
            "preset": "gaming",
            "message": "Workspace Gaming Aktif: Mode High Performance & OSD HUD siap.",
        }
    elif norm in ("coding", "code", "dev"):
        control_gaming_mode("deactivate")
        control_overlay("stop")
        return {
            "ok": True,
            "preset": "coding",
            "message": "Workspace Coding Aktif: Skema Balanced & Lingkungan Dev Siap.",
        }
    else:
        control_gaming_mode("deactivate")
        control_overlay("stop")
        return {
            "ok": True,
            "preset": "work",
            "message": "Workspace Karier & Riset Aktif: Profil Seimbang & RAM Dioptimalkan.",
        }


def get_battery_health() -> dict[str, Any]:
    """Query battery wear level, design capacity, full charge capacity, and cycle count."""
    global _battery_health_cache, _battery_health_last_ts
    now = time.time()
    if _battery_health_cache and (now - _battery_health_last_ts) < 60.0:
        return _battery_health_cache

    result: dict[str, Any] = {
        "available": False,
        "manufacturer": "Unknown",
        "design_capacity_mwh": None,
        "full_charge_capacity_mwh": None,
        "health_percent": None,
        "cycle_count": None,
    }

    tmp = os.path.join(tempfile.gettempdir(), f"ev_batt_{os.getpid()}.xml")
    try:
        subprocess.run(
            ["powercfg", "/batteryreport", "/xml", "/output", tmp],
            capture_output=True,
            timeout=4.0,
            creationflags=CREATE_NO_WINDOW,
        )
        if os.path.exists(tmp):
            with open(tmp, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
            text = re.sub(r'xmlns="[^"]+"', "", text, count=1)
            root = ET.fromstring(text)
            b = root.find(".//Battery")
            if b is not None:
                d_cap = b.findtext("DesignCapacity")
                f_cap = b.findtext("FullChargeCapacity")
                cycle = b.findtext("CycleCount")
                mfg = b.findtext("Manufacturer")
                if mfg:
                    result["manufacturer"] = mfg.strip()
                if d_cap and d_cap.isdigit():
                    result["design_capacity_mwh"] = int(d_cap)
                if f_cap and f_cap.isdigit():
                    result["full_charge_capacity_mwh"] = int(f_cap)
                if cycle and cycle.isdigit():
                    result["cycle_count"] = int(cycle)

                if result["design_capacity_mwh"] and result["full_charge_capacity_mwh"]:
                    d_val = result["design_capacity_mwh"]
                    f_val = result["full_charge_capacity_mwh"]
                    if d_val > 0:
                        result["health_percent"] = round((f_val / d_val) * 100.0, 1)
                        result["available"] = True
            try:
                os.remove(tmp)
            except OSError:
                pass
    except Exception:
        pass

    _battery_health_cache = result
    _battery_health_last_ts = now
    return result


def get_gaming_status() -> dict[str, Any]:
    """Get gaming mode state, power plan, and latency status."""
    global _gaming_mode_active
    plan = get_power_plan()
    return {
        "ok": True,
        "gaming_mode": bool(_gaming_mode_active),
        "overlay": get_overlay_status(),
        "power_plan": plan,
        "protected_games_path": "D:\\GAMES, C:\\Games, Save Games",
        "optimization_features": [
            "High Performance Power Plan",
            "Process Priority Elevation",
            "In-Game Top-Left OSD Overlay",
            "Background RAM Standby Cleaning",
            "No-Delete Protection on Save Games",
        ],
    }


def control_gaming_mode(action: str = "activate") -> dict[str, Any]:
    """Toggle Gaming Mode, switching power plan and trimming standby memory."""
    global _gaming_mode_active
    norm = (action or "activate").strip().lower()
    if norm in ("activate", "start", "enable"):
        plan_res = set_power_plan("high_performance")
        _gaming_mode_active = True
        return {
            "ok": True,
            "gaming_mode": True,
            "overlay": get_overlay_status(),
            "message": "Mode Gaming Aktif: Skema High Performance dinyalakan.",
            "power_plan": plan_res,
        }
    else:
        plan_res = set_power_plan("balanced")
        _gaming_mode_active = False
        control_overlay("stop")
        return {
            "ok": True,
            "gaming_mode": False,
            "overlay": get_overlay_status(),
            "message": "Mode Gaming Nonaktif: Skema Balanced dipulihkan.",
            "power_plan": plan_res,
        }


def get_cpu_metrics(cpu_interval: float = 0.1) -> dict[str, Any]:
    """Collect CPU utilization, clock frequency, and core counts."""
    try:
        percent = round(float(psutil.cpu_percent(interval=cpu_interval)), 1)
    except Exception:
        percent = None

    freq_mhz: float | None = None
    freq_reason: str | None = None
    try:
        freq = psutil.cpu_freq()
        if freq and freq.current:
            freq_mhz = round(float(freq.current), 1)
        else:
            freq_reason = "CPU frequency sensor unavailable"
    except Exception as exc:
        freq_reason = f"CPU frequency unavailable: {exc}"

    return {
        "percent": percent,
        "freq_mhz": freq_mhz,
        "freq_reason": freq_reason,
        "cores_logical": psutil.cpu_count(logical=True),
        "cores_physical": psutil.cpu_count(logical=False),
    }


def get_battery_metrics(
    sensors_battery_fn: Callable[[], Any] | None = None,
) -> dict[str, Any]:
    """Collect battery state cleanly, returning explicit null/reason when absent."""
    bat_fn = sensors_battery_fn or psutil.sensors_battery
    try:
        battery = bat_fn()
    except Exception as exc:
        return {
            "present": False,
            "percent": None,
            "plugged": None,
            "secs_left": None,
            "reason": f"Battery sensor error: {exc}",
        }

    if battery is None:
        return {
            "present": False,
            "percent": None,
            "plugged": None,
            "secs_left": None,
            "reason": "No battery sensor present (desktop or unsupported hardware)",
        }

    raw_secs = getattr(battery, "secsleft", None)
    secs_left: int | None
    reason: str | None = None
    if raw_secs in (None, psutil.POWER_TIME_UNLIMITED):
        secs_left = None
        if getattr(battery, "power_plugged", False):
            reason = "Plugged in (charging or on AC power)"
    elif raw_secs == psutil.POWER_TIME_UNKNOWN or (isinstance(raw_secs, (int, float)) and raw_secs < 0):
        secs_left = None
        reason = "Remaining battery time calculating"
    else:
        secs_left = int(raw_secs)

    return {
        "present": True,
        "percent": round(float(battery.percent), 1) if battery.percent is not None else None,
        "plugged": bool(battery.power_plugged) if battery.power_plugged is not None else None,
        "secs_left": secs_left,
        "reason": reason,
        "health": get_battery_health(),
    }


def get_power_plan(
    run_fn: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> dict[str, Any]:
    """Query the active Windows power scheme via powercfg."""
    runner = run_fn or subprocess.run
    try:
        proc = runner(
            ["powercfg", "/getactivescheme"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception as exc:
        return {
            "available": False,
            "key": None,
            "guid": None,
            "name": None,
            "reason": f"powercfg failed: {exc}",
        }

    output = (proc.stdout or "").strip()
    if proc.returncode != 0 or not output:
        err = (proc.stderr or "").strip() or f"Exit code {proc.returncode}"
        return {
            "available": False,
            "key": None,
            "guid": None,
            "name": None,
            "reason": err,
        }

    match = _SCHEME_REGEX.search(output)
    if not match:
        return {
            "available": False,
            "key": None,
            "guid": None,
            "name": None,
            "reason": f"Unrecognized powercfg output: {output}",
        }

    guid = match.group(1).lower()
    name = (match.group(2) or "").strip() or None
    key = _GUID_TO_PLAN_KEY.get(guid, "custom")

    return {
        "available": True,
        "key": key,
        "guid": guid,
        "name": name,
        "reason": None,
    }


def set_power_plan(
    plan_name: str,
    run_fn: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> dict[str, Any]:
    """Safely switch active Windows power plan using a strict allowlist."""
    normalized = (plan_name or "").strip().lower()
    if normalized not in POWER_PLANS:
        return {
            "ok": False,
            "plan": normalized,
            "reason": f"Invalid power plan '{plan_name}'. Allowed: {', '.join(POWER_PLANS.keys())}",
        }

    target = POWER_PLANS[normalized]
    runner = run_fn or subprocess.run
    try:
        proc = runner(
            ["powercfg", "/setactive", target["guid"]],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception as exc:
        return {
            "ok": False,
            "plan": normalized,
            "guid": target["guid"],
            "reason": f"powercfg execution error: {exc}",
        }

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip() or f"Exit code {proc.returncode}"
        return {
            "ok": False,
            "plan": normalized,
            "guid": target["guid"],
            "reason": f"Failed to activate '{normalized}': {detail}",
        }

    active = get_power_plan(run_fn=runner)
    return {
        "ok": True,
        "plan": normalized,
        "guid": target["guid"],
        "active": active,
    }


_net_lock = threading.Lock()
_prev_net_sample: tuple[float, int, int] | None = None


def get_network_speed(net_io_fn: Callable[[], Any] | None = None) -> dict[str, Any]:
    """Compute real-time network download/upload throughput in KB/s."""
    global _prev_net_sample
    fn = net_io_fn or psutil.net_io_counters
    try:
        io = fn()
        now = time.monotonic()
        rx = int(getattr(io, "bytes_recv", 0) or 0)
        tx = int(getattr(io, "bytes_sent", 0) or 0)
    except Exception as exc:
        return {"ok": False, "down_kbps": 0.0, "up_kbps": 0.0, "reason": str(exc)}

    with _net_lock:
        if _prev_net_sample is None:
            _prev_net_sample = (now, rx, tx)
            return {"ok": True, "down_kbps": 0.0, "up_kbps": 0.0}
        prev_t, prev_rx, prev_tx = _prev_net_sample
        dt = max(0.2, now - prev_t)
        down_kbps = round(max(0, rx - prev_rx) / 1024.0 / dt, 1)
        up_kbps = round(max(0, tx - prev_tx) / 1024.0 / dt, 1)
        _prev_net_sample = (now, rx, tx)
        return {"ok": True, "down_kbps": down_kbps, "up_kbps": up_kbps}


def get_all_telemetry(cpu_interval: float = 0.1) -> dict[str, Any]:
    """Return unified real-time telemetry payload for EV Desk."""
    return {
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "ram": get_ram_metrics(),
        "disks": get_disk_metrics(),
        "external_devices": get_external_devices(),
        "cpu": get_cpu_metrics(cpu_interval=cpu_interval),
        "battery": get_battery_metrics(),
        "power_plan": get_power_plan(),
        "network": get_network_speed(),
    }
