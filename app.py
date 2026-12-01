"""EV Desk tray & Edge --app launcher."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import signal
import sys
import threading
import time
from typing import Any

from PIL import Image
import pystray

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from assets.ev_icon import ensure_icons, render_ev_icon  # noqa: E402
from backend import ecosystem  # noqa: E402
from backend.server import (  # noqa: E402
    DEFAULT_PORT,
    create_server_on_available_port,
    remove_session_file,
    write_session_file,
)
import psutil  # noqa: E402
import urllib.request  # noqa: E402


def _init_app_user_model_id() -> None:
    """Keep default browser app ID so Taskbar and MyDockFinder cleanly render Edge icon without blank square placeholders."""
    pass


def _start_window_icon_daemon(ico_path: Path) -> None:
    """No-op: keep native Edge icon stable on Taskbar and MyDockFinder without getting stripped or hidden."""
    pass


def _is_edge_app_running() -> bool:
    """Return True if an Edge instance dedicated to EV Desk is currently running."""
    try:
        for proc in psutil.process_iter(["pid", "name", "cmdline"]):
            name = (proc.info.get("name") or "").lower()
            if "edge" in name:
                cmd = " ".join(str(x) for x in (proc.info.get("cmdline") or [])).lower()
                if "--app=" in cmd and ("19840" in cmd or "ev desk" in cmd or "localhost" in cmd or "evdesk" in cmd or "edge_profile" in cmd):
                    return True
    except Exception:
        pass
    return False


def _try_open_existing_instance() -> bool:
    """If an EV Desk server is already running, bring up its Edge window. Otherwise start fresh."""
    session_file = ROOT_DIR / ".session.json"
    if not session_file.exists():
        return False
    try:
        data = json.loads(session_file.read_text(encoding="utf-8"))
        port = int(data.get("port") or 0)
        token = str(data.get("token") or "")
        url = str(data.get("dashboard_url") or "")
        pid = int(data.get("pid") or 0)
        if port and token and url:
            if pid and psutil.pid_exists(pid):
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/health",
                    headers={"X-EV-Token": token},
                )
                with urllib.request.urlopen(req, timeout=1.0) as resp:
                    if resp.status == 200:
                        ecosystem.open_edge_app(url)
                        return True
    except Exception:
        pass
    try:
        session_file.unlink(missing_ok=True)
    except Exception:
        pass
    return False


def _cleanup_previous_instances() -> None:
    """Terminate previous orphan EV Desk instances to prevent port/token collisions."""
    current_pid = os.getpid()
    try:
        for proc in psutil.process_iter(["pid", "name", "cmdline"]):
            try:
                pid = int(proc.info.get("pid") or 0)
                if pid <= 4 or pid == current_pid:
                    continue
                name = (proc.info.get("name") or "").lower()
                cmdline = " ".join(str(x) for x in (proc.info.get("cmdline") or [])).lower()
                if "python" in name and "ev desk" in cmdline and "app.py" in cmdline:
                    proc.kill()
            except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
                continue
    except Exception:
        pass

    try:
        for conn in psutil.net_connections(kind="tcp"):
            if conn.laddr and conn.laddr.port == 19840 and conn.pid and conn.pid != current_pid:
                try:
                    p = psutil.Process(conn.pid)
                    p.kill()
                except Exception:
                    pass
    except Exception:
        pass


def _load_tray_image(png_path: Path) -> Image.Image:
    if png_path.exists():
        try:
            return Image.open(png_path)
        except OSError:
            pass
    return render_ev_icon(64)


def run_app(
    port: int = DEFAULT_PORT,
    open_browser: bool = True,
    headless: bool = False,
) -> int:
    """Start EV Desk local server, Edge --app window, and system tray icon."""
    def _log_debug(msg: str) -> None:
        try:
            with open(ROOT_DIR / "app_debug.log", "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} - {msg}\n")
        except Exception:
            pass

    _init_app_user_model_id()
    _log_debug("run_app started")
    if not headless and _try_open_existing_instance():
        _log_debug("Existing instance found and opened")
        _start_window_icon_daemon(ROOT_DIR / "assets" / "ev-desk-luxury-v4.ico")
        return 0

    _log_debug("Cleaning previous instances")
    _cleanup_previous_instances()
    png_path, _ico_path = ensure_icons(ROOT_DIR / "assets")
    stop_event = threading.Event()
    tray_ref: dict[str, pystray.Icon | None] = {"icon": None}

    def _shutdown() -> None:
        _log_debug("_shutdown called")
        stop_event.set()
        remove_session_file()
        icon = tray_ref.get("icon")
        if icon is not None:
            try:
                icon.stop()
            except Exception:
                pass

    _log_debug(f"Creating server on port {port}")
    server = create_server_on_available_port(preferred_port=port, on_quit=_shutdown)
    write_session_file(server)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    _log_debug(f"Server started on port {server.server_port}")

    if open_browser:
        _log_debug(f"Opening browser: {server.dashboard_url()}")
        ecosystem.open_edge_app(server.dashboard_url())

    def _on_open_desk(_icon: pystray.Icon | None = None, _item: pystray.MenuItem | None = None) -> None:
        ecosystem.open_edge_app(server.dashboard_url())

    def _on_open_hud(_icon: pystray.Icon | None = None, _item: pystray.MenuItem | None = None) -> None:
        ecosystem.open_edge_app(server.jarvis_hud_url())

    def _on_quit(_icon: pystray.Icon | None = None, _item: pystray.MenuItem | None = None) -> None:
        _shutdown()

    signal.signal(signal.SIGINT, lambda *_args: _shutdown())

    try:
        if not headless:
            try:
                menu = pystray.Menu(
                    pystray.MenuItem("EV Desk", _on_open_desk, default=True),
                    pystray.MenuItem("Open EV Desk", _on_open_desk),
                    pystray.MenuItem("Open Jarvis HUD", _on_open_hud),
                    pystray.Menu.SEPARATOR,
                    pystray.MenuItem("Quit", _on_quit),
                )
                tray_icon = pystray.Icon(
                    name="ev_desk",
                    icon=_load_tray_image(png_path),
                    title="EV Desk",
                    menu=menu,
                )
                tray_ref["icon"] = tray_icon
                tray_icon.run_detached()
                _log_debug("tray_icon.run_detached() started successfully")
            except Exception as tray_err:
                _log_debug(f"Tray icon warning (running without tray): {tray_err}")

        while not stop_event.wait(0.5):
            pass
    except Exception as exc:
        import traceback
        (ROOT_DIR / "app_error.log").write_text(traceback.format_exc(), encoding="utf-8")
    finally:
        server.shutdown()
        server.server_close()

    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="EV Desk Command Center")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Preferred localhost port")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open Edge --app window")
    parser.add_argument("--headless", action="store_true", help="Run server without system tray icon")
    args = parser.parse_args(argv)
    return run_app(
        port=args.port,
        open_browser=not args.no_browser,
        headless=args.headless,
    )


if __name__ == "__main__":
    raise SystemExit(main())
