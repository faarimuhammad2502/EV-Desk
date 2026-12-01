"""Advanced Disk & SSD Cleaner module for EV Desk with categorized scanning and strict safety."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass, field
import os
from pathlib import Path
import stat
import tempfile
import time
from typing import Any

from backend.guardian_bridge import (
    NO_DELETE_ZONES,
    TEMP_MIN_AGE_MINUTES,
    matches_no_delete_zone,
    is_safe_temp_target,
    _is_reparse_point,
)

FILE_ATTRIBUTE_REPARSE_POINT = 0x0400


class SHQUERYRBINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("i64Size", ctypes.c_int64),
        ("i64NumItems", ctypes.c_int64),
    ]


def _get_recycle_bin_info() -> tuple[int, int]:
    """Return (item_count, total_bytes) of the Recycle Bin via Win32 Shell API."""
    try:
        info = SHQUERYRBINFO()
        info.cbSize = ctypes.sizeof(SHQUERYRBINFO)
        res = ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info))
        if res == 0:
            return int(info.i64NumItems), int(info.i64Size)
    except Exception:
        pass
    return 0, 0


def _empty_recycle_bin() -> bool:
    """Safely empty the Recycle Bin without UI prompts."""
    try:
        # SHERB_NOCONFIRMATION (0x00000001) | SHERB_NOPROGRESSUI (0x00000002) | SHERB_NOSOUND (0x00000004) = 7
        res = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7)
        return res == 0
    except Exception:
        return False


def _safe_scan_dir(
    target_dir: Path,
    min_age_minutes: float = 0.0,
    max_depth: int = 4,
) -> tuple[int, int, list[tuple[Path, int]]]:
    """Scan directory recursively for files, skipping reparse points and protected zones."""
    if not target_dir.exists() or not target_dir.is_dir() or _is_reparse_point(target_dir):
        return 0, 0, []

    if matches_no_delete_zone(target_dir):
        return 0, 0, []

    now = time.time()
    min_age_sec = max_depth * 60.0 if min_age_minutes else 0.0
    total_bytes = 0
    total_files = 0
    file_list: list[tuple[Path, int]] = []

    try:
        for dirpath, dirnames, filenames in os.walk(str(target_dir), topdown=True, followlinks=False):
            curr_dir = Path(dirpath)
            # Filter subdirs strictly
            safe_subdirs = []
            for d in dirnames:
                sub = curr_dir / d
                if not matches_no_delete_zone(sub) and not _is_reparse_point(sub):
                    safe_subdirs.append(d)
            dirnames[:] = safe_subdirs

            for f in filenames:
                fpath = curr_dir / f
                if matches_no_delete_zone(fpath) or _is_reparse_point(fpath):
                    continue
                try:
                    st = os.lstat(fpath)
                    if not stat.S_ISREG(st.st_mode):
                        continue
                    if min_age_minutes > 0.0:
                        if (now - float(st.st_mtime)) < (min_age_minutes * 60.0):
                            continue
                    size = int(st.st_size)
                    total_bytes += size
                    total_files += 1
                    file_list.append((fpath, size))
                except OSError:
                    continue
    except OSError:
        pass

    return total_files, total_bytes, file_list


def get_cleanup_categories_spec() -> dict[str, dict[str, Any]]:
    """Return catalog of recognized cleanup targets on Windows."""
    user_home = Path(os.environ.get("USERPROFILE", r"C:\Users\Faari"))
    local_app_data = Path(os.environ.get("LOCALAPPDATA", str(user_home / "AppData" / "Local")))

    return {
        "user_temp": {
            "name": "File Sementara Pengguna (%TEMP%)",
            "desc": "File temporer aplikasi, installer, dan sisa cache sesi",
            "path": Path(os.environ.get("TEMP", str(local_app_data / "Temp"))),
            "is_default": True,
            "min_age": TEMP_MIN_AGE_MINUTES,
            "badge": "Otomatis Bersih",
        },
        "crash_dumps": {
            "name": "Crash Dumps & Laporan Crash",
            "desc": "File dump memori (.dmp) sisa aplikasi yang mengalami error",
            "path": local_app_data / "CrashDumps",
            "is_default": True,
            "min_age": 0.0,
            "badge": "Otomatis Bersih",
        },
        "system_temp": {
            "name": "File Sementara Sistem (Windows Temp)",
            "desc": "File temporer sistem di C:\\Windows\\Temp",
            "path": Path(r"C:\Windows\Temp"),
            "is_default": True,
            "min_age": TEMP_MIN_AGE_MINUTES,
            "badge": "Otomatis Bersih",
        },
        "edge_cache": {
            "name": "Cache Browser Microsoft Edge",
            "desc": "Cache data web, gambar, dan GPU cache (riwayat & password tetap aman)",
            "path": local_app_data / "Microsoft" / "Edge" / "User Data" / "Default" / "Cache" / "Cache_Data",
            "is_default": False,
            "min_age": 0.0,
            "badge": "Opsional",
        },
        "edge_code_cache": {
            "name": "Cache Kode Web Browser (Edge V8/Wasm)",
            "desc": "Cache kompilasi JavaScript/Wasm yang aman dibuat ulang oleh browser",
            "path": local_app_data / "Microsoft" / "Edge" / "User Data" / "Default" / "Code Cache",
            "is_default": False,
            "min_age": 0.0,
            "badge": "Opsional",
        },
        "d3d_cache": {
            "name": "Cache Shader DirectX (D3DSCache)",
            "desc": "Cache grafis rendering yang otomatis dibangun ulang oleh GPU",
            "path": local_app_data / "D3DSCache",
            "is_default": False,
            "min_age": 0.0,
            "badge": "Opsional",
        },
        "pip_cache": {
            "name": "Cache Paket Python (pip)",
            "desc": "Arsip unduhan roda/paket Python di AppData",
            "path": local_app_data / "pip" / "cache",
            "is_default": False,
            "min_age": 0.0,
            "badge": "Opsional",
        },
        "recycle_bin": {
            "name": "Keranjang Sampah (Recycle Bin)",
            "desc": "File yang telah dibuang ke keranjang sampah Windows",
            "path": None,  # Handled via Win32 API
            "is_default": False,
            "min_age": 0.0,
            "badge": "Opsional",
        },
    }


def scan_all_categories() -> dict[str, Any]:
    """Scan all junk categories and return detailed breakdown for UI."""
    spec = get_cleanup_categories_spec()
    categories: list[dict[str, Any]] = []
    total_all_bytes = 0
    total_all_files = 0
    default_bytes = 0

    for cat_id, info in spec.items():
        if cat_id == "recycle_bin":
            rb_count, rb_bytes = _get_recycle_bin_info()
            size_mb = round(rb_bytes / (1024 * 1024), 2)
            categories.append({
                "id": cat_id,
                "name": info["name"],
                "desc": info["desc"],
                "size_mb": size_mb,
                "size_bytes": rb_bytes,
                "file_count": rb_count,
                "is_default": info["is_default"],
                "badge": info["badge"],
                "exists": rb_count > 0 or rb_bytes > 0,
            })
            total_all_bytes += rb_bytes
            total_all_files += rb_count
            continue

        target_path: Path = info["path"]
        if not target_path.exists():
            categories.append({
                "id": cat_id,
                "name": info["name"],
                "desc": info["desc"],
                "size_mb": 0.0,
                "size_bytes": 0,
                "file_count": 0,
                "is_default": info["is_default"],
                "badge": info["badge"],
                "exists": False,
            })
            continue

        f_count, f_bytes, _ = _safe_scan_dir(target_path, min_age_minutes=info["min_age"])
        size_mb = round(f_bytes / (1024 * 1024), 2)
        total_all_bytes += f_bytes
        total_all_files += f_count
        if info["is_default"]:
            default_bytes += f_bytes

        categories.append({
            "id": cat_id,
            "name": info["name"],
            "desc": info["desc"],
            "size_mb": size_mb,
            "size_bytes": f_bytes,
            "file_count": f_count,
            "is_default": info["is_default"],
            "badge": info["badge"],
            "exists": f_count > 0 or f_bytes > 0,
        })

    return {
        "ok": True,
        "total_junk_mb": round(total_all_bytes / (1024 * 1024), 2),
        "total_junk_files": total_all_files,
        "default_junk_mb": round(default_bytes / (1024 * 1024), 2),
        "categories": categories,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def execute_category_clean(selected_ids: list[str]) -> dict[str, Any]:
    """Execute clean strictly for selected categories with safety checks."""
    if not isinstance(selected_ids, list):
        return {"ok": False, "error": "selected_ids must be a list"}

    spec = get_cleanup_categories_spec()
    total_deleted = 0
    total_freed_bytes = 0
    errors: list[str] = []
    category_results: dict[str, Any] = {}

    for cat_id in selected_ids:
        if cat_id not in spec:
            continue

        if cat_id == "recycle_bin":
            rb_count, rb_bytes = _get_recycle_bin_info()
            ok = _empty_recycle_bin()
            if ok:
                total_deleted += rb_count
                total_freed_bytes += rb_bytes
                category_results[cat_id] = {"deleted": rb_count, "freed_mb": round(rb_bytes / (1024 * 1024), 2)}
            else:
                category_results[cat_id] = {"deleted": 0, "freed_mb": 0.0, "error": "Recycle Bin empty failed"}
            continue

        info = spec[cat_id]
        target_path: Path = info["path"]
        if not target_path.exists():
            continue

        f_count, f_bytes, file_list = _safe_scan_dir(target_path, min_age_minutes=info["min_age"])
        cat_deleted = 0
        cat_freed = 0

        for fpath, fsize in file_list:
            # Absolute guard check before deletion
            if matches_no_delete_zone(fpath):
                continue
            try:
                # Remove read-only attribute if set so unlinking succeeds
                os.chmod(fpath, stat.S_IWRITE | stat.S_IREAD)
                fpath.unlink(missing_ok=True)
                cat_deleted += 1
                cat_freed += fsize
            except OSError as exc:
                errors.append(f"{fpath.name}: {exc}")

        total_deleted += cat_deleted
        total_freed_bytes += cat_freed
        category_results[cat_id] = {
            "deleted": cat_deleted,
            "freed_mb": round(cat_freed / (1024 * 1024), 2),
        }

    return {
        "ok": True,
        "deleted_count": total_deleted,
        "freed_mb": round(total_freed_bytes / (1024 * 1024), 2),
        "categories_processed": category_results,
        "error_count": len(errors),
        "errors": errors[:10],
    }
