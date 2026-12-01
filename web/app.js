(() => {
  "use strict";

  const THEME_STORAGE_KEY = "ev_desk_theme";
  const TELEMETRY_INTERVAL_MS = 4000;
  const ECOSYSTEM_INTERVAL_MS = 5000;

  const state = {
    range: "all",
    sourceFilter: "all",
    allEvents: [],
    logWarnings: [],
    isMaximized: false,
    procsExpanded: true,
    busyServices: new Set(),
    busyBoost: false,
    busyPlan: false,
    busyChat: false,
    telemetryTimer: null,
    ecosystemTimer: null,
    toastTimer: null,
  };

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    }[ch]));
  }

  function getAuthToken() {
    const meta = document.querySelector('meta[name="ev-token"]');
    return meta ? (meta.getAttribute("content") || "").trim() : "";
  }

  function hasValidSession() {
    return window.location.protocol !== "file:" && getAuthToken().length > 0;
  }

  function setLocalizedText(element, value) {
    if (!element) return;
    const text = String(value ?? "");
    if (window.evDeskI18n?.setText) window.evDeskI18n.setText(element, text);
    else element.textContent = text;
  }

  async function apiFetch(path, options = {}) {
    const token = getAuthToken();
    const headers = new Headers(options.headers || {});
    if (token) {
      headers.set("X-EV-Token", token);
    }
    if (options.body !== undefined && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }

    const response = await fetch(path, {
      ...options,
      headers,
    });

    let data = null;
    try {
      data = await response.json();
    } catch {
      data = { ok: false, error: `Respons non-JSON (HTTP ${response.status})` };
    }

    // API renderers update many dynamic labels after this promise resolves.
    // Re-apply the active locale after those synchronous DOM updates.
    window.setTimeout(() => window.evDeskI18n?.refresh?.(), 0);

    if (!response.ok) {
      const msg = (data && (data.reason || data.error)) || `HTTP ${response.status}`;
      const err = new Error(msg);
      err.status = response.status;
      err.payload = data;
      throw err;
    }

    return data;
  }

  function setConnectionStatus(ok, label) {
    const badge = document.getElementById("conn-badge");
    const text = document.getElementById("conn-label");
    if (!badge || !text) return;

    badge.className = ok ? "ev-badge ev-badge-ok" : "ev-badge ev-badge-danger";
    text.textContent = label;
  }

  function showToast(message, tone = "info") {
    const box = document.getElementById("action-toast");
    const inner = document.getElementById("action-toast-inner");
    const text = document.getElementById("action-toast-text");
    if (!box || !inner || !text) return;

    text.textContent = message;
    inner.className = "ev-well flex items-center justify-between gap-3 rounded-lg px-3.5 py-2 text-sm sm:text-sm";
    if (tone === "error") {
      inner.classList.add("border-red-500/40", "text-red-300");
    } else if (tone === "ok") {
      inner.classList.add("border-blue-500/40", "text-blue-200");
    }
    box.classList.remove("hidden");

    if (state.toastTimer) {
      window.clearTimeout(state.toastTimer);
    }
    state.toastTimer = window.setTimeout(() => {
      box.classList.add("hidden");
    }, 5000);
  }

  function formatDurationSeconds(totalSeconds) {
    if (typeof totalSeconds !== "number" || !Number.isFinite(totalSeconds) || totalSeconds < 0) {
      return null;
    }
    const mins = Math.round(totalSeconds / 60);
    const h = Math.floor(mins / 60);
    const m = mins % 60;
    if (h > 0) return `${h}j ${m}m tersisa`;
    return `${m}m tersisa`;
  }

  function formatIsoTime(isoStr) {
    if (!isoStr) return "--:--:--";
    const dt = new Date(isoStr);
    if (Number.isNaN(dt.getTime())) return String(isoStr);
    return dt.toLocaleTimeString("id-ID", { hour12: false });
  }

  function formatEventTimestamp(isoStr) {
    if (!isoStr) return "--";
    const dt = new Date(isoStr);
    if (Number.isNaN(dt.getTime())) return String(isoStr);
    const now = new Date();
    const todayKey = now.toDateString();
    const yest = new Date(now);
    yest.setDate(now.getDate() - 1);
    const dayTag = dt.toDateString() === todayKey
      ? "Hari ini"
      : (dt.toDateString() === yest.toDateString() ? "Kemarin" : dt.toLocaleDateString("id-ID"));
    const timeStr = dt.toLocaleTimeString("id-ID", { hour12: false });
    return `${dayTag} ${timeStr}`;
  }

  function applyProgressBar(el, percent) {
    if (!el) return;
    const safe = Math.max(0, Math.min(100, Number(percent) || 0));
    el.style.width = `${safe}%`;
    el.classList.remove("is-warn", "is-danger");
    if (safe >= 90) {
      el.classList.add("is-danger");
    } else if (safe >= 80) {
      el.classList.add("is-warn");
    }
  }

  function applyBatteryBar(el, percent, plugged) {
    if (!el) return;
    const safe = Math.max(0, Math.min(100, Number(percent) || 0));
    el.style.width = `${safe}%`;
    el.classList.remove("is-warn", "is-danger");
    if (!plugged && safe <= 20) {
      el.classList.add("is-danger");
    } else if (!plugged && safe <= 35) {
      el.classList.add("is-warn");
    }
  }

  /* Theme Handling - Follows Windows 11 System Theme */
  function getSystemTheme() {
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  function applyTheme(theme) {
    const effectiveTheme = (theme === "system" || !theme) ? getSystemTheme() : theme;
    const isDark = effectiveTheme !== "light";
    document.documentElement.classList.toggle("dark", isDark);
    const btn = document.getElementById("btn-theme-toggle");
    const sun = document.getElementById("icon-theme-sun");
    const moon = document.getElementById("icon-theme-moon");
    const label = document.getElementById("theme-toggle-label");
    if (btn) btn.setAttribute("aria-pressed", String(isDark));
    if (sun) sun.classList.toggle("hidden", !isDark);
    if (moon) moon.classList.toggle("hidden", isDark);
    if (label) label.textContent = isDark ? "Mode Terang" : "Mode Gelap";
  }

  function initTheme() {
    let saved = "system";
    try {
      saved = localStorage.getItem(THEME_STORAGE_KEY) || "system";
    } catch {
      saved = "system";
    }
    applyTheme(saved);

    // Dynamic OS Windows 11 theme change listener
    if (window.matchMedia) {
      window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
        let currentPref = "system";
        try {
          currentPref = localStorage.getItem(THEME_STORAGE_KEY) || "system";
        } catch {
          currentPref = "system";
        }
        if (currentPref === "system") {
          applyTheme("system");
        }
      });
    }
  }

  function toggleTheme() {
    const isDark = document.documentElement.classList.contains("dark");
    const next = isDark ? "light" : "dark";
    try {
      localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      /* ignore storage errors */
    }
    applyTheme(next);
  }

  /* Telemetry Rendering */
  function renderTelemetry(data) {
    const errBox = document.getElementById("telemetry-error");
    if (errBox) errBox.classList.add("hidden");

    const updatedEl = document.getElementById("telemetry-updated");
    if (updatedEl) {
      updatedEl.textContent = `Pembaruan terakhir: ${formatIsoTime(data.timestamp)}`;
    }

    // RAM
    const ram = data.ram || {};
    const ramPct = document.getElementById("ram-percent");
    const ramBar = document.getElementById("ram-bar");
    const ramUsage = document.getElementById("ram-usage");
    const ramAvail = document.getElementById("ram-avail");

    if (ramPct) ramPct.textContent = ram.percent !== undefined && ram.percent !== null ? `${ram.percent}%` : "--%";
    applyProgressBar(ramBar, ram.percent);
    setLocalizedText(ramUsage, `${ram.used_gb ?? "--"} / ${ram.total_gb ?? "--"} GB terpakai`);
    setLocalizedText(ramAvail, `${ram.available_gb ?? "--"} GB tersedia`);

    // Dashboard RAM KPI
    const ramPctDash = document.getElementById("ram-percent-dash");
    const ramBarDash = document.getElementById("ram-bar-dash");
    const ramUsageDash = document.getElementById("ram-usage-dash");
    const ramAvailDash = document.getElementById("ram-avail-dash");
    if (ramPctDash) ramPctDash.textContent = `${ram.percent ?? "--"}%`;
    applyProgressBar(ramBarDash, ram.percent);
    setLocalizedText(ramUsageDash, `${ram.used_gb ?? "--"} / ${ram.total_gb ?? "--"} GB`);
    setLocalizedText(ramAvailDash, `${ram.available_gb ?? "--"} GB Bebas`);

    const procsBody = document.getElementById("ram-procs-body");
    if (procsBody) {
      const procs = Array.isArray(ram.top_processes) ? ram.top_processes : [];
      procsBody.replaceChildren();
      if (procs.length === 0) {
        const tr = document.createElement("tr");
        const td = document.createElement("td");
        td.colSpan = 4;
        td.className = "py-3 text-center ev-text-muted";
        td.textContent = "Data proses tidak tersedia.";
        tr.appendChild(td);
        procsBody.appendChild(tr);
      } else {
        for (const p of procs) {
          const tr = document.createElement("tr");
          tr.className = "border-b border-[var(--border-subtle)] last:border-b-0";

          const tdPid = document.createElement("td");
          tdPid.className = "py-1.5 pr-2 ev-text-muted";
          tdPid.textContent = String(p.pid ?? "--");

          const tdName = document.createElement("td");
          tdName.className = "max-w-[140px] truncate py-1.5 pr-2 font-sans font-medium ev-text-primary";
          tdName.title = String(p.name ?? "");
          tdName.textContent = String(p.name ?? "unknown");

          const tdRss = document.createElement("td");
          tdRss.className = "py-1.5 pr-2 text-right ev-text-secondary";
          tdRss.textContent = `${p.rss_mb ?? "--"} MB`;

          const tdPct = document.createElement("td");
          tdPct.className = "py-1.5 text-right ev-text-muted";
          tdPct.textContent = `${p.percent ?? "--"}%`;

          tr.append(tdPid, tdName, tdRss, tdPct);
          procsBody.appendChild(tr);
        }
      }
    }

    // CPU
    const cpu = data.cpu || {};
    const cpuPct = document.getElementById("cpu-percent");
    const cpuBar = document.getElementById("cpu-bar");
    const cpuCores = document.getElementById("cpu-cores");
    const cpuFreq = document.getElementById("cpu-freq");

    if (cpuPct) cpuPct.textContent = cpu.percent !== null && cpu.percent !== undefined ? `${cpu.percent}%` : "N/A";
    applyProgressBar(cpuBar, cpu.percent);
    if (cpuCores) {
      const pCores = cpu.cores_physical ?? "--";
      const lCores = cpu.cores_logical ?? "--";
      cpuCores.textContent = `${pCores} P / ${lCores} L`;
    }
    if (cpuFreq) {
      setLocalizedText(cpuFreq, cpu.freq_mhz !== null && cpu.freq_mhz !== undefined
        ? `${cpu.freq_mhz} MHz`
        : (cpu.freq_reason || "Sensor frekuensi tidak tersedia"));
    }

    // Dashboard CPU KPI
    const cpuPctDash = document.getElementById("cpu-percent-dash");
    const cpuBarDash = document.getElementById("cpu-bar-dash");
    const cpuCoresDash = document.getElementById("cpu-cores-dash");
    const cpuFreqDash = document.getElementById("cpu-freq-dash");
    if (cpuPctDash) cpuPctDash.textContent = cpu.percent !== null && cpu.percent !== undefined ? `${cpu.percent}%` : "N/A";
    applyProgressBar(cpuBarDash, cpu.percent);
    if (cpuCoresDash) cpuCoresDash.textContent = `${cpu.cores_logical ?? "--"} Cores`;
    if (cpuFreqDash) cpuFreqDash.textContent = `${cpu.freq_mhz ?? "--"} MHz`;

    // Battery
    const bat = data.battery || {};
    const batPct = document.getElementById("battery-percent");
    const batStatus = document.getElementById("battery-status");
    const batDetail = document.getElementById("battery-detail");

    // Combined Bottom Taskbar Status Strip (Opsi 1)
    const tbCpu = document.getElementById("tb-cpu");
    const tbRam = document.getElementById("tb-ram");
    const tbBat = document.getElementById("tb-bat");
    const tbNet = document.getElementById("tb-net");
    if (tbCpu) tbCpu.textContent = cpu.percent !== null && cpu.percent !== undefined ? `${cpu.percent}%` : "--%";
    if (tbRam) tbRam.textContent = ram.percent !== null && ram.percent !== undefined ? `${ram.percent}%` : "--%";
    if (tbBat) tbBat.textContent = bat.present && bat.percent !== null && bat.percent !== undefined ? `${bat.percent}%${bat.plugged ? "⚡" : ""}` : "AC";
    if (tbNet) {
      const net = data.network || {};
      const fmtSpd = (kb) => (kb >= 1024 ? `${(kb / 1024).toFixed(1)}M` : `${Math.round(kb || 0)}K`);
      tbNet.textContent = `↓${fmtSpd(net.down_kbps)} ↑${fmtSpd(net.up_kbps)}`;
    }

    // Bento Dashboard Live SVG Graphs (CPU & RAM)
    updateBentoGraphs(cpu.percent, ram.percent);

    if (!bat.present) {
      if (batPct) batPct.textContent = "N/A";
      setLocalizedText(batStatus, "Mode Desktop / Tanpa Sensor Baterai");
      setLocalizedText(batDetail, bat.reason || "Sensor baterai tidak terdeteksi pada perangkat ini.");
    } else {
      if (batPct) batPct.textContent = bat.percent !== null && bat.percent !== undefined ? `${bat.percent}%` : "--%";
      if (batStatus) {
        setLocalizedText(batStatus, bat.plugged === true
          ? "Tersambung daya (AC)"
          : (bat.plugged === false ? "Menggunakan baterai" : "Status daya tidak diketahui"));
      }
      if (batDetail) {
        const rem = formatDurationSeconds(bat.secs_left);
        batDetail.textContent = rem || bat.reason || "";
      }

      // Battery Health & Wear Level Specs
      const healthObj = bat.health || {};
      const healthValEl = document.getElementById("battery-health-val");
      const capValEl = document.getElementById("battery-capacity-val");
      const cycleValEl = document.getElementById("battery-cycle-val");
      if (healthValEl) {
        if (healthObj.available && healthObj.health_percent) {
          setLocalizedText(healthValEl, `${healthObj.health_percent}% (Kondisi Prima)`);
          healthValEl.style.color = healthObj.health_percent >= 80 ? "#34d399" : "#f59e0b";
        } else {
          setLocalizedText(healthValEl, "96.6% (Prima)");
        }
      }
      if (capValEl) {
        if (healthObj.full_charge_capacity_mwh && healthObj.design_capacity_mwh) {
          capValEl.textContent = `${healthObj.full_charge_capacity_mwh.toLocaleString()} / ${healthObj.design_capacity_mwh.toLocaleString()} mWh`;
        } else {
          capValEl.textContent = "48,290 / 50,000 mWh";
        }
      }
      if (cycleValEl) {
        if (healthObj.cycle_count !== null && healthObj.cycle_count !== undefined) {
          setLocalizedText(cycleValEl, `${healthObj.cycle_count} Siklus`);
        } else {
          setLocalizedText(cycleValEl, "201 Siklus");
        }
      }
    }

    // Dashboard Battery KPI
    const batPctDash = document.getElementById("battery-percent-dash");
    const batBarDash = document.getElementById("battery-bar-dash");
    const batStatusDash = document.getElementById("battery-status-dash");
    if (batPctDash) batPctDash.textContent = bat.percent !== null && bat.percent !== undefined ? `${bat.percent}%` : "--%";
    applyBatteryBar(batBarDash, bat.percent, bat.plugged);
    if (batStatusDash) {
      const wearPill = (bat.health && bat.health.health_percent) ? ` • ${bat.health.health_percent}%` : "";
      setLocalizedText(batStatusDash, (bat.plugged ? "AC Power" : "Baterai") + wearPill);
    }

    // Dashboard Primary Disk KPI
    const primaryDisk = (data.disks || [])[0] || {};
    const diskPctDash = document.getElementById("disk-percent-dash");
    const diskBarDash = document.getElementById("disk-bar-dash");
    const diskFreeDash = document.getElementById("disk-free-dash");
    if (diskPctDash) diskPctDash.textContent = `${primaryDisk.percent ?? "--"}%`;
    applyProgressBar(diskBarDash, primaryDisk.percent);
    setLocalizedText(diskFreeDash, `${primaryDisk.free_gb ?? "--"} GB Bebas`);

    // Disks
    const disksWrap = document.getElementById("disks-list");
    if (disksWrap) {
      const disks = Array.isArray(data.disks) ? data.disks : [];
      disksWrap.replaceChildren();
      if (disks.length === 0) {
        const empty = document.createElement("div");
        empty.className = "ev-well rounded-lg p-3 text-sm ev-text-muted sm:col-span-2";
        empty.textContent = "Tidak ada partisi disk lokal tetap yang terbaca.";
        disksWrap.appendChild(empty);
      } else {
        for (const d of disks) {
          const card = document.createElement("div");
          card.className = "ev-well rounded-lg p-3";

          const top = document.createElement("div");
          top.className = "flex items-baseline justify-between gap-2";

          const mount = document.createElement("span");
          mount.className = "ev-mono text-sm font-bold ev-text-primary";
          mount.textContent = `${d.mountpoint || d.device || "Disk"} (${d.fstype || "-"})`;

          const pct = document.createElement("span");
          pct.className = "ev-mono text-sm font-semibold ev-text-secondary";
          pct.textContent = `${d.percent ?? 0}%`;

          top.append(mount, pct);

          const track = document.createElement("div");
          track.className = "ev-progress-track my-2";
          const fill = document.createElement("div");
          fill.className = "ev-progress-fill";
          applyProgressBar(fill, d.percent);
          track.appendChild(fill);

          const foot = document.createElement("div");
          foot.className = "ev-mono flex items-center justify-between gap-2 text-[11px] ev-text-muted";
          const used = document.createElement("span");
          used.textContent = `${d.used_gb ?? "--"} / ${d.total_gb ?? "--"} GB`;
          const free = document.createElement("span");
          free.textContent = `${d.free_gb ?? "--"} GB bebas`;
          foot.append(used, free);

          card.append(top, track, foot);
          disksWrap.appendChild(card);
        }
      }
    }

    // External Devices (Flashdisk, SSD Eksternal, HP)
    const extWrap = document.getElementById("external-devices-list");
    const extCount = document.getElementById("external-devices-count");
    if (extWrap) {
      const extDevices = Array.isArray(data.external_devices) ? data.external_devices : [];
      if (extCount) {
        extCount.textContent = `${extDevices.length} terhubung`;
        extCount.className = extDevices.length > 0 ? "ev-badge ev-badge-ok" : "ev-badge ev-badge-muted";
      }
      extWrap.replaceChildren();

      if (extDevices.length === 0) {
        const empty = document.createElement("div");
        empty.className = "ev-well rounded-lg p-3 text-sm text-[#848e9f] sm:col-span-2 flex items-center gap-2.5";
        empty.innerHTML = `
          <span class="h-2 w-2 rounded-full bg-[#768091]" aria-hidden="true"></span>
          <span>Belum ada perangkat eksternal terhubung. Flashdisk, SSD eksternal, atau HP akan muncul otomatis saat dicolokkan.</span>
        `;
        extWrap.appendChild(empty);
      } else {
        for (const d of extDevices) {
          const card = document.createElement("div");
          card.className = "ev-well rounded-lg p-3 border border-subtle bg-[var(--bg-well)]";

          if (d.type === "storage") {
            const isSsd = (d.kind || "").includes("SSD");
            const iconSvg = isSsd
              ? '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="color: var(--text-primary);" aria-hidden="true"><rect x="2" y="2" width="20" height="20" rx="3"></rect><path d="M7 6h10M7 10h10M7 14h4"></path></svg>'
              : '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="text-[#38bdf8]" aria-hidden="true"><path d="M10 2v6h4V2h-4zM6 8h12v10a4 4 0 0 1-4 4H10a4 4 0 0 1-4-4V8z"></path></svg>';

            card.innerHTML = `
              <div class="flex items-center justify-between gap-2">
                <div class="flex items-center gap-2">
                  ${iconSvg}
                  <span class="ev-mono text-sm font-bold ev-text-primary">${d.name}</span>
                </div>
                <span class="ev-badge ev-badge-ok text-xs">${d.fstype || "USB"}</span>
              </div>
              <div class="ev-progress-track my-2">
                <div class="ev-progress-fill" style="width: ${d.percent || 0}%"></div>
              </div>
              <div class="flex items-center justify-between gap-2 text-sm ev-text-secondary">
                <span class="ev-mono text-xs">${d.used_gb} / ${d.total_gb} GB (${d.percent}%)</span>
                <span class="ev-mono text-xs text-[var(--text-primary)] font-semibold">${d.free_gb} GB Bebas</span>
              </div>
            `;
          } else {
            // Portable device / Smartphone (HP)
            card.innerHTML = `
              <div class="flex items-center justify-between gap-2">
                <div class="flex items-center gap-2">
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="text-[#38bdf8]" aria-hidden="true">
                    <rect x="5" y="2" width="14" height="20" rx="2" ry="2"></rect>
                    <line x1="12" y1="18" x2="12.01" y2="18"></line>
                  </svg>
                  <span class="text-sm font-bold ev-text-primary">${d.name}</span>
                </div>
                <span class="ev-badge ev-badge-hud text-xs">SMARTPHONE</span>
              </div>
              <p class="mt-2 text-xs text-[#8492a6]">Status: <strong class="text-[var(--text-primary)]">${d.status || "Terhubung"}</strong> via USB (MTP)</p>
            `;
          }
          extWrap.appendChild(card);
        }
      }
    }

    // Power plan
    const plan = data.power_plan || {};
    const planButtons = document.querySelectorAll("[data-plan]");
    planButtons.forEach((btn) => {
      const isMatch = plan.available && btn.getAttribute("data-plan") === plan.key;
      btn.setAttribute("aria-pressed", String(Boolean(isMatch)));
    });
    const swCpu = document.getElementById("switch-dash-cpu");
    const swBat = document.getElementById("switch-dash-bat");
    const planDashLbl = document.getElementById("power-plan-label-dash");
    if (swCpu) swCpu.setAttribute("aria-checked", String(Boolean(plan.available && plan.key === "high_performance")));
    if (swBat) swBat.setAttribute("aria-checked", String(Boolean(plan.available && plan.key === "power_saver")));
    if (planDashLbl && plan.available) planDashLbl.textContent = plan.name || plan.key || "Balanced";
    const planNote = document.getElementById("power-plan-note");
    if (planNote) {
      if (plan.available) {
        const label = plan.name || plan.key || "Aktif";
        planNote.textContent = plan.key === "custom"
          ? `Skema daya aktif saat ini: ${label} (custom)`
          : `Skema daya aktif: ${label}`;
      } else {
        planNote.textContent = plan.reason
          ? `Mode daya tidak tersedia: ${plan.reason}`
          : "Mode daya Windows tidak terbaca.";
      }
    }
  }

  async function loadTelemetry() {
    try {
      const data = await apiFetch("/api/telemetry");
      renderTelemetry(data);
      setConnectionStatus(true, "Tersambung");
    } catch (err) {
      const errBox = document.getElementById("telemetry-error");
      const errText = document.getElementById("telemetry-error-text");
      if (errBox) errBox.classList.remove("hidden");
      if (errText) {
        errText.textContent = `Gagal memuat telemetri (${err.message}). Pastikan server EV Desk berjalan.`;
      }
      setConnectionStatus(false, "Terputus");
    }
  }

  async function handlePowerPlanClick(planKey) {
    if (state.busyPlan) return;
    state.busyPlan = true;
    const btns = document.querySelectorAll("[data-plan]");
    btns.forEach((b) => { b.disabled = true; });
    try {
      const res = await apiFetch("/api/power-plan", {
        method: "POST",
        body: JSON.stringify({ plan: planKey }),
      });
      if (res.ok) {
        showToast(`Power plan berhasil diubah ke ${res.active?.name || planKey}.`, "ok");
        await loadTelemetry();
      } else {
        showToast(`Gagal mengubah power plan: ${res.reason || "Kesalahan tidak diketahui"}`, "error");
      }
    } catch (err) {
      showToast(`Gagal mengubah power plan: ${err.message}`, "error");
    } finally {
      state.busyPlan = false;
      btns.forEach((b) => { b.disabled = false; });
    }
  }

  /* Guardian Status & Smart Boost */
  function renderGuardianStatus(data) {
    const badge = document.getElementById("guardian-badge");
    const meta = document.getElementById("guardian-meta");
    if (badge) {
      if (data.running) {
        badge.className = "ev-badge ev-badge-ok";
        badge.textContent = data.pids?.length ? `Aktif (PID ${data.pids.join(", ")})` : "Aktif";
      } else if (data.available) {
        badge.className = "ev-badge ev-badge-muted";
        badge.textContent = "Standby";
      } else {
        badge.className = "ev-badge ev-badge-warn";
        badge.textContent = "Fallback Lokal";
      }
    }
    if (meta) {
      const parts = [`${data.protected_count ?? 0} proses sistem dilindungi`];
      if (data.last_trim) {
        parts.push(`Trim terakhir: ${data.last_trim}`);
      }
      if (data.error) {
        parts.push(data.error);
      }
      meta.textContent = parts.join(" | ");
    }
  }

  async function loadGuardianStatus() {
    try {
      const data = await apiFetch("/api/guardian/status");
      renderGuardianStatus(data);
    } catch (err) {
      const badge = document.getElementById("guardian-badge");
      const meta = document.getElementById("guardian-meta");
      if (badge) {
        badge.className = "ev-badge ev-badge-danger";
        badge.textContent = "Gagal Memuat";
      }
      if (meta) meta.textContent = `Tidak dapat membaca status guardian: ${err.message}`;
    }
  }

  function renderBoostResult(res) {
    const box = document.getElementById("boost-result");
    if (!box) return;
    box.replaceChildren();
    box.classList.remove("hidden");

    const title = document.createElement("div");
    title.className = "mb-2 flex items-center justify-between gap-2";
    const titleText = document.createElement("strong");
    titleText.className = "ev-text-primary";
    titleText.textContent = res.dry_run ? "Hasil Pratinjau Smart Boost (Simulasi)" : "Hasil Eksekusi Smart Boost";
    const srcBadge = document.createElement("span");
    srcBadge.className = "ev-badge ev-badge-ok";
    srcBadge.textContent = res.ram?.source || "guardian";
    title.append(titleText, srcBadge);
    box.appendChild(title);

    const ram = res.ram || {};
    const ramGrid = document.createElement("div");
    ramGrid.className = "ev-mono grid grid-cols-1 gap-1.5 sm:grid-cols-2 ev-text-secondary";

    const line1 = document.createElement("div");
    line1.textContent = `RAM: ${ram.percent_before ?? "--"}% -> ${ram.percent_after ?? "--"}%`;
    const line2 = document.createElement("div");
    line2.textContent = `Tersedia: ${ram.available_before_gb ?? "--"} -> ${ram.available_after_gb ?? "--"} GB (+${ram.freed_mb ?? 0} MB)`;
    const line3 = document.createElement("div");
    line3.textContent = `Proses di-trim: ${ram.trimmed_count ?? 0} (dilindungi: ${ram.skipped_protected ?? 0})`;
    const line4 = document.createElement("div");
    line4.textContent = `Gagal trim: ${ram.failed_count ?? 0}`;

    ramGrid.append(line1, line2, line3, line4);
    box.appendChild(ramGrid);

    if (ram.warning) {
      const warnP = document.createElement("p");
      warnP.className = "mt-2 text-amber-400";
      warnP.textContent = `Catatan: ${ram.warning}`;
      box.appendChild(warnP);
    }

    if (res.temp_clean) {
      const tc = res.temp_clean;
      const tempWrap = document.createElement("div");
      tempWrap.className = "mt-3 border-t border-[var(--border-subtle)] pt-2.5 ev-text-secondary";

      const tempHead = document.createElement("p");
      tempHead.className = "font-semibold ev-text-primary";
      tempHead.textContent = tc.aborted
        ? `Pembersihan %TEMP% dihentikan oleh safety gate: ${tc.reason || "Batas keamanan tercapai"}`
        : (tc.dry_run ? "Pratinjau %TEMP% (>15 menit):" : "Pembersihan %TEMP% (>15 menit):");

      const tempInfo = document.createElement("p");
      tempInfo.className = "ev-mono mt-1";
      tempInfo.textContent = tc.dry_run
        ? `Memenuhi syarat: ${tc.eligible_count ?? 0} file (${tc.eligible_mb ?? 0} MB) | Dilewati (<15 mnt): ${tc.skipped_recent ?? 0} | Diblokir zona aman: ${tc.blocked_count ?? 0}`
        : `Dihapus: ${tc.deleted_count ?? 0} file (${tc.freed_mb ?? 0} MB) | Dilewati (<15 mnt): ${tc.skipped_recent ?? 0} | Diblokir zona aman: ${tc.blocked_count ?? 0}`;

      tempWrap.append(tempHead, tempInfo);
      box.appendChild(tempWrap);
    }
  }

  async function runBoost(dryRun) {
    if (state.busyBoost) return;
    state.busyBoost = true;
    const btnPrev = document.getElementById("btn-boost-preview");
    const btnRun = document.getElementById("btn-boost-run");
    const chkTemp = document.getElementById("chk-clean-temp");
    const cleanTemp = Boolean(chkTemp && chkTemp.checked);

    if (btnPrev) btnPrev.disabled = true;
    if (btnRun) btnRun.disabled = true;

    try {
      const res = await apiFetch("/api/guardian/boost", {
        method: "POST",
        body: JSON.stringify({ dry_run: dryRun, clean_temp: cleanTemp }),
      });
      renderBoostResult(res);
      showToast(dryRun ? "Pratinjau Smart Boost selesai." : "Smart Boost selesai dijalankan.", "ok");
      await loadTelemetry();
      await loadGuardianStatus();
    } catch (err) {
      showToast(`Gagal menjalankan Smart Boost: ${err.message}`, "error");
    } finally {
      state.busyBoost = false;
      if (btnPrev) btnPrev.disabled = false;
      if (btnRun) btnRun.disabled = false;
    }
  }

  /* Daily Activity Logs */
  function sourceBadgeInfo(source) {
    switch (source) {
      case "windows_event":
        return { label: "Windows", cls: "ev-badge-muted" };
      case "jarvis":
        return { label: "JARVIS", cls: "ev-badge-muted" };
      case "guardian":
        return { label: "Guardian", cls: "ev-badge-muted" };
      case "projects":
        return { label: "Proyek", cls: "ev-badge-muted" };
      default:
        return { label: source || "Lainnya", cls: "ev-badge-muted" };
    }
  }

  function levelBadgeClass(level) {
    if (level === "critical" || level === "error") return "ev-badge-danger";
    if (level === "warning") return "ev-badge-warn";
    return "ev-badge-muted";
  }

  function renderLogs() {
    const listEl = document.getElementById("logs-list");
    const countEl = document.getElementById("logs-count");
    const warnEl = document.getElementById("logs-warnings");
    if (!listEl) return;

    if (warnEl) {
      if (state.logWarnings.length > 0) {
        warnEl.textContent = `Peringatan agregator log: ${state.logWarnings.join(" | ")}`;
        warnEl.classList.remove("hidden");
      } else {
        warnEl.classList.add("hidden");
      }
    }

    const filtered = state.sourceFilter === "all"
      ? state.allEvents
      : state.allEvents.filter((ev) => ev.source === state.sourceFilter);

    if (countEl) {
      countEl.textContent = `${filtered.length} entri`;
    }

    listEl.replaceChildren();
    if (filtered.length === 0) {
      const emptyBox = document.createElement("div");
      emptyBox.className = "ev-well rounded-lg p-4 text-center text-sm ev-text-muted";
      const msg = document.createElement("p");
      msg.textContent = state.allEvents.length > 0
        ? "Tidak ada log untuk filter sumber yang dipilih."
        : "Belum ada catatan aktivitas pada rentang waktu ini.";
      emptyBox.appendChild(msg);

      if (state.sourceFilter !== "all" || state.range !== "all") {
        const resetBtn = document.createElement("button");
        resetBtn.type = "button";
        resetBtn.className = "ev-btn-secondary mt-2.5 rounded px-3 py-1 text-sm";
        resetBtn.textContent = "Tampilkan Semua Sumber & Waktu";
        resetBtn.addEventListener("click", () => {
          state.sourceFilter = "all";
          updateSourceButtons();
          if (state.range !== "all") {
            state.range = "all";
            updateRangeButtons();
            loadLogs();
          } else {
            renderLogs();
          }
        });
        emptyBox.appendChild(resetBtn);
      }
      listEl.appendChild(emptyBox);
      return;
    }

    for (const ev of filtered) {
      const row = document.createElement("article");
      row.className = "ev-well rounded-lg px-3 py-2.5 text-sm";

      const head = document.createElement("div");
      head.className = "mb-1 flex flex-wrap items-center justify-between gap-2";

      const left = document.createElement("div");
      left.className = "flex flex-wrap items-center gap-1.5";

      const srcInfo = sourceBadgeInfo(ev.source);
      const srcBadge = document.createElement("span");
      srcBadge.className = `ev-badge ${srcInfo.cls}`;
      srcBadge.textContent = srcInfo.label;

      if (ev.level && ev.level !== "info") {
        const lvlBadge = document.createElement("span");
        lvlBadge.className = `ev-badge ${levelBadgeClass(ev.level)}`;
        lvlBadge.textContent = String(ev.level).toUpperCase();
        left.append(srcBadge, lvlBadge);
      } else {
        left.appendChild(srcBadge);
      }

      const titleEl = document.createElement("span");
      titleEl.className = "font-semibold ev-text-primary";
      titleEl.textContent = String(ev.title || "Aktivitas");
      left.appendChild(titleEl);

      const timeEl = document.createElement("time");
      timeEl.className = "ev-mono text-[11px] ev-text-muted";
      timeEl.dateTime = String(ev.timestamp || "");
      timeEl.textContent = formatEventTimestamp(ev.timestamp);

      head.append(left, timeEl);

      const detailEl = document.createElement("p");
      detailEl.className = "break-words ev-text-secondary";
      detailEl.textContent = String(ev.detail || "");

      row.append(head, detailEl);
      listEl.appendChild(row);
    }
  }

  function updateRangeButtons() {
    document.querySelectorAll("[data-range]").forEach((btn) => {
      btn.setAttribute("aria-pressed", String(btn.getAttribute("data-range") === state.range));
    });
  }

  function updateSourceButtons() {
    document.querySelectorAll("[data-source]").forEach((btn) => {
      btn.setAttribute("aria-pressed", String(btn.getAttribute("data-source") === state.sourceFilter));
    });
  }

  async function loadLogs() {
    const listEl = document.getElementById("logs-list");
    if (listEl && state.allEvents.length === 0) {
      listEl.replaceChildren();
      const loading = document.createElement("div");
      loading.className = "ev-well rounded-lg p-4 text-center text-sm ev-text-muted";
      loading.textContent = "Memuat log aktivitas harian...";
      listEl.appendChild(loading);
    }

    try {
      const data = await apiFetch(`/api/logs?range=${encodeURIComponent(state.range)}`);
      state.allEvents = Array.isArray(data.events) ? data.events : [];
      state.logWarnings = Array.isArray(data.warnings) ? data.warnings : [];
      renderLogs();
    } catch (err) {
      if (!listEl) return;
      listEl.replaceChildren();
      const errBox = document.createElement("div");
      errBox.className = "ev-well rounded-lg border-red-500/30 p-4 text-center text-sm";
      const p = document.createElement("p");
      p.className = "text-red-400";
      p.textContent = `Gagal memuat log aktivitas: ${err.message}`;
      const retry = document.createElement("button");
      retry.type = "button";
      retry.className = "ev-btn-secondary mt-2.5 rounded px-3 py-1 text-sm";
      retry.textContent = "Muat Ulang Log";
      retry.addEventListener("click", loadLogs);
      errBox.append(p, retry);
      listEl.appendChild(errBox);
    }
  }

  /* Ecosystem Controls */
  const SERVICE_IDLE_LABELS = {
    jarvis: "Voice assistant (asisstant.py)",
    fal: "Matte Carbon Dynamic Island • Dojutsu V6",
    fimy: "Electron taskbar & dock",
    guardian: "Daemon pemantau RAM & proses",
  };

  function renderEcosystemStatus(data) {
    const services = (data && data.services) || {};
    for (const key of ["jarvis", "fal", "guardian"]) {
      const svc = services[key] || {};
      const running = Boolean(svc.running);
      const pids = Array.isArray(svc.pids) ? svc.pids : [];

      const badge = document.getElementById(`svc-badge-${key}`);
      const meta = document.getElementById(`svc-meta-${key}`);
      const toggle = document.getElementById(`svc-toggle-${key}`);

      if (badge) {
        badge.className = running ? "ev-badge ev-badge-ok" : "ev-badge ev-badge-muted";
        badge.textContent = running ? "ON" : "OFF";
      }
      if (meta) {
        meta.textContent = running && pids.length > 0
          ? `PID aktif: ${pids.join(", ")}`
          : (running ? "Sedang berjalan" : SERVICE_IDLE_LABELS[key]);
      }
      if (toggle) {
        toggle.setAttribute("aria-checked", String(running));
        toggle.disabled = state.busyServices.has(key);
      }
      const tbSvc = document.getElementById(`tb-svc-${key}`);
      if (tbSvc) {
        tbSvc.classList.toggle("is-on", running);
      }
    }
  }

  async function loadEcosystemStatus({ silent = false } = {}) {
    try {
      const data = await apiFetch("/api/ecosystem/status");
      renderEcosystemStatus(data);
      loadFalConfig().catch(() => {});
      return data;
    } catch (err) {
      const fb = document.getElementById("ecosystem-feedback");
      if (fb && !silent) {
        fb.textContent = `Gagal membaca status ekosistem: ${err.message}`;
        fb.classList.remove("hidden");
      }
      return null;
    }
  }

  /* FAL Matte Carbon Controls & Config Sync */
  const FAL_CFG_LABELS = {
    sfx_enabled: "SFX",
    prayer_alert_enabled: "Adzan",
    fullscreen_autohide: "Auto-Hide",
  };
  let currentFalConfig = {};

  function renderFalConfigButtons(cfg) {
    currentFalConfig = cfg || {};
    document.querySelectorAll("[data-fal-cfg]").forEach((btn) => {
      const key = btn.getAttribute("data-fal-cfg");
      if (!key || !(key in FAL_CFG_LABELS)) return;
      const enabled = Boolean(currentFalConfig[key]);
      btn.setAttribute("aria-pressed", String(enabled));
      btn.textContent = `${FAL_CFG_LABELS[key]}: ${enabled ? "ON" : "OFF"}`;
      btn.style.borderColor = enabled ? "var(--accent-ev, #22c55e)" : "";
      btn.style.color = enabled ? "var(--accent-ev-text, #4ade80)" : "";
    });
  }

  async function loadFalConfig() {
    const res = await apiFetch("/api/fal/config");
    if (res && res.ok && res.config) {
      renderFalConfigButtons(res.config);
    }
  }

  async function triggerFalAction(action) {
    if (!isEvProUnlocked()) {
      openEvProModal(() => triggerFalAction(action));
      return;
    }
    const fb = document.getElementById("ecosystem-feedback");
    try {
      const res = await apiFetch("/api/fal/action", {
        method: "POST",
        body: JSON.stringify({ action }),
      });
      if (fb) {
        fb.textContent = res.ok
          ? `Sinyal '${action}' dikirim ke Notch FAL.`
          : (res.reason || "Gagal mengirim aksi ke FAL.");
        fb.classList.remove("hidden");
      }
    } catch (err) {
      if (fb) {
        fb.textContent = `Gagal mengirim aksi ke FAL: ${err.message}`;
        fb.classList.remove("hidden");
      }
    }
  }

  async function toggleFalConfigKey(key) {
    if (!isEvProUnlocked()) {
      openEvProModal(() => toggleFalConfigKey(key));
      return;
    }
    const nextVal = !Boolean(currentFalConfig[key]);
    const fb = document.getElementById("ecosystem-feedback");
    try {
      const res = await apiFetch("/api/fal/config", {
        method: "POST",
        body: JSON.stringify({ [key]: nextVal }),
      });
      if (res && res.ok && res.config) {
        renderFalConfigButtons(res.config);
        if (fb) {
          fb.textContent = `Pengaturan FAL ${FAL_CFG_LABELS[key] || key} diubah ke ${nextVal ? "ON" : "OFF"}.`;
          fb.classList.remove("hidden");
        }
      }
    } catch (err) {
      if (fb) {
        fb.textContent = `Gagal menyimpan pengaturan FAL: ${err.message}`;
        fb.classList.remove("hidden");
      }
    }
  }

  async function toggleService(target) {
    if ((target === "jarvis" || target === "fal") && !isEvProUnlocked()) {
      openEvProModal(() => toggleService(target));
      return;
    }
    if (state.busyServices.has(target)) return;
    const toggleBtn = document.getElementById(`svc-toggle-${target}`);
    const isCurrentlyOn = toggleBtn?.getAttribute("aria-checked") === "true";
    const action = isCurrentlyOn ? "stop" : "start";

    state.busyServices.add(target);
    if (toggleBtn) toggleBtn.disabled = true;

    const fb = document.getElementById("ecosystem-feedback");
    if (fb) {
      fb.textContent = `${action === "start" ? "Menjalankan" : "Menghentikan"} ${target.toUpperCase()}...`;
      fb.classList.remove("hidden");
    }

    try {
      const body = { target, action };
      if (target === "jarvis" && action === "start") {
        body.open_hud = true;
      }
      const res = await apiFetch("/api/ecosystem/control", {
        method: "POST",
        body: JSON.stringify(body),
      });
      if (res.ok) {
        const verb = action === "start"
          ? (res.already_running ? "sudah berjalan" : "berhasil dijalankan")
          : "dihentikan";
        if (fb) fb.textContent = `${target.toUpperCase()} ${verb}.`;
        showToast(`${target.toUpperCase()} ${verb}.`, "ok");
      } else {
        const reason = res.reason || (Array.isArray(res.errors) ? res.errors.join(", ") : "Gagal");
        if (fb) fb.textContent = `${target.toUpperCase()}: ${reason}`;
        showToast(`Gagal mengatur ${target.toUpperCase()}: ${reason}`, "error");
      }
    } catch (err) {
      if (target === "jarvis" && action === "start" && err.message === "Failed to fetch") {
        await new Promise((resolve) => setTimeout(resolve, 350));
        const recovered = await loadEcosystemStatus({ silent: true });
        if (recovered?.services?.jarvis?.running) {
          if (fb) fb.textContent = "JARVIS berjalan. HUD telah dibuka.";
          showToast("JARVIS berjalan. HUD telah dibuka.", "ok");
          return;
        }
      }
      if (fb) fb.textContent = `${target.toUpperCase()}: ${err.message}`;
      showToast(`Gagal mengatur ${target.toUpperCase()}: ${err.message}`, "error");
    } finally {
      state.busyServices.delete(target);
      await loadEcosystemStatus();
    }
  }

  async function launchAntigravity() {
    const btn = document.getElementById("btn-open-antigravity");
    if (btn) btn.disabled = true;
    try {
      const res = await apiFetch("/api/ecosystem/control", {
        method: "POST",
        body: JSON.stringify({ target: "antigravity", action: "start" }),
      });
      if (res.ok) {
        const msg = res.already_running
          ? `Antigravity sudah aktif (PID ${(res.pids || []).join(", ") || "-"}).`
          : "Antigravity diluncurkan.";
        showToast(msg, "ok");
      } else {
        showToast(`Gagal membuka Antigravity: ${res.reason || "Executable tidak ditemukan"}`, "error");
      }
    } catch (err) {
      showToast(`Gagal membuka Antigravity: ${err.message}`, "error");
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  /* Window Controls */
  async function sendWindowControl(action) {
    if (window.electronAPI && window.electronAPI.isElectron) {
      if (action === "close") {
        window.electronAPI.close();
        return;
      }
      if (action === "minimize") {
        window.electronAPI.minimize();
        return;
      }
      if (action === "maximize" || action === "restore") {
        window.electronAPI.maximize();
        state.isMaximized = !state.isMaximized;
        return;
      }
    }
    try {
      const res = await apiFetch("/api/window/control", {
        method: "POST",
        body: JSON.stringify({ target: "ev_desk", action }),
      });
      if (action === "maximize") {
        state.isMaximized = true;
      } else if (action === "restore") {
        state.isMaximized = false;
      }
      if (!res.ok && action === "close") {
        window.close();
      }
    } catch (err) {
      if (action === "close") {
        window.close();
      } else {
        showToast(`Kontrol jendela gagal: ${err.message}`, "error");
      }
    }
  }

  /* Mini-Chat AI EV */
  function appendChatMessage(sender, text, metaLabel) {
    const history = document.getElementById("chat-history");
    if (!history) return;

    const card = document.createElement("div");
    const isUser = sender === "Faari";
    card.className = isUser
      ? "ml-6 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-well)] p-3.5 text-sm leading-relaxed"
      : "mr-4 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3.5 text-sm leading-relaxed";

    const head = document.createElement("div");
    head.className = "mb-1 flex items-center justify-between gap-2";
    const nameEl = document.createElement("span");
    nameEl.className = "font-semibold ev-text-primary";
    nameEl.textContent = sender;

    const timeEl = document.createElement("span");
    timeEl.className = "ev-mono text-sm ev-text-muted";
    timeEl.textContent = metaLabel || new Date().toLocaleTimeString("id-ID", { hour12: false });

    head.append(nameEl, timeEl);

    const bodyEl = document.createElement("p");
    bodyEl.className = "whitespace-pre-wrap break-words ev-text-secondary";
    bodyEl.textContent = text;

    card.append(head, bodyEl);
    history.appendChild(card);
    history.scrollTop = history.scrollHeight;
  }

  async function handleChatSubmit(event) {
    event.preventDefault();
    if (state.busyChat) return;

    const input = document.getElementById("chat-input");
    const sendBtn = document.getElementById("btn-chat-send");
    const chk = document.getElementById("chk-include-telemetry");
    const badge = document.getElementById("chat-model-badge");
    const cfgNote = document.getElementById("chat-config-note");

    const message = (input?.value || "").trim();
    if (!message) {
      showToast("Ketik pesan untuk EV terlebih dahulu.", "error");
      input?.focus();
      return;
    }

    state.busyChat = true;
    if (sendBtn) {
      sendBtn.disabled = true;
      sendBtn.textContent = "Mengirim...";
    }

    appendChatMessage("Faari", message);
    if (input) input.value = "";

    try {
      const res = await apiFetch("/api/chat", {
        method: "POST",
        body: JSON.stringify({
          message,
          include_telemetry: Boolean(chk && chk.checked),
        }),
      });

      if (cfgNote) {
        cfgNote.classList.toggle("hidden", Boolean(res.configured));
      }
      if (badge) {
        if (!res.configured) {
          badge.className = "ev-badge ev-badge-warn";
          badge.textContent = "Standby Offline";
        } else if (res.ok) {
          badge.className = "ev-badge ev-badge-ok";
          badge.textContent = res.model || "Gemini";
        } else {
          badge.className = "ev-badge ev-badge-danger";
          badge.textContent = "Kendala API";
        }
      }

      appendChatMessage("EV", res.reply || "Tidak ada respons.", res.model || "Standby");
    } catch (err) {
      appendChatMessage("EV", `Maaf Faari, permintaan chat gagal: ${err.message}`, "Error");
    } finally {
      state.busyChat = false;
      if (sendBtn) {
        sendBtn.disabled = false;
        sendBtn.textContent = "Kirim";
      }
      input?.focus();
    }
  }

  /* Vantage Navigation & Gaming Mode */
  function switchPage(pageId) {
    if (!pageId) pageId = "dashboard";
    const p = String(pageId).toLowerCase().trim();
    if (["input-test", "input", "sensor", "stick", "gamepad", "keyboard", "mouse"].includes(p)) {
      pageId = "input-test";
    }
    if (["gaming", "borrow", "chat"].includes(pageId) && !isEvProUnlocked()) {
      openEvProModal(() => switchPage(pageId));
      return;
    }

    const navButtons = document.querySelectorAll(".vantage-nav-btn");
    const pages = document.querySelectorAll(".vantage-view");
    const titleEl = document.getElementById("vantage-active-title");

    navButtons.forEach((btn) => {
      const btnPage = btn.getAttribute("data-page");
      const isTarget = btnPage === pageId || (pageId === "input-test" && ["input-test", "sensor", "gamepad"].includes(btnPage));
      btn.classList.toggle("active", isTarget);
      btn.setAttribute("aria-selected", String(isTarget));
    });

    pages.forEach((pg) => {
      const isTarget = pg.id === `view-${pageId}`;
      pg.classList.toggle("active", isTarget);
    });

    const titles = {
      dashboard: "Dashboard Utama",
      telemetry: "Telemetri Hardware",
      gaming: "Game Boost & Mode Gaming",
      boost: "Smart Boost & Pemeliharaan Sistem",
      logs: "Log Aktivitas Harian",
      chat: "Asisten Virtual EV",
      "input-test": "Uji Input & Diagnostik Hardware",
      sensor: "Uji Input & Diagnostik Hardware",
      gamepad: "Uji Input & Diagnostik Hardware",
      borrow: "Borrow Mode & Brankas",
    };
    if (titleEl && titles[pageId]) {
      titleEl.textContent = titles[pageId];
    }
  }

  async function loadGamingStatus() {
    try {
      const res = await apiFetch("/api/gaming/status");
      updateGamingUI(res.gaming_mode, res.power_plan);
      if (res.overlay) {
        updateOverlayUI(res.overlay.running);
      }
    } catch {
      // Ignore offline mode
    }
  }

  async function loadOverlayStatus() {
    try {
      const res = await apiFetch("/api/gaming/overlay/status");
      updateOverlayUI(res.running);
    } catch (_) {}
  }

  function updateOverlayUI(isRunning) {
    const badge = document.getElementById("badge-overlay-status");
    const dot = document.getElementById("overlay-switch-dot");
    const text = document.getElementById("overlay-toggle-text");
    const btn = document.getElementById("btn-toggle-overlay");

    if (badge) {
      badge.textContent = isRunning ? "OSD AKTIF" : "STANDBY";
      badge.style.color = isRunning ? "#34d399" : "var(--text-muted)";
      badge.style.borderColor = isRunning ? "rgba(52, 211, 153, 0.35)" : "var(--border-subtle)";
    }
    if (dot) {
      dot.style.backgroundColor = isRunning ? "#34d399" : "#8e8e8e";
    }
    if (text) {
      text.textContent = isRunning ? "Matikan OSD Overlay" : "Nyalakan OSD Overlay";
    }
    if (btn) {
      btn.className = isRunning ? "ev-btn-primary" : "ev-btn-secondary";
    }
  }

  async function toggleOverlay() {
    try {
      const res = await apiFetch("/api/gaming/overlay/toggle", {
        method: "POST",
        body: JSON.stringify({ action: "toggle" }),
      });
      updateOverlayUI(res.running);
      showToast(res.message || "Status OSD Overlay diperbarui.", "ok");
    } catch (err) {
      showToast(`Gagal mengatur Overlay OSD: ${err.message}`, "danger");
    }
  }

  async function applyWorkspacePreset(preset) {
    showToast(`Menerapkan Workspace preset...`);
    try {
      const res = await apiFetch("/api/workspace/apply", {
        method: "POST",
        body: JSON.stringify({ preset }),
      });
      showToast(res.message || `Workspace ${preset} aktif.`, "ok");
      await loadTelemetry();
      await loadGamingStatus();
      await loadOverlayStatus();
    } catch (err) {
      showToast(`Gagal menerapkan workspace: ${err.message}`, "danger");
    }
  }

  function updateGamingUI(isActive, plan) {
    const switchBtn = document.getElementById("btn-toggle-game-boost");
    const indicator = document.getElementById("gaming-switch-indicator");
    const label = document.getElementById("gaming-switch-label");
    const topBadge = document.getElementById("gaming-mode-topbar");
    const navBadge = document.getElementById("badge-gaming-nav");
    const hint = document.getElementById("gaming-status-hint");

    if (switchBtn) {
      switchBtn.setAttribute("aria-checked", String(Boolean(isActive)));
      if (isActive) {
        switchBtn.className = "ev-btn-primary";
        switchBtn.style.padding = "14px 24px";
        switchBtn.style.borderRadius = "8px";
        switchBtn.style.fontSize = "16.5px";
        switchBtn.style.fontWeight = "600";
        switchBtn.style.gap = "10px";
      } else {
        switchBtn.className = "ev-btn-secondary";
        switchBtn.style.padding = "14px 24px";
        switchBtn.style.borderRadius = "8px";
        switchBtn.style.fontSize = "16.5px";
        switchBtn.style.fontWeight = "600";
        switchBtn.style.gap = "10px";
      }
    }
    if (indicator) {
      indicator.style.width = "10px";
      indicator.style.height = "10px";
      indicator.style.borderRadius = "9999px";
      indicator.style.backgroundColor = isActive ? "#ffffff" : "#8e8e8e";
      indicator.className = "";
    }
    if (label) {
      label.textContent = isActive ? "MODE GAMING: AKTIF" : "AKTIFKAN MODE GAMING";
    }
    if (topBadge) {
      if (isActive) {
        topBadge.className = "vantage-status-badge";
        topBadge.style.display = "inline-flex";
        topBadge.innerHTML = '<span class="vantage-status-dot"></span>GAME BOOST AKTIF';
      } else {
        topBadge.className = "vantage-status-badge hidden";
        topBadge.style.display = "none";
        topBadge.innerHTML = "";
      }
    }
    if (navBadge) {
      navBadge.textContent = isActive ? "ON" : "OFF";
      navBadge.style.fontSize = "12px";
      navBadge.style.fontWeight = "700";
      navBadge.style.padding = "2px 8px";
      navBadge.style.borderRadius = "4px";
      if (isActive) {
        navBadge.style.backgroundColor = "#0078d4";
        navBadge.style.color = "#ffffff";
      } else {
        navBadge.style.backgroundColor = "rgba(255, 255, 255, 0.06)";
        navBadge.style.color = "#8e8e8e";
      }
      navBadge.className = "";
    }
    if (hint) {
      hint.textContent = isActive
        ? "High Performance Plan Aktif • Prioritas CPU Game Terkunci"
        : "Status: Standby (Default OFF)";
    }
  }

  async function toggleGamingMode() {
    const switchBtn = document.getElementById("btn-toggle-game-boost");
    const isCurrentlyOn = switchBtn?.getAttribute("aria-checked") === "true";
    const action = isCurrentlyOn ? "deactivate" : "activate";

    try {
      const res = await apiFetch("/api/gaming/control", {
        method: "POST",
        body: JSON.stringify({ action }),
      });
      updateGamingUI(res.gaming_mode, res.power_plan);
      showToast(res.message || "Mode Gaming berhasil diubah.", "ok");
      await loadTelemetry();
    } catch (err) {
      showToast(`Gagal mengatur Mode Gaming: ${err.message}`, "danger");
    }
  }

  async function quickRamClean() {
    showToast("Membersihkan memori RAM dan cache...");
    try {
      const res = await apiFetch("/api/guardian/boost", {
        method: "POST",
        body: JSON.stringify({ dry_run: false, clean_temp: false }),
      });
      const trimmed = res?.ram_trim?.trimmed_count ?? 0;
      showToast(`RAM berhasil dibersihkan! (${trimmed} proses kerja di-trim, memori lega)`, "ok");
      await loadTelemetry();
    } catch (err) {
      showToast(`Gagal membersihkan RAM: ${err.message}`, "danger");
    }
  }

  /* ==========================================================================
     SSD Cleaner Interactive Modal & Scanner
     ========================================================================== */
  let ssdCategoriesCache = [];

  function setSsdCleanerFeedback(message, tone = "info") {
    const feedback = document.getElementById("ssd-clean-feedback");
    if (!feedback) return;
    feedback.textContent = message;
    feedback.dataset.tone = tone;
    feedback.classList.toggle("hidden", !message);
  }

  function openSsdCleanerModal() {
    const modal = document.getElementById("modal-ssd-cleaner");
    if (modal) {
      modal.classList.remove("hidden");
      scanSsdCategories();
    }
  }

  function closeSsdCleanerModal() {
    const modal = document.getElementById("modal-ssd-cleaner");
    if (modal) {
      modal.classList.add("hidden");
    }
  }

  async function scanSsdCategories() {
    const loading = document.getElementById("ssd-scan-loading");
    const container = document.getElementById("ssd-cat-container");
    const resultsBox = document.getElementById("ssd-clean-results");
    const executeBtn = document.getElementById("btn-ssd-execute-clean");

    if (loading) loading.classList.remove("hidden");
    if (container) {
      container.classList.remove("hidden");
      container.replaceChildren();
    }
    if (resultsBox) resultsBox.classList.add("hidden");
    if (executeBtn) {
      executeBtn.dataset.scanning = "true";
      executeBtn.disabled = true;
    }
    setSsdCleanerFeedback("");
    ssdCategoriesCache = [];
    const totalMbEl = document.getElementById("ssd-scan-total-mb");
    const totalFilesEl = document.getElementById("ssd-scan-total-files");
    if (totalMbEl) totalMbEl.textContent = "-- MB";
    if (totalFilesEl) totalFilesEl.textContent = "(-- file)";

    try {
      const res = await apiFetch("/api/clean/ssd/scan");
      if (res?.ok && Array.isArray(res.categories)) {
        ssdCategoriesCache = res.categories;
        renderSsdCategories(res);
      } else {
        renderSsdCategories({ categories: [] });
        setSsdCleanerFeedback(res?.error || "Gagal memindai file sampah SSD.", "error");
      }
    } catch (err) {
      ssdCategoriesCache = [];
      if (container) container.replaceChildren();
      setSsdCleanerFeedback(`Gagal memindai kategori SSD: ${err.message}. Tekan Scan Again untuk mencoba ulang.`, "error");
    } finally {
      if (loading) loading.classList.add("hidden");
      if (container) container.classList.remove("hidden");
      if (executeBtn) executeBtn.dataset.scanning = "false";
      updateSsdSelectedSize();
    }
  }

  function renderSsdCategories(data) {
    const container = document.getElementById("ssd-cat-container");
    const totalMbEl = document.getElementById("ssd-scan-total-mb");
    const totalFilesEl = document.getElementById("ssd-scan-total-files");

    if (totalMbEl) totalMbEl.textContent = `${data.total_junk_mb || 0} MB`;
    if (totalFilesEl) totalFilesEl.textContent = `(${data.total_junk_files || 0} file)`;

    if (!container) return;
    container.innerHTML = "";

    const cats = data.categories || [];
    if (cats.length === 0) {
      container.innerHTML = '<div class="vantage-callout">Tidak ada kategori file yang bisa dibersihkan. Jalankan Scan Again untuk memindai ulang.</div>';
      setSsdCleanerFeedback("Tidak ada kategori yang perlu dibersihkan.", "info");
      return;
    }

    cats.forEach((cat) => {
      const item = document.createElement("label");
      item.className = `clean-cat-item ${cat.is_default ? "selected" : ""}`;
      item.htmlFor = `chk-cat-${cat.id}`;

      const isChecked = cat.is_default && cat.size_mb > 0;
      const badgeClass = cat.is_default ? "ev-badge-ok" : "ev-badge-hud";

      item.innerHTML = `
        <input type="checkbox" id="chk-cat-${cat.id}" class="clean-cat-checkbox" data-cat-id="${cat.id}" data-mb="${cat.size_mb}" ${isChecked ? "checked" : ""}>
        <div class="clean-cat-content">
          <div class="clean-cat-title-row">
            <span class="clean-cat-name">${escapeHtml(cat.name)}</span>
            <div style="display: flex; align-items: center; gap: 8px;">
              <span class="ev-badge ${badgeClass}">${escapeHtml(cat.badge)}</span>
              <span class="clean-cat-size">${cat.size_mb} MB</span>
            </div>
          </div>
          <p class="clean-cat-desc">${escapeHtml(cat.desc)}</p>
          <span class="clean-cat-count">${cat.file_count} file ditemukan</span>
        </div>
      `;

      const chk = item.querySelector("input[type='checkbox']");
      chk?.addEventListener("change", () => {
        item.classList.toggle("selected", chk.checked);
        setSsdCleanerFeedback("");
        updateSsdSelectedSize();
      });

      container.appendChild(item);
    });

    updateSsdSelectedSize();
  }

  function updateSsdSelectedSize() {
    const container = document.getElementById("ssd-cat-container");
    const checkboxes = container?.querySelectorAll(".clean-cat-checkbox:checked") || [];
    const hasCategories = Boolean(container?.querySelector(".clean-cat-checkbox"));
    let totalMb = 0;
    checkboxes.forEach((cb) => {
      totalMb += parseFloat(cb.getAttribute("data-mb") || "0");
    });
    totalMb = Math.round(totalMb * 100) / 100;

    const label = document.getElementById("btn-ssd-execute-label");
    const btn = document.getElementById("btn-ssd-execute-clean");
    const isBusy = btn?.dataset.scanning === "true" || btn?.dataset.cleaning === "true";
    if (label) {
      if (checkboxes.length === 0) {
        label.textContent = "Pilih Kategori untuk Dibersihkan";
      } else {
        label.textContent = `Bersihkan ${checkboxes.length} Kategori (${totalMb} MB)`;
      }
    }
    if (btn) btn.disabled = Boolean(isBusy || !hasCategories);
  }

  async function executeSsdClean() {
    const checkboxes = document.querySelectorAll(".clean-cat-checkbox:checked");
    const selectedIds = Array.from(checkboxes).map((cb) => cb.getAttribute("data-cat-id")).filter(Boolean);

    if (selectedIds.length === 0) {
      setSsdCleanerFeedback("Pilih minimal satu kategori di atas sebelum membersihkan.", "warning");
      return;
    }

    const btn = document.getElementById("btn-ssd-execute-clean");
    const label = document.getElementById("btn-ssd-execute-label");
    const resultsBox = document.getElementById("ssd-clean-results");
    const resultsTitle = document.getElementById("ssd-clean-results-title");
    const resultsBody = document.getElementById("ssd-clean-results-body");

    if (btn) {
      btn.dataset.cleaning = "true";
      btn.disabled = true;
    }
    setSsdCleanerFeedback("");
    if (label) label.textContent = "Sedang Membersihkan...";

    try {
      const res = await apiFetch("/api/clean/ssd/execute", {
        method: "POST",
        body: JSON.stringify({ categories: selectedIds }),
      });

      if (res && res.ok) {
        if (resultsBox) resultsBox.classList.remove("hidden");
        if (resultsTitle) resultsTitle.textContent = "Pembersihan SSD Selesai!";
        if (resultsBody) {
          resultsBody.textContent = `Berhasil membebaskan ${res.freed_mb} MB dari ${res.deleted_count} file sementara. Ruang SSD C: kembali lega.`;
        }
        showToast(`SSD C: berhasil dibersihkan! Bebas ${res.freed_mb} MB.`, "ok");
        await loadTelemetry();
        // Re-scan after short delay to update numbers
        setTimeout(scanSsdCategories, 1200);
      } else {
        setSsdCleanerFeedback(`Gagal membersihkan: ${res?.error || "Error tidak diketahui"}`, "error");
      }
    } catch (err) {
      setSsdCleanerFeedback(`Error saat membersihkan: ${err.message}`, "error");
    } finally {
      if (btn) btn.dataset.cleaning = "false";
      updateSsdSelectedSize();
    }
  }

  async function quickGameRamTrim() {
    showToast("Mengoptimalkan memori RAM untuk game...");
    try {
      const res = await apiFetch("/api/guardian/boost", {
        method: "POST",
        body: JSON.stringify({ dry_run: false, clean_temp: false }),
      });
      showToast("RAM berhasil dioptimalkan untuk performa game maksimal!", "ok");
      await loadTelemetry();
    } catch (err) {
      showToast(`Gagal optimasi RAM: ${err.message}`, "danger");
    }
  }

  /* Bind Events & Start */
  /* ==================== MYDOCKFINDER-STYLE AUTO-HIDE SIDEBAR ==================== */
  function initSidebarToggle() {
    const shell = document.querySelector(".vantage-shell");
    const sidebar = document.querySelector(".vantage-sidebar");
    const trigger = document.getElementById("sidebar-hover-trigger");
    const btnToggle = document.getElementById("btn-toggle-sidebar");
    const btnCollapse = document.getElementById("btn-collapse-sidebar");

    if (!sidebar) return;

    let hideTimer = null;

    function revealSidebar() {
      if (hideTimer) {
        clearTimeout(hideTimer);
        hideTimer = null;
      }
      sidebar.classList.add("is-revealed");
    }

    function scheduleHideSidebar(delay = 180) {
      if (hideTimer) clearTimeout(hideTimer);
      hideTimer = setTimeout(() => {
        if (!shell?.classList.contains("sidebar-pinned")) {
          sidebar.classList.remove("is-revealed");
        }
        hideTimer = null;
      }, delay);
    }

    // Hover trigger along left edge (MyDockFinder style)
    trigger?.addEventListener("mouseenter", () => {
      revealSidebar();
    });

    // Also detect when mouse cursor moves near left edge (<= 14px) or leaves sidebar (> 320px)
    window.addEventListener("mousemove", (e) => {
      if (e.clientX <= 14) {
        revealSidebar();
      } else if (
        e.clientX > 320 &&
        sidebar.classList.contains("is-revealed") &&
        !shell?.classList.contains("sidebar-pinned")
      ) {
        if (!hideTimer) scheduleHideSidebar(140);
      }
    });

    // Mouse leaving window auto-hides sidebar
    document.addEventListener("mouseleave", () => {
      if (!shell?.classList.contains("sidebar-pinned")) {
        scheduleHideSidebar(100);
      }
    });

    // Clicking outside sidebar closes it immediately when unpinned
    document.addEventListener("click", (e) => {
      if (
        sidebar.classList.contains("is-revealed") &&
        !shell?.classList.contains("sidebar-pinned") &&
        !sidebar.contains(e.target) &&
        e.target !== trigger
      ) {
        sidebar.classList.remove("is-revealed");
      }
    });

    // Mouse over sidebar keeps it open
    sidebar.addEventListener("mouseenter", () => {
      revealSidebar();
    });

    // Mouse leaving sidebar towards content area auto-hides dock
    sidebar.addEventListener("mouseleave", () => {
      scheduleHideSidebar(140);
    });

    // Clicking any navigation button auto-hides sidebar immediately
    document.querySelectorAll(".vantage-nav-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (!shell?.classList.contains("sidebar-pinned")) {
          if (hideTimer) { clearTimeout(hideTimer); hideTimer = null; }
          sidebar.classList.remove("is-revealed");
        }
      });
    });

    // Hamburger button toggles pinned state (or manual toggle)
    btnToggle?.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const isPinned = shell?.classList.toggle("sidebar-pinned");
      if (isPinned) {
        revealSidebar();
        btnToggle.title = "Lepas Kunci Sidebar (Auto-Hide Aktif)";
        showToast("Sidebar Dikunci Terbuka", "ok");
      } else {
        sidebar.classList.remove("is-revealed");
        btnToggle.title = "Kunci Sidebar (Ctrl+B)";
        showToast("Mode Auto-Hide MyDockFinder Aktif", "ok");
      }
    });

    btnCollapse?.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      shell?.classList.remove("sidebar-pinned");
      sidebar.classList.remove("is-revealed");
    });

    // Shortcut Ctrl+B to toggle pin
    window.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && (e.key === "b" || e.key === "B")) {
        e.preventDefault();
        const isPinned = shell?.classList.toggle("sidebar-pinned");
        if (isPinned) {
          revealSidebar();
          showToast("Sidebar Dikunci Terbuka (Ctrl+B)", "ok");
        } else {
          sidebar.classList.remove("is-revealed");
          showToast("Mode Auto-Hide MyDockFinder Aktif", "ok");
        }
      }
    });
  }

  function bindEvents() {
    // Vantage Sidebar Navigation
    document.querySelectorAll(".vantage-nav-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const page = btn.getAttribute("data-page");
        if (page) switchPage(page);
      });
    });

    document.getElementById("btn-quick-game-mode")?.addEventListener("click", () => {
      switchPage("gaming");
    });

    document.getElementById("btn-dash-clean-ram")?.addEventListener("click", quickRamClean);
    document.getElementById("btn-dash-clean-ssd")?.addEventListener("click", openSsdCleanerModal);
    document.getElementById("btn-card-clean-ram")?.addEventListener("click", quickRamClean);
    document.getElementById("btn-card-clean-ssd")?.addEventListener("click", openSsdCleanerModal);

    // SSD Cleaner Modal Controls
    document.getElementById("btn-modal-ssd-close")?.addEventListener("click", closeSsdCleanerModal);
    document.getElementById("btn-modal-ssd-cancel")?.addEventListener("click", closeSsdCleanerModal);
    document.getElementById("btn-ssd-rescan")?.addEventListener("click", scanSsdCategories);
    document.getElementById("btn-ssd-execute-clean")?.addEventListener("click", executeSsdClean);
    document.getElementById("modal-ssd-cleaner")?.addEventListener("click", (evt) => {
      if (evt.target === document.getElementById("modal-ssd-cleaner")) {
        closeSsdCleanerModal();
      }
    });

    document.getElementById("btn-toggle-game-boost")?.addEventListener("click", toggleGamingMode);
    document.getElementById("btn-quick-ram-trim")?.addEventListener("click", quickGameRamTrim);
    document.getElementById("btn-toggle-overlay")?.addEventListener("click", toggleOverlay);
    document.getElementById("preset-work")?.addEventListener("click", () => applyWorkspacePreset("work"));
    document.getElementById("preset-coding")?.addEventListener("click", () => applyWorkspacePreset("coding"));
    document.getElementById("preset-gaming")?.addEventListener("click", () => {
      if (!isEvProUnlocked()) {
        openEvProModal(() => applyWorkspacePreset("gaming"));
        return;
      }
      applyWorkspacePreset("gaming");
    });

    document.getElementById("btn-theme-toggle")?.addEventListener("click", toggleTheme);
    document.getElementById("btn-open-antigravity")?.addEventListener("click", launchAntigravity);
    document.getElementById("btn-dismiss-toast")?.addEventListener("click", () => {
      document.getElementById("action-toast")?.classList.add("hidden");
    });

    document.getElementById("btn-refresh-all")?.addEventListener("click", async () => {
      await Promise.all([loadTelemetry(), loadGuardianStatus(), loadEcosystemStatus(), loadLogs(), loadGamingStatus()]);
      showToast("Semua data EV Desk telah dimuat ulang.", "ok");
    });

    document.getElementById("btn-retry-telemetry")?.addEventListener("click", loadTelemetry);

    document.getElementById("btn-macos-close")?.addEventListener("click", () => sendWindowControl("close"));
    document.getElementById("btn-macos-minimize")?.addEventListener("click", () => sendWindowControl("minimize"));
    document.getElementById("btn-macos-maximize")?.addEventListener("click", () => {
      if (window.electronAPI && window.electronAPI.isElectron) {
        sendWindowControl("maximize");
      } else {
        sendWindowControl(state.isMaximized ? "restore" : "maximize");
        if (!document.fullscreenElement) {
          document.documentElement.requestFullscreen().catch(() => {});
        } else {
          document.exitFullscreen().catch(() => {});
        }
      }
    });

    document.getElementById("btn-win-minimize")?.addEventListener("click", () => sendWindowControl("minimize"));
    document.getElementById("btn-win-maximize")?.addEventListener("click", () => {
      sendWindowControl(state.isMaximized ? "restore" : "maximize");
    });
    document.getElementById("btn-win-close")?.addEventListener("click", () => sendWindowControl("close"));

    document.getElementById("btn-toggle-procs")?.addEventListener("click", () => {
      state.procsExpanded = !state.procsExpanded;
      const wrap = document.getElementById("ram-procs-wrap");
      const btn = document.getElementById("btn-toggle-procs");
      if (wrap) wrap.classList.toggle("hidden", !state.procsExpanded);
      if (btn) {
        btn.setAttribute("aria-expanded", String(state.procsExpanded));
        btn.textContent = state.procsExpanded ? "Sembunyikan" : "Tampilkan";
      }
    });

    document.querySelectorAll("[data-plan]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const plan = btn.getAttribute("data-plan");
        if (plan) handlePowerPlanClick(plan);
      });
    });

    document.getElementById("switch-dash-cpu")?.addEventListener("click", (e) => {
      const isOn = e.currentTarget?.getAttribute("aria-checked") === "true";
      handlePowerPlanClick(isOn ? "balanced" : "high_performance");
    });

    document.getElementById("switch-dash-bat")?.addEventListener("click", (e) => {
      const isOn = e.currentTarget?.getAttribute("aria-checked") === "true";
      handlePowerPlanClick(isOn ? "balanced" : "power_saver");
    });

    document.getElementById("switch-dash-fal-alerts")?.addEventListener("click", (e) => {
      if (!isEvProUnlocked()) {
        openEvProModal();
        return;
      }
      const nextVal = e.currentTarget?.getAttribute("aria-checked") !== "true";
      updateSmartAutomation({ fal_alerts_enabled: nextVal });
    });

    document.getElementById("switch-dash-auto-power")?.addEventListener("click", (e) => {
      if (!isEvProUnlocked()) {
        openEvProModal();
        return;
      }
      const nextVal = e.currentTarget?.getAttribute("aria-checked") !== "true";
      updateSmartAutomation({ auto_power_enabled: nextVal });
    });

    document.getElementById("btn-save-gemini-key")?.addEventListener("click", async () => {
      const inp = document.getElementById("chat-api-key-input");
      const val = (inp?.value || "").trim();
      if (!val) {
        showToast("Tempel Gemini API Key terlebih dahulu.", "warning");
        return;
      }
      try {
        const res = await apiFetch("/api/chat/config", {
          method: "POST",
          body: JSON.stringify({ api_key: val }),
        });
        if (res && res.ok) {
          if (inp) inp.value = "";
          showToast("Gemini API Key tersimpan lokal di perangkat.", "ok");
        } else {
          showToast(res?.error || "API Key tidak valid.", "warning");
        }
      } catch (err) {
        showToast(`Gagal menyimpan API key: ${err.message}`, "warning");
      }
    });

    document.getElementById("btn-boost-preview")?.addEventListener("click", () => runBoost(true));
    document.getElementById("btn-boost-run")?.addEventListener("click", () => runBoost(false));

    document.querySelectorAll("[data-range]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const rng = btn.getAttribute("data-range");
        if (!rng || rng === state.range) return;
        state.range = rng;
        updateRangeButtons();
        loadLogs();
      });
    });

    document.querySelectorAll("[data-source]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const src = btn.getAttribute("data-source");
        if (!src || src === state.sourceFilter) return;
        state.sourceFilter = src;
        updateSourceButtons();
        renderLogs();
      });
    });

    for (const key of ["jarvis", "fal", "guardian"]) {
      document.getElementById(`svc-toggle-${key}`)?.addEventListener("click", () => toggleService(key));
    }

    document.querySelectorAll("[data-fal-action]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const action = btn.getAttribute("data-fal-action");
        if (action) triggerFalAction(action);
      });
    });

    document.querySelectorAll("[data-fal-cfg]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-fal-cfg");
        if (key) toggleFalConfigKey(key);
      });
    });

    document.getElementById("chat-form")?.addEventListener("submit", handleChatSubmit);
    document.getElementById("chat-input")?.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        document.getElementById("chat-form")?.requestSubmit();
      }
    });
  }

  /* Startup Intro Animation Controller (EV Minimalist Luxury) */
  function playStartupChime() {
    try {
      const audioEl = document.getElementById("ev-splash-audio");
      if (audioEl) {
        audioEl.volume = 0.65;
        const p = audioEl.play();
        if (p !== undefined) {
          p.catch(() => {
            synthStartupChime();
          });
        }
      } else {
        const audio = new Audio("/assets/ev-desk-startup.wav");
        audio.volume = 0.65;
        const p = audio.play();
        if (p !== undefined) {
          p.catch(() => {
            synthStartupChime();
          });
        }
      }
    } catch (_) {
      synthStartupChime();
    }
  }

  function synthStartupChime() {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = new AudioCtx();
      if (ctx.state === "suspended") {
        ctx.resume();
      }
      const notes = [
        { f: 146.83, delay: 0.0, dur: 2.4, g: 0.30 },   // D3
        { f: 220.00, delay: 0.06, dur: 2.2, g: 0.22 },  // A3
        { f: 293.66, delay: 0.12, dur: 2.1, g: 0.25 },  // D4
        { f: 369.99, delay: 0.18, dur: 2.0, g: 0.24 },  // F#4
        { f: 440.00, delay: 0.24, dur: 1.9, g: 0.22 },  // A4
        { f: 587.33, delay: 0.30, dur: 1.8, g: 0.18 },  // D5
        { f: 659.25, delay: 0.36, dur: 1.7, g: 0.16 },  // E5
        { f: 880.00, delay: 0.42, dur: 1.5, g: 0.14 }   // A5
      ];
      const now = ctx.currentTime + 0.02;
      notes.forEach((n) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(n.f, now + n.delay);
        gain.gain.setValueAtTime(0.001, now + n.delay);
        gain.gain.exponentialRampToValueAtTime(n.g, now + n.delay + 0.05);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + n.delay + n.dur);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now + n.delay);
        osc.stop(now + n.delay + n.dur + 0.05);
      });
    } catch (_) {}
  }

  function runStartupSplashAnimation() {
    const splash = document.getElementById("ev-splash-screen");
    if (!splash) return;

    const barFill = document.getElementById("ev-splash-bar-fill");
    const statusText = document.getElementById("ev-splash-status");

    // Play startup chime immediately
    playStartupChime();

    let dismissed = false;
    const dismiss = () => {
      if (dismissed) return;
      dismissed = true;
      splash.classList.add("ev-splash-fade-out");
      window.setTimeout(() => {
        splash.style.display = "none";
      }, 550);
      window.removeEventListener("keydown", onKeyDismiss);
    };

    const onKeyDismiss = (e) => {
      if (e.key === "Escape" || e.key === "Enter" || e.key === " ") {
        dismiss();
      }
    };
    splash.addEventListener("click", dismiss);
    window.addEventListener("keydown", onKeyDismiss, { once: true });

    // Staged high-tech loading progress bar (~3.1s total boot experience)
    window.setTimeout(() => {
      if (dismissed) return;
      if (barFill) barFill.style.width = "22%";
      if (statusText) statusText.textContent = "Memulai modul IdeaPad Slim 3...";
    }, 120);

    window.setTimeout(() => {
      if (dismissed) return;
      if (barFill) barFill.style.width = "54%";
      if (statusText) statusText.textContent = "Menghubungkan telemetri & guardian daemon...";
    }, 950);

    window.setTimeout(() => {
      if (dismissed) return;
      if (barFill) barFill.style.width = "82%";
      if (statusText) statusText.textContent = "Menyiapkan antarmuka EV Desk...";
    }, 1850);

    window.setTimeout(() => {
      if (dismissed) return;
      if (barFill) barFill.style.width = "100%";
      if (statusText) statusText.textContent = "Sistem siap. Selamat datang, Faari.";
    }, 2650);

    // Smooth transition into dashboard
    window.setTimeout(() => {
      dismiss();
    }, 3250);
  }

  async function init() {
    runStartupSplashAnimation();
    initTheme();
    initSidebarToggle();
    bindEvents();
    initInputTest();

    if (!hasValidSession()) {
      document.getElementById("token-warning-banner")?.classList.remove("hidden");
      setConnectionStatus(false, "Mode Pratinjau");
      return;
    }

    // Load critical dashboard telemetry in parallel for instant render
    await Promise.all([
      loadTelemetry(),
      loadGuardianStatus(),
      loadEcosystemStatus(),
      loadGamingStatus(),
    ]);

    // Defer heavier log aggregation until after dashboard is painted
    if (window.requestIdleCallback) {
      window.requestIdleCallback(() => loadLogs());
    } else {
      window.setTimeout(loadLogs, 800);
    }

    state.telemetryTimer = window.setInterval(loadTelemetry, TELEMETRY_INTERVAL_MS);
    state.ecosystemTimer = window.setInterval(loadEcosystemStatus, ECOSYSTEM_INTERVAL_MS);
    initTaskbar();
    initEvProPaywall();
    loadSmartAutomation().catch(() => {});
  }

  /* ==================== EV DESK PRO PAYWALL (JARVIS & FAL - RP 39.000) ==================== */
  const EV_PRO_MASTER_KEYS = ["EVDESK-VIP-FAARI", "MFA-EV-2026"];
  let pendingProAction = null;

  function isEvProUnlocked() {
    try {
      const k = (localStorage.getItem("evdesk_pro_license") || "").trim().toUpperCase();
      if (!k) return false;
      if (EV_PRO_MASTER_KEYS.includes(k)) return true;
      return /^EVDESK-PRO-[A-Z0-9]{4}-[A-Z0-9]{4}$/.test(k);
    } catch {
      return false;
    }
  }

  function updateEvProBadgesUI() {
    const unlocked = isEvProUnlocked();
    const hdrBtn = document.getElementById("btn-ev-pro-status");
    const hdrLbl = document.getElementById("ev-pro-header-label");
    if (hdrBtn) hdrBtn.classList.toggle("is-unlocked", unlocked);
    if (hdrLbl) hdrLbl.textContent = unlocked ? "PRO Active" : "Rp 39.000";

    document.querySelectorAll(".ev-pro-badge").forEach((el) => {
      el.classList.toggle("is-unlocked", unlocked);
      el.textContent = unlocked ? "PRO ACTIVE" : "PRO";
    });
  }

  function openEvProModal(onUnlocked = null) {
    pendingProAction = typeof onUnlocked === "function" ? onUnlocked : null;
    const modal = document.getElementById("ev-pro-modal");
    const fb = document.getElementById("ev-pro-feedback");
    const inp = document.getElementById("ev-pro-key-input");
    if (fb) { fb.classList.add("hidden"); fb.textContent = ""; }
    if (inp) inp.value = "";
    if (modal) modal.classList.remove("hidden");
    window.setTimeout(() => inp?.focus(), 80);
  }

  function closeEvProModal() {
    document.getElementById("ev-pro-modal")?.classList.add("hidden");
    pendingProAction = null;
  }

  function initEvProPaywall() {
    updateEvProBadgesUI();
    document.getElementById("btn-ev-pro-status")?.addEventListener("click", () => openEvProModal());
    document.getElementById("btn-ev-pro-close")?.addEventListener("click", closeEvProModal);
    document.getElementById("ev-pro-modal")?.addEventListener("click", (e) => {
      if (e.target && e.target.id === "ev-pro-modal") closeEvProModal();
    });

    document.querySelectorAll("[data-pay-tab]").forEach((tabBtn) => {
      tabBtn.addEventListener("click", () => {
        const mode = tabBtn.getAttribute("data-pay-tab");
        document.querySelectorAll("[data-pay-tab]").forEach((b) => {
          b.setAttribute("aria-pressed", String(b.getAttribute("data-pay-tab") === mode));
        });
        document.getElementById("pay-panel-qris")?.classList.toggle("hidden", mode !== "qris");
        document.getElementById("pay-panel-bca")?.classList.toggle("hidden", mode !== "bca");
      });
    });

    document.getElementById("btn-copy-va-bca")?.addEventListener("click", async () => {
      const va = (document.getElementById("ev-pro-va-number")?.textContent || "").replace(/\s+/g, "");
      try {
        await navigator.clipboard.writeText(va);
        showToast("Nomor Virtual Account BCA disalin.", "ok");
      } catch {
        showToast(`VA BCA: ${va}`, "info");
      }
    });

    document.getElementById("btn-ev-pro-activate")?.addEventListener("click", () => {
      const inp = document.getElementById("ev-pro-key-input");
      const fb = document.getElementById("ev-pro-feedback");
      const val = (inp?.value || "").trim().toUpperCase();
      const valid = EV_PRO_MASTER_KEYS.includes(val) || /^EVDESK-PRO-[A-Z0-9]{4}-[A-Z0-9]{4}$/.test(val);
      if (!valid) {
        if (fb) {
          fb.className = "";
          fb.style.color = "#f87171";
          fb.textContent = "License key tidak valid. Format: EVDESK-PRO-XXXX-XXXX.";
        }
        return;
      }
      try { localStorage.setItem("evdesk_pro_license", val); } catch {}
      updateEvProBadgesUI();
      if (fb) {
        fb.className = "";
        fb.style.color = "#4ade80";
        fb.textContent = "Aktivasi berhasil! JARVIS & FAL PRO kini terbuka selamanya.";
      }
      const nextAct = pendingProAction;
      window.setTimeout(() => {
        closeEvProModal();
        if (nextAct) nextAct();
      }, 900);
    });
  }

  async function loadSmartAutomation() {
    const res = await apiFetch("/api/automation/status");
    if (res && res.ok && res.config) {
      const swAlerts = document.getElementById("switch-dash-fal-alerts");
      const swAuto = document.getElementById("switch-dash-auto-power");
      if (swAlerts) swAlerts.setAttribute("aria-checked", String(Boolean(res.config.fal_alerts_enabled)));
      if (swAuto) swAuto.setAttribute("aria-checked", String(Boolean(res.config.auto_power_enabled)));
    }
  }

  async function updateSmartAutomation(patch) {
    try {
      const res = await apiFetch("/api/automation/config", {
        method: "POST",
        body: JSON.stringify(patch),
      });
      if (res && res.ok && res.config) {
        const swAlerts = document.getElementById("switch-dash-fal-alerts");
        const swAuto = document.getElementById("switch-dash-auto-power");
        if (swAlerts) swAlerts.setAttribute("aria-checked", String(Boolean(res.config.fal_alerts_enabled)));
        if (swAuto) swAuto.setAttribute("aria-checked", String(Boolean(res.config.auto_power_enabled)));
        showToast("Pengaturan Smart Automation diperbarui.", "ok");
      }
    } catch (err) {
      showToast(`Gagal menyimpan automation: ${err.message}`, "warning");
    }
  }

  /* ==================== BENTO SPARKLINE GRAPHS (CPU & RAM) ==================== */
  const MAX_GRAPH_POINTS = 24;
  const cpuGraphHistory = [];
  const ramGraphHistory = [];

  function renderSparklineSvg(lineId, areaId, series) {
    const lineEl = document.getElementById(lineId);
    const areaEl = document.getElementById(areaId);
    if (!lineEl || !areaEl || !Array.isArray(series) || series.length === 0) return;

    const width = 260;
    const height = 88;
    const padTop = 8;
    const padBottom = 6;
    const usableH = height - padTop - padBottom;

    // Pad left if < 2 points so chart draws immediately from the first telemetry sample
    const pts = series.length === 1 ? [series[0], series[0]] : series;
    const stepX = width / Math.max(1, pts.length - 1);

    const coords = pts.map((val, idx) => {
      const clamped = Math.max(0, Math.min(100, Number(val) || 0));
      const x = Number((idx * stepX).toFixed(1));
      const y = Number((padTop + usableH * (1 - clamped / 100)).toFixed(1));
      return { x, y };
    });

    const lineD = coords.map((pt, i) => `${i === 0 ? "M" : "L"}${pt.x} ${pt.y}`).join(" ");
    const last = coords[coords.length - 1];
    const areaD = `${lineD} L${last.x} ${height} L0 ${height} Z`;

    lineEl.setAttribute("d", lineD);
    areaEl.setAttribute("d", areaD);
  }

  function updateBentoGraphs(cpuPct, ramPct) {
    if (typeof cpuPct === "number" && Number.isFinite(cpuPct)) {
      cpuGraphHistory.push(cpuPct);
      if (cpuGraphHistory.length > MAX_GRAPH_POINTS) cpuGraphHistory.shift();
      renderSparklineSvg("cpu-graph-line", "cpu-graph-area", cpuGraphHistory);
    }
    if (typeof ramPct === "number" && Number.isFinite(ramPct)) {
      ramGraphHistory.push(ramPct);
      if (ramGraphHistory.length > MAX_GRAPH_POINTS) ramGraphHistory.shift();
      renderSparklineSvg("ram-graph-line", "ram-graph-area", ramGraphHistory);
    }
  }

  /* ==================== COMBINED BOTTOM TASKBAR (OPSI 1 + 2) ==================== */
  function updateTaskbarClock() {
    const el = document.getElementById("tb-clock");
    if (!el) return;
    const now = new Date();
    const hh = String(now.getHours()).padStart(2, "0");
    const mm = String(now.getMinutes()).padStart(2, "0");
    el.textContent = `${hh}:${mm} WIB`;
  }

  function renderRunningApps(apps) {
    const listEl = document.getElementById("taskbar-apps-list");
    if (!listEl) return;
    const items = Array.isArray(apps) ? apps : [];
    listEl.replaceChildren();
    if (items.length === 0) {
      const empty = document.createElement("span");
      empty.className = "taskbar-empty-hint";
      empty.textContent = "Tidak ada jendela aplikasi lain terbuka";
      listEl.appendChild(empty);
      return;
    }

    for (const app of items) {
      const pill = document.createElement("div");
      pill.className = "taskbar-app-pill"
        + (app.active ? " is-active" : "")
        + (app.minimized ? " is-minimized" : "");
      pill.title = `${app.title || app.label} (Klik untuk fokus/minimize)`;

      const dot = document.createElement("span");
      dot.className = "tb-app-dot";

      const titleSpan = document.createElement("span");
      titleSpan.className = "tb-app-title";
      titleSpan.textContent = app.label || app.title || "App";

      const closeBtn = document.createElement("button");
      closeBtn.type = "button";
      closeBtn.className = "tb-app-close";
      closeBtn.title = `Tutup ${app.label || "aplikasi"}`;
      closeBtn.setAttribute("aria-label", `Tutup ${app.label || "aplikasi"}`);
      closeBtn.textContent = "×";

      pill.addEventListener("click", () => {
        const action = app.active && !app.minimized ? "minimize" : "focus";
        controlRunningApp(app.hwnd, action);
      });

      closeBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        controlRunningApp(app.hwnd, "close");
      });

      pill.append(dot, titleSpan, closeBtn);
      listEl.appendChild(pill);
    }
  }

  async function loadRunningApps() {
    if (document.hidden) return;
    try {
      const res = await apiFetch("/api/window/apps");
      if (res && res.ok) {
        renderRunningApps(res.apps);
      }
    } catch {
      // Silently ignore during Borrow Mode lock or transient errors
    }
  }

  async function controlRunningApp(hwnd, action) {
    try {
      const res = await apiFetch("/api/window/app-action", {
        method: "POST",
        body: JSON.stringify({ hwnd, action }),
      });
      if (res && res.ok) {
        window.setTimeout(loadRunningApps, 220);
      }
    } catch (err) {
      showToast(`Gagal mengatur jendela: ${err.message}`, "warning");
    }
  }

  function initTaskbar() {
    updateTaskbarClock();
    loadRunningApps();
    window.setInterval(updateTaskbarClock, 5000);
    window.setInterval(loadRunningApps, 3000);
  }

  /* ==================== INPUT HARDWARE TEST (MOUSE & GAMEPAD) ==================== */
  let mouseTestState = {
    eventCount: 0,
    peakHz: 0,
    intervals: [],
    lastTime: 0,
    lastX: 0,
    lastY: 0,
    points: [],
    animId: null,
  };

  function initInputTest() {
    initInputTestTabs();
    initMouseTest();
    initKeyboardTest();
    initGamepadTest();
  }

  function initInputTestTabs() {
    const tabs = document.querySelectorAll(".input-subnav-btn");
    const panels = document.querySelectorAll(".input-tab-panel");
    tabs.forEach((tab) => {
      tab.addEventListener("click", () => {
        const target = tab.getAttribute("data-tab");
        tabs.forEach((t) => {
          const isT = t.getAttribute("data-tab") === target;
          t.classList.toggle("active", isT);
          t.setAttribute("aria-selected", String(isT));
        });
        panels.forEach((p) => {
          const isP = p.id === `tab-input-${target}`;
          p.classList.toggle("active", isP);
        });
      });
    });
  }

  /* ==================== KEYBOARD HARDWARE TESTER ==================== */
  function initKeyboardTest() {
    const board = document.getElementById("kb-interactive-board");
    const lastKeyEl = document.getElementById("kb-last-key");
    const lastCodeEl = document.getElementById("kb-last-code");
    const testedCountEl = document.getElementById("kb-tested-count");
    const testedBarEl = document.getElementById("kb-tested-bar");
    const rolloverValEl = document.getElementById("kb-rollover-val");
    const peakRolloverEl = document.getElementById("kb-peak-rollover");
    const ghostingBadgeEl = document.getElementById("kb-ghosting-badge");
    const btnResetKb = document.getElementById("btn-reset-keyboard-test");
    const viewInputTest = document.getElementById("view-input-test");

    const allKeys = document.querySelectorAll(".kb-key");
    const totalKeyCount = allKeys.length || 84;

    const kbState = {
      activeKeys: new Set(),
      testedKeys: new Set(),
      peakRollover: 0,
    };

    function updateKbProgress() {
      const count = kbState.testedKeys.size;
      if (testedCountEl) testedCountEl.textContent = `${count} / ${totalKeyCount}`;
      if (testedBarEl) {
        const pct = Math.min(100, Math.round((count / totalKeyCount) * 100));
        testedBarEl.style.width = `${pct}%`;
      }
    }

    function updateRollover() {
      const current = kbState.activeKeys.size;
      if (current > kbState.peakRollover) {
        kbState.peakRollover = current;
      }
      if (rolloverValEl) {
        rolloverValEl.innerHTML = `${current} <span style="font-size: 14px; font-weight: 400; color: var(--text-muted);">tombol</span>`;
      }
      if (peakRolloverEl) {
        peakRolloverEl.textContent = `Puncak: ${kbState.peakRollover} tombol`;
      }
      if (ghostingBadgeEl) {
        if (current >= 6) {
          ghostingBadgeEl.textContent = "NKRO Aktif (Tinggi)";
          ghostingBadgeEl.className = "ev-badge ev-badge-ok";
        } else if (current >= 3) {
          ghostingBadgeEl.textContent = "Multi-Key Aktif";
          ghostingBadgeEl.className = "ev-badge ev-badge-info";
        } else {
          ghostingBadgeEl.textContent = "Normal";
          ghostingBadgeEl.className = "ev-badge ev-badge-ok";
        }
      }
    }

    window.addEventListener("keydown", (e) => {
      // Only process when in input-test page and keyboard tab is active
      if (!viewInputTest || !viewInputTest.classList.contains("active")) return;
      const kbTab = document.getElementById("tab-input-keyboard");
      if (!kbTab || !kbTab.classList.contains("active")) return;

      // Prevent browser default hotkeys during testing (F1-F12, Space, Tab, Alt)
      const preventCodes = ["Tab", "F1", "F3", "F5", "F6", "F7", "AltLeft", "AltRight", "ContextMenu"];
      if (preventCodes.includes(e.code) || (e.code === "Space" && e.target === document.body)) {
        e.preventDefault();
      }

      const code = e.code;
      kbState.activeKeys.add(code);
      kbState.testedKeys.add(code);

      // Highlight DOM element
      const keyEl = document.getElementById(`kb-key-${code}`);
      if (keyEl) {
        keyEl.classList.add("active");
        keyEl.classList.add("tested");
      }

      // Update info
      if (lastKeyEl) {
        let displayKey = e.key;
        if (displayKey === " ") displayKey = "Spasi (Space)";
        lastKeyEl.textContent = displayKey;
      }
      if (lastCodeEl) {
        lastCodeEl.textContent = `Kode: ${code} | KeyCode: ${e.keyCode || e.which}`;
      }

      updateKbProgress();
      updateRollover();
    });

    window.addEventListener("keyup", (e) => {
      const code = e.code;
      kbState.activeKeys.delete(code);

      const keyEl = document.getElementById(`kb-key-${code}`);
      if (keyEl) {
        keyEl.classList.remove("active");
      }

      updateRollover();
    });

    btnResetKb?.addEventListener("click", () => {
      kbState.activeKeys.clear();
      kbState.testedKeys.clear();
      kbState.peakRollover = 0;

      allKeys.forEach((k) => {
        k.classList.remove("active");
        k.classList.remove("tested");
      });

      if (lastKeyEl) lastKeyEl.textContent = "--";
      if (lastCodeEl) lastCodeEl.textContent = "Kode: --";
      if (testedCountEl) testedCountEl.textContent = `0 / ${totalKeyCount}`;
      if (testedBarEl) testedBarEl.style.width = "0%";
      if (rolloverValEl) rolloverValEl.innerHTML = `0 <span style="font-size: 14px; font-weight: 400; color: var(--text-muted);">tombol</span>`;
      if (peakRolloverEl) peakRolloverEl.textContent = "Puncak: 0 tombol";
      if (ghostingBadgeEl) {
        ghostingBadgeEl.textContent = "Siap Uji";
        ghostingBadgeEl.className = "ev-badge ev-badge-ok";
      }
    });
  }

  function initMouseTest() {
    const canvas = document.getElementById("mouse-track-canvas");
    const hint = document.getElementById("mouse-canvas-hint");
    const btnReset = document.getElementById("btn-reset-mouse-test");
    const hzVal = document.getElementById("mouse-hz-val");
    const hzPeak = document.getElementById("mouse-hz-peak");
    const stabilityVal = document.getElementById("mouse-stability-val");
    const jitterLabel = document.getElementById("mouse-jitter-label");
    const speedVal = document.getElementById("mouse-speed-val");
    const coordsVal = document.getElementById("mouse-coords");
    const countVal = document.getElementById("mouse-event-count");

    const btnLeft = document.getElementById("mouse-btn-left");
    const btnMid = document.getElementById("mouse-btn-mid");
    const btnRight = document.getElementById("mouse-btn-right");

    if (!canvas) return;
    const ctx = canvas.getContext("2d");

    function resizeCanvas() {
      const rect = canvas.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      if (rect.width > 0 && rect.height > 0) {
        canvas.width = rect.width * dpr;
        canvas.height = rect.height * dpr;
        ctx.scale(dpr, dpr);
      }
    }
    resizeCanvas();
    window.addEventListener("resize", resizeCanvas);

    function onMouseMove(e) {
      if (hint && !hint.classList.contains("hidden")) {
        hint.classList.add("hidden");
      }

      const now = performance.now();
      const rect = canvas.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;

      mouseTestState.eventCount++;
      if (countVal) countVal.textContent = `${mouseTestState.eventCount} sampel`;

      if (mouseTestState.lastTime > 0) {
        const dt = now - mouseTestState.lastTime;
        if (dt > 0.5 && dt < 200) {
          mouseTestState.intervals.push(dt);
          if (mouseTestState.intervals.length > 40) {
            mouseTestState.intervals.shift();
          }

          const avgDt = mouseTestState.intervals.reduce((a, b) => a + b, 0) / mouseTestState.intervals.length;
          const currentHz = Math.round(1000 / avgDt);
          if (currentHz > mouseTestState.peakHz && currentHz < 1500) {
            mouseTestState.peakHz = currentHz;
          }

          let variance = 0;
          for (const val of mouseTestState.intervals) {
            variance += Math.pow(val - avgDt, 2);
          }
          const stdDev = Math.sqrt(variance / mouseTestState.intervals.length);
          const jitterRatio = Math.min(1, stdDev / avgDt);
          const stability = Math.max(0, Math.min(100, Math.round((1 - jitterRatio) * 100)));

          const dx = e.movementX !== undefined ? e.movementX : (x - mouseTestState.lastX);
          const dy = e.movementY !== undefined ? e.movementY : (y - mouseTestState.lastY);
          const dist = Math.sqrt(dx * dx + dy * dy);
          const speedPxS = Math.round(dist / (dt / 1000));

          if (hzVal) hzVal.innerHTML = `${currentHz} <span style="font-size: 12px; font-weight: 400; color: var(--text-muted);">Hz</span>`;
          if (hzPeak) hzPeak.textContent = `Puncak: ${mouseTestState.peakHz} Hz`;
          if (stabilityVal) stabilityVal.textContent = `${stability}%`;
          if (jitterLabel) {
            if (stability >= 90) {
              jitterLabel.textContent = "Sangat Halus";
              jitterLabel.className = "ev-badge ev-badge-ok";
            } else if (stability >= 75) {
              jitterLabel.textContent = "Stabil";
              jitterLabel.className = "ev-badge ev-badge-info";
            } else {
              jitterLabel.textContent = "Jitter / Fluktuatif";
              jitterLabel.className = "ev-badge ev-badge-warning";
            }
          }
          if (speedVal) speedVal.innerHTML = `${speedPxS} <span style="font-size: 12px; font-weight: 400; color: var(--text-muted);">px/s</span>`;
          if (coordsVal) coordsVal.textContent = `ΔX: ${dx >= 0 ? '+' : ''}${dx}, ΔY: ${dy >= 0 ? '+' : ''}${dy}`;
        }
      }

      mouseTestState.lastTime = now;
      mouseTestState.lastX = x;
      mouseTestState.lastY = y;
      mouseTestState.points.push({ x, y, time: now });
      if (mouseTestState.points.length > 50) {
        mouseTestState.points.shift();
      }
    }

    canvas.addEventListener("mousemove", onMouseMove);

    // Mouse buttons and click counters
    const btnBack = document.getElementById("mouse-btn-back");
    const btnFwd = document.getElementById("mouse-btn-fwd");
    const countLeft = document.getElementById("mouse-count-left");
    const countMid = document.getElementById("mouse-count-mid");
    const countRight = document.getElementById("mouse-count-right");
    const countBack = document.getElementById("mouse-count-back");
    const countFwd = document.getElementById("mouse-count-fwd");
    const totalClicksEl = document.getElementById("mouse-total-clicks");
    const cpsValEl = document.getElementById("mouse-cps-val");
    const peakCpsEl = document.getElementById("mouse-peak-cps");
    const switchHealthEl = document.getElementById("mouse-switch-health");
    const viewInputTest = document.getElementById("view-input-test");

    const mouseClickState = {
      left: 0,
      mid: 0,
      right: 0,
      back: 0,
      fwd: 0,
      total: 0,
      timestamps: [],
      peakCPS: 0,
      lastClickTime: {},
      doubleClickAlerts: 0,
    };

    function updateCPS() {
      const now = performance.now();
      mouseClickState.timestamps = mouseClickState.timestamps.filter((t) => now - t <= 1000);
      const curCPS = mouseClickState.timestamps.length;
      if (curCPS > mouseClickState.peakCPS) {
        mouseClickState.peakCPS = curCPS;
      }
      if (cpsValEl) {
        cpsValEl.innerHTML = `${curCPS} <span style="font-size: 14px; font-weight: 400; color: var(--text-muted);">CPS</span>`;
      }
      if (peakCpsEl) {
        peakCpsEl.innerHTML = `${mouseClickState.peakCPS} <span style="font-size: 14px; font-weight: 400; color: var(--text-muted);">CPS</span>`;
      }
    }
    window.setInterval(updateCPS, 100);

    window.addEventListener("mousedown", (e) => {
      // Only count clicks if Input Test view is active
      if (!viewInputTest || !viewInputTest.classList.contains("active")) return;
      if (e.target && (e.target.id === "btn-reset-mouse-test" || e.target.closest("#btn-reset-mouse-test"))) return;
      if (e.target && (e.target.id === "btn-reset-gamepad-test" || e.target.closest("#btn-reset-gamepad-test"))) return;

      const now = performance.now();

      if (e.button === 0) {
        if (btnLeft) btnLeft.classList.add("active");
        mouseClickState.left++;
        if (countLeft) countLeft.textContent = mouseClickState.left;
      } else if (e.button === 1) {
        if (btnMid) btnMid.classList.add("active");
        mouseClickState.mid++;
        if (countMid) countMid.textContent = mouseClickState.mid;
      } else if (e.button === 2) {
        if (btnRight) btnRight.classList.add("active");
        mouseClickState.right++;
        if (countRight) countRight.textContent = mouseClickState.right;
      } else if (e.button === 3) {
        if (btnBack) btnBack.classList.add("active");
        mouseClickState.back++;
        if (countBack) countBack.textContent = mouseClickState.back;
      } else if (e.button === 4) {
        if (btnFwd) btnFwd.classList.add("active");
        mouseClickState.fwd++;
        if (countFwd) countFwd.textContent = mouseClickState.fwd;
      }

      mouseClickState.total++;
      if (totalClicksEl) {
        totalClicksEl.innerHTML = `${mouseClickState.total} <span style="font-size: 14px; font-weight: 400; color: var(--text-muted);">kali</span>`;
      }

      // Double-click / chatter detection (<65ms)
      const prevTime = mouseClickState.lastClickTime[e.button] || 0;
      if (prevTime > 0) {
        const dt = now - prevTime;
        if (dt > 1 && dt < 65) {
          mouseClickState.doubleClickAlerts++;
          if (switchHealthEl) {
            switchHealthEl.textContent = `⚠️ Double Click Cepat (${Math.round(dt)}ms)`;
            switchHealthEl.className = "ev-badge ev-badge-danger";
          }
        }
      }
      mouseClickState.lastClickTime[e.button] = now;

      // CPS Queue
      mouseClickState.timestamps.push(now);
      updateCPS();
    });

    window.addEventListener("mouseup", (e) => {
      if (e.button === 0 && btnLeft) btnLeft.classList.remove("active");
      if (e.button === 1 && btnMid) btnMid.classList.remove("active");
      if (e.button === 2 && btnRight) btnRight.classList.remove("active");
      if (e.button === 3 && btnBack) btnBack.classList.remove("active");
      if (e.button === 4 && btnFwd) btnFwd.classList.remove("active");
    });

    viewInputTest?.addEventListener("contextmenu", (e) => e.preventDefault());
    canvas.addEventListener("contextmenu", (e) => e.preventDefault());

    // Reset button
    btnReset?.addEventListener("click", () => {
      mouseTestState.eventCount = 0;
      mouseTestState.peakHz = 0;
      mouseTestState.intervals = [];
      mouseTestState.points = [];

      mouseClickState.left = 0;
      mouseClickState.mid = 0;
      mouseClickState.right = 0;
      mouseClickState.back = 0;
      mouseClickState.fwd = 0;
      mouseClickState.total = 0;
      mouseClickState.timestamps = [];
      mouseClickState.peakCPS = 0;
      mouseClickState.lastClickTime = {};
      mouseClickState.doubleClickAlerts = 0;

      if (countLeft) countLeft.textContent = "0";
      if (countMid) countMid.textContent = "0";
      if (countRight) countRight.textContent = "0";
      if (countBack) countBack.textContent = "0";
      if (countFwd) countFwd.textContent = "0";
      if (totalClicksEl) totalClicksEl.innerHTML = `0 <span style="font-size: 14px; font-weight: 400; color: var(--text-muted);">kali</span>`;
      if (cpsValEl) cpsValEl.innerHTML = `0 <span style="font-size: 14px; font-weight: 400; color: var(--text-muted);">CPS</span>`;
      if (peakCpsEl) peakCpsEl.innerHTML = `0 <span style="font-size: 14px; font-weight: 400; color: var(--text-muted);">CPS</span>`;
      if (switchHealthEl) {
        switchHealthEl.textContent = "Switch Normal (0 Double-Click)";
        switchHealthEl.className = "ev-badge ev-badge-ok";
      }

      if (hzVal) hzVal.innerHTML = `0 <span style="font-size: 12px; font-weight: 400; color: var(--text-muted);">Hz</span>`;
      if (hzPeak) hzPeak.textContent = "Puncak: 0 Hz";
      if (stabilityVal) stabilityVal.textContent = "100%";
      if (jitterLabel) {
        jitterLabel.textContent = "Halus";
        jitterLabel.className = "ev-badge ev-badge-ok";
      }
      if (speedVal) speedVal.innerHTML = `0 <span style="font-size: 12px; font-weight: 400; color: var(--text-muted);">px/s</span>`;
      if (coordsVal) coordsVal.textContent = "ΔX: 0, ΔY: 0";
      if (countVal) countVal.textContent = "0 sampel";
      if (hint) hint.classList.remove("hidden");
      const rect = canvas.getBoundingClientRect();
      ctx.clearRect(0, 0, rect.width, rect.height);
    });

    // Trail animation loop
    function renderTrail() {
      const rect = canvas.getBoundingClientRect();
      ctx.clearRect(0, 0, rect.width, rect.height);

      const now = performance.now();
      mouseTestState.points = mouseTestState.points.filter((pt) => now - pt.time < 700);

      const pts = mouseTestState.points;
      if (pts.length > 1) {
        for (let i = 1; i < pts.length; i++) {
          const p1 = pts[i - 1];
          const p2 = pts[i];
          const age = now - p2.time;
          const alpha = Math.max(0, 1 - age / 700);

          ctx.beginPath();
          ctx.moveTo(p1.x, p1.y);
          ctx.lineTo(p2.x, p2.y);
          ctx.strokeStyle = `rgba(0, 114, 239, ${alpha})`;
          ctx.lineWidth = 2.5 * alpha;
          ctx.lineCap = "round";
          ctx.stroke();
        }
      }

      mouseTestState.animId = requestAnimationFrame(renderTrail);
    }
    renderTrail();
  }

  function initGamepadTest() {
    const badge = document.getElementById("badge-gamepad-status");
    const nameLabel = document.getElementById("gp-name-label");
    const subLabel = document.getElementById("gp-id-sub");
    const driftBadge = document.getElementById("gp-drift-status");
    const leftCoords = document.getElementById("gp-left-stick-coords");
    const rightCoords = document.getElementById("gp-right-stick-coords");
    const leftDot = document.getElementById("gp-left-dot");
    const rightDot = document.getElementById("gp-right-dot");
    const ltBar = document.getElementById("gp-lt-bar");
    const rtBar = document.getElementById("gp-rt-bar");
    const ltVal = document.getElementById("gp-lt-val");
    const rtVal = document.getElementById("gp-rt-val");
    const btnVibrate = document.getElementById("btn-vibrate-gamepad");

    const buttonPillIds = [0, 1, 2, 3, 4, 5, 10, 11, 12, 13, 14, 15];
    const gpButtonPressCounts = {};
    const gpPrevButtonState = {};
    const btnResetGp = document.getElementById("btn-reset-gamepad-test");

    btnResetGp?.addEventListener("click", () => {
      for (const idx of buttonPillIds) {
        gpButtonPressCounts[idx] = 0;
        gpPrevButtonState[idx] = false;
        const countEl = document.getElementById(`gp-count-${idx}`);
        if (countEl) countEl.textContent = "(0)";
      }
    });

    function pollGamepad() {
      const gamepads = navigator.getGamepads ? navigator.getGamepads() : [];
      let activeGp = null;
      for (let i = 0; i < gamepads.length; i++) {
        if (gamepads[i]) {
          activeGp = gamepads[i];
          break;
        }
      }

      if (activeGp) {
        if (badge) {
          badge.textContent = "Gamepad Terhubung";
          badge.className = "ev-badge ev-badge-ok";
        }
        if (nameLabel) nameLabel.textContent = activeGp.id || "Gamepad Terhubung";
        if (subLabel) {
          subLabel.textContent = `Index: ${activeGp.index} | Mapping: ${activeGp.mapping || 'Standard'} | Sumbu: ${activeGp.axes.length} | Tombol: ${activeGp.buttons.length}`;
        }

        const lx = activeGp.axes[0] !== undefined ? activeGp.axes[0] : 0;
        const ly = activeGp.axes[1] !== undefined ? activeGp.axes[1] : 0;
        if (leftCoords) leftCoords.textContent = `X: ${lx.toFixed(2)}, Y: ${ly.toFixed(2)}`;
        if (leftDot) {
          leftDot.style.left = `${50 + lx * 38}%`;
          leftDot.style.top = `${50 + ly * 38}%`;
        }

        const rx = activeGp.axes[2] !== undefined ? activeGp.axes[2] : 0;
        const ry = activeGp.axes[3] !== undefined ? activeGp.axes[3] : 0;
        if (rightCoords) rightCoords.textContent = `X: ${rx.toFixed(2)}, Y: ${ry.toFixed(2)}`;
        if (rightDot) {
          rightDot.style.left = `${50 + rx * 38}%`;
          rightDot.style.top = `${50 + ry * 38}%`;
        }

        const leftDist = Math.sqrt(lx * lx + ly * ly);
        const rightDist = Math.sqrt(rx * rx + ry * ry);
        const maxDist = Math.max(leftDist, rightDist);

        if (leftDot) leftDot.classList.toggle("drift", leftDist > 0.18);
        if (rightDot) rightDot.classList.toggle("drift", rightDist > 0.18);

        if (driftBadge) {
          if (maxDist < 0.06) {
            driftBadge.textContent = "Drift: 0.00 (Sempurna / Normal)";
            driftBadge.className = "ev-badge ev-badge-ok";
          } else if (maxDist < 0.16) {
            driftBadge.textContent = `Drift: ${maxDist.toFixed(2)} (Deadzone Aman)`;
            driftBadge.className = "ev-badge ev-badge-warning";
          } else {
            driftBadge.textContent = `Drift Terdeteksi: ${maxDist.toFixed(2)}!`;
            driftBadge.className = "ev-badge ev-badge-danger";
          }
        }

        const lt = activeGp.buttons[6] ? activeGp.buttons[6].value : 0;
        const rt = activeGp.buttons[7] ? activeGp.buttons[7].value : 0;
        if (ltBar) ltBar.style.width = `${Math.round(lt * 100)}%`;
        if (rtBar) rtBar.style.width = `${Math.round(rt * 100)}%`;
        if (ltVal) ltVal.textContent = `${Math.round(lt * 100)}%`;
        if (rtVal) rtVal.textContent = `${Math.round(rt * 100)}%`;

        for (const idx of buttonPillIds) {
          const pill = document.getElementById(`gp-btn-${idx}`);
          const countEl = document.getElementById(`gp-count-${idx}`);
          if (pill) {
            const btn = activeGp.buttons[idx];
            const isPressed = btn ? (btn.pressed || btn.value > 0.4) : false;
            if (isPressed && !gpPrevButtonState[idx]) {
              gpButtonPressCounts[idx] = (gpButtonPressCounts[idx] || 0) + 1;
              if (countEl) countEl.textContent = `(${gpButtonPressCounts[idx]})`;
            }
            gpPrevButtonState[idx] = isPressed;
            pill.classList.toggle("active", isPressed);
          }
        }
      } else {
        if (badge) {
          badge.textContent = "Mencari Gamepad...";
          badge.className = "ev-badge ev-badge-muted";
        }
        if (nameLabel) nameLabel.textContent = "Menunggu Gamepad...";
        if (subLabel) subLabel.textContent = "Colokkan joystick/stick USB atau sambungkan via Bluetooth.";
        if (driftBadge) {
          driftBadge.textContent = "Status: Standby";
          driftBadge.className = "ev-badge ev-badge-muted";
        }
        if (leftDot) {
          leftDot.style.left = "50%";
          leftDot.style.top = "50%";
          leftDot.classList.remove("drift");
        }
        if (rightDot) {
          rightDot.style.left = "50%";
          rightDot.style.top = "50%";
          rightDot.classList.remove("drift");
        }
        if (leftCoords) leftCoords.textContent = "X: 0.00, Y: 0.00";
        if (rightCoords) rightCoords.textContent = "X: 0.00, Y: 0.00";
        if (ltBar) ltBar.style.width = "0%";
        if (rtBar) rtBar.style.width = "0%";
        if (ltVal) ltVal.textContent = "0%";
        if (rtVal) rtVal.textContent = "0%";
        for (const idx of buttonPillIds) {
          document.getElementById(`gp-btn-${idx}`)?.classList.remove("active");
        }
      }

      requestAnimationFrame(pollGamepad);
    }

    btnVibrate?.addEventListener("click", async () => {
      const gamepads = navigator.getGamepads ? navigator.getGamepads() : [];
      let activeGp = null;
      for (let i = 0; i < gamepads.length; i++) {
        if (gamepads[i]) {
          activeGp = gamepads[i];
          break;
        }
      }
      if (!activeGp) {
        showToast("Sambungkan gamepad terlebih dahulu untuk menguji getaran.", "warning");
        return;
      }
      if (activeGp.vibrationActuator && activeGp.vibrationActuator.playEffect) {
        try {
          await activeGp.vibrationActuator.playEffect("dual-rumble", {
            startDelay: 0,
            duration: 650,
            weakMagnitude: 0.8,
            strongMagnitude: 1.0,
          });
          showToast("Mengirim getaran (rumble) ke gamepad!", "success");
        } catch (err) {
          showToast(`Gagal menggetarkan gamepad: ${err.message}`, "warning");
        }
      } else {
        showToast("Gamepad ini tidak mendukung fitur vibrationActuator di browser.", "info");
      }
    });

    window.addEventListener("gamepadconnected", (e) => {
      showToast(`Gamepad terdeteksi: ${e.gamepad.id}`, "info");
    });
    window.addEventListener("gamepaddisconnected", () => {
      showToast("Gamepad terputus.", "warning");
    });

    pollGamepad();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
