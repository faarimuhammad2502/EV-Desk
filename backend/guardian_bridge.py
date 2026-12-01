"""Safe bridge to EV System Guardian (RAM governance, status & guarded %TEMP% cleaner)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import importlib
import os
from pathlib import Path
import stat
import sys
import tempfile
import time
from typing import Any, Callable

import psutil

DEFAULT_GUARDIAN_DIR = Path(r"C:\Users\Faari\.gemini\antigravity\scratch\ev-system-guardian")

# Hardcoded No-Delete Zones (case-insensitive normalized matching)
NO_DELETE_ZONES: tuple[str, ...] = (
    "project coding",
    "system jf",
    "foto pribadi & wisuda",
    "konami",
    "electronic arts",
    "spider-man",
    "cpy_saves",
    "my games",
    "d:\\games",
    "c:\\games",
    "tugas tugas",
    ".env",
    ".ssh",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "id_dsa",
    ".pem",
    ".key",
    "known_hosts",
    "authorized_keys",
)

FALLBACK_PROTECTED_PROCESSES: frozenset[str] = frozenset({
    "system",
    "system idle process",
    "registry",
    "memory compression",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "services.exe",
    "lsass.exe",
    "lsm.exe",
    "svchost.exe",
    "dwm.exe",
    "winlogon.exe",
    "explorer.exe",
    "audiodg.exe",
    "msmpeng.exe",
    "dock_64.exe",
    "mydock.exe",
})

TEMP_MIN_AGE_MINUTES = 15.0
TEMP_MAX_FILES_LIMIT = 2000
TEMP_MAX_BYTES_GATE = 1024 ** 3  # 1 GB safety confirmation gate
FILE_ATTRIBUTE_REPARSE_POINT = 0x0400


@dataclass
class GuardianModules:
    available: bool
    guardian_dir: Path
    config: Any | None = None
    guardian_core: Any | None = None
    manual_clean: Any | None = None
    error: str | None = None


def load_guardian_modules(guardian_dir: Path | None = None) -> GuardianModules:
    """Safely load ev-system-guardian modules without failing if standalone."""
    target_dir = Path(guardian_dir) if guardian_dir else DEFAULT_GUARDIAN_DIR
    if not target_dir.exists() or not (target_dir / "guardian_core.py").exists():
        return GuardianModules(
            available=False,
            guardian_dir=target_dir,
            error=f"Guardian modules not found in: {target_dir}",
        )

    dir_str = str(target_dir)
    if dir_str not in sys.path:
        sys.path.insert(0, dir_str)

    try:
        g_config = importlib.import_module("config")
        g_core = importlib.import_module("guardian_core")
        g_manual = importlib.import_module("manual_clean")
        return GuardianModules(
            available=True,
            guardian_dir=target_dir,
            config=g_config,
            guardian_core=g_core,
            manual_clean=g_manual,
        )
    except Exception as exc:
        return GuardianModules(
            available=False,
            guardian_dir=target_dir,
            error=f"Failed to import guardian modules: {exc}",
        )


def _read_tail_lines(file_path: Path, max_lines: int = 40, max_bytes: int = 32768) -> list[str]:
    """Read last max_lines of a UTF-8 log file safely without loading the whole file."""
    if not file_path.exists() or not file_path.is_file():
        return []
    try:
        with file_path.open("rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            start = max(0, size - max_bytes)
            fh.seek(start)
            raw = fh.read()
        text = raw.decode("utf-8", errors="replace")
        lines = text.splitlines()
        if start > 0 and lines:
            lines = lines[1:]  # Drop potentially partial first line
        return list(deque(lines, maxlen=max_lines))
    except OSError:
        return []


def _find_guardian_pids(process_iter_fn: Callable[..., Any] | None = None) -> list[int]:
    """Return PIDs of running guardian_daemon processes."""
    proc_iter = process_iter_fn or psutil.process_iter
    pids: list[int] = []
    try:
        for proc in proc_iter(["pid", "name", "cmdline"]):
            try:
                info = getattr(proc, "info", None) or {}
                name = str(info.get("name") or "").lower()
                if "python" not in name:
                    continue
                cmdline = " ".join(str(part) for part in (info.get("cmdline") or [])).lower()
                if "guardian_daemon" in cmdline or "guardian_core" in cmdline:
                    pid = int(info.get("pid") or 0)
                    if pid > 0:
                        pids.append(pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError):
                continue
    except Exception:
        pass
    return pids


def get_guardian_status(
    guardian_dir: Path | None = None,
    log_lines: int = 30,
    process_iter_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Return live status of EV System Guardian daemon and recent log entries."""
    mods = load_guardian_modules(guardian_dir)
    g_dir = mods.guardian_dir
    log_path = g_dir / "logs" / "guardian.log"
    if guardian_dir is None and mods.available and getattr(mods.config, "LOG_FILE", None):
        log_path = Path(mods.config.LOG_FILE)

    pids = _find_guardian_pids(process_iter_fn=process_iter_fn)
    mutex_held = False
    if mods.available and hasattr(mods.guardian_core, "is_mutex_held"):
        try:
            mutex_held = bool(mods.guardian_core.is_mutex_held())
        except Exception:
            mutex_held = False

    recent_logs = _read_tail_lines(log_path, max_lines=log_lines)
    last_trim = next((line for line in reversed(recent_logs) if "RAM Governor trim" in line), None)
    protected_set = (
        getattr(mods.config, "PROTECTED_PROCESSES", FALLBACK_PROTECTED_PROCESSES)
        if mods.available
        else FALLBACK_PROTECTED_PROCESSES
    )

    return {
        "available": mods.available,
        "running": bool(pids) or mutex_held,
        "pids": pids,
        "mutex_held": mutex_held,
        "guardian_dir": str(g_dir),
        "log_path": str(log_path),
        "log_exists": log_path.exists(),
        "recent_logs": recent_logs,
        "last_trim": last_trim,
        "protected_count": len(protected_set),
        "error": mods.error,
    }


def _is_reparse_point(path: Path) -> bool:
    """Check whether path is a symlink or Windows junction/reparse point."""
    try:
        if path.is_symlink():
            return True
        st = os.lstat(path)
        attrs = getattr(st, "st_file_attributes", 0)
        return bool(attrs & FILE_ATTRIBUTE_REPARSE_POINT)
    except OSError:
        return True


def matches_no_delete_zone(path: Path | str) -> str | None:
    """Return matched NO_DELETE_ZONES token if path touches a protected zone, else None."""
    raw_str = str(path).replace("/", "\\").lower()
    try:
        resolved_str = os.path.realpath(str(path)).replace("/", "\\").lower()
    except OSError:
        resolved_str = raw_str

    for candidate in (raw_str, resolved_str):
        parts = [p.strip() for p in candidate.split("\\") if p.strip()]
        for zone in NO_DELETE_ZONES:
            if zone in ("d:\\games", "c:\\games"):
                if candidate == zone or candidate.startswith(zone + "\\"):
                    return zone
            elif zone == ".env":
                if any(part == ".env" or part.startswith(".env.") or part.endswith(".env") for part in parts):
                    return zone
            elif zone in (".pem", ".key"):
                if any(part.endswith(zone) for part in parts):
                    return zone
            elif zone in candidate:
                return zone
    return None


def is_safe_temp_target(candidate: Path, temp_root: Path) -> tuple[bool, str]:
    """Validate that candidate lies strictly inside temp_root and outside NO_DELETE_ZONES."""
    zone = matches_no_delete_zone(candidate)
    if zone:
        return False, f"Blocked by No-Delete Zone ({zone})"

    if _is_reparse_point(candidate):
        return False, "Blocked symlink/reparse point inside temp"

    try:
        real_root = Path(os.path.realpath(temp_root))
        real_cand = Path(os.path.realpath(candidate))
    except OSError as exc:
        return False, f"Path resolution error: {exc}"

    zone_real = matches_no_delete_zone(real_cand)
    if zone_real:
        return False, f"Resolved path blocked by No-Delete Zone ({zone_real})"

    try:
        common = Path(os.path.commonpath([str(real_root), str(real_cand)]))
    except ValueError:
        return False, "Path outside temp root drive"

    if common != real_root or real_cand == real_root:
        return False, "Path escapes temp root"

    return True, "ok"


def clean_safe_temp(
    dry_run: bool = True,
    min_age_minutes: float = TEMP_MIN_AGE_MINUTES,
    max_files: int = TEMP_MAX_FILES_LIMIT,
    max_bytes: int = TEMP_MAX_BYTES_GATE,
    temp_dir: Path | None = None,
    now_epoch: float | None = None,
) -> dict[str, Any]:
    """Safely scan or clean files older than 15 minutes inside %TEMP% with strict No-Delete Zones."""
    temp_root = Path(temp_dir) if temp_dir else Path(tempfile.gettempdir())
    now = float(now_epoch if now_epoch is not None else time.time())
    min_age_sec = max(0.0, float(min_age_minutes)) * 60.0

    root_zone = matches_no_delete_zone(temp_root)
    if root_zone:
        return {
            "dry_run": dry_run,
            "temp_dir": str(temp_root),
            "aborted": True,
            "reason": f"Temp root blocked by No-Delete Zone: {root_zone}",
            "eligible_count": 0,
            "deleted_count": 0,
            "freed_mb": 0.0,
            "blocked_count": 1,
            "blocked_samples": [str(temp_root)],
            "skipped_recent": 0,
            "errors": [],
        }

    if not temp_root.exists() or not temp_root.is_dir() or _is_reparse_point(temp_root):
        return {
            "dry_run": dry_run,
            "temp_dir": str(temp_root),
            "aborted": True,
            "reason": "Temp directory unavailable or unsafe",
            "eligible_count": 0,
            "deleted_count": 0,
            "freed_mb": 0.0,
            "blocked_count": 0,
            "blocked_samples": [],
            "skipped_recent": 0,
            "errors": [],
        }

    eligible: list[tuple[Path, int]] = []
    blocked_samples: list[str] = []
    blocked_count = 0
    skipped_recent = 0
    total_eligible_bytes = 0
    errors: list[str] = []

    for dirpath, dirnames, filenames in os.walk(temp_root, topdown=True, followlinks=False):
        current_dir = Path(dirpath)
        safe_dirs: list[str] = []
        for dname in dirnames:
            sub = current_dir / dname
            ok, _reason = is_safe_temp_target(sub, temp_root)
            if ok:
                safe_dirs.append(dname)
            else:
                blocked_count += 1
                if len(blocked_samples) < 10:
                    blocked_samples.append(str(sub))
        dirnames[:] = safe_dirs

        for fname in filenames:
            fpath = current_dir / fname
            ok, _reason = is_safe_temp_target(fpath, temp_root)
            if not ok:
                blocked_count += 1
                if len(blocked_samples) < 10:
                    blocked_samples.append(str(fpath))
                continue

            try:
                st = os.lstat(fpath)
                if not stat.S_ISREG(st.st_mode):
                    continue
                age_sec = now - float(st.st_mtime)
                if age_sec < min_age_sec:
                    skipped_recent += 1
                    continue
                eligible.append((fpath, int(st.st_size)))
                total_eligible_bytes += int(st.st_size)
            except OSError as exc:
                errors.append(f"{fpath}: {exc}")

            if len(eligible) > max_files:
                return {
                    "dry_run": dry_run,
                    "temp_dir": str(temp_root),
                    "aborted": True,
                    "reason": f"Aborted: eligible file count exceeds safety limit ({max_files})",
                    "eligible_count": len(eligible),
                    "deleted_count": 0,
                    "freed_mb": 0.0,
                    "blocked_count": blocked_count,
                    "blocked_samples": blocked_samples,
                    "skipped_recent": skipped_recent,
                    "errors": errors[:10],
                }

    if total_eligible_bytes > max_bytes:
        return {
            "dry_run": dry_run,
            "temp_dir": str(temp_root),
            "aborted": True,
            "reason": "Aborted: total eligible temp size exceeds 1 GB confirmation gate",
            "eligible_count": len(eligible),
            "deleted_count": 0,
            "freed_mb": 0.0,
            "blocked_count": blocked_count,
            "blocked_samples": blocked_samples,
            "skipped_recent": skipped_recent,
            "errors": errors[:10],
        }

    deleted_count = 0
    deleted_bytes = 0
    if not dry_run:
        for fpath, fsize in eligible:
            ok, _reason = is_safe_temp_target(fpath, temp_root)
            if not ok:
                blocked_count += 1
                continue
            try:
                fpath.unlink()
                deleted_count += 1
                deleted_bytes += fsize
            except OSError as exc:
                errors.append(f"{fpath}: {exc}")

    return {
        "dry_run": dry_run,
        "temp_dir": str(temp_root),
        "aborted": False,
        "reason": None,
        "eligible_count": len(eligible),
        "eligible_mb": round(total_eligible_bytes / (1024 ** 2), 2),
        "deleted_count": deleted_count,
        "freed_mb": round(deleted_bytes / (1024 ** 2), 2),
        "blocked_count": blocked_count,
        "blocked_samples": blocked_samples,
        "skipped_recent": skipped_recent,
        "errors": errors[:10],
    }


def run_smart_boost(
    dry_run: bool = True,
    clean_temp: bool = False,
    guardian_dir: Path | None = None,
    temp_dir: Path | None = None,
    virtual_memory_fn: Callable[[], Any] | None = None,
) -> dict[str, Any]:
    """Run safe Smart RAM Boost via ev-system-guardian and optional guarded %TEMP% clean."""
    mods = load_guardian_modules(guardian_dir)
    vm_fn = virtual_memory_fn or psutil.virtual_memory

    mem_before = vm_fn()
    avail_before_gb = round(float(mem_before.available) / (1024 ** 3), 2)
    percent_before = round(float(mem_before.percent), 1)

    trim_info: dict[str, Any]
    if mods.available and mods.guardian_core and mods.config:
        trim_res = mods.guardian_core.trim_working_sets(
            protected_processes=mods.config.PROTECTED_PROCESSES,
            dry_run=dry_run,
        )
        trim_info = {
            "source": "ev-system-guardian",
            "trimmed_count": int(trim_res.trimmed_count),
            "skipped_protected": int(trim_res.skipped_protected),
            "failed_count": int(trim_res.failed_count),
        }
    else:
        trim_info = {
            "source": "standalone-fallback",
            "trimmed_count": 0,
            "skipped_protected": 0,
            "failed_count": 0,
            "warning": mods.error or "Guardian modules unavailable",
        }

    mem_after = vm_fn()
    avail_after_gb = round(float(mem_after.available) / (1024 ** 3), 2)
    percent_after = round(float(mem_after.percent), 1)
    freed_ram_mb = round(max(0.0, (float(mem_after.available) - float(mem_before.available)) / (1024 ** 2)), 1)

    temp_report: dict[str, Any] | None = None
    if clean_temp:
        temp_report = clean_safe_temp(dry_run=dry_run, temp_dir=temp_dir)

    return {
        "ok": True,
        "dry_run": dry_run,
        "ram": {
            "percent_before": percent_before,
            "percent_after": percent_after,
            "available_before_gb": avail_before_gb,
            "available_after_gb": avail_after_gb,
            "freed_mb": freed_ram_mb,
            **trim_info,
        },
        "temp_clean": temp_report,
    }
