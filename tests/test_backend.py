"""Comprehensive unit tests for the EV Desk Python backend."""

from __future__ import annotations

from datetime import datetime, timedelta
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import threading
import time
import unittest
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from assets import ev_icon  # noqa: E402
from backend import ecosystem, ev_chat, guardian_bridge, logs_aggregator, telemetry  # noqa: E402
from backend.server import create_server  # noqa: E402


class TestServerSecurityAndRoutes(unittest.TestCase):
    """Verify localhost binding, token auth, Origin checks, CSP meta injection, and path traversal guard."""

    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.web_dir = Path(self.tmpdir.name) / "web"
        self.assets_dir = Path(self.tmpdir.name) / "assets"
        self.web_dir.mkdir(parents=True, exist_ok=True)
        self.assets_dir.mkdir(parents=True, exist_ok=True)

        (self.web_dir / "app.js").write_text("console.log('ev-desk');", encoding="utf-8")
        ev_icon.ensure_icons(self.assets_dir)

        self.server = create_server(
            port=0,
            session_token="test-secret-token-123",
            web_dir=self.web_dir,
            assets_dir=self.assets_dir,
        )
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmpdir.cleanup()

    def _request(
        self,
        method: str,
        path: str,
        headers: dict[str, str] | None = None,
        body: dict | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        req_headers = dict(headers or {})
        raw_body = None
        if body is not None:
            raw_body = json.dumps(body).encode("utf-8")
            req_headers["Content-Type"] = "application/json"
        conn.request(method, path, body=raw_body, headers=req_headers)
        resp = conn.getresponse()
        data = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        conn.close()
        return resp.status, resp_headers, data

    def test_api_requires_valid_token(self) -> None:
        for method, path in [
            ("GET", "/api/telemetry"),
            ("GET", "/api/guardian/status"),
            ("POST", "/api/guardian/boost"),
            ("POST", "/api/ecosystem/control"),
        ]:
            status, _, data = self._request(method, path)
            self.assertEqual(status, 401, f"Expected 401 for {method} {path}")
            self.assertFalse(json.loads(data.decode())["ok"])

        status, _, _ = self._request(
            "GET",
            "/api/health",
            headers={"X-EV-Token": "wrong-token"},
        )
        self.assertEqual(status, 401)

    def test_origin_check_blocks_untrusted_origin(self) -> None:
        status, _, _ = self._request(
            "GET",
            "/api/health",
            headers={
                "X-EV-Token": "test-secret-token-123",
                "Origin": "http://evil.example:9999",
            },
        )
        self.assertEqual(status, 403)

        status, _, data = self._request(
            "GET",
            "/api/health",
            headers={
                "X-EV-Token": "test-secret-token-123",
                "Origin": f"http://127.0.0.1:{self.port}",
            },
        )
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(data.decode())["ok"])

    def test_html_routes_require_token_and_return_404_when_web_missing(self) -> None:
        status, _, _ = self._request("GET", "/")
        self.assertEqual(status, 401)

        status, _, _ = self._request("GET", "/jarvis-hud?token=invalid")
        self.assertEqual(status, 401)

        # Authenticated request when web/index.html is absent returns 404 JSON cleanly
        status, _, data = self._request("GET", "/?token=test-secret-token-123")
        self.assertEqual(status, 404)
        self.assertIn("not found", json.loads(data.decode())["error"].lower())

    def test_authenticated_html_injects_meta_token_with_strict_csp(self) -> None:
        (self.web_dir / "index.html").write_text(
            "<!doctype html><html><head><title>EV Desk</title></head><body>Hi</body></html>",
            encoding="utf-8",
        )
        status, headers, data = self._request("GET", "/?token=test-secret-token-123")
        self.assertEqual(status, 200)
        html_body = data.decode("utf-8")
        self.assertIn('<meta name="ev-token" content="test-secret-token-123">', html_body)
        self.assertNotIn("<script>window", html_body)
        csp = headers.get("content-security-policy", "")
        self.assertIn("script-src 'self'", csp)
        self.assertNotIn("'unsafe-inline'", csp.split("script-src")[1].split(";")[0])

    def test_path_traversal_is_blocked(self) -> None:
        for bad_path in [
            "/../../app.py",
            "/%2e%2e/app.py",
            "/..%2f..%2fWindows/win.ini",
            "/assets/%2e%2e/app.py",
            "/..\\app.py",
        ]:
            status, _, _ = self._request("GET", bad_path)
            self.assertEqual(status, 403, f"Expected 403 for traversal {bad_path}")

        status, headers, data = self._request("GET", "/app.js")
        self.assertEqual(status, 200)
        self.assertIn("javascript", headers.get("content-type", ""))
        self.assertIn(b"ev-desk", data)

    def test_gaming_mode_status_and_control(self) -> None:
        status, _, data = self._request("GET", "/api/gaming/status", headers={"X-EV-Token": "test-secret-token-123"})
        self.assertEqual(status, 200)
        parsed = json.loads(data.decode("utf-8"))
        self.assertTrue(parsed["ok"])
        self.assertIn("gaming_mode", parsed)

        status, _, data = self._request(
            "POST",
            "/api/gaming/control",
            headers={"X-EV-Token": "test-secret-token-123"},
            body={"action": "activate"},
        )
        self.assertEqual(status, 200)
        parsed = json.loads(data.decode("utf-8"))
        self.assertTrue(parsed["ok"])
        self.assertTrue(parsed["gaming_mode"])

        # Always restore to deactivate to keep system on Balanced scheme
        status, _, data = self._request(
            "POST",
            "/api/gaming/control",
            headers={"X-EV-Token": "test-secret-token-123"},
            body={"action": "deactivate"},
        )
        self.assertEqual(status, 200)


class TestGuardianBridge(unittest.TestCase):
    """Verify No-Delete Zones, 15-min age guard, 2000-file cap, and Smart Boost dry-run."""

    def test_no_delete_zones_cover_all_protected_paths(self) -> None:
        blocked_samples = [
            r"C:\Users\Faari\Documents\PROJECT CODING\app.py",
            r"C:\Users\Faari\Documents\SYSTEM JF\JARVIS\asisstant.py",
            r"C:\Users\Faari\Pictures\Foto Pribadi & Wisuda\img.jpg",
            r"C:\Users\Faari\Documents\KONAMI\save.bin",
            r"C:\Users\Faari\Documents\Electronic Arts\save.dat",
            r"C:\Users\Faari\Documents\Spider-Man\slot1.sav",
            r"C:\Users\Faari\Documents\CPY_SAVES\data.bin",
            r"C:\Users\Faari\Documents\My Games\game.cfg",
            r"D:\GAMES\Roughtale\data.pak",
            r"C:\Games\Test\save.dat",
            r"C:\Users\Faari\Documents\tugas tugas\essay.docx",
            r"C:\Users\Faari\Temp\.env",
            r"C:\Users\Faari\Temp\.env.local",
            r"C:\Users\Faari\.ssh\id_rsa",
            r"C:\Users\Faari\Temp\id_ed25519",
        ]
        for sample in blocked_samples:
            self.assertIsNotNone(
                guardian_bridge.matches_no_delete_zone(sample),
                f"Expected No-Delete Zone match for: {sample}",
            )

    def test_clean_safe_temp_respects_zones_age_and_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            now = 2_000_000.0

            old_safe = temp_root / "old_cache.tmp"
            old_safe.write_text("stale", encoding="utf-8")
            os.utime(old_safe, (now - 3600, now - 3600))

            recent_safe = temp_root / "fresh_cache.tmp"
            recent_safe.write_text("fresh", encoding="utf-8")
            os.utime(recent_safe, (now - 120, now - 120))

            env_file = temp_root / ".env"
            env_file.write_text("SECRET=1", encoding="utf-8")
            os.utime(env_file, (now - 3600, now - 3600))

            protected_dir = temp_root / "SYSTEM JF"
            protected_dir.mkdir()
            protected_file = protected_dir / "important.txt"
            protected_file.write_text("keep", encoding="utf-8")
            os.utime(protected_file, (now - 3600, now - 3600))

            # Dry run deletes nothing
            dry_res = guardian_bridge.clean_safe_temp(
                dry_run=True,
                temp_dir=temp_root,
                now_epoch=now,
            )
            self.assertFalse(dry_res["aborted"])
            self.assertEqual(dry_res["eligible_count"], 1)
            self.assertEqual(dry_res["deleted_count"], 0)
            self.assertGreaterEqual(dry_res["blocked_count"], 2)
            self.assertEqual(dry_res["skipped_recent"], 1)
            self.assertTrue(old_safe.exists())

            # Real run deletes only old_safe
            real_res = guardian_bridge.clean_safe_temp(
                dry_run=False,
                temp_dir=temp_root,
                now_epoch=now,
            )
            self.assertFalse(real_res["aborted"])
            self.assertEqual(real_res["deleted_count"], 1)
            self.assertFalse(old_safe.exists())
            self.assertTrue(recent_safe.exists())
            self.assertTrue(env_file.exists())
            self.assertTrue(protected_file.exists())

    def test_clean_safe_temp_aborts_above_file_limit(self) -> None:
        self.assertEqual(guardian_bridge.TEMP_MAX_FILES_LIMIT, 2000)
        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            now = 2_000_000.0
            for idx in range(6):
                p = temp_root / f"f_{idx}.tmp"
                p.write_text("x", encoding="utf-8")
                os.utime(p, (now - 3600, now - 3600))

            res = guardian_bridge.clean_safe_temp(
                dry_run=False,
                max_files=5,
                temp_dir=temp_root,
                now_epoch=now,
            )
            self.assertTrue(res["aborted"])
            self.assertEqual(res["deleted_count"], 0)
            for idx in range(6):
                self.assertTrue((temp_root / f"f_{idx}.tmp").exists())

    def test_clean_safe_temp_aborts_if_temp_root_is_no_delete_zone(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_root = Path(tmp) / "PROJECT CODING"
            bad_root.mkdir()
            res = guardian_bridge.clean_safe_temp(dry_run=False, temp_dir=bad_root)
            self.assertTrue(res["aborted"])
            self.assertIn("No-Delete Zone", res["reason"])

    def test_smart_boost_dry_run_and_guardian_status(self) -> None:
        res = guardian_bridge.run_smart_boost(dry_run=True, clean_temp=False)
        self.assertTrue(res["ok"])
        self.assertTrue(res["dry_run"])
        self.assertIn("percent_before", res["ram"])
        self.assertIn("percent_after", res["ram"])
        self.assertGreater(res["ram"]["skipped_protected"], 0)

        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp)
            (gdir / "logs").mkdir()
            (gdir / "logs" / "guardian.log").write_text(
                "2026-11-28 08:00:00 [INFO] ev_system_guardian: RAM Governor trim (threshold_reached): 80.0% -> 72.0%\n",
                encoding="utf-8",
            )
            fake_procs = [
                SimpleNamespace(info={"pid": 4321, "name": "pythonw.exe", "cmdline": ["pythonw.exe", "guardian_daemon.pyw"]})
            ]
            status = guardian_bridge.get_guardian_status(
                guardian_dir=gdir,
                process_iter_fn=lambda _attrs: fake_procs,
            )
            self.assertTrue(status["running"])
            self.assertIn(4321, status["pids"])
            self.assertIn("RAM Governor trim", status["last_trim"] or "")


class TestJarvisStateParser(unittest.TestCase):
    """Verify Jarvis HUD state machine & log_jarvis.txt parsing."""

    def test_offline_overrides_log_tail(self) -> None:
        tail = "[Standby...] Menunggu panggilan suara 'JARVIS'..."
        parsed = logs_aggregator.parse_jarvis_log_state(tail, is_running=False)
        self.assertEqual(parsed["state"], "OFFLINE")

    def test_standby_state_and_diagnostics(self) -> None:
        tail = "\n".join([
            "[JARVISBridgeServer] Online on 127.0.0.1:19827",
            "[JARVIS Bridge] IPC Server and FAL Client successfully connected to FAL Notch.",
            "[JARVIS] Mic calibration complete. Energy threshold: 1021.4",
            "[JARVIS]: Good afternoon, Sir Faari. JARVIS online.",
            "[Standby...] Menunggu panggilan suara 'JARVIS'...",
        ])
        parsed = logs_aggregator.parse_jarvis_log_state(tail, is_running=True)
        self.assertEqual(parsed["state"], "STANDBY")
        self.assertTrue(parsed["mic_calibrated"])
        self.assertEqual(parsed["energy_threshold"], 1021.4)
        self.assertTrue(parsed["fal_connected"])
        self.assertEqual(parsed["last_spoken"], ["Good afternoon, Sir Faari. JARVIS online."])

    def test_listening_processing_and_speaking_states(self) -> None:
        listening_tail = "[JARVIS]: Yes Sir, I am listening."
        self.assertEqual(
            logs_aggregator.parse_jarvis_log_state(listening_tail, is_running=True)["state"],
            "LISTENING",
        )

        processing_tail = "\n".join([
            "[JARVIS]: Yes Sir, I am listening.",
            "> Terdengar: 'buka chrome'",
            "[DEBUG TEKS PERINTAH]: 'buka chrome'",
        ])
        proc_parsed = logs_aggregator.parse_jarvis_log_state(processing_tail, is_running=True)
        self.assertEqual(proc_parsed["state"], "PROCESSING")
        self.assertEqual(proc_parsed["last_heard"], "buka chrome")

        speaking_tail = "\n".join([
            "[DEBUG TEKS PERINTAH]: 'buka chrome'",
            "[JARVIS]: Opening Google Chrome, Sir.",
        ])
        self.assertEqual(
            logs_aggregator.parse_jarvis_log_state(speaking_tail, is_running=True)["state"],
            "SPEAKING",
        )

    def test_get_jarvis_hud_state_with_file_and_mock_process(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "log_jarvis.txt"
            log_path.write_text(
                "[JARVIS] Mic calibration complete. Energy threshold: 600.0\n"
                "[Standby...] Menunggu panggilan suara 'JARVIS'...\n",
                encoding="utf-8",
            )
            fake_procs = [
                SimpleNamespace(info={"pid": 9999, "name": "pythonw.exe", "cmdline": ["pythonw.exe", r"C:\...\asisstant.py"]}),
            ]
            hud = logs_aggregator.get_jarvis_hud_state(
                log_path=log_path,
                process_iter_fn=lambda _attrs: fake_procs,
            )
            self.assertEqual(hud["state"], "STANDBY")
            self.assertTrue(hud["running"])
            self.assertEqual(hud["pids"], [9999])


class TestLogsAggregator(unittest.TestCase):
    """Verify yesterday/today/all window filtering, event parsing, and safe project scan."""

    def test_range_filtering_yesterday_today_all(self) -> None:
        now = datetime(2026, 11, 28, 14, 30, 0).astimezone()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            g_log = root / "guardian.log"
            g_log.write_text(
                "\n".join([
                    "2026-11-26 22:00:00 [INFO] ev_system_guardian: Two days ago event",
                    "2026-11-27 15:00:00 [INFO] ev_system_guardian: Yesterday event",
                    "2026-11-28 09:00:00 [INFO] ev_system_guardian: Today event",
                ]),
                encoding="utf-8",
            )

            proj_dir = root / "proj"
            proj_dir.mkdir()
            safe_file = proj_dir / "main.py"
            safe_file.write_text("print('ok')", encoding="utf-8")
            yesterday_ts = (now - timedelta(days=1)).timestamp()
            os.utime(safe_file, (yesterday_ts, yesterday_ts))

            # Ignored directories and secret files must never appear
            nm_dir = proj_dir / "node_modules"
            nm_dir.mkdir()
            (nm_dir / "pkg.js").write_text("x", encoding="utf-8")
            (proj_dir / ".env").write_text("API=secret", encoding="utf-8")

            res_yesterday = logs_aggregator.aggregate_logs(
                filter_range="yesterday",
                now=now,
                guardian_log_path=g_log,
                jarvis_log_path=root / "missing_jarvis.txt",
                project_roots=[proj_dir],
                include_windows_events=False,
            )
            details_y = [e["detail"] for e in res_yesterday["events"]]
            self.assertIn("Yesterday event", details_y)
            self.assertNotIn("Today event", details_y)
            self.assertNotIn("Two days ago event", details_y)
            self.assertTrue(any("main.py" in d for d in details_y))
            self.assertFalse(any(".env" in d or "pkg.js" in d for d in details_y))

            res_today = logs_aggregator.aggregate_logs(
                filter_range="today",
                now=now,
                guardian_log_path=g_log,
                jarvis_log_path=root / "missing_jarvis.txt",
                project_roots=[proj_dir],
                include_windows_events=False,
            )
            details_t = [e["detail"] for e in res_today["events"]]
            self.assertIn("Today event", details_t)
            self.assertNotIn("Yesterday event", details_t)

            res_all = logs_aggregator.aggregate_logs(
                filter_range="all",
                now=now,
                guardian_log_path=g_log,
                jarvis_log_path=root / "missing_jarvis.txt",
                project_roots=[proj_dir],
                include_windows_events=False,
            )
            details_a = [e["detail"] for e in res_all["events"]]
            self.assertIn("Today event", details_a)
            self.assertIn("Yesterday event", details_a)
            self.assertNotIn("Two days ago event", details_a)

    def test_fetch_windows_events_parses_json_and_handles_failure(self) -> None:
        now = datetime(2026, 11, 28, 12, 0, 0).astimezone()
        start_dt, end_dt, rng = logs_aggregator.get_time_window("all", now=now)

        fake_json = json.dumps([
            {
                "TimeCreated": "2026-11-28T08:15:00+07:00",
                "Id": 1,
                "LevelDisplayName": "Information",
                "ProviderName": "Microsoft-Windows-Power-Troubleshooter",
                "LogName": "System",
                "Message": "The system has returned from a low power state.",
            },
            {
                "TimeCreated": "2026-11-27T20:00:00+07:00",
                "Id": 1000,
                "LevelDisplayName": "Error",
                "ProviderName": "Application Error",
                "LogName": "Application",
                "Message": "Faulting application sample",
            },
        ])
        events, warnings = logs_aggregator.fetch_windows_events(
            start_dt,
            end_dt,
            filter_range=rng,
            run_fn=lambda *_a, **_kw: subprocess.CompletedProcess([], 0, stdout=fake_json, stderr=""),
        )
        self.assertEqual(warnings, [])
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["source"], "windows_event")

        events_err, warnings_err = logs_aggregator.fetch_windows_events(
            start_dt,
            end_dt,
            filter_range=rng,
            run_fn=lambda *_a, **_kw: subprocess.CompletedProcess([], 1, stdout="", stderr="denied"),
        )
        self.assertEqual(events_err, [])
        self.assertEqual(len(warnings_err), 1)


class TestModulesAndAssets(unittest.TestCase):
    """Verify telemetry null handling, UDP command IPC, ev_chat fallback, and icon output."""

    def test_battery_absent_returns_explicit_null_and_reason(self) -> None:
        bat = telemetry.get_battery_metrics(sensors_battery_fn=lambda: None)
        self.assertFalse(bat["present"])
        self.assertIsNone(bat["percent"])
        self.assertIsNone(bat["secs_left"])
        self.assertIsNotNone(bat["reason"])

    def test_power_plan_parse_and_validation(self) -> None:
        bad = telemetry.set_power_plan("turbo_nuclear")
        self.assertFalse(bad["ok"])

        sample = "Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Balanced)"
        plan = telemetry.get_power_plan(
            run_fn=lambda *_a, **_kw: subprocess.CompletedProcess([], 0, stdout=sample, stderr="")
        )
        self.assertTrue(plan["available"])
        self.assertEqual(plan["key"], "balanced")

    def test_send_jarvis_command_udp(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("127.0.0.1", 0))
        sock.settimeout(2.0)
        try:
            port = sock.getsockname()[1]
            res = ecosystem.send_jarvis_command("text_prompt", "cek sistem", host="127.0.0.1", port=port)
            self.assertTrue(res["ok"])
            data, _ = sock.recvfrom(4096)
            payload = json.loads(data.decode("utf-8"))
            self.assertEqual(payload, {"command": "text_prompt", "prompt": "cek sistem"})
        finally:
            sock.close()

        empty_prompt = ecosystem.send_jarvis_command("text_prompt", "")
        self.assertFalse(empty_prompt["ok"])

    @mock.patch("backend.ev_chat._resolve_from_registry", return_value="")
    def test_ev_chat_without_key_returns_structured_offline_reply(self, mock_reg: Any) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            res = ev_chat.chat_with_ev("Halo EV")
            self.assertFalse(res["configured"])
            self.assertIn("Faari", res["reply"])

    def test_ev_chat_model_fallback(self) -> None:
        calls = []

        class MockModelRunner:
            def generate_content(self, model: str, contents: Any, config: Any) -> Any:
                calls.append(model)
                if model == ev_chat.DEFAULT_MODEL:
                    raise RuntimeError("404 model deprecated")
                return SimpleNamespace(text="Halo Faari, fallback sukses!")

        class MockClient:
            def __init__(self) -> None:
                self.models = MockModelRunner()

        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "dummy-key"}):
            res = ev_chat.chat_with_ev("test fallback", client_factory=lambda _: MockClient())
            self.assertTrue(res["ok"])
            self.assertEqual(res["model"], ev_chat.FALLBACK_MODELS[0])
            self.assertIn("Faari", res["reply"])
            self.assertIn(ev_chat.DEFAULT_MODEL, calls)
            self.assertIn(ev_chat.FALLBACK_MODELS[0], calls)

    def test_ev_icon_generates_png_and_ico(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            png, ico = ev_icon.ensure_icons(Path(tmp))
            self.assertTrue(png.exists())
            self.assertTrue(ico.exists())
            self.assertGreater(png.stat().st_size, 500)
            self.assertGreater(ico.stat().st_size, 500)

    def test_external_devices_detection(self) -> None:
        from collections import namedtuple
        Part = namedtuple("Partition", ["device", "mountpoint", "fstype", "opts"])
        Usage = namedtuple("Usage", ["total", "used", "free", "percent"])

        mock_parts = [
            Part("C:\\", "C:\\", "NTFS", "rw,fixed"),
            Part("E:\\", "E:\\", "FAT32", "rw,removable"),
            Part("F:\\", "F:\\", "NTFS", "rw,fixed"),
        ]
        def mock_usage(path: str) -> Any:
            if path == "E:\\":
                return Usage(64 * 1024**3, 14 * 1024**3, 50 * 1024**3, 21.8)
            if path == "F:\\":
                return Usage(1000 * 1024**3, 400 * 1024**3, 600 * 1024**3, 40.0)
            return Usage(500 * 1024**3, 200 * 1024**3, 300 * 1024**3, 40.0)

        devices = telemetry.get_external_devices(
            partitions_fn=lambda all=True: mock_parts,
            disk_usage_fn=mock_usage,
            wpd_fn=lambda: [],
        )
        self.assertEqual(len(devices), 2)
        flash = next(d for d in devices if d["mountpoint"] == "E:\\")
        ssd = next(d for d in devices if d["mountpoint"] == "F:\\")
        self.assertEqual(flash["kind"], "Flashdisk / USB Drive")
        self.assertEqual(ssd["kind"], "External SSD")
        self.assertEqual(flash["total_gb"], 64.0)
        self.assertEqual(ssd["total_gb"], 1000.0)

    def test_disk_cleaner_scan_and_clean_safety(self) -> None:
        from backend import disk_cleaner
        scan = disk_cleaner.scan_all_categories()
        self.assertTrue(scan["ok"])
        self.assertIn("categories", scan)
        self.assertIsInstance(scan["categories"], list)
        self.assertGreater(len(scan["categories"]), 3)

        # Check safety on execution with invalid input
        bad = disk_cleaner.execute_category_clean("not_a_list")  # type: ignore
        self.assertFalse(bad["ok"])

        # Check clean on empty / dummy list
        clean_res = disk_cleaner.execute_category_clean([])
        self.assertTrue(clean_res["ok"])
        self.assertEqual(clean_res["deleted_count"], 0)

    def test_fimy_disambiguation_never_matches_ev_desk(self) -> None:
        from backend.ecosystem import _match_service_process

        # 1. EV Desk main window via electron.exe must NEVER match FIMY
        ev_cmd1 = [
            r"C:\Users\Faari\Documents\SYSTEM JF\macos-finder\node_modules\electron\dist\electron.exe",
            r"C:\Users\Faari\Documents\EV Desk\electron_app.js",
            "http://127.0.0.1:19840/",
        ]
        self.assertFalse(_match_service_process("fimy", "electron.exe", ev_cmd1))

        # 2. EV Desk main window via branded EV Desk.exe must NEVER match FIMY
        ev_cmd2 = [
            r"C:\Users\Faari\Documents\SYSTEM JF\macos-finder\node_modules\electron\dist\EV Desk.exe",
            r"C:\Users\Faari\Documents\EV Desk\electron_app.js",
            "http://127.0.0.1:19840/",
        ]
        self.assertFalse(_match_service_process("fimy", "EV Desk.exe", ev_cmd2))

        # 3. EV Desk renderer child process must NEVER match FIMY
        ev_cmd_renderer = [
            r"C:\Users\Faari\Documents\SYSTEM JF\macos-finder\node_modules\electron\dist\EV Desk.exe",
            "--type=renderer",
            r"--app-path=C:\Users\Faari\Documents\EV Desk",
        ]
        self.assertFalse(_match_service_process("fimy", "EV Desk.exe", ev_cmd_renderer))

        # 4. Genuine FIMY instance must be detected
        fimy_cmd = [
            r"C:\Users\Faari\Documents\SYSTEM JF\macos-finder\node_modules\electron\dist\electron.exe",
            r"C:\Users\Faari\Documents\SYSTEM JF\macos-finder",
            "--no-sandbox",
        ]
        self.assertTrue(_match_service_process("fimy", "electron.exe", fimy_cmd))

        # 5. FIMY standalone binary must be detected
        self.assertTrue(_match_service_process("fimy", "fimy.exe", ["fimy.exe"]))

    def test_fal_config_and_bridge_action(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config_fal.json"
            initial = ecosystem.get_fal_config(cfg_path)
            self.assertTrue(initial["ok"])
            self.assertTrue(initial["config"]["sfx_enabled"])

            updated = ecosystem.update_fal_config({"sfx_enabled": False, "eye_cycle_minutes": 30}, cfg_path)
            self.assertTrue(updated["ok"])
            self.assertFalse(updated["config"]["sfx_enabled"])
            self.assertEqual(updated["config"]["eye_cycle_minutes"], 30)

            reloaded = ecosystem.get_fal_config(cfg_path)
            self.assertFalse(reloaded["config"]["sfx_enabled"])

        bad_act = ecosystem.send_fal_action("invalid_cmd")
        self.assertFalse(bad_act["ok"])
        ok_act = ecosystem.send_fal_action("awaken_eyes", port=19999)
        self.assertTrue(ok_act["ok"])
        self.assertEqual(ok_act["payload"]["action"], "awaken_eyes")

    def test_running_apps_and_validation(self) -> None:
        apps_res = ecosystem.get_running_apps(limit=5)
        self.assertTrue(apps_res["ok"])
        self.assertIsInstance(apps_res["apps"], list)

        bad_act = ecosystem.control_running_app(12345, "kill_all")
        self.assertFalse(bad_act["ok"])
        bad_hwnd = ecosystem.control_running_app("not-an-int", "focus")
        self.assertFalse(bad_hwnd["ok"])

    def test_network_speed_and_smart_automation(self) -> None:
        from types import SimpleNamespace
        from backend import smart_automation

        s1 = telemetry.get_network_speed(net_io_fn=lambda: SimpleNamespace(bytes_recv=1000, bytes_sent=500))
        self.assertTrue(s1["ok"])
        s2 = telemetry.get_network_speed(net_io_fn=lambda: SimpleNamespace(bytes_recv=11240, bytes_sent=2548))
        self.assertTrue(s2["ok"])
        self.assertGreaterEqual(s2["down_kbps"], 0.0)

        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "smart.json"
            upd = smart_automation.update_config({"auto_power_enabled": True, "ram_threshold": 80}, cfg_path)
            self.assertTrue(upd["ok"])
            alerts = []
            plans = []
            res = smart_automation.evaluate(
                {"ram": {"percent": 92.0}, "battery": {"present": True, "percent": 15.0, "plugged": False}, "power_plan": {"key": "balanced"}},
                config_path=cfg_path,
                notify_fn=lambda t, m, d=3.0: alerts.append((t, m)),
                gaming_fn=lambda: {"active_games": []},
                set_plan_fn=lambda p: plans.append(p) or {"ok": True},
                now_fn=lambda: 999999.0,
            )
            self.assertTrue(res["ok"])
            self.assertIn("fal_ram_alert", res["events"])
            self.assertIn("fal_battery_alert", res["events"])
            self.assertEqual(plans, ["power_saver"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
