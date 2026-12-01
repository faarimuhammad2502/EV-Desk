"""Borrow Mode vault: encrypt a folder into one verified, password-protected archive.

Envelope (all integers little-endian):

    magic            6  bytes   b"BMVL1\\x00"
    format version   1  byte    currently 1
    salt             16 bytes   PBKDF2 salt
    IV               16 bytes   AES-CBC IV
    HMAC-SHA256      32 bytes   over header-with-zeroed-HMAC + ciphertext
    plaintext length 8  bytes   size of the zip that was encrypted
    ciphertext       n  bytes   AES-256-CBC, PKCS7 padded

KDF: PBKDF2-HMAC-SHA256, 200000 iterations, 64 bytes -> AES key | MAC key.

The archive is written to "<name>.part", fsynced and only then renamed into
place, so a half-written archive can never carry the final name.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import shutil
import struct
import tempfile
import time
import zipfile
import zlib
from dataclasses import dataclass, field
from typing import Callable, Iterable

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

MAGIC = b"BMVL1\x00"
FORMAT_VERSION = 1
SALT_LEN = 16
IV_LEN = 16
HMAC_LEN = 32
LEN_LEN = 8
HEADER_LEN = len(MAGIC) + 1 + SALT_LEN + IV_LEN + HMAC_LEN + LEN_LEN
HMAC_OFFSET = len(MAGIC) + 1 + SALT_LEN + IV_LEN
KDF_ITERATIONS = 200_000
CHUNK = 1024 * 1024
BLOCK = 16


class VaultError(Exception):
    """Base class for all vault failures shown to the user."""


class InsufficientSpace(VaultError):
    def __init__(self, needed: int, available: int, where: str):
        self.needed = needed
        self.available = available
        self.where = where
        super().__init__(
            f"Ruang disk tidak cukup: butuh {needed:,} byte, "
            f"tersedia {available:,} byte ({where})."
        )


class SourceChanged(VaultError):
    def __init__(self, detail: str):
        self.detail = detail
        super().__init__(f"Folder berubah selama proses lock: {detail}. Tidak ada file yang dipindahkan.")


class IntegrityError(VaultError):
    """MAC/zip verification failed: wrong password OR damaged archive."""


class Cancelled(VaultError):
    pass


class LockedFileError(VaultError):
    pass


def _emit(progress: Callable[[str, int, int], None] | None, stage: str, done: int, total: int) -> None:
    if progress is not None:
        progress(stage, done, total)


def _check_cancel(cancel: Callable[[], bool] | None) -> None:
    if cancel is not None and cancel():
        raise Cancelled("Dibatalkan oleh pengguna. File asli tidak disentuh.")


def _derive_keys(password: str, salt: bytes) -> tuple[bytes, bytes]:
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=64, salt=salt,
                     iterations=KDF_ITERATIONS)
    material = kdf.derive(password.encode("utf-8"))
    return material[:32], material[32:]


class _BlockStream:
    """CBC context that accepts arbitrary chunk sizes and buffers partial blocks."""

    def __init__(self, key: bytes, iv: bytes, encrypt: bool):
        ctx = Cipher(algorithms.AES(key), modes.CBC(iv))
        self._ctx = ctx.encryptor() if encrypt else ctx.decryptor()
        self._buf = b""

    def update(self, data: bytes) -> bytes:
        data = self._buf + data
        cut = len(data) - (len(data) % BLOCK)
        self._buf = data[cut:]
        if not cut:
            return b""
        return self._ctx.update(data[:cut])

    def finalize(self, pad: bool) -> bytes:
        if pad:
            n = BLOCK - (len(self._buf) % BLOCK)
            self._buf += bytes([n]) * n
        out = self._ctx.update(self._buf) if self._buf else b""
        self._buf = b""
        return out + self._ctx.finalize()


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(CHUNK)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _crc32_file(path: str) -> int:
    crc = 0
    with open(path, "rb") as f:
        while True:
            chunk = f.read(CHUNK)
            if not chunk:
                break
            crc = zlib.crc32(chunk, crc)
    return crc & 0xFFFFFFFF


def _iter_dir_tree(root: str) -> tuple[list[str], list[str]]:
    """Return (sorted relative dirs, sorted relative files) using '/' separators.

    Symlinks and special files are refused instead of silently skipped, so a
    pack can never quietly lose data.
    """
    dirs: list[str] = []
    files: list[str] = []
    for cur, dirnames, filenames in os.walk(root, followlinks=False):
        rel_cur = os.path.relpath(cur, root)
        if rel_cur != ".":
            dirs.append(rel_cur.replace(os.sep, "/"))
        for name in dirnames:
            full = os.path.join(cur, name)
            if os.path.islink(full):
                raise VaultError(f"Symlink tidak didukung: {full}")
        for name in filenames:
            full = os.path.join(cur, name)
            if os.path.islink(full):
                raise VaultError(f"Symlink tidak didukung: {full}")
            if not os.path.isfile(full):
                raise VaultError(f"Bukan file biasa: {full}")
            files.append(os.path.relpath(full, root).replace(os.sep, "/"))
    dirs.sort()
    files.sort()
    return dirs, files


def folder_size(root: str) -> int:
    total = 0
    _, files = _iter_dir_tree(root)
    for rel in files:
        total += os.path.getsize(os.path.join(root, rel.replace("/", os.sep)))
    return total


@dataclass
class FileEntry:
    rel: str
    size: int
    mtime_ns: int
    crc32: int


@dataclass
class Snapshot:
    root: str
    dirs: list[str]
    files: dict[str, FileEntry]
    total_bytes: int

    def fingerprint(self) -> dict:
        return {
            "dirs": list(self.dirs),
            "files": {rel: (e.size, e.mtime_ns, e.crc32) for rel, e in self.files.items()},
        }


def take_snapshot(root: str, progress=None, cancel=None) -> Snapshot:
    """Record path/size/mtime/CRC32 of everything under *root*, before packing."""
    dirs, files = _iter_dir_tree(root)
    entries: dict[str, FileEntry] = {}
    total = 0
    for i, rel in enumerate(files, 1):
        _check_cancel(cancel)
        full = os.path.join(root, rel.replace("/", os.sep))
        try:
            st = os.stat(full)
            crc = _crc32_file(full)
        except OSError as exc:
            raise VaultError(
                f"Tidak bisa membaca '{rel}': {exc}. File mungkin sedang dikunci "
                f"atau dipakai proses lain. Tidak ada file yang dipindahkan."
            ) from exc
        entries[rel] = FileEntry(rel, st.st_size, st.st_mtime_ns, crc)
        total += st.st_size
        _emit(progress, "snapshot", i, len(files))
    return Snapshot(root, dirs, entries, total)


def _assert_unchanged(root: str, snap: Snapshot) -> None:
    dirs, files = _iter_dir_tree(root)
    if dirs != snap.dirs:
        raise SourceChanged(f"daftar folder berubah (sebelum {len(snap.dirs)}, sekarang {len(dirs)})")
    if set(files) != set(snap.files):
        added = set(files) - set(snap.files)
        removed = set(snap.files) - set(files)
        raise SourceChanged(f"daftar file berubah (baru: {sorted(added)[:3]}, hilang: {sorted(removed)[:3]})")
    for rel in files:
        full = os.path.join(root, rel.replace("/", os.sep))
        st = os.stat(full)
        old = snap.files[rel]
        if st.st_size != old.size:
            raise SourceChanged(f"ukuran {rel} berubah ({old.size} -> {st.st_size})")
        if st.st_mtime_ns != old.mtime_ns:
            raise SourceChanged(f"mtime {rel} berubah")
        try:
            crc = _crc32_file(full)
        except OSError as exc:
            raise VaultError(
                f"Tidak bisa memverifikasi '{rel}': {exc}. File mungkin terkunci. "
                f"Tidak ada file yang dipindahkan."
            ) from exc
        if crc != old.crc32:
            raise SourceChanged(f"isi {rel} berubah (CRC32 berbeda)")


def _free_space_probe(path: str) -> int:
    return shutil.disk_usage(path).free


def precheck_space(directory: str, needed: int, probe: Callable[[str], int] | None = None) -> None:
    """Refuse before any work if *needed* bytes are not free on *directory*'s drive."""
    probe = probe or _free_space_probe
    available = probe(directory)
    if available < needed:
        raise InsufficientSpace(needed, available, os.path.splitdrive(os.path.abspath(directory))[0] or directory)


# --------------------------------------------------------------------------- zip


def _build_zip(root: str, snap: Snapshot, zip_path: str, progress=None, cancel=None) -> None:
    total = len(snap.files) + len(snap.dirs)
    done = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, allowZip64=True,
                         compresslevel=5) as zf:
        for rel_dir in snap.dirs:
            _check_cancel(cancel)
            info = zipfile.ZipInfo(rel_dir + "/")
            info.external_attr = (0o40755 << 16) | 0x10
            zf.writestr(info, b"")
            done += 1
            _emit(progress, "zip", done, total)
        for rel in snap.files:
            _check_cancel(cancel)
            full = os.path.join(root, rel.replace("/", os.sep))
            try:
                zf.write(full, arcname=rel)
            except OSError as exc:
                raise VaultError(
                    f"Gagal menambahkan '{rel}' ke arsip: {exc}. File mungkin terkunci. "
                    f"Tidak ada file yang dipindahkan."
                ) from exc
            done += 1
            _emit(progress, "zip", done, total)


# ------------------------------------------------------------------ encryption


def _write_encrypted(zip_path: str, archive_part: str, password: str,
                     progress=None, cancel=None) -> tuple[bytes, bytes]:
    salt = os.urandom(SALT_LEN)
    iv = os.urandom(IV_LEN)
    aes_key, mac_key = _derive_keys(password, salt)
    zip_len = os.path.getsize(zip_path)
    header = MAGIC + bytes([FORMAT_VERSION]) + salt + iv + b"\x00" * HMAC_LEN + struct.pack("<Q", zip_len)

    mac = hmac.new(mac_key, digestmod=hashlib.sha256)
    mac.update(header)
    cipher = _BlockStream(aes_key, iv, encrypt=True)

    written = 0
    with open(zip_path, "rb") as src, open(archive_part, "wb") as dst:
        dst.write(header)
        while True:
            _check_cancel(cancel)
            chunk = src.read(CHUNK)
            if not chunk:
                break
            ct = cipher.update(chunk)
            if ct:
                dst.write(ct)
                mac.update(ct)
            written += len(chunk)
            _emit(progress, "encrypt", written, zip_len)
        tail = cipher.finalize(pad=True)
        dst.write(tail)
        mac.update(tail)
        dst.seek(HMAC_OFFSET)
        dst.write(mac.digest())
        dst.flush()
        os.fsync(dst.fileno())
    return salt, iv


def _parse_header(header: bytes) -> tuple[int, bytes, bytes, bytes, int]:
    if len(header) != HEADER_LEN:
        raise IntegrityError("Arsip terpotong: header tidak lengkap.")
    if not header.startswith(MAGIC):
        raise IntegrityError("Bukan arsip Borrow Mode (magic tidak dikenal).")
    version = header[len(MAGIC)]
    if version != FORMAT_VERSION:
        raise IntegrityError(f"Versi arsip {version} tidak didukung (engine ini versi {FORMAT_VERSION}).")
    salt = header[7:7 + SALT_LEN]
    iv = header[7 + SALT_LEN:7 + SALT_LEN + IV_LEN]
    stored_mac = header[HMAC_OFFSET:HMAC_OFFSET + HMAC_LEN]
    plain_len = struct.unpack("<Q", header[HMAC_OFFSET + HMAC_LEN:HEADER_LEN])[0]
    return version, salt, iv, stored_mac, plain_len


def _open_and_verify(archive: str, password: str, progress=None, cancel=None) -> tuple[bytes, bytes, int]:
    """Validate magic/version and the HMAC. Returns (aes_key, iv, plain_len)."""
    try:
        total_size = os.path.getsize(archive)
    except OSError as exc:
        raise VaultError(f"Arsip tidak bisa dibaca: {exc}") from exc
    if total_size < HEADER_LEN + BLOCK:
        raise IntegrityError("Arsip rusak atau terpotong (terlalu kecil).")

    with open(archive, "rb") as f:
        header = f.read(HEADER_LEN)
        _, salt, iv, stored_mac, plain_len = _parse_header(header)
        aes_key, mac_key = _derive_keys(password, salt)

        zeroed = header[:HMAC_OFFSET] + b"\x00" * HMAC_LEN + header[HMAC_OFFSET + HMAC_LEN:]
        mac = hmac.new(mac_key, digestmod=hashlib.sha256)
        mac.update(zeroed)

        ct_len = total_size - HEADER_LEN
        if ct_len <= 0 or ct_len % BLOCK != 0:
            raise IntegrityError("Panjang ciphertext tidak valid (arsip rusak atau terpotong).")
        expected_ct = ((plain_len // BLOCK) + 1) * BLOCK
        if ct_len != expected_ct:
            raise IntegrityError("Panjang ciphertext tidak cocok dengan header (arsip rusak atau terpotong).")

        read = 0
        while True:
            _check_cancel(cancel)
            chunk = f.read(CHUNK)
            if not chunk:
                break
            mac.update(chunk)
            read += len(chunk)
            _emit(progress, "verify_mac", read, ct_len)

    if not hmac.compare_digest(mac.digest(), stored_mac):
        raise IntegrityError(
            "Verifikasi integritas gagal: password salah atau arsip rusak. "
            "Tidak ada file yang diekstrak."
        )
    return aes_key, iv, plain_len


def _decrypt_to_zip(archive: str, aes_key: bytes, iv: bytes, plain_len: int,
                    out_path: str, progress=None, cancel=None) -> None:
    total = os.path.getsize(archive) - HEADER_LEN
    cipher = _BlockStream(aes_key, iv, encrypt=False)
    written = 0
    read = 0
    with open(archive, "rb") as src, open(out_path, "wb") as dst:
        src.seek(HEADER_LEN)
        while True:
            _check_cancel(cancel)
            chunk = src.read(CHUNK)
            if not chunk:
                break
            read += len(chunk)
            pt = cipher.update(chunk)
            if pt:
                dst.write(pt)
                written += len(pt)
            _emit(progress, "decrypt", read, total)
        tail = cipher.finalize(pad=False)
        if tail:
            dst.write(tail)
            written += len(tail)

    expected = plain_len + (BLOCK - plain_len % BLOCK)
    if written != expected:
        raise IntegrityError("Ukuran plaintext hasil dekripsi tidak sesuai header.")
    # Strip PKCS7 padding: every padding byte must equal the padding length.
    with open(out_path, "r+b") as dst:
        dst.seek(-1, os.SEEK_END)
        pad_len = dst.read(1)[0]
        if not 1 <= pad_len <= BLOCK or pad_len > written:
            raise IntegrityError("Padding PKCS7 tidak valid.")
        dst.seek(-pad_len, os.SEEK_END)
        if dst.read(pad_len) != bytes([pad_len]) * pad_len:
            raise IntegrityError("Padding PKCS7 tidak valid.")
        dst.truncate(plain_len)
    if os.path.getsize(out_path) != plain_len:
        raise IntegrityError("Ukuran zip hasil dekripsi tidak sesuai.")


def _verify_entries(zip_path: str, snap: Snapshot) -> None:
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            infos = zf.infolist()
            zip_dirs = sorted(i.filename.rstrip("/") for i in infos if i.is_dir())
            zip_files = {i.filename: i for i in infos if not i.is_dir()}
            if zip_dirs != snap.dirs:
                raise IntegrityError("Struktur folder di arsip tidak cocok dengan snapshot.")
            if set(zip_files) != set(snap.files):
                raise IntegrityError("Daftar file di arsip tidak cocok dengan snapshot.")
            for rel, info in zip_files.items():
                old = snap.files[rel]
                if info.file_size != old.size:
                    raise IntegrityError(f"Ukuran entry {rel} tidak cocok ({info.file_size} != {old.size}).")
                if (info.CRC & 0xFFFFFFFF) != old.crc32:
                    raise IntegrityError(f"CRC32 entry {rel} tidak cocok.")
    except zipfile.BadZipFile as exc:
        raise IntegrityError(f"Zip di dalam arsip tidak bisa dibuka: {exc}") from exc


def _safe_members(zf: zipfile.ZipFile) -> Iterable[zipfile.ZipInfo]:
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        if name.startswith("/") or ".." in name.split("/"):
            raise IntegrityError(f"Nama entry berbahaya di arsip: {info.filename}")
        yield info


def _extract_zip(zip_path: str, dest: str, progress=None, cancel=None) -> list[str]:
    os.makedirs(dest, exist_ok=True)
    extracted: list[str] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        members = list(_safe_members(zf))
        files = [i for i in members if not i.is_dir()]
        for info in members:
            _check_cancel(cancel)
            target = os.path.join(dest, info.filename.replace("/", os.sep))
            if info.is_dir():
                os.makedirs(target, exist_ok=True)
        for i, info in enumerate(files, 1):
            _check_cancel(cancel)
            target = os.path.join(dest, info.filename.replace("/", os.sep))
            os.makedirs(os.path.dirname(target) or dest, exist_ok=True)
            with zf.open(info, "r") as src, open(target, "wb") as dst:
                while True:
                    chunk = src.read(CHUNK)
                    if not chunk:
                        break
                    dst.write(chunk)
            extracted.append(info.filename)
            _emit(progress, "extract", i, len(files))
    return extracted


def _verify_extracted_sha(source_root: str, extracted_root: str, snap: Snapshot) -> None:
    for rel in snap.files:
        src = os.path.join(source_root, rel.replace("/", os.sep))
        out = os.path.join(extracted_root, rel.replace("/", os.sep))
        if not os.path.isfile(out):
            raise IntegrityError(f"File {rel} hilang setelah ekstraksi.")
        if _sha256_file(src) != _sha256_file(out):
            raise IntegrityError(f"SHA256 tidak cocok untuk {rel}.")


# ------------------------------------------------------------------ moving out


def _shfileop_delete(path: str) -> tuple[int, bool]:
    """Send one file to the Recycle Bin. Returns (win32_result, aborted)."""
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", ctypes.c_uint16),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    FO_DELETE = 3
    FOF_ALLOWUNDO = 0x40
    FOF_NOCONFIRMATION = 0x10
    FOF_SILENT = 0x4
    FOF_NOERRORUI = 0x400
    FOF_NOCONFIRMMKDIR = 0x200

    op = SHFILEOPSTRUCTW()
    op.hwnd = None
    op.wFunc = FO_DELETE
    op.pFrom = ctypes.cast(ctypes.create_unicode_buffer(path + "\0"), wintypes.LPCWSTR)
    op.pTo = None
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI | FOF_NOCONFIRMMKDIR
    res = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    return res, bool(op.fAnyOperationsAborted)


_RECYCLE_LOCKED_CODES = {32, 33, 5}  # sharing violation, lock violation, access denied


def _recycle_one(path: str) -> None:
    res, aborted = _shfileop_delete(path)
    code = res & 0xFFFF
    if aborted:
        raise LockedFileError("Operasi ke Recycle Bin dibatalkan.")
    if code != 0:
        if code in _RECYCLE_LOCKED_CODES:
            raise LockedFileError(f"file terkunci (kode {code})")
        raise VaultError(f"Recycle Bin menolak file (kode {code})")
    if os.path.exists(path):
        raise VaultError("SHFileOperation melaporkan sukses tetapi file masih ada.")


def _remove_empty_dirs(root: str) -> None:
    for cur, dirnames, filenames in os.walk(root, topdown=False):
        if cur == root:
            continue
        try:
            if not os.listdir(cur):
                os.rmdir(cur)
        except OSError:
            pass
    try:
        if not os.listdir(root):
            os.rmdir(root)
    except OSError:
        pass


class MoveLog:
    """Append-only JSONL log, fsynced after every record (crash-safe evidence)."""

    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self._f = open(path, "a", encoding="utf-8")

    def record(self, rel: str, action: str, ok: bool, detail: str = "") -> None:
        line = json.dumps({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "rel": rel, "action": action, "ok": ok, "detail": detail,
        }, ensure_ascii=False)
        self._f.write(line + "\n")
        self._f.flush()
        os.fsync(self._f.fileno())

    def close(self) -> None:
        if not self._f.closed:
            self._f.close()


def move_originals(root: str, snap: Snapshot, *, mode: str, quarantine_dir: str | None,
                   log_path: str, progress=None, cancel=None) -> tuple[list[str], list[dict]]:
    """Move every original file out, one at a time, fsyncing the log after each.

    Returns (moved_rel_paths, skipped_records). A skipped file always means both
    copies exist (duplicate), never that the only copy was lost.
    """
    if mode not in ("quarantine", "recycle"):
        raise ValueError(f"mode pindah tidak dikenal: {mode}")
    if mode == "quarantine" and not quarantine_dir:
        raise ValueError("quarantine_dir wajib untuk mode quarantine")

    log = MoveLog(log_path)
    moved: list[str] = []
    skipped: list[dict] = []
    total = len(snap.files)
    try:
        for i, rel in enumerate(snap.files, 1):
            _check_cancel(cancel)
            src = os.path.join(root, rel.replace("/", os.sep))
            if not os.path.exists(src):
                rec = {"rel": rel, "reason": "sudah tidak ada"}
                skipped.append(rec)
                log.record(rel, "skip", False, rec["reason"])
                _emit(progress, "move", i, total)
                continue
            try:
                if mode == "quarantine":
                    dst = os.path.join(quarantine_dir, rel.replace("/", os.sep))
                    os.makedirs(os.path.dirname(dst) or quarantine_dir, exist_ok=True)
                    shutil.move(src, dst)
                    if not os.path.isfile(dst) or os.path.exists(src):
                        raise VaultError("pemindahan tidak lengkap")
                else:
                    _recycle_one(src)
                moved.append(rel)
                log.record(rel, "move", True, mode)
            except LockedFileError as exc:
                rec = {"rel": rel, "reason": f"file terkunci: {exc}"}
                skipped.append(rec)
                log.record(rel, "skip", False, rec["reason"])
            except PermissionError as exc:
                rec = {"rel": rel, "reason": f"file terkunci: {exc}"}
                skipped.append(rec)
                log.record(rel, "skip", False, rec["reason"])
            except OSError as exc:
                rec = {"rel": rel, "reason": f"gagal memindahkan: {exc}"}
                skipped.append(rec)
                log.record(rel, "skip", False, rec["reason"])
            _emit(progress, "move", i, total)
        _remove_empty_dirs(root)
    finally:
        log.close()
    return moved, skipped


def resume_move(root: str, snap: Snapshot, moved: Iterable[str], *, mode: str,
                quarantine_dir: str | None, log_path: str, progress=None,
                cancel=None) -> tuple[list[str], list[dict]]:
    """Retry files that were skipped (e.g. locked). Already-moved files are ignored."""
    done = set(moved)
    remaining = Snapshot(root, snap.dirs, {k: v for k, v in snap.files.items() if k not in done},
                         snap.total_bytes)
    if not remaining.files:
        return [], []
    return move_originals(root, remaining, mode=mode, quarantine_dir=quarantine_dir,
                          log_path=log_path, progress=progress, cancel=cancel)


# --------------------------------------------------------------------- public


@dataclass
class PackResult:
    archive: str
    snapshot: Snapshot
    moved: list[str] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)
    log_path: str = ""
    elapsed: float = 0.0
    resumed: bool = False

    @property
    def complete(self) -> bool:
        return not self.skipped

    def resume(self, **kwargs) -> "PackResult":
        """Retry the files that were skipped. Already-moved files are not touched."""
        if self.complete:
            return self
        moved, skipped = resume_move(self.snapshot.root, self.snapshot,
                                     self.moved, **kwargs)
        return PackResult(self.archive, self.snapshot,
                          moved=self.moved + moved, skipped=skipped,
                          log_path=self.log_path, resumed=True)


def pack(source_dir: str, archive_path: str, password: str, *,
         move_mode: str = "recycle",
         quarantine_dir: str | None = None,
         log_path: str | None = None,
         progress: Callable[[str, int, int], None] | None = None,
         cancel: Callable[[], bool] | None = None,
         free_space_probe: Callable[[str], int] | None = None,
         after_pack_hook: Callable[[], None] | None = None,
         before_move: Callable[[], None] | None = None) -> PackResult:
    """Pack + verify + move originals. Raises VaultError subclasses on failure.

    after_pack_hook / before_move exist for fault-injection in tests: they run
    real code at those points, they do not fake a result.
    """
    started = time.monotonic()
    source_dir = os.path.abspath(source_dir)
    archive_path = os.path.abspath(archive_path)
    archive_dir = os.path.dirname(archive_path) or "."
    if not os.path.isdir(source_dir):
        raise VaultError(f"Folder sumber tidak ada: {source_dir}")
    if source_dir == archive_dir or archive_path.startswith(source_dir + os.sep):
        raise VaultError("Arsip tidak boleh berada di dalam folder yang dipak.")
    os.makedirs(archive_dir, exist_ok=True)
    if log_path is None:
        log_path = archive_path + ".move.jsonl"

    size = folder_size(source_dir)
    # Real peak: source (1x) + vault (1x) + decrypted zip (1x) + extracted copy (1x).
    # The plan asks for "at least 2x"; 4x is the measured requirement for the
    # full verify-then-extract pipeline, so refuse up front instead of failing
    # halfway. 1 MiB covers zip headers / AES padding.
    required = 4 * size + 1024 * 1024
    precheck_space(archive_dir, required, free_space_probe)
    _emit(progress, "precheck", 0, 1)

    snap = take_snapshot(source_dir, progress=progress, cancel=cancel)
    _check_cancel(cancel)

    zip_tmp = os.path.join(archive_dir, f".bm_zip_{os.getpid()}_{int(time.time()*1000)}.tmp")
    part = archive_path + ".part"
    verify_dir = None
    finalized = False
    moving = False
    try:
        _build_zip(source_dir, snap, zip_tmp, progress=progress, cancel=cancel)
        if after_pack_hook is not None:
            after_pack_hook()
        _assert_unchanged(source_dir, snap)
        _check_cancel(cancel)

        _write_encrypted(zip_tmp, part, password, progress=progress, cancel=cancel)
        os.replace(part, archive_path)
        finalized = True
        try:
            os.remove(zip_tmp)  # free 1x before the verification copies
        except OSError:
            pass
        _emit(progress, "archive_written", 1, 1)

        aes_key, iv, plain_len = _open_and_verify(archive_path, password,
                                                 progress=progress, cancel=cancel)
        # MAC passed; the decrypted zip and the extracted copy still need ~2x.
        precheck_space(archive_dir, plain_len + snap.total_bytes + 1024 * 1024,
                       free_space_probe)
        decrypted_zip = os.path.join(archive_dir, f".bm_verify_{os.getpid()}_{int(time.time()*1000)}.tmp")
        try:
            _decrypt_to_zip(archive_path, aes_key, iv, plain_len, decrypted_zip,
                            progress=progress, cancel=cancel)
            _verify_entries(decrypted_zip, snap)
            verify_dir = tempfile.mkdtemp(prefix=".bm_extract_", dir=archive_dir)
            _extract_zip(decrypted_zip, verify_dir, progress=progress, cancel=cancel)
            try:
                os.remove(decrypted_zip)
            except OSError:
                pass
            _verify_extracted_sha(source_dir, verify_dir, snap)
        finally:
            try:
                os.remove(decrypted_zip)
            except OSError:
                pass

        _check_cancel(cancel)
        if before_move is not None:
            before_move()

        moving = True
        moved, skipped = move_originals(
            source_dir, snap, mode=move_mode, quarantine_dir=quarantine_dir,
            log_path=log_path, progress=progress, cancel=cancel,
        )
        _emit(progress, "done", 1, 1)
        return PackResult(archive_path, snap, moved, skipped, log_path,
                          time.monotonic() - started)
    except BaseException:
        # Never leave a half-written final archive; .part is allowed to remain only
        # if the process is killed, which this cleanup cannot run for. An archive
        # that failed verification is removed too: originals are still in place,
        # so the safe remainder is "nothing moved", not "unverified vault".
        try:
            if os.path.exists(part):
                os.remove(part)
        except OSError:
            pass
        # Once originals start moving, the verified archive must stay: it is the
        # duplicate that makes a partial move recoverable. Only remove an
        # archive whose verification never reached the move phase.
        if finalized and not moving:
            try:
                os.remove(archive_path)
            except OSError:
                pass
        raise
    finally:
        for tmp in (zip_tmp,):
            try:
                os.remove(tmp)
            except OSError:
                pass
        if verify_dir:
            shutil.rmtree(verify_dir, ignore_errors=True)


@dataclass
class UnlockResult:
    files: list[str]
    dirs: list[str]
    bytes_written: int


def unlock(archive_path: str, password: str, dest_dir: str, *,
           progress=None, cancel=None) -> UnlockResult:
    """Verify HMAC first, then extract. Nothing is written to dest before MAC passes."""
    archive_path = os.path.abspath(archive_path)
    dest_dir = os.path.abspath(dest_dir)
    aes_key, iv, plain_len = _open_and_verify(archive_path, password,
                                             progress=progress, cancel=cancel)
    tmp_zip = os.path.join(os.path.dirname(archive_path),
                           f".bm_unlock_{os.getpid()}_{int(time.time()*1000)}.tmp")
    staging = None
    try:
        _decrypt_to_zip(archive_path, aes_key, iv, plain_len, tmp_zip,
                        progress=progress, cancel=cancel)
        staging = tempfile.mkdtemp(prefix=".bm_unlock_", dir=os.path.dirname(archive_path))
        files = _extract_zip(tmp_zip, staging, progress=progress, cancel=cancel)
        with zipfile.ZipFile(tmp_zip) as zf:
            dirs = sorted(i.filename.rstrip("/") for i in zf.infolist() if i.is_dir())
        # Move the verified staging tree into place, so a failure mid-copy cannot
        # leave a half-extracted destination.
        os.makedirs(dest_dir, exist_ok=True)
        for rel_dir in dirs:
            os.makedirs(os.path.join(dest_dir, rel_dir.replace("/", os.sep)), exist_ok=True)
        written = 0
        for rel in files:
            src = os.path.join(staging, rel.replace("/", os.sep))
            dst = os.path.join(dest_dir, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(dst) or dest_dir, exist_ok=True)
            shutil.move(src, dst)
            written += os.path.getsize(dst)
        return UnlockResult(files=sorted(files), dirs=dirs, bytes_written=written)
    finally:
        try:
            os.remove(tmp_zip)
        except OSError:
            pass
        if staging:
            shutil.rmtree(staging, ignore_errors=True)
