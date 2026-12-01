"""Single-instance ecosystem process controller, window manager & Jarvis UDP IPC."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
from typing import Any, Callable

import psutil

PYTHONW_DEFAULT = Path(r"C:\Users\Faari\AppData\Local\Programs\Python\Python312\pythonw.exe")
JARVIS_DIR = Path(r"C:\Users\Faari\Documents\SYSTEM JF\JARVIS")
JARVIS_SCRIPT = JARVIS_DIR / "asisstant.py"
FAL_DIR = Path(r"C:\Users\Faari\Documents\SYSTEM JF\FAL")
FAL_SCRIPT = FAL_DIR / "main.py"
FAL_CONFIG_FILE = FAL_DIR / "config_fal.json"
FAL_IPC_PORT = 19826
FIMY_DIR = Path(r"C:\Users\Faari\Documents\SYSTEM JF\macos-finder")
FIMY_ELECTRON = FIMY_DIR / "node_modules" / "electron" / "dist" / "electron.exe"
EV_DESK_ELECTRON = FIMY_DIR / "node_modules" / "electron" / "dist" / "EV Desk.exe"
EV_DESK_LOCAL_EXE = Path(__file__).resolve().parent.parent / "EV Desk.exe"
FIMY_LNK = Path(r"C:\Users\Faari\Documents\SYSTEM JF\FIMY.lnk")
ELECTRON_APP_SCRIPT = Path(__file__).resolve().parent.parent / "electron_app.js"
GUARDIAN_DIR = Path(r"C:\Users\Faari\.gemini\antigravity\scratch\ev-system-guardian")
GUARDIAN_SCRIPT = GUARDIAN_DIR / "guardian_daemon.pyw"

JARVIS_IPC_HOST = "127.0.0.1"
JARVIS_IPC_PORT = 19827

SW_MAXIMIZE = 3
SW_MINIMIZE = 6
SW_RESTORE = 9
WM_CLOSE = 0x0010

WS_CAPTION = 0x00C00000
WS_SYSMENU = 0x00080000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_THICKFRAME = 0x00040000
WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
GWL_STYLE = -16
SWP_FRAMECHANGED = 0x0020
SWP_NOZORDER = 0x0004
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SPI_GETWORKAREA = 0x0030

WINDOW_TARGETS: dict[str, str] = {
    "ev_desk": "EV Desk",
    "ev-desk": "EV Desk",
    "jarvis_hud": "JARVIS HUD",
    "jarvis-hud": "JARVIS HUD",
}

WINDOW_ACTIONS: dict[str, int] = {
    "minimize": SW_MINIMIZE,
    "maximize": SW_MAXIMIZE,
    "restore": SW_RESTORE,
    "close": WM_CLOSE,
}

SUPPORTED_SERVICES: tuple[str, ...] = ("jarvis", "fal", "fimy", "guardian", "antigravity")
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)


def get_pythonw_executable() -> str:
    """Resolve pythonw.exe cleanly with fallback to current Python executable."""
    if PYTHONW_DEFAULT.exists():
        return str(PYTHONW_DEFAULT)
    sibling = Path(sys.executable).with_name("pythonw.exe")
    if sibling.exists():
        return str(sibling)
    return sys.executable


def open_jarvis_hud(url: str, popen_fn: Callable[..., Any] | None = None) -> dict[str, Any]:
    """Launch a standalone HUD window and return a JSON-safe result."""
    spawner = popen_fn or subprocess.Popen
    edge_exe = find_edge_executable()
    if edge_exe:
        try:
            process = spawner(
                [edge_exe, f"--app={url}", "--start-maximized", "--new-window"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NEW_PROCESS_GROUP,
            )
            # Do not return the token-bearing URL or Popen object.
            return {"ok": True, "mode": "edge-app", "pid": getattr(process, "pid", None)}
        except Exception as exc:
            return {"ok": False, "reason": f"Gagal membuka jendela JARVIS HUD: {exc}"}

    result = open_edge_app(url, popen_fn=popen_fn)
    process = result.pop("process", None)
    result.pop("url", None)
    if process is not None:
        result["pid"] = getattr(process, "pid", None)
    return result

def find_antigravity_executable() -> str | None:
    """Locate Antigravity.exe across standard install paths and PATH."""
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Antigravity" / "Antigravity.exe",
        Path(os.environ.get("ProgramFiles", "")) / "Antigravity" / "Antigravity.exe",
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Antigravity" / "Antigravity.exe",
    ]
    for path in candidates:
        if str(path) and path.exists():
            return str(path)
    return shutil.which("Antigravity.exe") or shutil.which("antigravity")


def find_edge_executable() -> str | None:
    """Locate Microsoft Edge executable for --app mode windows."""
    candidates = [
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
    ]
    for path in candidates:
        if str(path) and path.exists():
            return str(path)
    return shutil.which("msedge.exe")


def strip_native_window_frame(hwnd: int, u32: Any | None = None) -> bool:
    """Strip native Windows title bar and system caption buttons (WS_CAPTION, WS_SYSMENU) so only custom in-app macOS traffic lights are active."""
    user32 = u32 or (getattr(ctypes, "windll", None) and ctypes.windll.user32)
    if not user32:
        return False
    try:
        old_style = user32.GetWindowLongW(hwnd, GWL_STYLE)
        if old_style & WS_CAPTION:
            new_style = (old_style & ~(WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX)) | WS_POPUP | WS_VISIBLE
            user32.SetWindowLongW(hwnd, GWL_STYLE, new_style)

            # Fit to Windows work area (cleanly under top dock / menu bar)
            work_area = wintypes.RECT()
            if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(work_area), 0):
                user32.SetWindowPos(
                    hwnd,
                    0,
                    work_area.left,
                    work_area.top,
                    work_area.right - work_area.left,
                    work_area.bottom - work_area.top,
                    SWP_NOZORDER | SWP_FRAMECHANGED,
                )
            else:
                user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED)
            return True
    except Exception:
        pass
    return False


def ensure_window_maximized_and_icon(title_needle: str = "ev desk") -> None:
    """Enforce window maximization, frameless macOS-style presentation, and luxury icon via Win32 API in a non-blocking thread."""
    u32 = getattr(ctypes, "windll", None) and ctypes.windll.user32
    if not u32:
        return

    ico_path = Path(__file__).resolve().parent.parent / "assets" / "ev-desk-luxury-v4.ico"
    hicon_big = None
    hicon_small = None
    if ico_path.exists():
        try:
            hicon_big = u32.LoadImageW(None, str(ico_path), 1, 48, 48, 0x00000010)
            hicon_small = u32.LoadImageW(None, str(ico_path), 1, 16, 16, 0x00000010)
        except Exception:
            pass

    def _worker() -> None:
        enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        for _ in range(24):
            time.sleep(0.25)
            matched: list[int] = []

            def _cb(hwnd: int, _lparam: int) -> bool:
                if u32.IsWindowVisible(hwnd):
                    length = u32.GetWindowTextLengthW(hwnd)
                    if length > 0:
                        buf = ctypes.create_unicode_buffer(length + 1)
                        u32.GetWindowTextW(hwnd, buf, length + 1)
                        val = buf.value.strip().lower()
                        if title_needle.lower() in val or "19840" in val:
                            matched.append(int(hwnd))
                return True

            try:
                u32.EnumWindows(enum_proc_type(_cb), 0)
            except Exception as e:
                print('EnumWindows error:', e)

            if matched:
                print('Worker found matched HWNDs:', matched)
                for hwnd in matched:
                    res = strip_native_window_frame(hwnd, u32)
                    print(f'strip_native_window_frame({hwnd}) returned:', res)
                    u32.SetForegroundWindow(hwnd)
                    if hicon_big:
                        u32.SendMessageW(hwnd, 0x0080, 1, hicon_big)
                    if hicon_small:
                        u32.SendMessageW(hwnd, 0x0080, 0, hicon_small)
                break

    threading.Thread(target=_worker, daemon=True).start()


def open_edge_app(
    url: str,
    popen_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Open a standalone chromeless app window.

    Prefers frameless Electron window (completely eliminating native Windows title bar and — ❐ ✕ buttons),
    falling back to Microsoft Edge --app if Electron runtime is not available.
    """
    spawner = popen_fn or subprocess.Popen

    # 1. Prefer local branded EV Desk executable (matches MyDockFinder pinned dock icon 100%)
    if EV_DESK_LOCAL_EXE.exists() and popen_fn is None:
        try:
            proc = spawner(
                [
                    str(EV_DESK_LOCAL_EXE),
                    url,
                ],
                cwd=str(EV_DESK_LOCAL_EXE.parent),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NEW_PROCESS_GROUP,
            )
            return {"ok": True, "executable": str(EV_DESK_LOCAL_EXE), "url": url, "process": proc, "mode": "electron"}
        except Exception:
            pass

    # 1b. Fallback to shared Electron runtime under branded EV Desk executable
    if (EV_DESK_ELECTRON.exists() or FIMY_ELECTRON.exists()) and ELECTRON_APP_SCRIPT.exists() and popen_fn is None:
        try:
            if not EV_DESK_ELECTRON.exists() and FIMY_ELECTRON.exists():
                try:
                    os.link(str(FIMY_ELECTRON), str(EV_DESK_ELECTRON))
                except Exception:
                    pass
            electron_bin = EV_DESK_ELECTRON if EV_DESK_ELECTRON.exists() else FIMY_ELECTRON
            proc = spawner(
                [
                    str(electron_bin),
                    str(ELECTRON_APP_SCRIPT),
                    url,
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NEW_PROCESS_GROUP,
            )
            return {"ok": True, "executable": str(electron_bin), "url": url, "process": proc, "mode": "electron"}
        except Exception:
            pass

    # 2. Fallback to Microsoft Edge --app
    edge_exe = find_edge_executable()
    if not edge_exe:
        return {"ok": False, "reason": "Neither Electron nor Microsoft Edge found", "url": url}

    try:
        profile_dir = Path.home() / "AppData" / "Local" / "EVDesk" / "edge_profile"
        profile_dir.mkdir(parents=True, exist_ok=True)
        proc = spawner(
            [
                edge_exe,
                f"--app={url}",
                "--start-maximized",
                "--new-window",
                f"--user-data-dir={profile_dir}",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NEW_PROCESS_GROUP,
        )
        if popen_fn is None:
            ensure_window_maximized_and_icon("ev desk")
        return {"ok": True, "executable": edge_exe, "url": url, "process": proc, "mode": "edge"}
    except Exception as exc:
        return {"ok": False, "reason": f"Failed to launch Edge: {exc}", "url": url}


def _match_service_process(target: str, name: str, cmdline: list[str] | tuple[str, ...] | None) -> bool:
    low_name = (name or "").lower()
    joined = " ".join(str(part) for part in (cmdline or [])).lower()

    if target == "jarvis":
        return "python" in low_name and "asisstant.py" in joined
    if target == "fal":
        return "python" in low_name and "system jf\\fal" in joined and "main.py" in joined
    if target == "fimy":
        # Process image must be Electron or FIMY standalone binary
        if not ("electron" in low_name or "fimy" in low_name):
            return False
        # Disambiguation: EV Desk uses shared Electron runtime, but must NEVER be misidentified as FIMY
        if "electron_app.js" in joined or "ev desk" in joined or "ev-desk" in joined or "evdesk" in joined:
            return False
        # Genuine FIMY instance
        if "macos-finder" in joined or "fimy" in low_name:
            return True
        return False
    if target == "guardian":
        return "python" in low_name and ("guardian_daemon" in joined or "guardian_core" in joined)
    if target == "antigravity":
        return low_name == "antigravity.exe" or "antigravity.exe" in joined
    return False


def find_service_pids(
    target: str,
    process_iter_fn: Callable[..., Any] | None = None,
) -> list[int]:
    """Find running PIDs belonging to a managed ecosystem target."""
    norm = (target or "").strip().lower()
    if norm not in SUPPORTED_SERVICES:
        return []

    proc_iter = process_iter_fn or psutil.process_iter
    pids: list[int] = []
    try:
        for proc in proc_iter(["pid", "name", "cmdline"]):
            try:
                info = getattr(proc, "info", None) or {}
                pid = int(info.get("pid") or 0)
                if pid <= 4 or pid == os.getpid():
                    continue
                if _match_service_process(norm, str(info.get("name") or ""), info.get("cmdline")):
                    pids.append(pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError):
                continue
    except Exception:
        pass
    return pids


def get_service_status(
    target: str,
    process_iter_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Return status metadata for one managed ecosystem service."""
    norm = (target or "").strip().lower()
    if norm not in SUPPORTED_SERVICES:
        return {"ok": False, "target": norm, "running": False, "pids": [], "error": "Unknown service"}

    pids = find_service_pids(norm, process_iter_fn=process_iter_fn)
    return {
        "ok": True,
        "target": norm,
        "running": bool(pids),
        "pids": pids,
    }


def get_all_status(process_iter_fn: Callable[..., Any] | None = None) -> dict[str, Any]:
    """Return status dictionary for all managed ecosystem services."""
    services = {
        svc: get_service_status(svc, process_iter_fn=process_iter_fn)
        for svc in SUPPORTED_SERVICES
    }
    return {"ok": True, "services": services}


def _build_launch_spec(target: str) -> tuple[list[str] | None, Path | None, Path | None, str | None]:
    """Return (cmd_args, cwd, fallback_lnk, error) for launching target."""
    pyw = get_pythonw_executable()

    if target == "jarvis":
        if not JARVIS_SCRIPT.exists():
            return None, None, None, f"JARVIS script not found: {JARVIS_SCRIPT}"
        return [pyw, str(JARVIS_SCRIPT)], JARVIS_DIR, None, None

    if target == "fal":
        if not FAL_SCRIPT.exists():
            return None, None, None, f"FAL script not found: {FAL_SCRIPT}"
        return [pyw, str(FAL_SCRIPT)], FAL_DIR, None, None

    if target == "fimy":
        if FIMY_ELECTRON.exists():
            return [str(FIMY_ELECTRON), str(FIMY_DIR), "--no-sandbox"], FIMY_DIR, FIMY_LNK, None
        if FIMY_LNK.exists():
            return None, FIMY_DIR, FIMY_LNK, None
        return None, None, None, f"FIMY launcher not found at {FIMY_ELECTRON} or {FIMY_LNK}"

    if target == "guardian":
        if not GUARDIAN_SCRIPT.exists():
            return None, None, None, f"Guardian daemon not found: {GUARDIAN_SCRIPT}"
        return [pyw, str(GUARDIAN_SCRIPT)], GUARDIAN_DIR, None, None

    if target == "antigravity":
        exe = find_antigravity_executable()
        if not exe:
            return None, None, None, "Antigravity.exe not found"
        return [exe], Path(exe).parent, None, None

    return None, None, None, f"Unknown service: {target}"


def start_service(
    target: str,
    open_hud: bool = False,
    hud_url: str | None = None,
    process_iter_fn: Callable[..., Any] | None = None,
    popen_fn: Callable[..., Any] | None = None,
    startfile_fn: Callable[[str], Any] | None = None,
) -> dict[str, Any]:
    """Start a managed service enforcing single-instance protection."""
    norm = (target or "").strip().lower()
    if norm not in SUPPORTED_SERVICES:
        return {"ok": False, "target": norm, "action": "start", "reason": f"Unknown target '{target}'"}

    existing_pids = find_service_pids(norm, process_iter_fn=process_iter_fn)
    if existing_pids:
        hud_result = None
        if norm == "jarvis" and open_hud and hud_url:
            hud_result = open_jarvis_hud(hud_url, popen_fn=popen_fn)
        return {
            "ok": True,
            "target": norm,
            "action": "start",
            "already_running": True,
            "pids": existing_pids,
            "hud": hud_result,
        }

    cmd, cwd, fallback_lnk, err = _build_launch_spec(norm)
    if err:
        return {"ok": False, "target": norm, "action": "start", "reason": err}

    spawner = popen_fn or subprocess.Popen
    starter = startfile_fn or getattr(os, "startfile", None)

    launched_pid: int | None = None
    try:
        if cmd:
            is_gui_app = norm in ("fimy", "antigravity")
            proc_flags = CREATE_NEW_PROCESS_GROUP if is_gui_app else (CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP)
            proc = spawner(
                cmd,
                cwd=str(cwd) if cwd else None,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=proc_flags,
            )
            launched_pid = getattr(proc, "pid", None)
        elif fallback_lnk and starter:
            starter(str(fallback_lnk))
        else:
            return {"ok": False, "target": norm, "action": "start", "reason": "No valid launcher available"}
    except Exception as exc:
        if norm == "fimy" and fallback_lnk and fallback_lnk.exists() and starter:
            try:
                starter(str(fallback_lnk))
            except Exception as exc2:
                return {"ok": False, "target": norm, "action": "start", "reason": f"Launch failed: {exc2}"}
        else:
            return {"ok": False, "target": norm, "action": "start", "reason": f"Launch failed: {exc}"}

    hud_result = None
    if norm == "jarvis" and open_hud and hud_url:
        hud_result = open_jarvis_hud(hud_url, popen_fn=popen_fn)

    return {
        "ok": True,
        "target": norm,
        "action": "start",
        "already_running": False,
        "pids": [launched_pid] if launched_pid else find_service_pids(norm, process_iter_fn=process_iter_fn),
        "hud": hud_result,
    }


def stop_service(
    target: str,
    process_iter_fn: Callable[..., Any] | None = None,
    wait_seconds: float = 3.0,
) -> dict[str, Any]:
    """Stop running processes for a managed ecosystem service."""
    norm = (target or "").strip().lower()
    if norm not in SUPPORTED_SERVICES:
        return {"ok": False, "target": norm, "action": "stop", "reason": f"Unknown target '{target}'"}

    pids = find_service_pids(norm, process_iter_fn=process_iter_fn)
    if not pids:
        return {"ok": True, "target": norm, "action": "stop", "stopped_pids": [], "was_running": False}

    stopped: list[int] = []
    errors: list[str] = []
    procs: list[psutil.Process] = []

    for pid in pids:
        try:
            proc = psutil.Process(pid)
            proc.terminate()
            procs.append(proc)
        except (psutil.NoSuchProcess, psutil.AccessDenied) as exc:
            errors.append(f"pid {pid}: {exc}")

    gone, alive = psutil.wait_procs(procs, timeout=wait_seconds)
    stopped.extend(p.pid for p in gone)

    for proc in alive:
        try:
            proc.kill()
            stopped.append(proc.pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied) as exc:
            errors.append(f"kill pid {proc.pid}: {exc}")

    return {
        "ok": len(errors) == 0,
        "target": norm,
        "action": "stop",
        "was_running": True,
        "stopped_pids": stopped,
        "errors": errors,
    }


def control_service(
    target: str,
    action: str,
    open_hud: bool = False,
    hud_url: str | None = None,
) -> dict[str, Any]:
    """Dispatch status/start/stop/restart for a managed service."""
    norm_action = (action or "").strip().lower()
    if norm_action == "status":
        return get_service_status(target)
    if norm_action == "start":
        return start_service(target, open_hud=open_hud, hud_url=hud_url)
    if norm_action == "stop":
        return stop_service(target)
    if norm_action == "restart":
        stop_res = stop_service(target)
        time.sleep(0.25)
        start_res = start_service(target, open_hud=open_hud, hud_url=hud_url)
        return {
            "ok": bool(start_res.get("ok")),
            "target": (target or "").strip().lower(),
            "action": "restart",
            "stop": stop_res,
            "start": start_res,
        }
    return {
        "ok": False,
        "target": (target or "").strip().lower(),
        "action": norm_action,
        "reason": f"Invalid action '{action}'. Allowed: status, start, stop, restart",
    }


def control_window(
    target: str,
    action: str,
    user32: Any | None = None,
) -> dict[str, Any]:
    """Minimize, maximize, restore, or close an EV Desk or JARVIS HUD window."""
    norm_target = (target or "").strip().lower()
    norm_action = (action or "").strip().lower()

    if norm_target not in WINDOW_TARGETS:
        return {
            "ok": False,
            "target": norm_target,
            "action": norm_action,
            "reason": f"Invalid window target '{target}'. Allowed: ev_desk, jarvis_hud",
        }
    if norm_action not in WINDOW_ACTIONS:
        return {
            "ok": False,
            "target": norm_target,
            "action": norm_action,
            "reason": f"Invalid window action '{action}'. Allowed: minimize, maximize, restore, close",
        }

    title_needle = WINDOW_TARGETS[norm_target].lower()
    u32 = user32 or getattr(ctypes, "windll", None) and ctypes.windll.user32
    if not u32:
        return {"ok": False, "target": norm_target, "action": norm_action, "reason": "user32 unavailable"}

    matched_hwnds: list[int] = []
    enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _callback(hwnd: int, _lparam: int) -> bool:
        length = u32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        u32.GetWindowTextW(hwnd, buf, length + 1)
        win_title = buf.value.strip().lower()
        if title_needle in win_title and u32.IsWindowVisible(hwnd):
            matched_hwnds.append(int(hwnd))
        return True

    u32.EnumWindows(enum_proc_type(_callback), 0)

    if not matched_hwnds:
        return {
            "ok": False,
            "target": norm_target,
            "action": norm_action,
            "matched": 0,
            "reason": f"No visible window matching '{WINDOW_TARGETS[norm_target]}' found",
        }

    for hwnd in matched_hwnds:
        if norm_action == "close":
            u32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        elif norm_action == "minimize":
            u32.ShowWindow(hwnd, SW_MINIMIZE)
        elif norm_action == "maximize":
            strip_native_window_frame(hwnd, u32)
        elif norm_action == "restore":
            work_area = wintypes.RECT()
            if u32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(work_area), 0):
                w = max(800, int((work_area.right - work_area.left) * 0.85))
                h = max(600, int((work_area.bottom - work_area.top) * 0.85))
                x = work_area.left + ((work_area.right - work_area.left) - w) // 2
                y = work_area.top + ((work_area.bottom - work_area.top) - h) // 2
                u32.SetWindowPos(hwnd, 0, x, y, w, h, SWP_NOZORDER | SWP_FRAMECHANGED)
            else:
                u32.ShowWindow(hwnd, SW_RESTORE)

    return {
        "ok": True,
        "target": norm_target,
        "action": norm_action,
        "matched": len(matched_hwnds),
        "hwnds": matched_hwnds,
    }


def send_jarvis_command(
    command: str,
    prompt: str = "",
    host: str = JARVIS_IPC_HOST,
    port: int = JARVIS_IPC_PORT,
) -> dict[str, Any]:
    """Send a UDP JSON command packet to JARVISBridgeServer on 127.0.0.1:19827."""
    cmd = (command or "").strip().lower()
    if not cmd:
        return {"ok": False, "reason": "Command must not be empty"}

    clean_prompt = (prompt or "").strip()
    if cmd in ("text_prompt", "text_command") and not clean_prompt:
        return {"ok": False, "command": cmd, "reason": "Prompt is required for text_prompt"}

    payload: dict[str, Any] = {"command": cmd}
    if clean_prompt:
        payload["prompt"] = clean_prompt

    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.sendto(raw, (host, port))
    except OSError as exc:
        return {"ok": False, "command": cmd, "reason": f"UDP send error: {exc}"}
    finally:
        sock.close()

    return {
        "ok": True,
        "host": host,
        "port": port,
        "payload": payload,
    }


FAL_DEFAULT_CONFIG: dict[str, Any] = {
    "sfx_enabled": True,
    "eye_cycle_minutes": 45,
    "caps_hud_enabled": True,
    "volume_hud_enabled": True,
    "fullscreen_autohide": True,
    "prayer_alert_enabled": True,
}
FAL_ALLOWED_ACTIONS = frozenset({"awaken_eyes", "show_prayer", "show_shelf", "notify"})


def get_fal_config(config_path: Path | None = None) -> dict[str, Any]:
    """Read FAL preferences from config_fal.json with safe defaults."""
    target = Path(config_path) if config_path else FAL_CONFIG_FILE
    cfg = dict(FAL_DEFAULT_CONFIG)
    exists = target.exists()
    if exists:
        try:
            loaded = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                for key, default_val in FAL_DEFAULT_CONFIG.items():
                    if key in loaded:
                        cfg[key] = int(loaded[key]) if isinstance(default_val, int) and not isinstance(default_val, bool) else bool(loaded[key])
        except (OSError, ValueError, TypeError):
            pass
    return {"ok": True, "exists": exists, "config": cfg, "path": str(target)}


def update_fal_config(patch: dict[str, Any], config_path: Path | None = None) -> dict[str, Any]:
    """Validate and atomically persist FAL config updates."""
    if not isinstance(patch, dict):
        return {"ok": False, "error": "Invalid config payload"}
    target = Path(config_path) if config_path else FAL_CONFIG_FILE
    current = get_fal_config(target)["config"]
    for key, default_val in FAL_DEFAULT_CONFIG.items():
        if key not in patch:
            continue
        if isinstance(default_val, bool):
            current[key] = bool(patch[key])
        else:
            try:
                val = int(patch[key])
            except (TypeError, ValueError):
                return {"ok": False, "error": f"Invalid integer value for {key}"}
            current[key] = max(5, min(240, val))

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, target)
    return {"ok": True, "config": current, "path": str(target)}


def send_fal_action(
    action: str,
    data: dict[str, Any] | None = None,
    host: str = JARVIS_IPC_HOST,
    port: int = FAL_IPC_PORT,
) -> dict[str, Any]:
    """Send a UDP JSON command to FALBridgeServer on 127.0.0.1:19826."""
    act = (action or "").strip().lower()
    if act not in FAL_ALLOWED_ACTIONS:
        return {"ok": False, "reason": f"Unsupported FAL action: {action}"}

    payload: dict[str, Any] = {"action": act}
    if isinstance(data, dict):
        for k in ("title", "message", "duration", "icon"):
            if k in data and data[k] is not None:
                payload[k] = data[k]
    if act == "notify" and not str(payload.get("message") or "").strip():
        payload.setdefault("title", "EV Desk")
        payload["message"] = "FAL Island terhubung dengan EV Desk"

    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.sendto(raw, (host, port))
    except OSError as exc:
        return {"ok": False, "action": act, "reason": f"UDP send error: {exc}"}
    finally:
        sock.close()

    return {"ok": True, "host": host, "port": port, "payload": payload}


_SKIP_APP_CLASSES = frozenset({
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "Progman",
    "WorkerW",
    "Windows.UI.Core.CoreWindow",
})
_SKIP_APP_TITLES = frozenset({
    "Program Manager",
    "Windows Input Experience",
    "Microsoft Text Input Application",
    "Settings",
})


def _friendly_app_label(proc_name: str, title: str) -> str:
    low = (proc_name or "").lower()
    mapping = {
        "chrome.exe": "Chrome",
        "msedge.exe": "Edge",
        "firefox.exe": "Firefox",
        "code.exe": "VS Code",
        "cursor.exe": "Cursor",
        "electron.exe": "FIMY",
        "fimy.exe": "FIMY",
        "explorer.exe": "Explorer",
        "spotify.exe": "Spotify",
        "discord.exe": "Discord",
        "whatsapp.exe": "WhatsApp",
        "telegram.exe": "Telegram",
        "windowsterminal.exe": "Terminal",
        "wt.exe": "Terminal",
        "cmd.exe": "CMD",
        "powershell.exe": "PowerShell",
        "winword.exe": "Word",
        "excel.exe": "Excel",
        "powerpnt.exe": "PowerPoint",
        "chatgpt.exe": "Codex",
        "ev desk.exe": "EV Desk",
    }
    if low in mapping:
        return mapping[low]
    if low.endswith(".exe"):
        return proc_name[:-4]
    return (title or "App")[:18]


def get_running_apps(limit: int = 12) -> dict[str, Any]:
    """Enumerate visible top-level Windows applications for the EV Desk taskbar."""
    u32 = getattr(ctypes, "windll", None) and ctypes.windll.user32
    if not u32:
        return {"ok": True, "apps": []}

    try:
        dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
    except OSError:
        dwmapi = None

    fg_hwnd = int(u32.GetForegroundWindow() or 0)
    apps: list[dict[str, Any]] = []
    seen_pids_titles: set[tuple[int, str]] = set()
    enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _cb(hwnd: int, _lparam: int) -> bool:
        try:
            if not u32.IsWindowVisible(hwnd):
                return True
            if u32.GetWindow(hwnd, 4):  # GW_OWNER = 4 (skip owned tool/popup windows)
                return True

            if dwmapi is not None:
                cloaked = ctypes.c_int(0)
                if dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) == 0:
                    if cloaked.value != 0:
                        return True

            length = u32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            u32.GetWindowTextW(hwnd, buf, length + 1)
            title = (buf.value or "").strip()
            if not title or title in _SKIP_APP_TITLES:
                return True

            cls_buf = ctypes.create_unicode_buffer(128)
            u32.GetClassNameW(hwnd, cls_buf, 128)
            if cls_buf.value in _SKIP_APP_CLASSES:
                return True

            pid_val = wintypes.DWORD(0)
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_val))
            pid = int(pid_val.value)
            if pid <= 0:
                return True

            dedup_key = (pid, title)
            if dedup_key in seen_pids_titles:
                return True
            seen_pids_titles.add(dedup_key)

            proc_name = ""
            try:
                proc_name = psutil.Process(pid).name() or ""
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                proc_name = ""

            # Skip EV Desk itself in the external switcher strip
            if "ev desk" in title.lower() or proc_name.lower() == "ev desk.exe":
                return True

            apps.append({
                "hwnd": int(hwnd),
                "pid": pid,
                "process": proc_name,
                "label": _friendly_app_label(proc_name, title),
                "title": title,
                "active": int(hwnd) == fg_hwnd,
                "minimized": bool(u32.IsIconic(hwnd)),
            })
        except Exception:
            pass
        return True

    try:
        u32.EnumWindows(enum_proc_type(_cb), 0)
    except Exception:
        return {"ok": True, "apps": []}

    return {"ok": True, "apps": apps[: max(1, int(limit))]}


def control_running_app(hwnd: int, action: str) -> dict[str, Any]:
    """Focus, minimize, or politely close a top-level window by HWND."""
    norm = (action or "").strip().lower()
    if norm not in ("focus", "minimize", "close"):
        return {"ok": False, "reason": f"Unsupported action '{action}'"}

    try:
        target_hwnd = int(hwnd)
    except (TypeError, ValueError):
        return {"ok": False, "reason": "Invalid hwnd"}

    u32 = getattr(ctypes, "windll", None) and ctypes.windll.user32
    if not u32:
        return {"ok": False, "reason": "user32 unavailable"}

    if not u32.IsWindow(target_hwnd):
        return {"ok": False, "reason": "Window no longer exists"}

    if norm == "focus":
        if u32.IsIconic(target_hwnd):
            u32.ShowWindow(target_hwnd, SW_RESTORE)
        u32.BringWindowToTop(target_hwnd)
        u32.SetForegroundWindow(target_hwnd)
    elif norm == "minimize":
        u32.ShowWindow(target_hwnd, SW_MINIMIZE)
    elif norm == "close":
        u32.PostMessageW(target_hwnd, WM_CLOSE, 0, 0)

    return {"ok": True, "hwnd": target_hwnd, "action": norm}
