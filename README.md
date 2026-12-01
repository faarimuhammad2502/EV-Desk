<div align="center">

<img src="assets/ev-desk-luxury-v4.png" alt="EV Desk Logo" width="128" />

# EV Desk

**Central Brain, System Control Center & Ecosystem Orchestrator for Windows 11**

[![Platform](https://img.shields.io/badge/Platform-Windows%2011%20x64-0B0C0E?style=flat-square&labelColor=14161A)](https://www.microsoft.com/windows)
[![Backend](https://img.shields.io/badge/Backend-Python%203.12-0B0C0E?style=flat-square&labelColor=14161A)](https://www.python.org)
[![Shell](https://img.shields.io/badge/Desktop-Electron-0B0C0E?style=flat-square&labelColor=14161A)](https://www.electronjs.org)
[![Security](https://img.shields.io/badge/Security-PBKDF2%20%2B%20DPAPI-22C55E?style=flat-square&labelColor=14161A)](backend/borrowmode/pinlock.py)
[![License](https://img.shields.io/badge/License-MIT-0B0C0E?style=flat-square&labelColor=14161A)](LICENSE)

[Direct Download ZIP](https://github.com/faarimuhammad2502/EV-Desk/archive/refs/heads/main.zip) &bull; [Architecture](#architecture) &bull; [Quick Start](#quick-start)

</div>

---

## Overview

**EV Desk** is a lightweight, matte-engineered desktop control center and system orchestrator built for Windows 11. Designed to minimize RAM and CPU overhead, it consolidates real-time hardware telemetry, an active-window switcher taskbar, automated power management, a user-space guest lock (**Borrow Mode**), and direct IPC orchestration for **JARVIS**, **FAL Dynamic Island**, and **FIMY**.

---

## Visual Showcase (Real Application Screenshots)

### 1. Bento Dashboard & Combined Live Taskbar
Real-time CPU & RAM SVG sparkline charts, Quick System Switches, PRO service cards, and a bottom taskbar unifying active Windows app switching with live system & network throughput metrics.

![EV Desk Bento Dashboard and Combined Taskbar](assets/showcase/dashboard-taskbar.png)

### 2. Borrow Mode & Encrypted Brankas Vault
Zero-registry, zero-admin guest isolation with PBKDF2-HMAC-SHA256 PIN protection, Windows DPAPI recovery codes, optional session countdown timer, guard activity logs, and encrypted `Brankas.vault` storage.

![EV Desk Borrow Mode and Encrypted Vault](assets/showcase/borrow-vault.png)

### 3. All-in-One PRO Activation (QRIS & BCA Virtual Account)
A single **Rp 39.000** lifetime license unlocks **JARVIS**, **FAL Dynamic Island**, **Asisten AI EV**, **Borrow Mode & Brankas**, and **Game Boost + Auto Power**.

![EV Desk PRO Activation Modal](assets/showcase/pro-modal.png)

---

## Core Capabilities

| Module | Description |
| :--- | :--- |
| **Bento Dashboard & Live Charts** | Real-time SVG area sparklines for **CPU** and **RAM** utilization paired with 1-click **Quick System Switches** (*CPU Boost*, *Battery Saver*, *FAL Smart Alerts*, and *Auto Power*). |
| **Combined Bottom Taskbar** | Dual-zone status bar featuring a live **Running Apps Switcher** (focus, minimize, or close active Windows apps) alongside real-time **CPU, RAM, Battery, Network (`↓ / ↑`), Service Indicators, and Clock**. |
| **FAL & Ecosystem Sync** | Live UDP bridge (`127.0.0.1:19826`) to **FAL Dynamic Island** for smart system alerts (*High RAM / Low Battery*), direct Notch triggers (*Dojutsu V6, Prayer Arc, Drop Shelf*), and `config_fal.json` synchronization. |
| **Auto-Power & Game Trigger** | Automatically shifts Windows power plans to *High Performance* when games are active, *Power Saver* when battery drops below threshold, and restores *Balanced* when idle. |
| **Borrow Mode (User-Space Lock)** | Zero-registry, zero-admin guest isolation. Protected by **PBKDF2-HMAC-SHA256** (200,000 iterations), 5-attempt lockout, **Windows DPAPI** recovery codes, optional session countdown timer, blocked-activity logs, and encrypted `Brankas.vault` storage. |
| **System Tray & Global Hotkey** | Minimizes cleanly to the Windows System Tray to conserve GPU/RAM and toggles instantly from anywhere via **`Ctrl + Alt + E`**. |
| **Hardware & Storage Utilities** | Safe RAM Working-Set trim, `%TEMP%` SSD cleaner with strict **No-Delete Zones**, **EV AI Chat** (Gemini API with automatic fallback), and Mouse Polling / Gamepad Drift Tester. |

| **Security & Privacy Guarantee** | Local-first execution with strict No-Delete Zones. |

---

## EV Desk PRO Tier (All-in-One Lifetime)

- **Free & Open-Source Forever:** Bento Dashboard, Live CPU/RAM Charts, Combined Running-Apps Taskbar, Hardware Telemetry, Network Speed Monitor, Input Hardware Tester (Mouse/Keyboard/Gamepad), Activity Logs, and Safe RAM/SSD Cleaner.
- **PRO Tier (Rp 39.000 One-Time Payment):** A single lifetime license unlocks **all PRO features at once**:
  - **JARVIS Voice Assistant & Arc Reactor HUD**
  - **FAL Dynamic Island, Dojutsu V6 & Smart Alerts**
  - **Asisten AI EV** (built-in Gemini Chat with local BYOK API key support)
  - **Borrow Mode & Brankas Vault** (User-space Guest Lock, Session Timer, Activity Logs & Encrypted Vault)
  - **Game Boost OSD & Auto-Power Engine**
  - Supports **QRIS** (All E-Wallets/Mobile Banking) and **BCA Virtual Account** activation inside the app.

---

## Security & Privacy Guarantee

- **100% Local-First Execution:** All telemetry, process management, encryption, and taskbar controls execute locally on your machine with zero external tracking or telemetry.
- **No-Delete Zones Enforced:** Automated cleanup routines explicitly protect personal documents, project directories, and game saves.
- **Auditable Open Source:** Built on standard Python (`psutil`, `ctypes`, `http.server`) and isolated Electron IPC (`contextIsolation: true`).

---

## Architecture

```text
EV-Desk/
├── app.py                   # Python backend & desktop launcher entry point
├── electron_app.js          # Frameless Electron shell, System Tray & Ctrl+Alt+E hotkey
├── electron_preload.js      # Sandboxed Electron IPC preload bridge
├── backend/
│   ├── server.py            # Local HTTP API server (127.0.0.1:19840, token-authenticated)
│   ├── telemetry.py         # CPU, RAM, Disk, Battery, Network & Power Plan telemetry
│   ├── smart_automation.py  # FAL Notch alerts & Auto-Power trigger engine
│   ├── ecosystem.py         # JARVIS, FAL, FIMY, Guardian & Running Apps orchestration
│   ├── ev_chat.py           # Gemini AI conversational bridge
│   ├── disk_cleaner.py      # Safe RAM & temporary storage cleaner
│   └── borrowmode/          # PBKDF2+DPAPI PinLock, Vault encryption & User-space Guard
├── web/
│   ├── index.html           # Bento Dashboard & Combined Bottom Taskbar layout
│   ├── app.js               # Real-time SVG charts, taskbar, telemetry & automation UI
│   ├── borrow.js            # Borrow Mode lock screen, timer & session summary UI
│   ├── styles.css           # Matte Carbon design tokens & responsive layouts
│   └── jarvis-hud.*         # Dedicated Arc Reactor HUD interface
└── tests/
    └── test_backend.py      # Automated backend & security test suite
```

---

## Quick Start

### Prerequisites
- **Operating System:** Windows 10 / 11 (64-bit)
- **Python:** 3.10 or higher (`pip install psutil pywin32`)

### Installation

1. **Download or Clone**
   ```bash
   git clone https://github.com/faarimuhammad2502/EV-Desk.git
   cd EV-Desk
   ```
   Or download directly via [EV-Desk-main.zip](https://github.com/faarimuhammad2502/EV-Desk/archive/refs/heads/main.zip).

2. **Launch EV Desk**
   ```powershell
   python app.py
   ```
   Or double-click **`Launch_EV_Desk.vbs`** for silent background startup.

3. **Run Verification Suite**
   ```powershell
   python -m unittest tests/test_backend.py
   ```

---

## Keyboard Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Ctrl + Alt + E` | Toggle EV Desk window visibility (Show / Minimize to Tray) |

---

## Author

- **Muhammad Faari Akbar** — *Creator & Lead Architect* ([LinkedIn](https://linkedin.com/in/faarimuhammad) &bull; [GitHub](https://github.com/faarimuhammad2502))
- **EV (Engineer Virtual)** — *Central Brain & Co-Architect*

---

## License

This project is licensed under the **MIT License**.
