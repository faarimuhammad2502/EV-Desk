"""PIN and recovery code storage.

Hard rules implemented here:
  * the PIN is only ever stored as PBKDF2-HMAC-SHA256 (200000 iterations, 16-byte
    random salt); the plaintext PIN never reaches disk.
  * five wrong attempts lock input for `lockout_seconds` (injectable so tests do
    not wait five real minutes); while locked even the correct PIN is rejected.
  * the recovery code is 12 Crockford-base32 characters, shown once, stored only
    as a PBKDF2 hash, and rotated the moment it is used.
  * a DPAPI-protected copy of the current code is written with
    CryptProtectData so only the same Windows user on this machine can read it.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timezone

KDF_ITERATIONS = 200_000
SALT_LEN = 16
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # no I, L, O, U
CODE_LEN = 12
MAX_ATTEMPTS = 5
LOCKOUT_SECONDS = 300


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"))


def _pbkdf2(secret: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, KDF_ITERATIONS)


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat()


def generate_code() -> str:
    return "".join(secrets.choice(CROCKFORD) for _ in range(CODE_LEN))


def normalize_code(code: str) -> str:
    """Crockford base32 is case-insensitive and treats O/I/L as 0/1/1."""
    cleaned = "".join(ch for ch in code.upper() if ch.isalnum())
    return cleaned.replace("O", "0").replace("I", "1").replace("L", "1")


def display_code(code: str) -> str:
    return "-".join(code[i:i + 4] for i in range(0, len(code), 4))


def _dpapi_protect(text: str) -> bytes:
    import win32crypt
    # Flags=0 -> user scope: same Windows user, same machine only.
    return win32crypt.CryptProtectData(text.encode("utf-8"),
                                       "BorrowMode recovery code", None, None, None, 0)


def _dpapi_unprotect(blob: bytes) -> str:
    import win32crypt
    _, data = win32crypt.CryptUnprotectData(blob, None, None, None, 0)
    return data.decode("utf-8")


class PinError(Exception):
    pass


class NotConfigured(PinError):
    pass


class InvalidPin(PinError):
    def __init__(self, attempts_left: int):
        self.attempts_left = attempts_left
        super().__init__(f"PIN salah. Sisa percobaan: {attempts_left}.")


class LockedOut(PinError):
    def __init__(self, retry_after: float, locked_until: float):
        self.retry_after = retry_after
        self.locked_until = locked_until
        import math
        super().__init__(f"Input terkunci. Coba lagi dalam {max(1, math.ceil(retry_after))} detik.")


class InvalidRecovery(PinError):
    pass


class PinLock:
    def __init__(self, state_path: str, *, lockout_seconds: float = LOCKOUT_SECONDS,
                 max_attempts: int = MAX_ATTEMPTS, clock=time.time,
                 dpapi_path: str | None = None):
        self.state_path = os.path.abspath(state_path)
        self.lockout_seconds = lockout_seconds
        self.max_attempts = max_attempts
        self.clock = clock
        self.dpapi_path = os.path.abspath(dpapi_path) if dpapi_path else self.state_path + ".recovery.dpapi"

    # ------------------------------------------------------------------ state

    def _load(self) -> dict:
        if not os.path.exists(self.state_path):
            return {"version": 1, "pin": None, "attempts": 0, "locked_until": None,
                    "recovery": None}
        with open(self.state_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _save(self, state: dict) -> None:
        state["updated_at"] = _iso(self.clock())
        os.makedirs(os.path.dirname(self.state_path) or ".", exist_ok=True)
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.state_path)

    # -------------------------------------------------------------------- PIN

    def set_pin(self, pin: str) -> None:
        if not pin.isdigit() or not 4 <= len(pin) <= 12:
            raise ValueError("PIN harus 4-12 digit angka.")
        state = self._load()
        salt = os.urandom(SALT_LEN)
        state["pin"] = {
            "kdf": "pbkdf2-sha256",
            "iterations": KDF_ITERATIONS,
            "salt": _b64(salt),
            "hash": _b64(_pbkdf2(pin, salt)),
        }
        state["attempts"] = 0
        state["locked_until"] = None
        state["locked_until_iso"] = None
        self._save(state)

    def verify_pin(self, pin: str) -> bool:
        state = self._load()
        if not state.get("pin"):
            raise NotConfigured("PIN belum diatur.")
        now = self.clock()
        locked_until = state.get("locked_until")
        if locked_until and now < locked_until:
            raise LockedOut(locked_until - now, locked_until)
        if locked_until and now >= locked_until:
            state["attempts"] = 0
            state["locked_until"] = None
            state["locked_until_iso"] = None

        rec = state["pin"]
        computed = _pbkdf2(pin, _unb64(rec["salt"]))
        if hmac.compare_digest(computed, _unb64(rec["hash"])):
            state["attempts"] = 0
            self._save(state)
            return True

        state["attempts"] = int(state.get("attempts", 0)) + 1
        if state["attempts"] >= self.max_attempts:
            state["locked_until"] = now + self.lockout_seconds
            state["locked_until_iso"] = _iso(state["locked_until"])
            self._save(state)
            raise LockedOut(self.lockout_seconds, state["locked_until"])
        self._save(state)
        raise InvalidPin(self.max_attempts - state["attempts"])

    def lockout_status(self) -> dict:
        state = self._load()
        now = self.clock()
        until = state.get("locked_until") or 0
        return {
            "locked": bool(until and now < until),
            "retry_after": max(0.0, until - now) if until else 0.0,
            "locked_until": until or None,
            "locked_until_iso": state.get("locked_until_iso"),
            "attempts": state.get("attempts", 0),
        }

    # --------------------------------------------------------------- recovery

    def generate_recovery_code(self) -> str:
        """Create (or rotate to) a new code. The plaintext is returned once, never stored."""
        code = generate_code()
        state = self._load()
        salt = os.urandom(SALT_LEN)
        state["recovery"] = {
            "kdf": "pbkdf2-sha256",
            "iterations": KDF_ITERATIONS,
            "salt": _b64(salt),
            "hash": _b64(_pbkdf2(code, salt)),
        }
        state["recovery_generated_at"] = _iso(self.clock())
        self._save(state)
        with open(self.dpapi_path, "wb") as f:
            f.write(_dpapi_protect(code))
            f.flush()
            os.fsync(f.fileno())
        return display_code(code)

    def verify_recovery_code(self, code: str) -> bool:
        state = self._load()
        rec = state.get("recovery")
        if not rec:
            raise InvalidRecovery("Kode recovery belum dibuat.")
        normalized = normalize_code(code)
        if len(normalized) != CODE_LEN:
            raise InvalidRecovery("Format kode recovery tidak valid.")
        computed = _pbkdf2(normalized, _unb64(rec["salt"]))
        if not hmac.compare_digest(computed, _unb64(rec["hash"])):
            raise InvalidRecovery("Kode recovery salah.")
        return True

    def use_recovery_code(self, code: str) -> str:
        """Unlock with the code, then rotate. Returns the new code (shown once)."""
        self.verify_recovery_code(code)
        state = self._load()
        state["attempts"] = 0
        state["locked_until"] = None
        state["locked_until_iso"] = None
        self._save(state)
        return self.generate_recovery_code()

    def load_dpapi_recovery_code(self) -> str:
        """Read the DPAPI copy (same Windows user + machine only)."""
        with open(self.dpapi_path, "rb") as f:
            return _dpapi_unprotect(f.read())

    # ------------------------------------------------------------------- info

    def state_snapshot(self) -> dict:
        """For tests/diagnostics: the on-disk record as-is."""
        return self._load()

    def stored_pin_record(self) -> dict:
        return self._load()["pin"]
