/* Borrow Mode — logika UI. Berdiri sendiri, tidak masuk ke IIFE app.js. */
(() => {
  "use strict";

  const POLL_ACTIVE_MS = 1500;
  const POLL_IDLE_MS = 6000;

  let timer = null;
  let lastStatus = null;
  let overlayFocusDone = false;

  const $ = (id) => document.getElementById(id);

  function authToken() {
    const meta = document.querySelector('meta[name="ev-token"]');
    return meta ? (meta.getAttribute("content") || "").trim() : "";
  }

  async function api(path, body) {
    const opts = { method: body === undefined ? "GET" : "POST", headers: {} };
    const token = authToken();
    if (token) opts.headers["X-EV-Token"] = token;
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(path, opts);
    let data = null;
    try {
      data = await res.json();
    } catch {
      data = { ok: false, error: `Respons non-JSON (HTTP ${res.status})` };
    }
    if (!res.ok) {
      const err = new Error(data.error || `HTTP ${res.status}`);
      err.data = data;
      throw err;
    }
    return data;
  }

  function fmtBytes(n) {
    const v = Number(n) || 0;
    if (v < 1024) return `${v} B`;
    if (v < 1024 * 1024) return `${(v / 1024).toFixed(1)} KB`;
    if (v < 1024 * 1024 * 1024) return `${(v / 1024 / 1024).toFixed(1)} MB`;
    return `${(v / 1024 / 1024 / 1024).toFixed(2)} GB`;
  }

  function setOverlay(on) {
    const el = $("borrow-lock");
    if (!el) return;
    el.classList.toggle("hidden", !on);
    if (on && !overlayFocusDone) {
      overlayFocusDone = true;
      setTimeout(() => $("borrow-unlock-pin")?.focus(), 150);
    }
    if (!on) overlayFocusDone = false;
  }

  function setBadge(el, text, tone) {
    if (!el) return;
    el.textContent = text;
    if (tone === "warn") {
      el.style.backgroundColor = "var(--status-warn-bg)";
      el.style.color = "var(--status-warn)";
    } else if (tone === "ok") {
      el.style.backgroundColor = "var(--accent-ev-soft)";
      el.style.color = "var(--accent-ev-text)";
    } else {
      el.style.backgroundColor = "var(--bg-well)";
      el.style.color = "var(--text-muted)";
    }
  }

  function showRecovery(code) {
    const card = $("borrow-recovery-card");
    const codeEl = $("borrow-recovery-code");
    const ack = $("borrow-recovery-ack");
    if (!card || !codeEl || !code) return;
    codeEl.textContent = code;
    card.classList.remove("hidden");
    if (ack) {
      ack.checked = false;
      ack.onchange = () => card.classList.toggle("hidden", ack.checked);
    }
  }

  function summarize(result) {
    if (!result) return "Selesai.";
    if (Array.isArray(result.moved)) {
      const skipped = Array.isArray(result.skipped) ? result.skipped.length : 0;
      return `Selesai. ${result.moved.length} file dipindah ke Recycle Bin` +
        (skipped ? `, ${skipped} dilewati (terkunci).` : ".");
    }
    if (Array.isArray(result.files)) {
      return `Selesai. ${result.files.length} file dipulihkan ke ${lastStatus?.vault?.folder || "brankas"}.`;
    }
    return "Selesai.";
  }

  function renderJob(job) {
    const wrap = $("borrow-vault-progress");
    const bar = $("borrow-vault-bar");
    const stage = $("borrow-vault-stage");
    const cancelBtn = $("btn-vault-cancel");
    if (!wrap || !bar || !stage) return;
    if (!job) return;

    if (job.running) {
      wrap.classList.remove("hidden");
      cancelBtn?.classList.remove("hidden");
      const pct = job.total > 0 ? Math.min(100, Math.round((job.done / job.total) * 100)) : 0;
      bar.style.width = `${pct}%`;
      stage.textContent = `${job.stage} — ${pct}%`;
      return;
    }

    cancelBtn?.classList.add("hidden");
    if (job.error) {
      wrap.classList.remove("hidden");
      bar.style.width = "100%";
      stage.textContent = `Gagal: ${job.error}`;
      return;
    }
    if (job.stage === "selesai" && job.result) {
      wrap.classList.remove("hidden");
      bar.style.width = "100%";
      stage.textContent = summarize(job.result);
    }
  }

  function renderEvents(guard, summary) {
    const box = $("borrow-events");
    const meta = $("borrow-guard-meta");
    if (meta && guard) {
      meta.textContent = `jendela ditutup ${guard.windows_closed} · proses dibunuh ${guard.processes_killed.length}`;
    } else if (meta && summary) {
      meta.textContent = `sesi terakhir: jendela ${summary.windows_closed || 0} · diblokir ${(summary.processes_killed || []).length}`;
    }
    if (!box) return;
    const events = guard && Array.isArray(guard.events) ? guard.events : [];
    if (events.length) {
      box.textContent = events.slice(-40).join("\n");
      box.scrollTop = box.scrollHeight;
      return;
    }
    if (summary) {
      const lines = [
        `[Sesi Terakhir] Durasi: ${summary.duration_sec || 0}d | Jendela ditutup: ${summary.windows_closed || 0} | Diblokir: ${(summary.processes_killed || []).length}`,
      ];
      if (Array.isArray(summary.events) && summary.events.length) {
        lines.push(...summary.events.slice(-25));
      }
      box.textContent = lines.join("\n");
      return;
    }
    box.textContent = "Tidak ada aktivitas.";
  }

  function render(status) {
    lastStatus = status;
    const on = !!status.mode_on;

    setOverlay(on);

    setBadge($("badge-borrow-nav"), on ? "ON" : "OFF", on ? "warn" : null);
    setBadge($("borrow-status-badge"), on ? "MODE AKTIF" : "SIAP", on ? "warn" : "ok");
    setBadge($("borrow-mode-pill"), on ? "AKTIF" : "OFF", on ? "warn" : null);

    const setup = $("borrow-pin-setup");
    if (setup) setup.classList.toggle("hidden", !!status.pin_configured);

    const enableBtn = $("btn-borrow-enable");
    const hint = $("borrow-enable-hint");
    if (enableBtn) {
      enableBtn.disabled = on;
      enableBtn.style.opacity = on ? "0.5" : "1";
    }
    if (hint) {
      if (on) hint.textContent = "Matikan lewat layar kunci dengan PIN.";
      else if (status.lockout?.locked) {
        hint.textContent = `Terkunci ${Math.ceil(status.lockout.retry_after)} detik.`;
      } else hint.textContent = "";
    }

    const vault = status.vault || {};
    const pathEl = $("borrow-vault-path");
    if (pathEl) pathEl.textContent = vault.folder || "";
    const metaEl = $("borrow-vault-meta");
    if (metaEl) {
      metaEl.textContent = vault.archive_exists
        ? `Terkunci — arsip ${fmtBytes(vault.archive_size)}`
        : `Terbuka — ${fmtBytes(vault.folder_size)} di folder`;
    }
    setBadge($("borrow-vault-pill"), vault.archive_exists ? "TERKUNCI" : "TERBUKA",
      vault.archive_exists ? "ok" : null);

    renderJob(status.job);
    renderEvents(status.guard, status.last_session_summary);

    const timerEl = $("borrow-lock-timer");
    if (timerEl) {
      if (on && typeof status.remaining_seconds === "number") {
        const mins = Math.floor(status.remaining_seconds / 60);
        const secs = status.remaining_seconds % 60;
        timerEl.textContent = status.time_expired
          ? "WAKTU HABIS"
          : `Sisa ${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
        timerEl.style.display = "inline-block";
      } else {
        timerEl.style.display = "none";
      }
    }

    if (status.last_recovery_code) {
      showRecovery(status.last_recovery_code);
    }

    // Tombol aplikasi: nonaktifkan yang tidak terpasang.
    const apps = status.apps || {};
    document.querySelectorAll("[data-borrow-app]").forEach((btn) => {
      const key = btn.getAttribute("data-borrow-app");
      btn.disabled = apps[key] === false;
    });
  }

  async function refresh() {
    try {
      const status = await api("/api/borrow/status");
      render(status);
    } catch {
      // Backend sedang mati/restart: overlay dibiarkan apa adanya.
    }
    schedule();
  }

  function schedule() {
    clearTimeout(timer);
    const delay = lastStatus && lastStatus.mode_on ? POLL_ACTIVE_MS : POLL_IDLE_MS;
    timer = setTimeout(refresh, delay);
  }

  // ------------------------------------------------------------------ actions

  async function enableMode() {
    const hint = $("borrow-enable-hint");
    const pin1 = $("borrow-new-pin");
    const pin2 = $("borrow-new-pin2");
    const durSel = $("borrow-duration-select");
    const body = {};
    const durVal = parseInt(durSel?.value || "0", 10);
    if (Number.isFinite(durVal) && durVal > 0) {
      body.duration_minutes = durVal;
    }

    if (lastStatus && !lastStatus.pin_configured) {
      const a = (pin1?.value || "").trim();
      const b = (pin2?.value || "").trim();
      if (!/^\d{4,12}$/.test(a)) {
        if (hint) hint.textContent = "PIN harus 4-12 digit angka.";
        return;
      }
      if (a !== b) {
        if (hint) hint.textContent = "PIN dan ulangannya tidak sama.";
        return;
      }
      body.pin = a;
    }

    try {
      const res = await api("/api/borrow/enable", body);
      if (pin1) pin1.value = "";
      if (pin2) pin2.value = "";
      if (res.recovery_code) showRecovery(res.recovery_code);
      if (hint) hint.textContent = "";
      render(res.status || (await api("/api/borrow/status")));
    } catch (err) {
      if (hint) hint.textContent = err.message;
      schedule();
    }
  }

  async function unlockMode() {
    const input = $("borrow-unlock-pin");
    const msg = $("borrow-unlock-msg");
    const pin = (input?.value || "").trim();
    if (!pin) {
      if (msg) { msg.textContent = "Masukkan PIN."; msg.className = "borrow-msg err"; }
      return;
    }
    try {
      await api("/api/borrow/disable", { pin });
      if (input) input.value = "";
      if (msg) msg.textContent = "";
      setOverlay(false);
      render(await api("/api/borrow/status"));
    } catch (err) {
      if (msg) { msg.textContent = err.message; msg.className = "borrow-msg err"; }
      if (err.data?.retry_after) {
        if (msg) msg.textContent = `Terkunci. Coba lagi dalam ${Math.ceil(err.data.retry_after)} detik.`;
      }
    }
  }

  async function unlockWithRecovery() {
    const input = $("borrow-recovery-input");
    const msg = $("borrow-unlock-msg");
    const code = (input?.value || "").trim();
    if (!code) {
      if (msg) { msg.textContent = "Masukkan kode recovery."; msg.className = "borrow-msg err"; }
      return;
    }
    try {
      const res = await api("/api/borrow/recovery", { code });
      if (input) input.value = "";
      setOverlay(false);
      if (res.new_recovery_code) {
        const box = $("borrow-recovery-new");
        if (box) {
          box.classList.remove("hidden");
          box.textContent = `Kode baru: ${res.new_recovery_code} — catat sekarang.`;
        }
        showRecovery(res.new_recovery_code);
      }
      render(await api("/api/borrow/status"));
    } catch (err) {
      if (msg) { msg.textContent = err.message; msg.className = "borrow-msg err"; }
    }
  }

  async function launchApp(btn) {
    const app = btn.getAttribute("data-borrow-app");
    if (!app) return;
    btn.disabled = true;
    try {
      await api("/api/borrow/launch", { app });
    } catch (err) {
      const msg = $("borrow-unlock-msg");
      if (msg) { msg.textContent = err.message; msg.className = "borrow-msg err"; }
    } finally {
      setTimeout(() => { btn.disabled = false; }, 1200);
    }
  }

  async function vaultLock() {
    const pass = $("borrow-vault-pass");
    const stage = $("borrow-vault-stage");
    const password = pass?.value || "";
    try {
      await api("/api/borrow/vault/lock", { password });
      if (pass) pass.value = "";
      if (stage) stage.textContent = "Mulai mengunci...";
      schedule();
    } catch (err) {
      if (stage) stage.textContent = err.message;
    }
  }

  async function vaultUnlock() {
    const pass = $("borrow-vault-pass");
    const stage = $("borrow-vault-stage");
    const password = pass?.value || "";
    try {
      await api("/api/borrow/vault/unlock", { password });
      if (pass) pass.value = "";
      if (stage) stage.textContent = "Mulai membuka...";
      schedule();
    } catch (err) {
      if (stage) stage.textContent = err.message;
    }
  }

  async function vaultOpenFolder() {
    const stage = $("borrow-vault-stage");
    try {
      const res = await api("/api/borrow/vault/open", {});
      if (stage) stage.textContent = `Membuka folder: ${res.folder || lastStatus?.vault?.folder || ""}`;
    } catch (err) {
      if (stage) stage.textContent = err.message;
    }
  }

  // --------------------------------------------------------------------- init

  function bind() {
    $("btn-borrow-enable")?.addEventListener("click", enableMode);
    $("btn-borrow-unlock")?.addEventListener("click", unlockMode);
    $("borrow-unlock-pin")?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") unlockMode();
    });
    $("btn-borrow-recovery-toggle")?.addEventListener("click", () => {
      $("borrow-recovery-box")?.classList.toggle("hidden");
    });
    $("btn-borrow-recovery")?.addEventListener("click", unlockWithRecovery);
    $("borrow-recovery-input")?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") unlockWithRecovery();
    });
    document.querySelectorAll("[data-borrow-app]").forEach((btn) => {
      btn.addEventListener("click", () => launchApp(btn));
    });
    $("btn-vault-lock")?.addEventListener("click", vaultLock);
    $("btn-vault-unlock")?.addEventListener("click", vaultUnlock);
    $("btn-vault-open")?.addEventListener("click", vaultOpenFolder);
    $("btn-vault-cancel")?.addEventListener("click", async () => {
      try { await api("/api/borrow/vault/cancel", {}); } catch { /* ignore */ }
    });
    refresh();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bind, { once: true });
  } else {
    bind();
  }
})();
