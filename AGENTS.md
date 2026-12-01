# EV Desk — Project Rules (`AGENTS.md`)

Aturan lokal ini melengkapi `C:\Users\Faari\.codex\AGENTS.md` khusus untuk repositori **EV Desk**.

## 1. Gambaran Proyek
- **Nama:** EV Desk (Desktop Control Center & Jarvis HUD untuk Windows 11).
- **Stack:** Python (`backend/server.py`, `backend/ecosystem.py`, `backend/ev_chat.py`, `backend/borrowmode/*`), Frontend Web (`web/index.html`, `web/app.js`, `web/borrow.js`, `web/i18n.js`, `web/jarvis-hud.*`), Electron wrapper (`electron_app.js`, `electron_preload.js`).
- **Target Perangkat:** Lenovo IdeaPad Slim 3 (Windows 11). Jaga penggunaan RAM/CPU tetap ringan.

## 2. Aturan Arsitektur Penting
- **Borrow Mode (`backend/borrowmode/`):**
  - Wajib berjalan 100% di ruang user (tanpa registry dan tanpa hak admin).
  - Jangan pernah membunuh proses `explorer.exe` secara paksa (bisa mematikan taskbar); gunakan penutupan jendela `WM_CLOSE` dan proteksi `Shell_TrayWnd`.
  - PIN dan kode recovery wajib tetap di-hash (`PBKDF2-HMAC-SHA256`, 200.000 iterasi) + DPAPI (`CryptProtectData`), tidak boleh menyimpan plaintext di disk.
  - Saat Borrow Mode aktif, endpoint non-borrow (kecuali `/api/health`) harus tetap terkunci di `backend/server.py`.
- **Window Focus (`electron_app.js`):**
  - Pertahankan mekanisme `bringWindowToFront()` agar tidak terkena Windows foreground lock saat diluncurkan dari MyDockFinder.
- **Keamanan & Git:**
  - Jangan pernah meng-commit `.ev_token`, `*.log`, `.session.json`, atau biner Electron (`*.exe`, `*.dll`, `*.pak`).

## 3. Verifikasi Wajib Setelah Edit
Setiap selesai mengubah kode Python atau JavaScript di EV Desk, jalankan:
```powershell
python -m unittest tests/test_backend.py
node --check web/app.js
node --check web/borrow.js
node --check electron_app.js
```
Laporkan hasil test secara jujur sesuai output aktual.
