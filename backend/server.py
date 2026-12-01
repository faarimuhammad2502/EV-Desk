"""Localhost-only authenticated HTTP server for EV Desk."""

from __future__ import annotations

from datetime import datetime
import hmac
import html
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import subprocess
import threading
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlparse

from backend import borrowmode, disk_cleaner, ecosystem, ev_chat, guardian_bridge, logs_aggregator, smart_automation, telemetry

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 19840
MAX_BODY_BYTES = 262144  # 256 KB
BACKEND_REVISION = "2026-11-30-jarvis-i18n-1"

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_WEB_DIR = ROOT_DIR / "web"
DEFAULT_ASSETS_DIR = ROOT_DIR / "assets"
TOKEN_FILE = ROOT_DIR / ".ev_token"


def get_or_create_persistent_token() -> str:
    """Read stable session token from .ev_token or create one."""
    try:
        if TOKEN_FILE.exists():
            token = TOKEN_FILE.read_text(encoding="utf-8").strip()
            if len(token) >= 20:
                return token
    except OSError:
        pass
    new_token = secrets.token_urlsafe(32)
    try:
        TOKEN_FILE.write_text(new_token, encoding="utf-8")
    except OSError:
        pass
    return new_token

CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "media-src 'self' data:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)

_HEAD_OPEN_RE = re.compile(r"(<head\b[^>]*>)", re.IGNORECASE)
_META_EXISTING_RE = re.compile(r'<meta\s+name=["\']ev-token["\'][^>]*>', re.IGNORECASE)


def inject_token_meta(html_text: str, token: str) -> str:
    """Inject CSP-safe <meta name='ev-token'> into HTML without inline scripts."""
    safe_token = html.escape(token, quote=True)
    meta_tag = f'<meta name="ev-token" content="{safe_token}">'
    cleaned = _META_EXISTING_RE.sub("", html_text)
    if _HEAD_OPEN_RE.search(cleaned):
        return _HEAD_OPEN_RE.sub(rf"\1\n    {meta_tag}", cleaned, count=1)
    return f"{meta_tag}\n{cleaned}"


def resolve_safe_subpath(base_dir: Path, rel_path: str) -> tuple[Path | None, str | None]:
    """Resolve rel_path strictly inside base_dir, rejecting traversal or escapes."""
    if not rel_path or "\x00" in rel_path or "\\" in rel_path:
        return None, "Invalid path"

    parts = [p for p in rel_path.split("/") if p]
    if not parts or any(part in (".", "..") for part in parts):
        return None, "Path traversal blocked"

    try:
        real_base = Path(os.path.realpath(base_dir))
        candidate = real_base.joinpath(*parts)
        real_target = Path(os.path.realpath(candidate))
        common = Path(os.path.commonpath([str(real_base), str(real_target)]))
    except (OSError, ValueError):
        return None, "Invalid path resolution"

    if common != real_base or real_target == real_base:
        return None, "Path escapes allowed root"

    return real_target, None


class EVDeskHTTPServer(ThreadingHTTPServer):
    """Threading HTTP server bound strictly to 127.0.0.1 with per-launch session token."""

    daemon_threads = True
    allow_reuse_address = False

    def __init__(
        self,
        server_address: tuple[str, int],
        RequestHandlerClass: type[BaseHTTPRequestHandler],
        session_token: str | None = None,
        web_dir: Path | None = None,
        assets_dir: Path | None = None,
        on_quit: Callable[[], None] | None = None,
    ) -> None:
        self.session_token = session_token or get_or_create_persistent_token()
        self.web_dir = Path(web_dir) if web_dir else DEFAULT_WEB_DIR
        self.assets_dir = Path(assets_dir) if assets_dir else DEFAULT_ASSETS_DIR
        self.on_quit = on_quit
        super().__init__(server_address, RequestHandlerClass)

    @property
    def base_url(self) -> str:
        return f"http://{self.server_address[0]}:{self.server_port}"

    def dashboard_url(self) -> str:
        return f"{self.base_url}/?token={self.session_token}"

    def jarvis_hud_url(self) -> str:
        return f"{self.base_url}/jarvis-hud?token={self.session_token}"


class EVDeskRequestHandler(BaseHTTPRequestHandler):
    """Authenticated API & static asset handler for EV Desk."""

    server: EVDeskHTTPServer
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        # Suppress noisy stdout HTTP logging in windowless mode
        return

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, status: int, html_text: str) -> None:
        body = html_text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", CSP_POLICY)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, file_path: Path) -> None:
        if not file_path.exists() or not file_path.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found"})
            return

        ctype, _ = mimetypes.guess_type(str(file_path))
        if file_path.suffix.lower() == ".js":
            ctype = "application/javascript; charset=utf-8"
        elif file_path.suffix.lower() == ".css":
            ctype = "text/css; charset=utf-8"
        elif file_path.suffix.lower() == ".ico":
            ctype = "image/x-icon"
        elif file_path.suffix.lower() in (".json", ".webmanifest") and "manifest" in file_path.name.lower():
            ctype = "application/manifest+json; charset=utf-8"
        elif not ctype:
            ctype = "application/octet-stream"

        data = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def _check_origin(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        expected = f"http://127.0.0.1:{self.server.server_port}"
        if origin.rstrip("/") != expected:
            self._send_json(
                HTTPStatus.FORBIDDEN,
                {"ok": False, "error": "Forbidden origin"},
            )
            return False
        return True

    def _check_api_token(self) -> bool:
        provided = (self.headers.get("X-EV-Token") or "").strip()
        expected = self.server.session_token
        if not provided or not hmac.compare_digest(provided, expected):
            self._send_json(
                HTTPStatus.UNAUTHORIZED,
                {"ok": False, "error": "Unauthorized: invalid or missing X-EV-Token"},
            )
            return False
        return True

    def _read_json_body(self) -> tuple[dict[str, Any] | None, str | None]:
        raw_len = self.headers.get("Content-Length")
        if not raw_len:
            return {}, None
        try:
            length = int(raw_len)
        except ValueError:
            return None, "Invalid Content-Length"
        if length < 0 or length > MAX_BODY_BYTES:
            return None, f"Payload size out of bounds (max {MAX_BODY_BYTES} bytes)"
        if length == 0:
            return {}, None
        raw = self.rfile.read(length)
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, "Malformed JSON body"
        if not isinstance(parsed, dict):
            return None, "JSON body must be an object"
        return parsed, None

    def _serve_authenticated_html(self, filename: str, query_params: dict[str, list[str]]) -> None:
        token_vals = query_params.get("token", [])
        provided = token_vals[0] if token_vals else ""
        accept = self.headers.get("Accept", "")
        is_browser_nav = "text/html" in accept or "application/xhtml+xml" in accept
        target_path = "/" if filename == "index.html" else "/jarvis-hud"

        # If token matches current active session, serve HTML directly
        if provided and hmac.compare_digest(provided, self.server.session_token):
            pass
        elif is_browser_nav:
            # Seamless auto-recovery for browser: redirect to active session token
            dest_url = f"{target_path}?token={self.server.session_token}"
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", dest_url)
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        else:
            self._send_json(
                HTTPStatus.UNAUTHORIZED,
                {"ok": False, "error": "Unauthorized: valid ?token= required"},
            )
            return

        target, err = resolve_safe_subpath(self.server.web_dir, filename)
        if err or target is None:
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err or "Forbidden"})
            return
        if not target.exists() or not target.is_file():
            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"ok": False, "error": f"UI asset '{filename}' not found"},
            )
            return

        raw_html = target.read_text(encoding="utf-8", errors="replace")
        injected = inject_token_meta(raw_html, self.server.session_token)
        self._send_html(HTTPStatus.OK, injected)

    def do_GET(self) -> None:
        if not self._check_origin():
            return

        parsed = urlparse(self.path)
        raw_path = parsed.path
        decoded_path = unquote(raw_path)
        query = parse_qs(parsed.query)

        # Early raw/decoded path traversal guard
        if ".." in raw_path or ".." in decoded_path or "\\" in decoded_path or "\x00" in decoded_path:
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Path traversal blocked"})
            return

        if decoded_path.startswith("/api/"):
            if not self._check_api_token():
                return
            self._handle_api_get(decoded_path, query)
            return

        if decoded_path in ("/", "/index.html"):
            self._serve_authenticated_html("index.html", query)
            return

        if decoded_path in ("/jarvis-hud", "/jarvis-hud.html"):
            self._serve_authenticated_html("jarvis-hud.html", query)
            return

        # Static assets under /assets/ (icon assets)
        if decoded_path.startswith("/assets/"):
            rel_asset = decoded_path[len("/assets/"):]
            target, err = resolve_safe_subpath(self.server.assets_dir, rel_asset)
            if err or target is None:
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err or "Forbidden"})
                return
            self._send_file(target)
            return

        # Favicon convenience fallback
        if decoded_path in ("/favicon.ico", "/ev-icon.png"):
            asset_name = "ev-icon.ico" if decoded_path == "/favicon.ico" else "ev-icon.png"
            web_target, _ = resolve_safe_subpath(self.server.web_dir, asset_name)
            if web_target and web_target.exists() and web_target.is_file():
                self._send_file(web_target)
                return
            asset_target, err = resolve_safe_subpath(self.server.assets_dir, asset_name)
            if err or asset_target is None:
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err or "Forbidden"})
                return
            self._send_file(asset_target)
            return

        # General static assets inside web/
        rel_web = decoded_path.lstrip("/")
        if not rel_web:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found"})
            return

        target, err = resolve_safe_subpath(self.server.web_dir, rel_web)
        if err or target is None:
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err or "Forbidden"})
            return
        self._send_file(target)

    def do_POST(self) -> None:
        if not self._check_origin():
            return

        parsed = urlparse(self.path)
        decoded_path = unquote(parsed.path)
        if ".." in parsed.path or ".." in decoded_path or "\\" in decoded_path or "\x00" in decoded_path:
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Path traversal blocked"})
            return

        if not decoded_path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Endpoint not found"})
            return

        if not self._check_api_token():
            return

        body, err = self._read_json_body()
        if err or body is None:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": err or "Invalid request"})
            return

        self._handle_api_post(decoded_path, body)

    def _borrow_locked(self, path: str) -> bool:
        """Saat Borrow Mode aktif, hanya endpoint borrow + health yang boleh lewat."""
        if not path.startswith("/api/borrow/") and path != "/api/health":
            try:
                if borrowmode.get_engine().is_active():
                    return True
            except Exception:
                return False
        return False

    def _send_borrow_error(self, exc: Exception) -> None:
        payload: dict[str, Any] = {"ok": False, "error": str(exc)}
        if hasattr(exc, "attempts_left"):
            payload["attempts_left"] = getattr(exc, "attempts_left")
        if hasattr(exc, "retry_after"):
            payload["retry_after"] = getattr(exc, "retry_after")
        if hasattr(exc, "new_code"):
            payload["new_recovery_code"] = getattr(exc, "new_code")
        locked = hasattr(exc, "retry_after")
        self._send_json(HTTPStatus.LOCKED if locked else HTTPStatus.BAD_REQUEST, payload)

    def _handle_api_get(self, path: str, query: dict[str, list[str]]) -> None:
        if self._borrow_locked(path):
            self._send_json(
                HTTPStatus.FORBIDDEN,
                {"ok": False, "error": "Borrow Mode aktif: endpoint ini dikunci."},
            )
            return

        if path == "/api/borrow/status":
            self._send_json(HTTPStatus.OK, borrowmode.get_engine().status())
            return

        if path == "/api/health":
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "service": "ev-desk",
                    "port": self.server.server_port,
                    "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
                },
            )
            return

        if path == "/api/telemetry":
            t_data = telemetry.get_all_telemetry()
            try:
                smart_automation.evaluate(t_data)
            except Exception:
                pass
            self._send_json(HTTPStatus.OK, t_data)
            return

        if path == "/api/automation/status":
            self._send_json(HTTPStatus.OK, smart_automation.get_config())
            return

        if path == "/api/guardian/status":
            self._send_json(HTTPStatus.OK, guardian_bridge.get_guardian_status())
            return

        if path == "/api/logs":
            rng = (query.get("range", ["all"])[0] or "all").strip().lower()
            if rng not in ("yesterday", "today", "all"):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"ok": False, "error": "range must be yesterday, today, or all"},
                )
                return
            self._send_json(HTTPStatus.OK, logs_aggregator.aggregate_logs(filter_range=rng))
            return

        if path == "/api/jarvis/hud":
            self._send_json(HTTPStatus.OK, logs_aggregator.get_jarvis_hud_state())
            return

        if path == "/api/ecosystem/status":
            self._send_json(HTTPStatus.OK, ecosystem.get_all_status())
            return

        if path == "/api/window/apps":
            self._send_json(HTTPStatus.OK, ecosystem.get_running_apps())
            return

        if path == "/api/fal/config":
            fal_status = ecosystem.get_service_status("fal")
            cfg = ecosystem.get_fal_config()
            cfg["running"] = bool(fal_status.get("running"))
            self._send_json(HTTPStatus.OK, cfg)
            return

        if path == "/api/gaming/status":
            self._send_json(HTTPStatus.OK, telemetry.get_gaming_status())
            return

        if path == "/api/gaming/overlay/status":
            self._send_json(HTTPStatus.OK, telemetry.get_overlay_status())
            return

        if path == "/api/battery/health":
            self._send_json(HTTPStatus.OK, telemetry.get_battery_health())
            return

        if path == "/api/clean/ssd/scan":
            self._send_json(HTTPStatus.OK, disk_cleaner.scan_all_categories())
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Unknown API route"})

    def _handle_borrow_post(self, path: str, body: dict[str, Any]) -> None:
        engine = borrowmode.get_engine()
        try:
            if path == "/api/borrow/enable":
                pin = body.get("pin")
                res = engine.enable(
                    str(pin) if pin else None,
                    duration_minutes=body.get("duration_minutes"),
                )
            elif path == "/api/borrow/disable":
                res = engine.disable(str(body.get("pin") or ""))
            elif path == "/api/borrow/recovery":
                res = engine.recovery(str(body.get("code") or ""))
            elif path == "/api/borrow/set-pin":
                res = engine.set_pin(str(body.get("pin") or ""))
            elif path == "/api/borrow/rotate-recovery":
                res = engine.rotate_recovery(str(body.get("pin") or ""))
            elif path == "/api/borrow/launch":
                res = engine.launch(str(body.get("app") or ""))
            elif path == "/api/borrow/vault/lock":
                res = engine.lock_vault(str(body.get("password") or ""))
            elif path == "/api/borrow/vault/unlock":
                res = engine.unlock_vault(str(body.get("password") or ""))
            elif path == "/api/borrow/vault/cancel":
                res = engine.cancel_job()
            elif path == "/api/borrow/vault/config":
                res = engine.set_vault_dir(str(body.get("folder") or ""))
            elif path == "/api/borrow/vault/open":
                res = engine.open_vault_folder()
            else:
                self._send_json(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "error": "Unknown borrow route"},
                )
                return
        except Exception as exc:  # noqa: BLE001 - semua kesalahan jadi respons JSON
            self._send_borrow_error(exc)
            return
        self._send_json(HTTPStatus.OK, res)

    def _handle_api_post(self, path: str, body: dict[str, Any]) -> None:
        if self._borrow_locked(path):
            self._send_json(
                HTTPStatus.FORBIDDEN,
                {"ok": False, "error": "Borrow Mode aktif: endpoint ini dikunci."},
            )
            return

        if path.startswith("/api/borrow/"):
            self._handle_borrow_post(path, body)
            return

        if path == "/api/power-plan":
            plan = str(body.get("plan") or "")
            res = telemetry.set_power_plan(plan)
            status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
            self._send_json(status, res)
            return

        if path == "/api/gaming/control":
            action = str(body.get("action") or "activate").strip().lower()
            res = telemetry.control_gaming_mode(action=action)
            status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
            self._send_json(status, res)
            return

        if path == "/api/gaming/overlay/toggle":
            action = str(body.get("action") or "toggle").strip().lower()
            res = telemetry.control_overlay(action=action)
            self._send_json(HTTPStatus.OK, res)
            return

        if path == "/api/workspace/apply":
            preset = str(body.get("preset") or "work").strip().lower()
            res = telemetry.apply_workspace_preset(preset=preset)
            self._send_json(HTTPStatus.OK, res)
            return

        if path == "/api/guardian/boost":
            dry_run = bool(body.get("dry_run", True))
            clean_temp = bool(body.get("clean_temp", False))
            res = guardian_bridge.run_smart_boost(dry_run=dry_run, clean_temp=clean_temp)
            self._send_json(HTTPStatus.OK, res)
            return

        if path == "/api/clean/ssd/execute":
            cats = body.get("categories")
            if not isinstance(cats, list):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "categories list required"})
                return
            res = disk_cleaner.execute_category_clean(cats)
            self._send_json(HTTPStatus.OK, res)
            return

        if path == "/api/jarvis/command":
            command = str(body.get("command") or "")
            prompt = str(body.get("prompt") or "")
            res = ecosystem.send_jarvis_command(command=command, prompt=prompt)
            status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
            self._send_json(status, res)
            return

        if path == "/api/fal/config":
            res = ecosystem.update_fal_config(body)
            status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
            self._send_json(status, res)
            return

        if path == "/api/fal/action":
            action = str(body.get("action") or "")
            res = ecosystem.send_fal_action(action=action, data=body)
            status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
            self._send_json(status, res)
            return

        if path == "/api/automation/config":
            res = smart_automation.update_config(body)
            status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
            self._send_json(status, res)
            return

        if path == "/api/ecosystem/control":
            target = str(body.get("target") or "")
            action = str(body.get("action") or "status")
            open_hud = bool(body.get("open_hud", target.strip().lower() == "jarvis" and action.strip().lower() in ("start", "restart")))
            hud_url = self.server.jarvis_hud_url()
            try:
                res = ecosystem.control_service(
                    target=target,
                    action=action,
                    open_hud=open_hud,
                    hud_url=hud_url,
                )
                # Fail here with a useful HTTP response if a platform object
                # accidentally leaks into a service result; never reset fetch.
                res = json.loads(json.dumps(res, ensure_ascii=False))
            except Exception as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"ok": False, "error": f"Ecosystem control failed: {type(exc).__name__}"},
                )
                return
            status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
            self._send_json(status, res)
            return

        if path == "/api/window/control":
            target = str(body.get("target") or "")
            action = str(body.get("action") or "")
            res = ecosystem.control_window(target=target, action=action)
            status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
            self._send_json(status, res)
            return

        if path == "/api/window/app-action":
            hwnd = body.get("hwnd")
            action = str(body.get("action") or "focus")
            res = ecosystem.control_running_app(hwnd=hwnd, action=action)
            status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
            self._send_json(status, res)
            return

        if path == "/api/chat":
            message = str(body.get("message") or "")
            include_telemetry = bool(body.get("include_telemetry", True))
            ctx: str | None = None
            if include_telemetry:
                t = telemetry.get_all_telemetry(cpu_interval=0.0)
                hud = logs_aggregator.get_jarvis_hud_state()
                ctx = (
                    f"RAM {t['ram']['percent']}% ({t['ram']['used_gb']}/{t['ram']['total_gb']} GB), "
                    f"CPU {t['cpu']['percent']}%, PowerPlan={t['power_plan'].get('name')}, "
                    f"JARVIS={hud['state']}"
                )
            res = ev_chat.chat_with_ev(message=message, context_summary=ctx)
            self._send_json(HTTPStatus.OK, res)
            return

        if path == "/api/chat/config":
            res = ev_chat.save_api_key(str(body.get("api_key") or ""))
            status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
            self._send_json(status, res)
            return

        if path == "/api/app/open-hud":
            res = ecosystem.open_jarvis_hud(self.server.jarvis_hud_url())
            status = HTTPStatus.OK if res.get("ok") else HTTPStatus.INTERNAL_SERVER_ERROR
            self._send_json(status, res)
            return

        if path == "/api/app/quit":
            self._send_json(HTTPStatus.OK, {"ok": True, "message": "Shutting down EV Desk"})
            if self.server.on_quit:
                threading.Timer(0.15, self.server.on_quit).start()
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Unknown API route"})


def create_server(
    port: int = DEFAULT_PORT,
    session_token: str | None = None,
    web_dir: Path | None = None,
    assets_dir: Path | None = None,
    on_quit: Callable[[], None] | None = None,
) -> EVDeskHTTPServer:
    """Instantiate an EVDeskHTTPServer bound strictly to 127.0.0.1."""
    return EVDeskHTTPServer(
        (DEFAULT_HOST, port),
        EVDeskRequestHandler,
        session_token=session_token,
        web_dir=web_dir,
        assets_dir=assets_dir,
        on_quit=on_quit,
    )


def create_server_on_available_port(
    preferred_port: int = DEFAULT_PORT,
    attempts: int = 10,
    **kwargs: Any,
) -> EVDeskHTTPServer:
    """Bind to preferred_port or fall back across nearby localhost ports."""
    for offset in range(max(1, attempts)):
        try:
            return create_server(port=preferred_port + offset, **kwargs)
        except OSError:
            continue
    return create_server(port=0, **kwargs)


def write_session_file(server: EVDeskHTTPServer) -> Path:
    """Write current session info to ROOT_DIR/.session.json."""
    session_file = ROOT_DIR / ".session.json"
    data = {
        "backend_revision": BACKEND_REVISION,
        "port": server.server_port,
        "token": server.session_token,
        "dashboard_url": server.dashboard_url(),
        "jarvis_hud_url": server.jarvis_hud_url(),
        "pid": os.getpid(),
    }
    session_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return session_file


def remove_session_file() -> None:
    """Remove session file on shutdown."""
    session_file = ROOT_DIR / ".session.json"
    try:
        if session_file.exists():
            session_file.unlink()
    except OSError:
        pass
