(() => {
  "use strict";

  const HUD_POLL_MS = 1400;

  const state = {
    hudState: "OFFLINE",
    running: false,
    bridgeConnected: false,
    animationsPaused: false,
    reducedMotion: false,
    refreshing: false,
    lastSpokenText: "",
    pendingCommand: null,
    isFullscreenFallbackMax: false,
    inputMode: "voice",
    busyAction: false,
    rafId: null,
    phase: 0,
    lastFrameTs: 0,
  };

  function getAuthToken() {
    const meta = document.querySelector('meta[name="ev-token"]');
    return meta ? (meta.getAttribute("content") || "").trim() : "";
  }

  function hasValidSession() {
    return window.location.protocol !== "file:" && getAuthToken().length > 0;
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

    if (!response.ok) {
      const msg = (data && (data.reason || data.error)) || `HTTP ${response.status}`;
      const err = new Error(msg);
      err.status = response.status;
      err.payload = data;
      throw err;
    }

    return data;
  }

  function stateBadgeMeta(hudState) {
    switch (hudState) {
      case "CONNECTION_ERROR":
        return { label: "STATUS • EV DESK TERPUTUS", cls: "ev-badge ev-badge-danger", color: "#F28B82" };
      case "LISTENING":
        return { label: "STATUS • LISTENING", cls: "ev-badge ev-badge-hud", color: "#8DD4F4" };
      case "PROCESSING":
        return { label: "STATUS • PROCESSING", cls: "ev-badge ev-badge-warn", color: "#D9A055" };
      case "SPEAKING":
        return { label: "STATUS • SPEAKING", cls: "ev-badge ev-badge-hud", color: "#B8E6FE" };
      case "STANDBY":
        return { label: "STATUS • STANDBY", cls: "ev-badge ev-badge-hud", color: "#8DD4F4" };
      default:
        return { label: "STATUS • OFFLINE", cls: "ev-badge ev-badge-muted", color: "#768091" };
    }
  }

  function setupCanvasHiDPI(canvas, cssW, cssH) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (canvas.width !== cssW * dpr || canvas.height !== cssH * dpr) {
      canvas.width = cssW * dpr;
      canvas.height = cssH * dpr;
    }
    const ctx = canvas.getContext("2d");
    if (ctx) {
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    return ctx;
  }

  /* Kinetic Gyroscopic Arc Reactor inspired by aerospace skeleton watch & Figma reference */
  function drawArcReactor(phase) {
    const canvas = document.getElementById("arc-reactor-canvas");
    if (!canvas) return;
    const size = 340;
    const ctx = setupCanvasHiDPI(canvas, size, size);
    if (!ctx) return;

    const cx = size / 2;
    const cy = size / 2;
    const mode = state.hudState;
    const meta = stateBadgeMeta(mode);
    const accent = meta.color;
    const isOffline = mode === "OFFLINE" || mode === "CONNECTION_ERROR";
    const isListening = mode === "LISTENING";
    const isProcessing = mode === "PROCESSING";
    const isSpeaking = mode === "SPEAKING";

    ctx.clearRect(0, 0, size, size);

    // 1. Subtle inner iris ambient glow (core only, zero page bleed)
    if (!isOffline) {
      const glowRadius = isSpeaking ? 95 : isListening ? 82 : 64;
      const alpha = isSpeaking ? 0.2 : isListening ? 0.14 : 0.08;
      const grad = ctx.createRadialGradient(cx, cy, 4, cx, cy, glowRadius);
      grad.addColorStop(0, `rgba(141, 212, 244, ${alpha})`);
      grad.addColorStop(1, "rgba(6, 7, 9, 0)");
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(cx, cy, glowRadius, 0, Math.PI * 2);
      ctx.fill();
    }

    // 2. Outer compass ring with 72 precision ticks & 000 / 090 / 180 / 270 azimuth markers
    const outerR = 136;
    ctx.strokeStyle = isOffline ? "rgba(255,255,255,0.08)" : "rgba(255,255,255,0.14)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(cx, cy, outerR, 0, Math.PI * 2);
    ctx.stroke();

    for (let i = 0; i < 72; i += 1) {
      const a = (i / 72) * Math.PI * 2 - Math.PI / 2;
      const major = i % 18 === 0;
      const mid = i % 6 === 0;
      const tickLen = major ? 9 : mid ? 5 : 2.5;
      ctx.strokeStyle = major
        ? (isOffline ? "rgba(255,255,255,0.22)" : accent)
        : "rgba(255,255,255,0.14)";
      ctx.lineWidth = major ? 1.5 : 1;
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(a) * (outerR - tickLen), cy + Math.sin(a) * (outerR - tickLen));
      ctx.lineTo(cx + Math.cos(a) * outerR, cy + Math.sin(a) * outerR);
      ctx.stroke();
    }

    ctx.fillStyle = isOffline ? "#64748B" : "#848E9F";
    ctx.font = '500 11px "JetBrains Mono", Consolas, monospace';
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("000", cx, cy - outerR - 14);
    ctx.fillText("090", cx + outerR + 18, cy);
    ctx.fillText("180", cx, cy + outerR + 15);
    ctx.fillText("270", cx - outerR - 18, cy);

    // 3. Rotating outer titanium vernier arcs
    const outerSpin = isProcessing ? phase * 1.9 : isSpeaking ? phase * 1.15 : isListening ? phase * 0.85 : phase * 0.25;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(outerSpin);
    ctx.lineCap = "round";
    for (let s = 0; s < 3; s += 1) {
      const start = (s * Math.PI * 2) / 3 + 0.15;
      const span = 1.05;
      ctx.strokeStyle = isOffline ? "rgba(132, 142, 159, 0.2)" : "rgba(141, 212, 244, 0.5)";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(0, 0, 122, start, start + span);
      ctx.stroke();
    }
    ctx.restore();

    // 4. Crossed tilted elliptical titanium gyroscope rings (matches Figma JARVIS HUD)
    const orbitSpeed = isProcessing ? phase * 1.6 : isSpeaking ? phase * 0.9 : phase * 0.35;
    const drawEllipticalOrbit = (tiltRad, spinDirection, colorAlpha) => {
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(tiltRad + orbitSpeed * spinDirection * 0.25);
      ctx.strokeStyle = isOffline ? "rgba(255,255,255,0.08)" : `rgba(141, 212, 244, ${colorAlpha})`;
      ctx.lineWidth = 1.25;
      ctx.beginPath();
      ctx.ellipse(0, 0, 108, 46, 0, 0, Math.PI * 2);
      ctx.stroke();

      // Orbital satellite node
      if (!isOffline) {
        const nodeAngle = phase * (isProcessing ? 2.4 : 1.1) * spinDirection;
        const nx = Math.cos(nodeAngle) * 108;
        const ny = Math.sin(nodeAngle) * 46;
        ctx.fillStyle = "#F2F4F8";
        ctx.beginPath();
        ctx.arc(nx, ny, 2.6, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    };

    drawEllipticalOrbit(0.56, 1, isListening || isSpeaking ? 0.5 : 0.26);
    drawEllipticalOrbit(-0.56, -1, isListening || isSpeaking ? 0.5 : 0.26);

    // 5. Listening sonar pulse waves
    if (isListening) {
      for (let w = 0; w < 2; w += 1) {
        const prog = ((phase * 0.65) + w * 0.5) % 1;
        const r = 56 + prog * 74;
        const a = Math.max(0, 0.45 * (1 - prog));
        ctx.strokeStyle = `rgba(141, 212, 244, ${a.toFixed(3)})`;
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.arc(cx, cy, r, 0, Math.PI * 2);
        ctx.stroke();
      }
    }

    // 6. Segmented counter-rotating inner collar
    const innerSpin = isProcessing ? -phase * 2.5 : isSpeaking ? -phase * 1.1 : -phase * 0.35;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(innerSpin);
    const segments = 10;
    const step = (Math.PI * 2) / segments;
    for (let i = 0; i < segments; i += 1) {
      const a0 = i * step + 0.08;
      const a1 = (i + 1) * step - 0.14;
      ctx.strokeStyle = isOffline
        ? "rgba(132,142,159,0.22)"
        : (i % 2 === 0 ? "rgba(242,244,248,0.45)" : "rgba(141,212,244,0.45)");
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.arc(0, 0, 62, a0, a1);
      ctx.stroke();
    }
    ctx.restore();

    // 7. Calibrated triangular core reticle + frosted ice-pearl iris (matches Figma AI precision HUD)
    const breath = isOffline ? 1 : 1 + Math.sin(phase * (isSpeaking ? 7.5 : 2.6)) * (isSpeaking ? 0.08 : 0.025);
    ctx.save();
    ctx.translate(cx, cy);
    ctx.scale(breath, breath);

    const triR = 34;
    // Primary upward triangle
    ctx.beginPath();
    for (let i = 0; i < 3; i += 1) {
      const a = -Math.PI / 2 + (i * Math.PI * 2) / 3;
      const px = Math.cos(a) * triR;
      const py = Math.sin(a) * triR;
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.closePath();
    ctx.strokeStyle = isOffline ? "rgba(132,142,159,0.45)" : accent;
    ctx.lineWidth = 1.8;
    ctx.stroke();

    // Secondary subtle inverted triangle (aerospace precision lattice from Figma)
    ctx.beginPath();
    for (let i = 0; i < 3; i += 1) {
      const a = Math.PI / 2 + (i * Math.PI * 2) / 3;
      const px = Math.cos(a) * (triR * 0.72);
      const py = Math.sin(a) * (triR * 0.72);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.closePath();
    ctx.strokeStyle = isOffline ? "rgba(132,142,159,0.2)" : "rgba(141, 212, 244, 0.35)";
    ctx.lineWidth = 1;
    ctx.stroke();

    // Concentric precision iris rings
    ctx.beginPath();
    ctx.arc(0, 0, 18, 0, Math.PI * 2);
    ctx.strokeStyle = isOffline ? "rgba(132,142,159,0.3)" : "rgba(141, 212, 244, 0.4)";
    ctx.lineWidth = 1;
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(0, 0, 12, 0, Math.PI * 2);
    ctx.fillStyle = isOffline ? "rgba(118,128,145,0.28)" : accent;
    ctx.fill();

    ctx.beginPath();
    ctx.arc(0, 0, 5, 0, Math.PI * 2);
    ctx.fillStyle = isOffline ? "#9CA5B4" : "#F2F4F8";
    ctx.fill();
    ctx.restore();
  }

  function drawVoiceWave(phase) {
    const canvas = document.getElementById("voice-wave-canvas");
    if (!canvas) return;
    const w = 320;
    const h = 38;
    const ctx = setupCanvasHiDPI(canvas, w, h);
    if (!ctx) return;

    ctx.clearRect(0, 0, w, h);
    const mode = state.hudState;
    const bars = 29;
    const spacing = w / bars;

    for (let i = 0; i < bars; i += 1) {
      const centerDist = Math.abs(i - (bars - 1) / 2) / ((bars - 1) / 2);
      const envelope = 1 - Math.pow(centerDist, 1.8);
      let barH = 3;

      if (mode === "SPEAKING") {
        const wave = Math.abs(Math.sin(phase * 8.5 + i * 0.55) * Math.cos(phase * 3.1 - i * 0.3));
        barH = 4 + wave * 28 * envelope;
      } else if (mode === "LISTENING") {
        const wave = Math.abs(Math.sin(phase * 5.2 + i * 0.45));
        barH = 4 + wave * 20 * envelope;
      } else if (mode === "PROCESSING") {
        const pulse = Math.abs(Math.sin(phase * 4.0 - i * 0.6));
        barH = 3 + pulse * 12 * envelope;
      } else if (mode === "STANDBY") {
        barH = 3 + Math.abs(Math.sin(phase * 1.4 + i * 0.25)) * 4 * envelope;
      }

      const x = Math.round(i * spacing + spacing / 2) - 1;
      const y = (h - barH) / 2;
      ctx.fillStyle = mode === "OFFLINE" || mode === "CONNECTION_ERROR"
        ? "rgba(118, 128, 145, 0.35)"
        : `rgba(141, 212, 244, ${(0.35 + 0.65 * envelope).toFixed(2)})`;
      ctx.fillRect(x, y, 2.5, barH);
    }
  }

  function stepAnimation(ts) {
    if (!state.lastFrameTs) state.lastFrameTs = ts;
    const dt = Math.min((ts - state.lastFrameTs) / 1000, 0.05);
    state.lastFrameTs = ts;

    if (!state.animationsPaused && !state.reducedMotion && !document.hidden) {
      state.phase += dt * 1.25;
      drawArcReactor(state.phase);
      drawVoiceWave(state.phase);
      state.rafId = window.requestAnimationFrame(stepAnimation);
    } else {
      state.rafId = null;
    }
  }

  function syncAnimationLoop() {
    const shouldAnimate = !state.animationsPaused && !state.reducedMotion && !document.hidden;
    if (shouldAnimate && !state.rafId) {
      state.lastFrameTs = 0;
      state.rafId = window.requestAnimationFrame(stepAnimation);
    } else if (!shouldAnimate) {
      if (state.rafId) {
        window.cancelAnimationFrame(state.rafId);
        state.rafId = null;
      }
      drawArcReactor(state.phase);
      drawVoiceWave(state.phase);
    }
  }

  function renderHudState(data) {
    const hudState = String(data.state || "OFFLINE").toUpperCase();
    state.hudState = hudState;
    state.running = Boolean(data.running);
    state.bridgeConnected = Boolean(data.fal_connected);

    const meta = stateBadgeMeta(hudState);
    const badge = document.getElementById("hud-topbar-state");
    if (badge) {
      badge.className = meta.cls;
      badge.textContent = meta.label;
    }

    const heardEl = document.getElementById("hud-heard-text");
    if (heardEl) {
      if (hudState === "CONNECTION_ERROR") {
        heardEl.textContent = "Status JARVIS belum bisa diperbarui.";
      } else if (data.last_heard) {
        heardEl.textContent = `Sir Faari: "${data.last_heard}"`;
      } else if (state.running) {
        heardEl.textContent = "Sir Faari: Menunggu perintah suara...";
      } else {
        heardEl.textContent = "Mesin suara JARVIS sedang tidak aktif";
      }
    }

    const spokenEl = document.getElementById("hud-spoken-text");
    if (spokenEl) {
      const spokenList = Array.isArray(data.last_spoken) ? data.last_spoken : [];
      const latest = spokenList.length > 0 ? spokenList[spokenList.length - 1] : null;
      if (state.pendingCommand) {
        if (hudState === "PROCESSING") state.pendingCommand.sawProcessing = true;
        if ((latest && latest !== state.pendingCommand.baseline) || (state.pendingCommand.sawProcessing && hudState === "SPEAKING")) {
          showCommandFeedback(latest ? `JARVIS menjawab: "${latest}"` : "JARVIS sedang merespons.");
          state.pendingCommand = null;
        } else if (Date.now() - state.pendingCommand.sentAt > 20000) {
          showCommandFeedback("Belum ada balasan suara dari JARVIS. Periksa status layanan dan Command Link.");
          state.pendingCommand = null;
        }
      }
      if (latest) state.lastSpokenText = latest;
      if (hudState === "CONNECTION_ERROR") {
        spokenEl.textContent = "Koneksi ke layanan EV Desk terputus.";
      } else if (latest) {
        spokenEl.textContent = `"${latest}"`;
      } else if (hudState === "LISTENING") {
        spokenEl.textContent = "Mendengarkan suara Faari...";
      } else if (hudState === "PROCESSING") {
        spokenEl.textContent = "Memproses perintah suara...";
      } else if (state.running) {
        spokenEl.textContent = 'Ucapkan "JARVIS" untuk memulai.';
      } else {
        spokenEl.textContent = "JARVIS Offline.";
      }
    }

    const offlineCta = document.getElementById("hud-offline-cta");
    if (offlineCta) {
      offlineCta.classList.toggle("hidden", state.running || hudState === "CONNECTION_ERROR");
    }

    const micDot = document.getElementById("hud-mic-dot");
    const micStatus = document.getElementById("hud-mic-status");
    if (micStatus) {
      const threshText = typeof data.energy_threshold === "number"
        ? `Ambang ${data.energy_threshold.toFixed(1)}`
        : "Menunggu kalibrasi";
      if (hudState === "CONNECTION_ERROR") {
        micStatus.textContent = "KONEKSI EV DESK TERPUTUS";
        if (micDot) micDot.style.backgroundColor = "#F28B82";
      } else if (!state.running) {
        micStatus.textContent = "JARVIS OFFLINE";
        if (micDot) micDot.style.backgroundColor = "#768091";
      } else if (hudState === "LISTENING") {
        micStatus.textContent = "MIC MENDENGARKAN";
        if (micDot) micDot.style.backgroundColor = "#8DD4F4";
      } else if (data.mic_calibrated) {
        micStatus.textContent = `KALIBRASI MIC TERCATAT · ${threshText}`;
        if (micDot) micDot.style.backgroundColor = "#8DD4F4";
      } else {
        micStatus.textContent = "JARVIS AKTIF · STATUS MIC MENUNGGU";
        if (micDot) micDot.style.backgroundColor = "#D9A055";
      }
    }

    const bridgeDot = document.getElementById("hud-bridge-dot");
    const bridgeStatus = document.getElementById("hud-bridge-status");
    if (bridgeStatus) {
      if (hudState === "CONNECTION_ERROR") {
        bridgeStatus.textContent = "EV DESK TERPUTUS";
        if (bridgeDot) bridgeDot.style.backgroundColor = "#F28B82";
      } else if (state.bridgeConnected) {
        bridgeStatus.textContent = "JARVIS BRIDGE TERDETEKSI";
        if (bridgeDot) bridgeDot.style.backgroundColor = "#8DD4F4";
      } else {
        bridgeStatus.textContent = "JARVIS BRIDGE BELUM TERDETEKSI";
        if (bridgeDot) bridgeDot.style.backgroundColor = "#768091";
      }
    }

    if (state.animationsPaused || state.reducedMotion) {
      drawArcReactor(state.phase);
      drawVoiceWave(state.phase);
    }
  }

  async function refreshHud() {
    if (!hasValidSession() || document.hidden || state.refreshing) return;
    state.refreshing = true;
    try {
      const data = await apiFetch("/api/jarvis/hud");
      renderHudState(data);
    } catch {
      renderHudState({
        state: "CONNECTION_ERROR",
        running: state.running,
        fal_connected: state.bridgeConnected,
        last_spoken: [],
      });
    } finally {
      state.refreshing = false;
    }
  }

  let hudPollingTimer = null;

  function syncHudVisibility() {
    syncAnimationLoop();
    if (document.hidden) {
      if (hudPollingTimer !== null) {
        window.clearInterval(hudPollingTimer);
        hudPollingTimer = null;
      }
      return;
    }
    if (hasValidSession() && hudPollingTimer === null) {
      refreshHud();
      hudPollingTimer = window.setInterval(refreshHud, HUD_POLL_MS);
    }
  }

  async function startJarvisFromHud() {
    const btn = document.getElementById("btn-hud-start-jarvis");
    if (btn) btn.disabled = true;
    try {
      await apiFetch("/api/ecosystem/control", {
        method: "POST",
        body: JSON.stringify({ target: "jarvis", action: "start", open_hud: false }),
      });
      await refreshHud();
    } catch (err) {
      showCommandFeedback(`Gagal menyalakan JARVIS: ${err.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function showCommandFeedback(message) {
    const el = document.getElementById("hud-command-feedback");
    if (!el) return;
    el.textContent = message;
    el.classList.remove("hidden");
  }

  async function sendJarvisCommand(command, prompt = "") {
    if (!hasValidSession()) {
      showCommandFeedback("Sesi lokal tidak tersedia. Buka HUD melalui EV Desk untuk mengirim perintah.");
      return false;
    }
    if (state.busyAction) {
      showCommandFeedback("Perintah sebelumnya masih dikirim. Tunggu sebentar ya.");
      return false;
    }
    const baselineSpoken = state.lastSpokenText;
    state.busyAction = true;
    try {
      const res = await apiFetch("/api/jarvis/command", {
        method: "POST",
        body: JSON.stringify({ command, prompt }),
      });
      if (res.ok) {
        state.pendingCommand = { baseline: baselineSpoken, sentAt: Date.now(), command };
        showCommandFeedback(`Perintah "${command}" diteruskan. Menunggu respons JARVIS…`);
        window.setTimeout(refreshHud, 700);
        return true;
      } else {
        showCommandFeedback(res.reason || "Perintah gagal dikirim.");
        return false;
      }
    } catch (err) {
      showCommandFeedback(`Error perintah: ${err.message}`);
      return false;
    } finally {
      state.busyAction = false;
    }
  }

  function setInputMode(mode) {
    state.inputMode = mode === "type" ? "type" : "voice";
    const dock = document.getElementById("hud-type-dock");
    const voiceBtn = document.getElementById("btn-mode-voice");
    const typeBtn = document.getElementById("btn-mode-type");

    if (voiceBtn) voiceBtn.setAttribute("aria-pressed", state.inputMode === "voice" ? "true" : "false");
    if (typeBtn) typeBtn.setAttribute("aria-pressed", state.inputMode === "type" ? "true" : "false");
    if (dock) {
      dock.classList.toggle("hidden", state.inputMode !== "type");
      if (state.inputMode === "type") {
        const input = document.getElementById("hud-command-input");
        if (input) input.focus();
      }
    }
  }

  function toggleMotionPause() {
    state.animationsPaused = !state.animationsPaused;
    const btn = document.getElementById("btn-hud-motion-toggle");
    const label = document.getElementById("hud-motion-label");
    const iconPause = document.getElementById("icon-motion-pause");
    const iconPlay = document.getElementById("icon-motion-play");

    if (btn) btn.setAttribute("aria-pressed", state.animationsPaused ? "true" : "false");
    if (label) label.textContent = state.animationsPaused ? "Putar Animasi" : "Jeda Animasi";
    if (iconPause) iconPause.classList.toggle("hidden", state.animationsPaused);
    if (iconPlay) iconPlay.classList.toggle("hidden", !state.animationsPaused);
    syncAnimationLoop();
  }

  async function toggleFullscreenWindow() {
    try {
      if (!document.fullscreenElement && document.documentElement.requestFullscreen) {
        await document.documentElement.requestFullscreen();
        return;
      }
      if (document.fullscreenElement && document.exitFullscreen) {
        await document.exitFullscreen();
        return;
      }
    } catch {
      // Fallback to OS maximize/restore
    }

    if (!hasValidSession()) return;
    const action = state.isFullscreenFallbackMax ? "restore" : "maximize";
    try {
      await apiFetch("/api/window/control", {
        method: "POST",
        body: JSON.stringify({ target: "jarvis_hud", action }),
      });
      state.isFullscreenFallbackMax = !state.isFullscreenFallbackMax;
    } catch {
      // Ignore if window unavailable
    }
  }

  async function controlHudWindow(action) {
    if (action === "close") {
      try {
        window.close();
      } catch {
        // Fallback below
      }
    }
    if (!hasValidSession()) return;
    try {
      await apiFetch("/api/window/control", {
        method: "POST",
        body: JSON.stringify({ target: "jarvis_hud", action }),
      });
    } catch {
      // Ignore if window handle unavailable
    }
  }

  function bindEvents() {
    const motionBtn = document.getElementById("btn-hud-motion-toggle");
    if (motionBtn) motionBtn.addEventListener("click", toggleMotionPause);

    const minBtn = document.getElementById("btn-hud-minimize");
    if (minBtn) minBtn.addEventListener("click", () => controlHudWindow("minimize"));

    const fsBtn = document.getElementById("btn-hud-fullscreen");
    if (fsBtn) fsBtn.addEventListener("click", toggleFullscreenWindow);

    const closeBtn = document.getElementById("btn-hud-close");
    if (closeBtn) closeBtn.addEventListener("click", () => controlHudWindow("close"));

    const startBtn = document.getElementById("btn-hud-start-jarvis");
    if (startBtn) startBtn.addEventListener("click", startJarvisFromHud);

    const modeVoice = document.getElementById("btn-mode-voice");
    if (modeVoice) modeVoice.addEventListener("click", () => setInputMode("voice"));

    const modeType = document.getElementById("btn-mode-type");
    if (modeType) modeType.addEventListener("click", () => setInputMode("type"));

    const form = document.getElementById("hud-command-form");
    const input = document.getElementById("hud-command-input");
    if (form && input) {
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const prompt = input.value.trim();
        if (!prompt) {
          showCommandFeedback("Ketik perintah terlebih dahulu.");
          return;
        }
        const sent = await sendJarvisCommand("text_prompt", prompt);
        if (sent) input.value = "";
      });
    }

    const scanBtn = document.getElementById("btn-cmd-scan");
    if (scanBtn) scanBtn.addEventListener("click", () => sendJarvisCommand("scan"));

    const briefBtn = document.getElementById("btn-cmd-briefing");
    if (briefBtn) briefBtn.addEventListener("click", () => sendJarvisCommand("briefing"));
  }

  function init() {
    const mq = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");
    state.reducedMotion = Boolean(mq && mq.matches);
    if (mq && typeof mq.addEventListener === "function") {
      mq.addEventListener("change", (ev) => {
        state.reducedMotion = ev.matches;
        syncAnimationLoop();
      });
    }

    bindEvents();
    document.addEventListener("visibilitychange", syncHudVisibility);
    drawArcReactor(0);
    drawVoiceWave(0);
    syncAnimationLoop();

    if (!hasValidSession()) {
      const warn = document.getElementById("hud-token-warning");
      if (warn) warn.classList.remove("hidden");
      return;
    }

    syncHudVisibility();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
