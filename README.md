# EV Desk — Central Brain & System Control Center

[![Platform](https://img.shields.io/badge/Platform-Windows%2011-0078d4?style=for-the-badge&logo=windows)](https://microsoft.com)
[![Backend](https://img.shields.io/badge/Backend-Python%203.12%20%7C%20psutil-3776AB?style=for-the-badge&logo=python)](https://python.org)
[![Desktop](https://img.shields.io/badge/Shell-Electron%20%7C%20Matte%20Carbon%20UI-47848F?style=for-the-badge&logo=electron)](https://electronjs.org)
[![Security](https://img.shields.io/badge/Borrow%20Mode-PBKDF2%20%2B%20DPAPI-20c997?style=for-the-badge)](backend/borrowmode/pinlock.py)

**EV Desk** is a lightweight, high-craft Windows 11 desktop control center and ecosystem orchestrator designed for speed, privacy, and low resource overhead. It unifies live hardware telemetry, a combined running-apps taskbar, smart power automation, a user-space Guest/Borrow Mode, and real-time integration with **JARVIS**, **FAL Dynamic Island**, and **FIMY**.

---

## Key Features

- **Bento Dashboard & Live Sparkline Graphs**
  - Real-time SVG area charts for **CPU** and **RAM** usage with frequency, core count, and memory availability.
  - **Quick System Switch**: 1-click toggles for **CPU Boost (High Performance)**, **Battery Saver**, **FAL Smart Alerts**, and **Auto Power**.
- **Combined Bottom Taskbar (Apps Switcher + Live Status)**
  - Lists active top-level Windows applications with instant focus, minimize, and safe close (`WM_CLOSE`) controls.
  - Displays live **CPU %**, **RAM %**, **Battery %**, **Network Speed (`↓ / ↑`)**, active ecosystem services (**JARVIS / FAL / FIMY**), and a live clock.
- **Smart Automation & FAL Notch Integration**
  - Pushes rate-limited system alerts (high RAM, low battery) directly to **FAL Dynamic Island** via UDP (`127.0.0.1:19826`).
  - Optional **Auto-Power** engine automatically switches power plans when games are active or battery drops below threshold.
  - Live sync with `config_fal.json` and direct Notch triggers (*Dojutsu V6*, *Prayer Arc*, *Drop Shelf*).
- **Borrow Mode (User-Space Guest Lock & Encrypted Vault)**
  - Operates 100% in user space—zero registry edits, zero admin elevation required.
  - **PBKDF2-HMAC-SHA256** (200,000 iterations) PIN protection, 5-attempt lockout, and **Windows DPAPI** (`CryptProtectData`) recovery codes.
  - Optional session countdown timer and blocked-activity summary log.
  - Encrypted `Brankas.vault` archive for sensitive folders.
- **System Tray & Global Quick-Toggle**
  - Minimizes cleanly to the Windows System Tray to conserve GPU/RAM and toggles instantly via **`Ctrl + Alt + E`**.
- **Additional Built-in Utilities**
  - Safe RAM Working-Set & `%TEMP%` SSD Cleaner (respecting strict No-Delete Zones).
  - **EV AI Chat** (Gemini API with automatic model fallback) & **JARVIS Arc Reactor HUD**.
  - Mouse Polling Rate & Gamepad / Drift Hardware Tester.

---

## Project Structure

```text
EV Desk/
├── app.py                   # Python backend & launcher entry point
├── electron_app.js          # Frameless Electron shell, Tray & Ctrl+Alt+E shortcut
├── electron_preload.js      # Sandboxed Electron IPC preload
├── backend/
│   ├── server.py            # Local HTTP API server (127.0.0.1:19840, token-auth)
│   ├── telemetry.py         # CPU, RAM, Disk, Battery, Network, Power Plan metrics
│   ├── smart_automation.py  # FAL Notch alerts & Auto-Power/Game trigger engine
│   ├── ecosystem.py         # JARVIS / FAL / FIMY / Guardian & Running Apps control
│   ├── ev_chat.py           # Gemini AI assistant bridge
│   ├── disk_cleaner.py      # Safe RAM & temporary file cleaner
│   └── borrowmode/          # PIN lock (PBKDF2+DPAPI), Vault encryption, User-space Guard
├── web/
│   ├── index.html           # Bento Dashboard & Combined Taskbar UI
│   ├── app.js               # Real-time charts, taskbar, telemetry & automation UI
│   ├── borrow.js            # Borrow Mode lock overlay & session timer UI
│   ├── styles.css           # Matte Carbon design tokens & responsive layouts
│   └── jarvis-hud.*         # Dedicated Arc Reactor HUD view
└── tests/
    └── test_backend.py      # Automated backend & module test suite
```

---

## Quick Start

### Prerequisites
- **OS:** Windows 10 / 11 (64-bit)
- **Python:** 3.10+ (`pip install psutil pywin32`)

### Run Locally
```powershell
python app.py
```
Or double-click **`Launch_EV_Desk.vbs`** / **`Launch_EV_Desk.cmd`**.

### Run Tests
```powershell
python -m unittest tests/test_backend.py
```

---

## Author

- **Muhammad Faari Akbar** — *Creator & Lead Architect* ([LinkedIn](https://linkedin.com/in/faarimuhammad))
- **EV (Engineer Virtual)** — *Central Brain & Co-Architect*
