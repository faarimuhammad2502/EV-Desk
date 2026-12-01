"""Orkestrasi Borrow Mode untuk EV Desk.

Semua state mode hidup di memori proses ini. Tidak ada registry, tidak ada
scheduled task, tidak ada admin. Kalau proses backend berhenti, mode berhenti —
itu jaring pengaman utama, bukan kebetulan.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import dataclasses
from pathlib import Path
from typing import Any

from . import guard as guard_mod
from . import pinlock
from . import vault as vault_mod

APPDATA = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
DATA_DIR = APPDATA / "EVDesk" / "borrow"
STATE_PATH = DATA_DIR / "pin_state.json"
ARCHIVE_PATH = DATA_DIR / "Brankas.vault"
LOG_PATH = DATA_DIR / "vault-last.log"
QUARANTINE_MARKER = DATA_DIR / "quarantine.txt"

DEFAULT_VAULT_DIR = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Brankas"

CHROME_CANDIDATES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    str(Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "Application" / "chrome.exe"),
)
OFFICE_DIRS = (
    r"C:\Program Files\Microsoft Office\root\Office16",
    r"C:\Program Files (x86)\Microsoft Office\root\Office16",
)
BORROW_CHROME_PROFILE = APPDATA / "EVDesk" / "borrow_chrome_profile"

APPS = {
    "chrome": {
        "label": "Google Chrome",
        "candidates": CHROME_CANDIDATES,
        "extra": ["--no-first-run", "--no-default-browser-check", "--start-maximized"],
    },
    "word": {"label": "Microsoft Word", "file": "WINWORD.EXE", "extra": []},
    "excel": {"label": "Microsoft Excel", "file": "EXCEL.EXE", "extra": []},
    "powerpoint": {"label": "PowerPoint", "file": "POWERPNT.EXE", "extra": []},
}


def _first_existing(paths) -> str | None:
    for p in paths:
        if p and os.path.exists(p):
            return p
    return None


def _office_exe(filename: str) -> str | None:
    for d in OFFICE_DIRS:
        candidate = os.path.join(d, filename)
        if os.path.exists(candidate):
            return candidate
    return None


class BorrowError(Exception):
    """Kesalahan yang aman ditampilkan ke UI."""


class BorrowEngine:
    def __init__(self, data_dir: Path | None = None, vault_dir: Path | None = None):
        self.data_dir = Path(data_dir) if data_dir else DATA_DIR
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.vault_dir = Path(vault_dir) if vault_dir else DEFAULT_VAULT_DIR
        self.archive_path = self.data_dir / "Brankas.vault"
        self.log_path = self.data_dir / "vault-last.log"

        self._lock = threading.RLock()
        self._pinlock = pinlock.PinLock(str(self.data_dir / "pin_state.json"))

        self._guard: guard_mod.Guard | None = None
        self._mode_on = False
        self._started_at: float | None = None
        self._expires_at: float | None = None
        self._last_session_summary: dict[str, Any] | None = None

        self._job_lock = threading.Lock()
        self._job: dict[str, Any] = {"running": False, "stage": "", "done": 0,
                                     "total": 0, "error": "", "result": None}
        self._cancel = threading.Event()

        self._last_recovery_code: str | None = None
        self._last_error = ""

        self._ensure_vault_dir()

    def _ensure_vault_dir(self) -> bool:
        """Folder brankas dibuat kalau belum ada, supaya tombol Kunci tidak
        langsung gagal hanya karena foldernya belum pernah dibuat."""
        try:
            self.vault_dir.mkdir(parents=True, exist_ok=True)
            return True
        except OSError as exc:
            self._last_error = f"Folder brankas tidak bisa dibuat: {exc}"
            return False

    def open_vault_folder(self) -> dict:
        if self._mode_on:
            raise BorrowError("Mode pinjam sedang aktif. Matikan dulu untuk membuka folder.")
        if not self._ensure_vault_dir():
            raise BorrowError(self._last_error or "Folder brankas tidak tersedia.")
        try:
            subprocess.Popen(["explorer.exe", str(self.vault_dir)], close_fds=True)
        except OSError as exc:
            raise BorrowError(f"Gagal membuka folder: {exc}") from exc
        return {"ok": True, "folder": str(self.vault_dir)}

    # ------------------------------------------------------------------ status

    def status(self) -> dict:
        with self._lock:
            mode_on = self._mode_on
            started = self._started_at
            guard = self._guard

        try:
            lockout = self._pinlock.lockout_status()
        except Exception:
            lockout = {"locked": False, "retry_after": 0.0, "attempts": 0}

        archive_exists = self.archive_path.exists()
        archive_size = self.archive_path.stat().st_size if archive_exists else 0

        now_ts = time.time()
        remaining_sec = None
        time_expired = False
        if mode_on and self._expires_at is not None:
            remaining_sec = max(0, int(self._expires_at - now_ts))
            time_expired = remaining_sec <= 0

        return {
            "ok": True,
            "mode_on": mode_on,
            "started_at": started,
            "elapsed": (now_ts - started) if (mode_on and started) else 0,
            "remaining_seconds": remaining_sec,
            "time_expired": time_expired,
            "last_session_summary": self._last_session_summary,
            "pin_configured": self._pin_is_configured(),
            "lockout": lockout,
            "vault": {
                "folder": str(self.vault_dir),
                "folder_exists": self.vault_dir.exists(),
                "folder_size": _dir_size(self.vault_dir) if self.vault_dir.exists() else 0,
                "archive": str(self.archive_path),
                "archive_exists": archive_exists,
                "archive_size": archive_size,
            },
            "job": self.job_status(),
            "guard": guard.snapshot() if guard else None,
            "apps": self.app_availability(),
            "last_recovery_code": self._last_recovery_code,
            "last_error": self._last_error,
        }

    def is_active(self) -> bool:
        """Cek murah, dipakai gerbang API pada setiap request."""
        return self._mode_on

    def _pin_is_configured(self) -> bool:
        try:
            return bool(self._pinlock.stored_pin_record())
        except Exception:
            return False

    def app_availability(self) -> dict:
        return {
            "chrome": _first_existing(CHROME_CANDIDATES) is not None,
            "word": _office_exe("WINWORD.EXE") is not None,
            "excel": _office_exe("EXCEL.EXE") is not None,
            "powerpoint": _office_exe("POWERPNT.EXE") is not None,
        }

    # -------------------------------------------------------------------- mode

    def enable(self, pin: str | None = None, duration_minutes: int | None = None) -> dict:
        """Nyalakan mode. Kalau PIN belum ada, `pin` wajib diisi dan recovery
        code dibuat sekali."""
        with self._lock:
            if self._mode_on:
                return {"ok": True, "already": True, "status": self.status()}

            if not self._pin_is_configured():
                if not pin:
                    raise BorrowError("PIN belum dibuat. Isi PIN baru untuk mengaktifkan.")
                self._pinlock.set_pin(pin)
                code = self._pinlock.generate_recovery_code()
                self._last_recovery_code = code
            elif pin:
                self._pinlock.verify_pin(pin)

            if not guard_mod.check_shell_present():
                raise BorrowError("Desktop Windows tidak terdeteksi. Mode tidak diaktifkan.")

            g = guard_mod.Guard(poll_interval=0.45,
                                exclude_pids={os.getpid()},
                                logger=None)
            g.start()
            self._guard = g
            self._mode_on = True
            self._started_at = time.time()
            if duration_minutes is not None:
                try:
                    mins = int(duration_minutes)
                except (TypeError, ValueError):
                    mins = 0
                self._expires_at = (self._started_at + min(480, mins) * 60) if mins > 0 else None
            else:
                self._expires_at = None
            self._last_error = ""
            return {"ok": True, "mode_on": True,
                    "recovery_code": self._last_recovery_code,
                    "status": self.status()}

    def disable(self, pin: str) -> dict:
        with self._lock:
            if not self._mode_on:
                return {"ok": True, "mode_on": False, "status": self.status()}
            self._pinlock.verify_pin(pin)
            return self._stop("pin")

    def recovery(self, code: str) -> dict:
        with self._lock:
            if not self._mode_on:
                raise BorrowError("Mode tidak sedang aktif.")
            new_code = self._pinlock.use_recovery_code(code)
            result = self._stop("recovery")
            result["new_recovery_code"] = new_code
            self._last_recovery_code = new_code
            return result

    def _stop(self, reason: str) -> dict:
        g = self._guard
        started = self._started_at
        self._guard = None
        self._mode_on = False
        self._started_at = None
        self._expires_at = None
        if g is not None:
            try:
                g.stop(timeout=3.0)
            except Exception as exc:
                self._last_error = f"guard stop: {exc!r}"
            try:
                snap = g.snapshot()
                self._last_session_summary = {
                    "ended_reason": reason,
                    "duration_sec": int(time.time() - started) if started else 0,
                    "windows_closed": snap.get("windows_closed", 0),
                    "processes_killed": list(snap.get("processes_killed") or [])[-20:],
                    "events": list(snap.get("events") or [])[-30:],
                }
            except Exception:
                pass
        return {"ok": True, "mode_on": False, "reason": reason, "status": self.status()}

    def set_pin(self, pin: str) -> dict:
        with self._lock:
            self._pinlock.set_pin(pin)
            code = self._pinlock.generate_recovery_code()
            self._last_recovery_code = code
            return {"ok": True, "recovery_code": code}

    def rotate_recovery(self, pin: str) -> dict:
        with self._lock:
            self._pinlock.verify_pin(pin)
            code = self._pinlock.generate_recovery_code()
            self._last_recovery_code = code
            return {"ok": True, "recovery_code": code}

    # ------------------------------------------------------------------ launch

    def launch(self, app: str) -> dict:
        app = (app or "").strip().lower()
        spec = APPS.get(app)
        if spec is None:
            raise BorrowError(f"Aplikasi tidak dikenal: {app}")

        extra = list(spec.get("extra") or [])
        if app == "chrome":
            exe = _first_existing(spec["candidates"])
            if not exe:
                raise BorrowError("Chrome tidak ditemukan.")
            BORROW_CHROME_PROFILE.mkdir(parents=True, exist_ok=True)
            extra = [f"--user-data-dir={BORROW_CHROME_PROFILE}"] + extra
        else:
            exe = _office_exe(spec["file"])
            if not exe:
                raise BorrowError(f"{spec['label']} tidak ditemukan.")

        try:
            subprocess.Popen([exe], cwd=os.path.dirname(exe), close_fds=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        except OSError as exc:
            raise BorrowError(f"Gagal membuka {spec['label']}: {exc}") from exc
        return {"ok": True, "app": app, "path": exe}

    # ------------------------------------------------------------------- vault

    def set_vault_dir(self, path: str) -> dict:
        p = Path(path).expanduser()
        if not p.is_absolute():
            raise BorrowError("Path brankas harus absolut.")
        with self._lock:
            self.vault_dir = p
            self._ensure_vault_dir()
        return {"ok": True, "folder": str(p)}

    def job_status(self) -> dict:
        with self._job_lock:
            return dict(self._job)

    def _start_job(self, stage: str, fn) -> dict:
        with self._job_lock:
            if self._job.get("running"):
                raise BorrowError("Masih ada proses brankas yang berjalan.")
            self._job = {"running": True, "stage": stage, "done": 0, "total": 0,
                         "error": "", "result": None}
        self._cancel.clear()

        def _progress(stage_name: str, done: int, total: int) -> None:
            with self._job_lock:
                self._job["stage"] = stage_name
                self._job["done"] = int(done)
                self._job["total"] = int(total)

        def _run() -> None:
            try:
                result = fn(_progress, self._cancel.is_set)
                with self._job_lock:
                    self._job.update({"running": False, "stage": "selesai",
                                      "result": _jsonable(result), "error": ""})
            except vault_mod.Cancelled:
                with self._job_lock:
                    self._job.update({"running": False, "stage": "dibatalkan",
                                      "error": "Dibatalkan. Tidak ada file yang dipindah."})
            except vault_mod.VaultError as exc:
                with self._job_lock:
                    self._job.update({"running": False, "stage": "gagal",
                                      "error": str(exc)})
            except Exception as exc:  # noqa: BLE001 - jangan sampai backend mati
                with self._job_lock:
                    self._job.update({"running": False, "stage": "gagal",
                                      "error": f"Kesalahan tak terduga: {exc!r}"})

        threading.Thread(target=_run, name="evdesk-borrow-vault", daemon=True).start()
        return {"ok": True, "started": True, "stage": stage}

    def cancel_job(self) -> dict:
        self._cancel.set()
        return {"ok": True, "cancel_requested": True}

    def lock_vault(self, password: str) -> dict:
        if not password or len(password) < 8:
            raise BorrowError("Password brankas minimal 8 karakter.")
        folder = self.vault_dir
        if not folder.exists():
            raise BorrowError(f"Folder brankas belum ada: {folder}")
        if _dir_size(folder) == 0:
            raise BorrowError("Folder brankas kosong, tidak ada yang perlu dikunci.")

        def _work(progress, cancel):
            return vault_mod.pack(str(folder), str(self.archive_path), password,
                                  move_mode="recycle", log_path=str(self.log_path),
                                  progress=progress, cancel=cancel)

        return self._start_job("mengunci", _work)

    def unlock_vault(self, password: str) -> dict:
        if not self.archive_path.exists():
            raise BorrowError("Tidak ada arsip brankas untuk dibuka.")

        def _work(progress, cancel):
            return vault_mod.unlock(str(self.archive_path), password, str(self.vault_dir),
                                    progress=progress, cancel=cancel)

        return self._start_job("membuka", _work)

    # --------------------------------------------------------------- diagnostics

    def events(self) -> dict:
        with self._lock:
            g = self._guard
        return {"ok": True, "guard": g.snapshot() if g else None}


def _jsonable(obj):
    """Ubah hasil dataclass jadi struktur yang aman untuk json.dumps."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {k: _jsonable(v) for k, v in dataclasses.asdict(obj).items()}
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, Path):
        return str(obj)
    return obj


def _dir_size(path: Path) -> int:
    total = 0
    try:
        for root, _dirs, files in os.walk(path):
            for name in files:
                try:
                    total += os.path.getsize(os.path.join(root, name))
                except OSError:
                    continue
    except OSError:
        return total
    return total


_engine: BorrowEngine | None = None
_engine_lock = threading.Lock()


def get_engine() -> BorrowEngine:
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = BorrowEngine()
        return _engine
