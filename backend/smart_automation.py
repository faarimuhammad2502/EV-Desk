"""Smart Automation Engine: FAL Notch Alerts & Auto-Power/Game Trigger."""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from backend import ecosystem, telemetry

APPDATA = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
CONFIG_PATH = APPDATA / "EVDesk" / "smart_automation.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "fal_alerts_enabled": True,
    "auto_power_enabled": False,
    "ram_threshold": 85,
    "battery_low_threshold": 20,
}

_lock = threading.Lock()
_last_eval_at: float = 0.0
_last_ram_alert_at: float = 0.0
_last_bat_alert_at: float = 0.0
_auto_managed_plan: str | None = None
_ALERT_COOLDOWN_SEC = 300.0
_EVAL_MIN_INTERVAL_SEC = 5.0


def get_config(config_path: Path | None = None) -> dict[str, Any]:
    target = Path(config_path) if config_path else CONFIG_PATH
    cfg = dict(DEFAULT_CONFIG)
    if target.exists():
        try:
            loaded = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cfg["fal_alerts_enabled"] = bool(loaded.get("fal_alerts_enabled", True))
                cfg["auto_power_enabled"] = bool(loaded.get("auto_power_enabled", False))
                cfg["ram_threshold"] = max(60, min(98, int(loaded.get("ram_threshold", 85))))
                cfg["battery_low_threshold"] = max(10, min(40, int(loaded.get("battery_low_threshold", 20))))
        except (OSError, ValueError, TypeError):
            pass
    return {"ok": True, "config": cfg, "auto_managed_plan": _auto_managed_plan}


def update_config(patch: dict[str, Any], config_path: Path | None = None) -> dict[str, Any]:
    if not isinstance(patch, dict):
        return {"ok": False, "error": "Invalid config payload"}
    target = Path(config_path) if config_path else CONFIG_PATH
    cfg = get_config(target)["config"]
    if "fal_alerts_enabled" in patch:
        cfg["fal_alerts_enabled"] = bool(patch["fal_alerts_enabled"])
    if "auto_power_enabled" in patch:
        cfg["auto_power_enabled"] = bool(patch["auto_power_enabled"])
    if "ram_threshold" in patch:
        cfg["ram_threshold"] = max(60, min(98, int(patch["ram_threshold"])))
    if "battery_low_threshold" in patch:
        cfg["battery_low_threshold"] = max(10, min(40, int(patch["battery_low_threshold"])))

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    os.replace(tmp, target)
    return {"ok": True, "config": cfg}


def notify_fal(title: str, message: str, duration: float = 4.0) -> dict[str, Any]:
    """Convenience helper to push a notification banner to FAL Dynamic Island."""
    return ecosystem.send_fal_action(
        "notify",
        {"title": title, "message": message, "duration": duration},
    )


def evaluate(
    telemetry_data: dict[str, Any],
    *,
    config_path: Path | None = None,
    notify_fn=None,
    gaming_fn=None,
    set_plan_fn=None,
    now_fn=time.monotonic,
) -> dict[str, Any]:
    """Evaluate telemetry against Smart Alert and Auto-Power rules (rate-limited)."""
    global _last_eval_at, _last_ram_alert_at, _last_bat_alert_at, _auto_managed_plan

    now = float(now_fn())
    with _lock:
        if now - _last_eval_at < _EVAL_MIN_INTERVAL_SEC:
            return {"ok": True, "skipped": True}
        _last_eval_at = now

    cfg = get_config(config_path)["config"]
    notifier = notify_fn or notify_fal
    game_probe = gaming_fn or telemetry.get_gaming_status
    plan_setter = set_plan_fn or telemetry.set_power_plan

    events: list[str] = []
    ram_pct = float((telemetry_data.get("ram") or {}).get("percent") or 0.0)
    bat = telemetry_data.get("battery") or {}
    bat_present = bool(bat.get("present"))
    bat_pct = float(bat.get("percent") or 100.0)
    bat_plugged = bat.get("plugged")

    # 1. Smart Alerts -> FAL Notch
    if cfg.get("fal_alerts_enabled"):
        if ram_pct >= cfg["ram_threshold"] and (now - _last_ram_alert_at) >= _ALERT_COOLDOWN_SEC:
            _last_ram_alert_at = now
            notifier("EV Desk", f"RAM tinggi ({ram_pct:.0f}%). Pertimbangkan Clean RAM.", 4.5)
            events.append("fal_ram_alert")

        if bat_present and bat_plugged is False and bat_pct <= cfg["battery_low_threshold"]:
            if (now - _last_bat_alert_at) >= _ALERT_COOLDOWN_SEC:
                _last_bat_alert_at = now
                notifier("EV Desk", f"Baterai rendah ({bat_pct:.0f}%). Colokkan charger.", 4.5)
                events.append("fal_battery_alert")

    # 2. Auto-Power & Game Trigger
    if cfg.get("auto_power_enabled"):
        current_plan = ((telemetry_data.get("power_plan") or {}).get("key") or "balanced").lower()
        desired_plan: str | None = None

        if bat_present and bat_plugged is False and bat_pct <= cfg["battery_low_threshold"]:
            desired_plan = "power_saver"
        else:
            try:
                g_status = game_probe() or {}
                game_active = bool(g_status.get("active_games"))
            except Exception:
                game_active = False

            if game_active:
                desired_plan = "high_performance"
            elif _auto_managed_plan in ("high_performance", "power_saver"):
                desired_plan = "balanced"

        if desired_plan and desired_plan != current_plan:
            res = plan_setter(desired_plan)
            if isinstance(res, dict) and res.get("ok"):
                _auto_managed_plan = desired_plan if desired_plan != "balanced" else None
                events.append(f"auto_plan:{desired_plan}")
                if cfg.get("fal_alerts_enabled"):
                    notifier("Auto Power", f"Mode daya -> {desired_plan.replace('_', ' ').title()}", 3.0)

    return {"ok": True, "events": events, "auto_managed_plan": _auto_managed_plan}
