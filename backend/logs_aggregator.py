"""Unified chronological activity log aggregator & Jarvis HUD state parser."""

from __future__ import annotations

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any, Callable, Iterable

import psutil

DEFAULT_GUARDIAN_LOG = Path(r"C:\Users\Faari\.gemini\antigravity\scratch\ev-system-guardian\logs\guardian.log")
DEFAULT_JARVIS_LOG = Path(r"C:\Users\Faari\Documents\SYSTEM JF\JARVIS\log_jarvis.txt")
DEFAULT_PROJECT_ROOTS: tuple[Path, ...] = (
    Path(r"C:\Users\Faari\.gemini\antigravity\scratch"),
    Path(r"C:\Users\Faari\Documents\PROJECT CODING"),
)

EXCLUDED_SCAN_DIRS: frozenset[str] = frozenset({
    "node_modules",
    ".git",
    "__pycache__",
    "dist",
    ".venv",
    "venv",
    ".next",
    "build",
    ".cache",
    ".ssh",
})

SENSITIVE_NAME_PATTERNS: tuple[str, ...] = (
    ".env",
    ".pem",
    ".key",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "id_dsa",
    "known_hosts",
    "authorized_keys",
    "cookies",
    "cookie",
    "secret",
    "password",
)

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_GUARDIAN_LINE_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\s+\[(\w+)\]\s+([^:]+):\s*(.*)$"
)
_ENERGY_RE = re.compile(
    r"(?:Energy threshold|Ambang energi respons|Sensitivitas energi mic)\s*:\s*([0-9]+(?:\.[0-9]+)?)",
    re.IGNORECASE,
)
_MS_DATE_RE = re.compile(r"/Date\((\d+)(?:[+-]\d+)?\)/")
_ISO_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})")


def get_time_window(
    filter_range: str = "all",
    now: datetime | None = None,
) -> tuple[datetime, datetime, str]:
    """Return (start_dt, end_dt, normalized_range) in local timezone."""
    current = now.astimezone() if now is not None else datetime.now().astimezone()
    today_start = current.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday_start = today_start - timedelta(days=1)

    normalized = (filter_range or "all").strip().lower()
    if normalized == "today":
        return today_start, current, "today"
    if normalized == "yesterday":
        return yesterday_start, today_start, "yesterday"
    return yesterday_start, current, "all"


def _in_window(dt: datetime, start_dt: datetime, end_dt: datetime, filter_range: str) -> bool:
    if filter_range == "yesterday":
        return start_dt <= dt < end_dt
    return start_dt <= dt <= end_dt


def _read_tail_bytes(file_path: Path, max_bytes: int = 12288) -> str:
    """Safely read up to the last max_bytes of a text file."""
    if not file_path.exists() or not file_path.is_file():
        return ""
    try:
        with file_path.open("rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            start = max(0, size - max_bytes)
            fh.seek(start)
            raw = fh.read()
        text = raw.decode("utf-8", errors="replace")
        if start > 0:
            nl = text.find("\n")
            if nl != -1:
                text = text[nl + 1:]
        return text
    except OSError:
        return ""


def _parse_ps_timestamp(raw_val: Any, local_tz: Any) -> datetime | None:
    if not raw_val:
        return None
    text = str(raw_val).strip()
    ms_match = _MS_DATE_RE.search(text)
    if ms_match:
        epoch_ms = int(ms_match.group(1))
        return datetime.fromtimestamp(epoch_ms / 1000.0, tz=local_tz)
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return dt.replace(tzinfo=local_tz)
        return dt.astimezone(local_tz)
    except ValueError:
        return None


def fetch_windows_events(
    start_dt: datetime,
    end_dt: datetime,
    filter_range: str = "all",
    run_fn: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Query Windows Event Log for Power-Troubleshooter and Critical/Error events."""
    runner = run_fn or subprocess.run
    local_tz = end_dt.tzinfo
    since_iso = start_dt.strftime("%Y-%m-%dT%H:%M:%S")

    ps_script = (
        f"$since = [datetime]::Parse('{since_iso}'); "
        "$items = @(); "
        "try { $items += Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='Microsoft-Windows-Power-Troubleshooter'; StartTime=$since} -MaxEvents 25 -ErrorAction SilentlyContinue } catch {}; "
        "try { $items += Get-WinEvent -FilterHashtable @{LogName='System'; Level=1,2; StartTime=$since} -MaxEvents 40 -ErrorAction SilentlyContinue } catch {}; "
        "try { $items += Get-WinEvent -FilterHashtable @{LogName='Application'; Level=1,2; StartTime=$since} -MaxEvents 40 -ErrorAction SilentlyContinue } catch {}; "
        "$items | Select-Object @{N='TimeCreated';E={$_.TimeCreated.ToString('o')}}, Id, LevelDisplayName, ProviderName, LogName, Message | ConvertTo-Json -Compress"
    )

    warnings: list[str] = []
    try:
        proc = runner(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception as exc:
        return [], [f"Windows Event Log query failed: {exc}"]

    if proc.returncode != 0:
        err = (proc.stderr or "").strip() or f"Exit code {proc.returncode}"
        return [], [f"Windows Event Log warning: {err}"]

    raw_out = (proc.stdout or "").strip()
    if not raw_out or raw_out == "null":
        return [], warnings

    try:
        parsed = json.loads(raw_out)
    except json.JSONDecodeError as exc:
        return [], [f"Windows Event Log JSON parse error: {exc}"]

    records = parsed if isinstance(parsed, list) else [parsed]
    events: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, int, str]] = set()

    for rec in records:
        if not isinstance(rec, dict):
            continue
        dt = _parse_ps_timestamp(rec.get("TimeCreated"), local_tz)
        if dt is None or not _in_window(dt, start_dt, end_dt, filter_range):
            continue

        provider = str(rec.get("ProviderName") or "Windows")
        event_id = int(rec.get("Id") or 0)
        level_raw = str(rec.get("LevelDisplayName") or "Information").lower()
        msg = " ".join(str(rec.get("Message") or "").split())
        if len(msg) > 220:
            msg = msg[:217] + "..."

        dedupe_key = (dt.isoformat(), event_id, provider)
        if dedupe_key in seen_keys:
            continue
        seen_keys.add(dedupe_key)

        if "critical" in level_raw:
            level = "critical"
        elif "error" in level_raw:
            level = "error"
        elif "warning" in level_raw:
            level = "warning"
        else:
            level = "info"

        is_power = "power-troubleshooter" in provider.lower()
        title = f"Power Wake/Sleep (ID {event_id})" if is_power else f"{rec.get('LogName', 'System')} {level.title()} ({provider})"
        events.append(
            {
                "timestamp": dt.isoformat(timespec="seconds"),
                "epoch": dt.timestamp(),
                "source": "windows_event",
                "level": level,
                "title": title,
                "detail": msg or f"Event ID {event_id}",
            }
        )

    return events, warnings


def parse_guardian_log_events(
    log_path: Path | None,
    start_dt: datetime,
    end_dt: datetime,
    filter_range: str = "all",
    max_items: int = 200,
) -> list[dict[str, Any]]:
    """Parse ev-system-guardian logs within [start_dt, end_dt]."""
    target = Path(log_path) if log_path else DEFAULT_GUARDIAN_LOG
    if not target.exists() or not target.is_file():
        return []

    local_tz = end_dt.tzinfo
    events: list[dict[str, Any]] = []
    try:
        with target.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                stripped = line.strip()
                if not stripped:
                    continue
                match = _GUARDIAN_LINE_RE.match(stripped)
                if not match:
                    continue
                ts_str, lvl, _logger_name, msg = match.groups()
                try:
                    dt = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=local_tz)
                except ValueError:
                    continue
                if not _in_window(dt, start_dt, end_dt, filter_range):
                    continue

                lvl_low = lvl.lower()
                level = lvl_low if lvl_low in {"info", "warning", "error", "critical"} else "info"
                if "RAM Governor" in msg:
                    title = "Guardian RAM Trim"
                elif "Ghost process" in msg or "Purged sneaky" in msg:
                    title = "Guardian Ghost Sentry"
                elif "daemon started" in msg or "daemon stopped" in msg:
                    title = "Guardian Daemon Lifecycle"
                elif "Shell_TrayWnd" in msg:
                    title = "Guardian Taskbar Guard"
                else:
                    title = "EV System Guardian"

                events.append(
                    {
                        "timestamp": dt.isoformat(timespec="seconds"),
                        "epoch": dt.timestamp(),
                        "source": "guardian",
                        "level": level,
                        "title": title,
                        "detail": msg,
                    }
                )
    except OSError:
        return []

    if len(events) > max_items:
        events = events[-max_items:]
    return events


def parse_jarvis_log_events(
    log_path: Path | None,
    start_dt: datetime,
    end_dt: datetime,
    filter_range: str = "all",
    max_items: int = 40,
) -> list[dict[str, Any]]:
    """Extract recent notable Jarvis log lines using inline timestamps or log mtime."""
    target = Path(log_path) if log_path else DEFAULT_JARVIS_LOG
    if not target.exists() or not target.is_file():
        return []

    local_tz = end_dt.tzinfo
    try:
        file_mtime = datetime.fromtimestamp(target.stat().st_mtime, tz=local_tz)
    except OSError:
        return []

    tail_text = _read_tail_bytes(target, max_bytes=12288)
    if not tail_text:
        return []

    events: list[dict[str, Any]] = []
    for raw_line in tail_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("[Standby...]"):
            continue

        dt = file_mtime
        ts_match = _ISO_PREFIX_RE.match(line)
        if ts_match:
            try:
                dt = datetime.fromisoformat(ts_match.group(1)).replace(tzinfo=local_tz)
            except ValueError:
                dt = file_mtime

        if not _in_window(dt, start_dt, end_dt, filter_range):
            continue

        if line.startswith("[JARVIS]:"):
            title = "JARVIS Speech"
            level = "info"
        elif line.startswith("[SENTRY POWER]:"):
            title = "JARVIS Power Sentry"
            level = "info"
        elif line.startswith("[DEBUG TEKS PERINTAH]:") or line.startswith("[Perintah Langsung"):
            title = "JARVIS Command"
            level = "info"
        elif "Error" in line or "Warning" in line:
            title = "JARVIS Alert"
            level = "warning"
        elif line.startswith("[JARVISBridgeServer]") or line.startswith("[JARVIS Bridge]"):
            title = "JARVIS Bridge"
            level = "info"
        else:
            continue

        events.append(
            {
                "timestamp": dt.isoformat(timespec="seconds"),
                "epoch": dt.timestamp(),
                "source": "jarvis",
                "level": level,
                "title": title,
                "detail": line[:240],
            }
        )

    if len(events) > max_items:
        events = events[-max_items:]
    return events


def _is_sensitive_name(name: str) -> bool:
    lowered = name.lower()
    return any(pat in lowered for pat in SENSITIVE_NAME_PATTERNS)


def scan_project_modifications(
    project_roots: Iterable[Path] | None,
    start_dt: datetime,
    end_dt: datetime,
    filter_range: str = "all",
    max_depth: int = 3,
    max_items: int = 80,
) -> list[dict[str, Any]]:
    """Safely scan project modification timestamps without reading file contents or secrets."""
    roots = list(project_roots) if project_roots is not None else list(DEFAULT_PROJECT_ROOTS)
    local_tz = end_dt.tzinfo
    events: list[dict[str, Any]] = []

    def _walk(current: Path, root_label: str, depth: int) -> None:
        if depth > max_depth or len(events) >= max_items * 2:
            return
        try:
            with os.scandir(current) as it:
                for entry in it:
                    name = entry.name
                    if name.lower() in EXCLUDED_SCAN_DIRS or _is_sensitive_name(name):
                        continue
                    try:
                        if entry.is_symlink():
                            continue
                        st = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue

                    mtime_dt = datetime.fromtimestamp(st.st_mtime, tz=local_tz)
                    if entry.is_dir(follow_symlinks=False):
                        if depth >= 1 and _in_window(mtime_dt, start_dt, end_dt, filter_range):
                            rel = os.path.relpath(entry.path, current.parent if depth == 0 else root_label)
                            events.append(
                                {
                                    "timestamp": mtime_dt.isoformat(timespec="seconds"),
                                    "epoch": mtime_dt.timestamp(),
                                    "source": "projects",
                                    "level": "info",
                                    "title": "Project Folder Updated",
                                    "detail": rel,
                                }
                            )
                        _walk(Path(entry.path), root_label, depth + 1)
                    else:
                        if _in_window(mtime_dt, start_dt, end_dt, filter_range):
                            try:
                                rel = os.path.relpath(entry.path, root_label)
                            except ValueError:
                                rel = name
                            events.append(
                                {
                                    "timestamp": mtime_dt.isoformat(timespec="seconds"),
                                    "epoch": mtime_dt.timestamp(),
                                    "source": "projects",
                                    "level": "info",
                                    "title": "Project File Modified",
                                    "detail": rel,
                                }
                            )
        except OSError:
            return

    for root in roots:
        if root.exists() and root.is_dir():
            _walk(root, str(root), 0)

    events.sort(key=lambda item: item["epoch"], reverse=True)
    return events[:max_items]


def aggregate_logs(
    filter_range: str = "all",
    now: datetime | None = None,
    guardian_log_path: Path | None = None,
    jarvis_log_path: Path | None = None,
    project_roots: Iterable[Path] | None = None,
    include_windows_events: bool = True,
    ps_run_fn: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> dict[str, Any]:
    """Build unified chronological activity timeline filtered by yesterday/today/all."""
    start_dt, end_dt, norm_range = get_time_window(filter_range=filter_range, now=now)
    warnings: list[str] = []
    timeline: list[dict[str, Any]] = []

    if include_windows_events:
        win_events, win_warnings = fetch_windows_events(
            start_dt=start_dt,
            end_dt=end_dt,
            filter_range=norm_range,
            run_fn=ps_run_fn,
        )
        timeline.extend(win_events)
        warnings.extend(win_warnings)

    timeline.extend(
        parse_guardian_log_events(
            log_path=guardian_log_path,
            start_dt=start_dt,
            end_dt=end_dt,
            filter_range=norm_range,
        )
    )
    timeline.extend(
        parse_jarvis_log_events(
            log_path=jarvis_log_path,
            start_dt=start_dt,
            end_dt=end_dt,
            filter_range=norm_range,
        )
    )
    timeline.extend(
        scan_project_modifications(
            project_roots=project_roots,
            start_dt=start_dt,
            end_dt=end_dt,
            filter_range=norm_range,
        )
    )

    timeline.sort(key=lambda item: item["epoch"], reverse=True)
    return {
        "range": norm_range,
        "window_start": start_dt.isoformat(timespec="seconds"),
        "window_end": end_dt.isoformat(timespec="seconds"),
        "count": len(timeline),
        "warnings": warnings,
        "events": timeline,
    }


def _find_jarvis_and_fal_processes(
    process_iter_fn: Callable[..., Any] | None = None,
) -> tuple[list[int], bool]:
    proc_iter = process_iter_fn or psutil.process_iter
    jarvis_pids: list[int] = []
    fal_running = False
    try:
        for proc in proc_iter(["pid", "name", "cmdline"]):
            try:
                info = getattr(proc, "info", None) or {}
                name = str(info.get("name") or "").lower()
                if "python" not in name:
                    continue
                cmdline = " ".join(str(part) for part in (info.get("cmdline") or [])).lower()
                if "asisstant.py" in cmdline:
                    pid = int(info.get("pid") or 0)
                    if pid > 0:
                        jarvis_pids.append(pid)
                elif "system jf\\fal" in cmdline and "main.py" in cmdline:
                    fal_running = True
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError):
                continue
    except Exception:
        pass
    return jarvis_pids, fal_running


def parse_jarvis_log_state(
    tail_text: str,
    is_running: bool,
    fal_process_running: bool = False,
) -> dict[str, Any]:
    """Parse Jarvis HUD state and diagnostics from log_jarvis.txt tail."""
    lines = [line.strip() for line in tail_text.splitlines() if line.strip()]

    mic_calibrated = False
    energy_threshold: float | None = None
    fal_connected = fal_process_running
    last_spoken: list[str] = []
    last_heard: str | None = None

    for line in lines:
        if "Mic calibration complete" in line or "Sensitivitas mic siap" in line:
            mic_calibrated = True
        energy_match = _ENERGY_RE.search(line)
        if energy_match:
            try:
                energy_threshold = float(energy_match.group(1))
            except ValueError:
                pass
        if "successfully connected to FAL Notch" in line or "[JARVISBridgeServer] Online" in line:
            fal_connected = True
        if line.startswith("[JARVIS]:"):
            spoken = line[len("[JARVIS]:"):].strip()
            if spoken:
                last_spoken.append(spoken)
        elif line.startswith("> Terdengar:"):
            last_heard = line[len("> Terdengar:"):].strip().strip("'\"")
        elif line.startswith("[DEBUG TEKS PERINTAH]:"):
            last_heard = line[len("[DEBUG TEKS PERINTAH]:"):].strip().strip("'\"")

    state = "OFFLINE"
    if is_running:
        state = "STANDBY"
        for line in reversed(lines):
            low = line.lower()
            if "[standby...]" in low or "standing by" in low:
                state = "STANDBY"
                break
            if (
                "yes sir, i am listening" in low
                or "listening for command" in low
                or "listening for response" in low
                or "obrolan dua arah aktif" in low
                or "sedang mendengarkan" in low
                or "listening" in low and "[jarvis]" in low
            ):
                state = "LISTENING"
                break
            if (
                "[debug teks perintah]" in low
                or "[perintah langsung terdeteksi]" in low
                or "[tanggapan balik user]" in low
                or "processing command" in low
                or "[jarvis code debugger]" in low
            ):
                state = "PROCESSING"
                break
            if line.startswith("[JARVIS]:"):
                state = "SPEAKING"
                break

    return {
        "state": state,
        "running": is_running,
        "mic_calibrated": mic_calibrated,
        "energy_threshold": energy_threshold,
        "fal_connected": fal_connected,
        "last_spoken": last_spoken[-5:],
        "last_heard": last_heard,
    }


def get_jarvis_hud_state(
    log_path: Path | None = None,
    process_iter_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Return real-time Jarvis HUD state from running process and log_jarvis.txt tail."""
    target = Path(log_path) if log_path else DEFAULT_JARVIS_LOG
    jarvis_pids, fal_running = _find_jarvis_and_fal_processes(process_iter_fn=process_iter_fn)
    is_running = bool(jarvis_pids)

    tail_text = _read_tail_bytes(target, max_bytes=12288)
    parsed = parse_jarvis_log_state(
        tail_text=tail_text,
        is_running=is_running,
        fal_process_running=fal_running,
    )
    parsed["pids"] = jarvis_pids
    parsed["fal_running"] = fal_running
    parsed["log_path"] = str(target)
    parsed["log_exists"] = target.exists()
    return parsed
