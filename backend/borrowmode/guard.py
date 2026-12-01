"""Penegakan Borrow Mode di ruang user.

Tidak menyentuh registry, tidak butuh admin. Setiap siklus (~450 ms):

  * memastikan shell (Shell_TrayWnd) masih hidup. Kalau hilang, pemblokiran
    jendela ditangguhkan supaya desktop bisa pulih sendiri.
  * menutup jendela folder Explorer (CabinetWClass / ExploreWClass) dengan
    WM_CLOSE. Proses host shell tidak pernah diterminasi — itu akan mematikan
    taskbar.
  * menutup dialog #32770 yang dimiliki explorer.exe (Run/Win+R, properti folder).
    Filter pemilik proses wajib: dialog Open milik Word/Excel juga #32770, dan
    itu tidak boleh ikut tertutup.
  * membunuh proses dari daftar blokir eksplisit.
  * membunuh proses BARU yang induknya explorer.exe (artinya dijalankan dari
    Start menu, desktop, taskbar, atau Win+R) dan tidak ada di daftar izin.

Tidak ada jalur "bunuh semua yang tidak diizinkan". Proses yang tidak bisa
dipastikan asalnya tidak dibunuh.
"""

from __future__ import annotations

import ctypes
import logging
import os
import threading
import time
from ctypes import wintypes

import psutil

WM_CLOSE = 0x0010
PROCESS_TERMINATE = 0x0001

EXPLORER_FOLDER_CLASSES = ("CabinetWClass", "ExploreWClass")
EXPLORER_DIALOG_CLASS = "#32770"
SHELL_WINDOW_CLASS = "Shell_TrayWnd"

# Daftar blokir eksplisit, dicocokkan pada nama image.
DEFAULT_BLOCKED_IMAGES = frozenset({
    # shell & alat sistem
    "cmd.exe",
    "powershell.exe",
    "pwsh.exe",
    "regedit.exe",
    "regedt32.exe",
    "taskmgr.exe",
    "mmc.exe",
    "control.exe",
    "msconfig.exe",
    "wt.exe",
    "windowsterminal.exe",
    "wscript.exe",
    "cscript.exe",
    "systemsettings.exe",
    "notepad.exe",
    "wordpad.exe",
    "write.exe",
    "mspaint.exe",
    "snippingtool.exe",
    # installer
    "msiexec.exe",
    "uninstall.exe",
    "unins000.exe",
    "setup.exe",
    # aplikasi lain
    "steam.exe",
    "discord.exe",
    "telegram.exe",
    "whatsapp.exe",
    "spotify.exe",
    "vlc.exe",
    "obs64.exe",
})

# Aplikasi yang boleh dipakai peminjam, plus proses EV Desk sendiri.
ALLOWED_IMAGES = frozenset({
    "chrome.exe",
    "winword.exe",
    "excel.exe",
    "powerpnt.exe",
    "ev desk.exe",
    "msedge.exe",
    "msedgewebview2.exe",
    "python.exe",
    "pythonw.exe",
})

# Proses sistem yang tidak pernah dibunuh oleh aturan induk-proses.
SYSTEM_IMAGES = frozenset({
    "explorer.exe",
    "sihost.exe",
    "dwm.exe",
    "taskhostw.exe",
    "ctfmon.exe",
    "dllhost.exe",
    "runtimebroker.exe",
    "shellexperiencehost.exe",
    "searchhost.exe",
    "searchapp.exe",
    "startmenuexperiencehost.exe",
    "textinputhost.exe",
    "applicationframehost.exe",
    "widgetservice.exe",
    "widgets.exe",
    "lockapp.exe",
    "userinit.exe",
    "conhost.exe",
    "backgroundtaskhost.exe",
    "smartscreen.exe",
    "securityhealthsystray.exe",
    "audiodg.exe",
})

SHELL_HOST_IMAGES = frozenset({"explorer.exe"})

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

_user32.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM),
                                wintypes.LPARAM]
_user32.EnumWindows.restype = wintypes.BOOL
_user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetClassNameW.restype = ctypes.c_int
_user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetWindowTextW.restype = ctypes.c_int
_user32.IsWindowVisible.argtypes = [wintypes.HWND]
_user32.IsWindowVisible.restype = wintypes.BOOL
_user32.IsWindow.argtypes = [wintypes.HWND]
_user32.IsWindow.restype = wintypes.BOOL
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD
_user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32.PostMessageW.restype = wintypes.BOOL
_user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
_user32.FindWindowW.restype = wintypes.HWND

_kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
_kernel32.TerminateProcess.restype = wintypes.BOOL
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL


def _real_shell_probe() -> int:
    return int(_user32.FindWindowW(SHELL_WINDOW_CLASS, None) or 0)


def _window_class(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    if _user32.GetClassNameW(hwnd, buf, 256) <= 0:
        return ""
    return buf.value


def _window_title(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(512)
    _user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def _window_pid(hwnd: int) -> int:
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def _enum_windows() -> list[int]:
    result: list[int] = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _cb(hwnd, _lparam):
        result.append(int(hwnd))
        return True

    _user32.EnumWindows(proto(_cb), 0)
    return result


def _terminate_pid(pid: int) -> bool:
    handle = _kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
    if not handle:
        return False
    try:
        return bool(_kernel32.TerminateProcess(handle, 1))
    finally:
        _kernel32.CloseHandle(handle)


class Guard:
    def __init__(self, *, poll_interval: float = 0.45,
                 blocked_images=DEFAULT_BLOCKED_IMAGES,
                 allowed_images=ALLOWED_IMAGES,
                 system_images=SYSTEM_IMAGES,
                 window_classes=EXPLORER_FOLDER_CLASSES,
                 visible_only: bool = True,
                 terminate_after: float = 1.0,
                 kill_explorer_children: bool = True,
                 shell_probe=None,
                 on_shell_missing=None,
                 logger: logging.Logger | None = None,
                 exclude_pids=None):
        self.poll_interval = poll_interval
        self.blocked_images = frozenset(n.lower() for n in blocked_images)
        self.allowed_images = frozenset(n.lower() for n in allowed_images)
        self.system_images = frozenset(n.lower() for n in system_images)
        self.window_classes = tuple(window_classes)
        self.visible_only = visible_only
        self.terminate_after = terminate_after
        self.kill_explorer_children = kill_explorer_children
        self.shell_probe = shell_probe or _real_shell_probe
        self.on_shell_missing = on_shell_missing
        self.exclude_pids = set(exclude_pids or ()) | {os.getpid()}
        self.events: list[str] = []
        self._logger = logger or logging.getLogger("evdesk.borrowmode.guard")
        self._pending: dict[int, tuple[float, int, str]] = {}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.shell_missing = False
        self.windows_closed = 0
        self.processes_killed: list[str] = []
        self._known_pids: set[int] | None = None

    # ------------------------------------------------------------------ logging

    def _log(self, message: str) -> None:
        stamped = f"{time.strftime('%H:%M:%S')} {message}"
        self.events.append(stamped)
        if len(self.events) > 200:
            del self.events[:-200]
        self._logger.info(message)

    # -------------------------------------------------------------------- loop

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="evdesk-borrow-guard", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout)
            self._thread = None

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception as exc:  # guard harus selamat dari bug-nya sendiri
                self._log(f"error pada tick: {exc!r}")
            self._stop.wait(self.poll_interval)

    def tick(self) -> None:
        self._check_shell()
        if not self.shell_missing:
            self._scan_windows()
        self._escalate_pending()
        self._kill_blocked_processes()
        if self.kill_explorer_children:
            self._kill_explorer_children()

    # -------------------------------------------------------------------- shell

    def _check_shell(self) -> None:
        present = bool(self.shell_probe())
        if not present:
            if not self.shell_missing:
                self.shell_missing = True
                self._log(f"{SHELL_WINDOW_CLASS} tidak ditemukan: pemblokiran jendela "
                          f"ditangguhkan agar desktop bisa pulih.")
                if self.on_shell_missing is not None:
                    try:
                        self.on_shell_missing()
                    except Exception as exc:
                        self._log(f"callback on_shell_missing gagal: {exc!r}")
            return
        if self.shell_missing:
            self.shell_missing = False
            self._log(f"{SHELL_WINDOW_CLASS} kembali terdeteksi: pemblokiran aktif lagi.")

    # ------------------------------------------------------------------ windows

    def _scan_windows(self) -> None:
        for hwnd in _enum_windows():
            if hwnd in self._pending:
                continue
            cls = _window_class(hwnd)
            if cls not in self.window_classes and cls != EXPLORER_DIALOG_CLASS:
                continue
            if self.visible_only and not _user32.IsWindowVisible(hwnd):
                continue
            pid = _window_pid(hwnd)
            if pid in self.exclude_pids:
                continue
            image = self._image_name(pid)
            if cls == EXPLORER_DIALOG_CLASS and image != "explorer.exe":
                # Dialog milik aplikasi lain (mis. Open di Word) tidak disentuh.
                continue
            self._pending[hwnd] = (time.monotonic() + self.terminate_after, pid, image)
            title = _window_title(hwnd)
            if not _user32.PostMessageW(hwnd, WM_CLOSE, 0, 0):
                self._log(f"WM_CLOSE gagal dikirim ke hwnd={hwnd} pid={pid} '{title}'")
            else:
                self.windows_closed += 1
                self._log(f"WM_CLOSE -> hwnd={hwnd} kelas={cls} pid={pid} '{title}'")

    def _escalate_pending(self) -> None:
        now = time.monotonic()
        for hwnd, (deadline, pid, image) in list(self._pending.items()):
            if not _user32.IsWindow(hwnd):
                del self._pending[hwnd]
                continue
            if now < deadline:
                continue
            # Identitas dicek ulang: handle/PID bisa didaur ulang Windows.
            if _window_pid(hwnd) != pid or pid in self.exclude_pids or pid == os.getpid():
                del self._pending[hwnd]
                continue
            if image in SHELL_HOST_IMAGES:
                # Terminate host shell = taskbar mati. Ulangi WM_CLOSE saja.
                self._log(f"menolak terminate {image} (pid {pid}): host shell. WM_CLOSE diulang.")
                _user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
                self._pending[hwnd] = (now + self.terminate_after, pid, image)
                continue
            if _terminate_pid(pid):
                self._log(f"terminate pid {pid} ({image}) karena jendela tidak menutup "
                          f"dalam {self.terminate_after:.1f}s")
                self.processes_killed.append(image)
            else:
                self._log(f"gagal terminate pid {pid} ({image})")
            del self._pending[hwnd]

    @staticmethod
    def _image_name(pid: int) -> str:
        try:
            return (psutil.Process(pid).name() or "").lower()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return ""

    # ----------------------------------------------------------------- blocklist

    def _kill_blocked_processes(self) -> None:
        own = os.getpid()
        for proc in psutil.process_iter(["pid", "name"]):
            name = (proc.info.get("name") or "").lower()
            if name not in self.blocked_images:
                continue
            if proc.info["pid"] in (own, os.getppid()):
                continue
            try:
                proc.kill()
                self.processes_killed.append(name)
                self._log(f"kill blocklist: {name} (pid {proc.info['pid']})")
            except (psutil.NoSuchProcess, psutil.AccessDenied) as exc:
                self._log(f"gagal kill {name}: {exc}")

    # ------------------------------------------------------ aturan induk-proses

    def _kill_explorer_children(self) -> None:
        """Bunuh proses baru yang dijalankan dari shell dan tidak diizinkan.

        Proses yang asalnya tidak bisa dipastikan TIDAK dibunuh.
        """
        try:
            current: dict[int, dict] = {}
            for proc in psutil.process_iter(["pid", "name", "ppid"]):
                current[proc.info["pid"]] = proc.info
        except Exception as exc:  # pragma: no cover - psutil hiccup
            self._log(f"gagal memindai proses: {exc!r}")
            return

        if self._known_pids is None:
            # Tick pertama hanya merekam baseline; jangan bunuh apa pun.
            self._known_pids = set(current)
            return

        own = os.getpid()
        for pid in set(current) - self._known_pids:
            info = current[pid]
            if pid in (own, os.getppid()) or pid in self.exclude_pids:
                continue
            name = (info.get("name") or "").lower()
            if not name or name in self.allowed_images or name in self.system_images:
                continue
            ppid = info.get("ppid")
            parent = current.get(ppid) if ppid else None
            parent_name = (parent.get("name") or "").lower() if parent else ""
            if parent_name != "explorer.exe":
                continue
            try:
                psutil.Process(pid).kill()
                self.processes_killed.append(name)
                self._log(f"kill (dijalankan dari Explorer): {name} (pid {pid})")
            except (psutil.NoSuchProcess, psutil.AccessDenied) as exc:
                self._log(f"gagal kill {name}: {exc}")

        self._known_pids = set(current)

    # ------------------------------------------------------------------- status

    def snapshot(self) -> dict:
        return {
            "running": bool(self._thread and self._thread.is_alive()),
            "shell_missing": self.shell_missing,
            "windows_closed": self.windows_closed,
            "processes_killed": list(self.processes_killed[-30:]),
            "events": list(self.events[-30:]),
            "poll_interval": self.poll_interval,
        }


def check_shell_present() -> bool:
    """Cek baca-saja, dipakai UI sebelum mengaktifkan mode."""
    return _real_shell_probe() != 0
