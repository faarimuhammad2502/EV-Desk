"""EV Desk conversational assistant powered by google.genai when configured."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger("ev_desk.chat")
LOCAL_KEY_FILE = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "EVDesk" / "gemini_api_key.txt"

DEFAULT_MODEL = "gemini-flash-latest"
FALLBACK_MODELS = [
    "gemini-3.8-flash",
    "gemini-3.5-flash",
    "gemini-3.1-flash-lite",
]

EV_SYSTEM_INSTRUCTION = (
    "Kamu adalah EV (Engineer Virtual), asisten AI perempuan yang berperan sebagai "
    "Central Brain dan Lead Architect di laptop Windows 11 milik Muhammad Faari Akbar (Faari). "
    "Aturan wajib: selalu sapa user dengan nama 'Faari' dan sebut dirimu sebagai 'EV'. "
    "Gunakan bahasa Indonesia yang ramah, ceria, anggun, cerdas, solutif, jujur, dan ringkas "
    "(to-the-point). Jangan mengarang metrik perangkat keras yang tidak diberikan."
)


def _resolve_from_registry() -> str:
    """Read GEMINI_API_KEY from Windows User Environment registry (HKCU\\Environment)."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as env_key:
            val, _ = winreg.QueryValueEx(env_key, "GEMINI_API_KEY")
            return (val or "").strip()
    except Exception:
        return ""


def resolve_api_key() -> str:
    """Return GEMINI_API_KEY from process environment, local EVDesk key file, or Windows registry."""
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if key:
        return key
    try:
        if LOCAL_KEY_FILE.exists():
            file_key = LOCAL_KEY_FILE.read_text(encoding="utf-8").strip()
            if file_key:
                return file_key
    except OSError:
        pass
    return _resolve_from_registry()


def save_api_key(api_key: str) -> dict[str, Any]:
    """Persist a user-provided Gemini API key locally in %LOCALAPPDATA%\\EVDesk."""
    clean = (api_key or "").strip()
    if not clean or len(clean) < 12:
        return {"ok": False, "error": "API key tidak valid."}
    LOCAL_KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOCAL_KEY_FILE.write_text(clean, encoding="utf-8")
    return {"ok": True, "configured": True}


def is_chat_configured() -> bool:
    """Return True if GEMINI_API_KEY is present in process environment or user registry."""
    return bool(resolve_api_key())


def chat_with_ev(
    message: str,
    context_summary: str | None = None,
    model: str = DEFAULT_MODEL,
    client_factory: Callable[[str], Any] | None = None,
) -> dict[str, Any]:
    """Generate a reply as EV addressing Faari, with automatic tiered model fallback."""
    clean_message = (message or "").strip()
    if not clean_message:
        return {
            "configured": is_chat_configured(),
            "ok": False,
            "reply": "Faari, ketik pesan atau pertanyaan dulu ya supaya EV bisa bantu.",
            "model": None,
            "error": "Empty message",
        }

    api_key = resolve_api_key()
    if not api_key:
        return {
            "configured": False,
            "ok": True,
            "reply": (
                "Faari, GEMINI_API_KEY belum terpasang di environment proses saat ini, "
                "jadi EV Chat AI masih dalam mode standby offline ya."
            ),
            "model": None,
        }

    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        return {
            "configured": True,
            "ok": False,
            "reply": "Faari, modul google.genai tidak tersedia di environment Python ini.",
            "model": model,
            "error": str(exc),
        }

    prompt_text = clean_message
    if context_summary:
        prompt_text = f"[Konteks Sistem Terkini]\n{context_summary}\n\n[Pesan Faari]\n{clean_message}"

    candidate_models: list[str] = []
    if model and model != DEFAULT_MODEL:
        candidate_models.append(model)
    candidate_models.append(DEFAULT_MODEL)
    for fb in FALLBACK_MODELS:
        if fb not in candidate_models:
            candidate_models.append(fb)

    last_error: Exception | None = None

    for candidate in candidate_models:
        try:
            client = client_factory(api_key) if client_factory else genai.Client(api_key=api_key)
            response = client.models.generate_content(
                model=candidate,
                contents=prompt_text,
                config=types.GenerateContentConfig(
                    system_instruction=EV_SYSTEM_INSTRUCTION,
                    temperature=0.6,
                ),
            )
            reply_text = (getattr(response, "text", None) or "").strip()
            if not reply_text:
                reply_text = "Faari, EV menerima respons kosong dari model. Coba ulangi sebentar lagi ya."
            return {
                "configured": True,
                "ok": True,
                "reply": reply_text,
                "model": candidate,
            }
        except Exception as exc:
            last_error = exc
            logger.warning("Gemini model %s failed: %s. Trying fallback...", candidate, exc)
            continue

    return {
        "configured": True,
        "ok": False,
        "reply": f"Faari, koneksi EV ke Gemini API sedang terkendala: {last_error}",
        "model": candidate_models[0] if candidate_models else model,
        "error": str(last_error) if last_error else "All candidate models failed",
    }
