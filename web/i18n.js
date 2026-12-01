(() => {
  "use strict";

  const STORAGE_KEY = "ev_desk_language";
  const ENGLISH = {
    "Lenovo Companion • Intelligent Control System": "Lenovo Companion • Intelligent Control System",
    "Memulai modul sistem...": "Starting system modules...",
    "Token sesi server lokal tidak ditemukan. Jalankan EV Desk lewat shortcut EV Desk atau app.py untuk menyambungkan telemetri hardware.": "Local server session token not found. Start EV Desk from its shortcut or app.py to connect hardware telemetry.",
    "CSP Localhost Auth": "CSP Localhost Auth",
    "Sistem & Performa": "System & Performance",
    "Dashboard Utama": "Main Dashboard",
    "Telemetri Hardware": "Hardware Telemetry",
    "Diagnostik & Pemeliharaan": "Diagnostics & Maintenance",
    "Uji Input (Mouse, Keyboard, Stick)": "Input Test (Mouse, Keyboard, Controller)",
    "Smart Boost & Safe": "Smart Boost & Safe",
    "Log Aktivitas Sistem": "System Activity Log",
    "Asisten Virtual": "Virtual Assistant",
    "Asisten AI EV": "EV AI Assistant",
    "Buka Antigravity": "Open Antigravity",
    "Mode Terang": "Light Mode",
    "Mode Gelap": "Dark Mode",
    "Ganti tema Terang atau Gelap": "Toggle light or dark theme",
    "Tema": "Theme",
    "Segarkan": "Refresh",
    "Muat ulang semua data": "Refresh all data",
    "Tutup": "Close",
    "Lenovo IdeaPad Slim 3": "Lenovo IdeaPad Slim 3",
    "Kondisi Prima": "Excellent Condition",
    "Sistem stabil, aman, dan siap untuk produktivitas maupun gaming ringan.": "System is stable, secure, and ready for productivity or light gaming.",
    "Bersihkan RAM": "Clean RAM",
    "Bersihkan SSD": "Clean SSD",
    "Smart Workspace:": "Smart Workspace:",
    "💼 Karier & Kerja": "💼 Work & Career",
    "💻 Coding & AI": "💻 Coding & AI",
    "🎮 Gaming & OSD": "🎮 Gaming & OSD",
    "Memori (RAM)": "Memory (RAM)",
    "GB Bebas": "GB Free",
    "Prosesor (CPU)": "Processor (CPU)",
    "Cores": "Cores",
    "Baterai & Daya": "Battery & Power",
    "Memeriksa...": "Checking...",
    "Tersambung daya (AC)": "Plugged in (AC)",
    "Menggunakan baterai": "On battery",
    "Status daya tidak diketahui": "Power status unknown",
    "Balanced": "Balanced",
    "Penyimpanan (C:)": "Storage (C:)",
    "NTFS SSD": "NTFS SSD",
    "Kontrol Ekosistem Asisten": "Assistant Ecosystem Controls",
    "JARVIS, FAL, FIMY & Guardian (Single-Instance)": "JARVIS, FAL, FIMY & Guardian (Single Instance)",
    "JARVIS Voice Assistant": "JARVIS Voice Assistant",
    "Asisten suara • Jendela Arc Reactor HUD otomatis muncul saat aktif": "Voice assistant • Arc Reactor HUD opens automatically when enabled",
    "FAL (Fun Assistant Land)": "FAL (Fun Assistant Land)",
    "Dynamic Island overlay (main.py)": "Dynamic Island overlay (main.py)",
    "FIMY (macOS Finder)": "FIMY (macOS Finder)",
    "Electron taskbar & dock (main.js)": "Electron taskbar & dock (main.js)",
    "EV System Guardian": "EV System Guardian",
    "Daemon pemantau memori & stabilitas laptop": "Laptop memory and stability monitor daemon",
    "Perangkat Eksternal & USB": "External Devices & USB",
    "Flashdisk, SSD Eksternal & HP terdeteksi otomatis": "USB drives, external SSDs, and phones are detected automatically",
    "terhubung": "connected",
    "Belum ada perangkat eksternal terhubung. Flashdisk, SSD eksternal, atau HP akan muncul otomatis saat dicolokkan.": "No external devices are connected. USB drives, external SSDs, and phones will appear here when plugged in.",
    "No-Delete Zones Protected": "No-Delete Zones Protected",
    "Folder game, SYSTEM JF, PROJECT CODING, dan file pribadi tidak pernah disentuh oleh sistem pembersihan otomatis.": "Game folders, SYSTEM JF, PROJECT CODING, and personal files are never touched by automatic cleanup.",
    "Telemetri Hardware Komprehensif": "Comprehensive Hardware Telemetry",
    "Memuat metrik perangkat...": "Loading device metrics...",
    "Skema Daya:": "Power Plan:",
    "Saver": "Power Saver",
    "Performance": "Performance",
    "Gagal membaca sensor telemetri.": "Failed to read telemetry sensors.",
    "Coba Lagi": "Try Again",
    "Memori RAM Fisik": "Physical RAM",
    "Terpakai": "Used",
    "Top 8 Proses (Penggunaan RSS)": "Top 8 Processes (RSS Usage)",
    "Sembunyikan": "Hide",
    "PID": "PID",
    "Nama Proses": "Process Name",
    "RSS (MB)": "RSS (MB)",
    "Memuat daftar proses...": "Loading process list...",
    "Core Logical/Physical:": "Logical/Physical Cores:",
    "Frekuensi Saat Ini:": "Current Frequency:",
    "Baterai & Pengisian Daya": "Battery & Charging",
    "Memeriksa status daya...": "Checking power status...",
    "Kesehatan Baterai (Health):": "Battery Health:",
    "Kapasitas Penuh / Desain:": "Full / Design Capacity:",
    "Siklus Pengisian (Cycle):": "Charge Cycles:",
    "Controller: Lenovo IdeaPad Slim 3 • ATL Lithium-Ion": "Controller: Lenovo IdeaPad Slim 3 • ATL Lithium-Ion",
    "Penyimpanan Internal & Partisi Disk": "Internal Storage & Disk Partitions",
    "Memuat partisi disk...": "Loading disk partitions...",
    "EV Game Boost & Mode Gaming": "EV Game Boost & Gaming Mode",
    "Hardware Profile & Save Game Sentinel • Lenovo IdeaPad Slim 3": "Hardware Profile & Save Game Sentinel • Lenovo IdeaPad Slim 3",
    "Profil daya Windows saat ini diset ke": "Current Windows power plan is set to",
    "Balanced (Stabil & Dingin)": "Balanced (Cool & Quiet)",
    ". Mode Gaming berada dalam status standby (OFF) sesuai kebutuhan harian Faari, dan dapat dinyalakan sewaktu-waktu bila ingin alokasi prioritas hardware maksimal.": ". Gaming Mode is on standby (OFF) for everyday use and can be enabled whenever you need maximum hardware priority.",
    "AKTIFKAN MODE GAMING": "ENABLE GAMING MODE",
    "Status: Standby (Default OFF)": "Status: Standby (Default OFF)",
    "Skema Daya Windows 11": "Windows 11 Power Plan",
    "Menjaga temperatur CPU & kipas laptop IdeaPad Slim 3 tetap tenang dan hening saat tidak bermain game. Efisiensi baterai dan kinerja berada pada titik optimal.": "Keeps the IdeaPad Slim 3 CPU and fan quiet when you are not gaming, while balancing battery life and performance.",
    "GUID:": "GUID:",
    "381b4222-Balanced (Aktif)": "381b4222-Balanced (Active)",
    "Pembersih RAM Standby": "RAM Cleaner Standby",
    "Membebaskan memori kerja dari cache Windows yang tidak terpakai tanpa menutup aplikasi aktif, memberikan ruang lebih lega untuk multitasking Faari.": "Frees unused Windows cache without closing active apps, leaving more memory for multitasking.",
    "Bersihkan Memori RAM Sekarang": "Clean RAM Now",
    "Save Games Aman 100%": "Save Games 100% Safe",
    "Folder game di D:\\GAMES, Save Games (KONAMI, Electronic Arts, ROUGHTALE8) dilindungi oleh aturan ketat No-Delete Zone permanen EV.": "Game folders on D:\\GAMES and save data (KONAMI, Electronic Arts, ROUGHTALE8) are protected by EV's permanent No-Delete Zone rules.",
    "STATUS: TERLINDUNGI & AMAN": "STATUS: PROTECTED & SAFE",
    "Profil Arsitektur & Termal Lenovo IdeaPad Slim 3": "Lenovo IdeaPad Slim 3 Architecture & Thermal Profile",
    "HARDWARE OK": "HARDWARE OK",
    "Profil Termal Kipas": "Fan Thermal Profile",
    "Intelligent Cooling": "Intelligent Cooling",
    "Otomatis hening & adaptif": "Quiet and adaptive automatically",
    "Arsitektur Memori": "Memory Architecture",
    "Dual-Channel LPDDR5": "Dual-Channel LPDDR5",
    "Shared VRAM Siap": "Shared VRAM Ready",
    "Resolusi & Refresh Layar": "Display Resolution & Refresh Rate",
    "FHD IPS Fluent Display": "FHD IPS Display",
    "Prioritas I/O Disk Storage": "Disk Storage I/O Priority",
    "NVMe SSD Fast I/O": "NVMe SSD Fast I/O",
    "Zero Latency Bottleneck": "Zero-Latency Bottleneck",
    "Direktori Game & Proyek Terpantau": "Monitored Game & Project Folders",
    "FOLDER TERKUNCI": "LOCKED FOLDERS",
    "Proyek Game Orisinal Siklus ke-8 • scratch\\roughtale8": "Original Game Project Cycle 8 • scratch\\roughtale8",
    "LORE & SAVE LOCKED": "LORE & SAVES LOCKED",
    "Drive D Repository Game Laptop IdeaPad": "IdeaPad Laptop Game Repository on Drive D",
    "NO-DELETE ZONE": "NO-DELETE ZONE",
    "Documents\\KONAMI & Documents\\Electronic Arts": "Documents\\KONAMI & Documents\\Electronic Arts",
    "SAFE BOUNDARY": "SAFE BOUNDARY",
    "In-Game HUD Overlay (OSD di Kiri Atas Layar)": "In-Game HUD Overlay (Top-Left OSD)",
    "STANDBY": "STANDBY",
    "Menampilkan": "Displays",
    "FPS, Latensi, CPU %, RAM & Status Mode": "FPS, latency, CPU %, RAM, and mode status",
    "di pojok kiri atas layar game. Otomatis muncul hanya saat Faari mengklik jendela game aktif, dan 100% tembus klik (zero lag).": "at the top-left of the game. It appears only when the game window is active and remains click-through.",
    "Nyalakan OSD Overlay": "Enable OSD Overlay",
    "Smart Boost & Safe System Maintenance": "Smart Boost & Safe System Maintenance",
    "Terhubung dengan ev-system-guardian daemon lokal Windows 11": "Connected to the local Windows 11 ev-system-guardian daemon",
    "Aturan Ketat No-Delete Zones (Safety Boundaries):": "Strict No-Delete Zone Rules (Safety Boundaries):",
    "Folder yang dilarang keras dihapus:": "Folders that must never be deleted:",
    "Foto Pribadi & Wisuda": "Personal & Graduation Photos",
    ", Save Games (KONAMI, Electronic Arts, Spider-Man, CPY_SAVES, My Games, D:\\GAMES, C:\\Games), dokumen CV, dan folder tugas. Pembersihan": ", save games (KONAMI, Electronic Arts, Spider-Man, CPY_SAVES, My Games, D:\\GAMES, C:\\Games), CV documents, and school folders. Cleanup of",
    "hanya memproses file berusia lebih dari 15 menit.": "only processes files older than 15 minutes.",
    "Sertakan pembersihan folder sementara (%TEMP% > 15 menit)": "Include temporary folder cleanup (%TEMP% > 15 minutes)",
    "Pratinjau Boost (Dry Run)": "Preview Boost (Dry Run)",
    "Jalankan Smart Boost": "Run Smart Boost",
    "Pilar 1: RAM Working Set": "Pillar 1: RAM Working Set",
    "Mengosongkan memory pages tidak aktif ke disk cache tanpa mematikan aplikasi kerja Faari.": "Moves inactive memory pages to disk cache without closing work apps.",
    "Win32 EmptyWorkingSet API": "Win32 EmptyWorkingSet API",
    "Pilar 2: Temp Cache Filter": "Pillar 2: Temporary Cache Filter",
    "Membersihkan residu installer dan crash dump lama (> 15 menit) tanpa menyentuh file sistem.": "Cleans old installer residue and crash dumps (> 15 minutes) without touching system files.",
    "Age Filter > 15m Safe": "Safe Age Filter > 15m",
    "Pilar 3: System Stability": "Pillar 3: System Stability",
    "Proteksi 100% pada proses inti Windows, driver audio Realtek, display, dan antarmuka aktif.": "Protects core Windows processes, Realtek audio and display drivers, and active interfaces.",
    "Zero-Crash Certified": "Zero-Crash Certified",
    "Status Guardian Daemon (Win11)": "Guardian Daemon Status (Win11)",
    "RUNNING SILENT": "RUNNING SILENTLY",
    "Memory Footprint": "Memory Footprint",
    "Mode Pemantauan": "Monitoring Mode",
    "Hardware & SSD": "Hardware & SSD",
    "Integritas & Transparansi Sistem": "System Integrity & Transparency",
    "AUDITED": "AUDITED",
    "Setiap proses pembersihan mencatat jumlah file yang dipangkas dan total memori yang berhasil dilegakan. Tidak ada tindakan latar belakang diam-diam yang menghapus berkas penting Faari.": "Every cleanup records the number of files removed and memory freed. No important files are silently deleted in the background.",
    "Log Aktivitas Harian": "Daily Activity Log",
    "Kemarin & Hari Ini (Windows, JARVIS, Guardian, Proyek)": "Yesterday & Today (Windows, JARVIS, Guardian, Projects)",
    "Semua": "All",
    "Hari Ini": "Today",
    "Kemarin": "Yesterday",
    "Windows": "Windows",
    "Guardian": "Guardian",
    "Proyek": "Projects",
    "Lainnya": "Other",
    "0 entri": "0 entries",
    "Memuat log aktivitas...": "Loading activity log...",
    "Asisten Virtual EV (Central Brain)": "EV Virtual Assistant (Central Brain)",
    "Konsul telemetri, kesehatan hardware, dan arah ekosistem bersama EV": "Ask EV about telemetry, hardware health, and ecosystem controls",
    "Siap": "Ready",
    "Central Command": "Central Command",
    "Halo Faari! EV siap bantu cek kondisi laptop Lenovo IdeaPad Slim 3, analisis performa Game Boost, pantau log harian, atau kendalikan layanan ekosistem.": "Hi Faari! EV can check your Lenovo IdeaPad Slim 3, analyze Game Boost performance, review daily logs, or control ecosystem services.",
    "Mode standby offline: variabel lingkungan": "Offline standby mode: environment variable",
    "belum disetel pada proses ini. Setel API key di Windows environment lalu restart EV Desk untuk menghubungkan model Gemini.": "is not set for this process. Set the API key in the Windows environment and restart EV Desk to connect to Gemini.",
    "Sertakan data sensor RAM, CPU, dan status Game Boost saat bertanya": "Include RAM, CPU, and Game Boost sensor data with questions",
    "Pesan untuk EV": "Message EV",
    "Kirim": "Send",
    "Diagnostik & Uji Input Perangkat": "Diagnostics & Device Input Tests",
    "Uji presisi mouse, fungsi tombol keyboard laptop & eksternal, serta analog stick drift gamepad tanpa aplikasi pihak ketiga.": "Test mouse precision, laptop and external keyboard keys, and gamepad analog stick drift without third-party apps.",
    "Uji Mouse": "Mouse Test",
    "Uji Keyboard": "Keyboard Test",
    "Uji Gamepad": "Gamepad Test",
    "Sensor Mouse & Polling Rate": "Mouse Sensor & Polling Rate",
    "Reset Tes Mouse": "Reset Mouse Test",
    "Polling Rate (Hz)": "Polling Rate (Hz)",
    "Puncak: 0 Hz": "Peak: 0 Hz",
    "Stabilitas Sensor": "Sensor Stability",
    "Halus": "Smooth",
    "Kecepatan Gerak": "Movement Speed",
    "Uji Switch & Penghitung Klik (Click Counter):": "Switch Test & Click Counter:",
    "Switch Normal (0 Double-Click)": "Switch Normal (0 Double-Clicks)",
    "Klik Kiri (L)": "Left Click (L)",
    "Roda (M)": "Wheel (M)",
    "Klik Kanan (R)": "Right Click (R)",
    "Samping 1": "Side 1",
    "Samping 2": "Side 2",
    "Total Klik Mouse": "Total Mouse Clicks",
    "Kecepatan Klik (CPS)": "Click Speed (CPS)",
    "Rekor Kecepatan": "Speed Record",
    "Kanvas Uji Kehalusan Gerak Sensor:": "Sensor Movement Smoothness Test Canvas:",
    "sampel": "samples",
    "Gerakkan kursor secara memutar/cepat di area ini untuk menguji sensor": "Move the cursor in circles or quickly in this area to test the sensor",
    "Uji Fungsi Keyboard (Laptop & Eksternal)": "Keyboard Test (Laptop & External)",
    "Tekan sembarang tombol di keyboard. Tombol yang berfungsi normal akan menyala hijau (lulus tes).": "Press any key. Keys that work normally will light up green (test passed).",
    "Reset Tes Keyboard": "Reset Keyboard Test",
    "Tombol Terakhir": "Last Key",
    "Kode: --": "Code: --",
    "Progres Tombol Teruji": "Tested Keys Progress",
    "Simultan (Rollover)": "Simultaneous (Rollover)",
    "tombol": "keys",
    "Status Anti-Ghosting": "Anti-Ghosting Status",
    "Siap Uji": "Ready to Test",
    "Deteksi Tombol Macet": "Stuck Key Detection",
    "Uji Getar (Rumble)": "Vibration Test (Rumble)",
    "Menunggu Gamepad...": "Waiting for Gamepad...",
    "Colokkan joystick/stick USB atau sambungkan via Bluetooth.": "Connect a USB controller or pair one via Bluetooth.",
    "Status: Standby": "Status: Standby",
    "Analog Kiri (L-Stick)": "Left Analog Stick (L-Stick)",
    "Center Presisi": "Precision Center",
    "Analog Kanan (R-Stick)": "Right Analog Stick (R-Stick)",
    "Sensitivitas Trigger Analog (LT / RT):": "Analog Trigger Sensitivity (LT / RT):",
    "Uji Tombol Fisik (Menyala saat ditekan & menghitung tekanan):": "Physical Button Test (lights up and counts presses):",
    "D-Atas": "D-Pad Up",
    "D-Bawah": "D-Pad Down",
    "D-Kiri": "D-Pad Left",
    "D-Kanan": "D-Pad Right",
    "Pembersih Penyimpanan SSD (C:)": "SSD Storage Cleaner (C:)",
    "Pilih kategori file sampah yang ingin dibersihkan. Kategori standar aman terpilih otomatis.": "Choose the junk file categories to clean. Safe standard categories are selected automatically.",
    "Total Sampah Ditemukan": "Total Junk Found",
    "NO-DELETE ZONES AKTIF": "NO-DELETE ZONES ACTIVE",
    "Folder Proyek & Save Game Terlindungi": "Project & Save Game Folders Protected",
    "-- / -- GB": "-- / -- GB",
    "0 terhubung": "0 connected",
    "-- / -- mWh": "-- / -- mWh",
    "-- Siklus": "-- Cycles",
    "Folder game di D:\\GAMES, C:\\Games, Save Games (KONAMI, Electronic Arts, ROUGHTALE8) dilindungi oleh aturan ketat No-Delete Zone permanen EV.": "Game folders on D:\\GAMES, C:\\Games, and save data (KONAMI, Electronic Arts, ROUGHTALE8) are protected by EV's permanent No-Delete Zone rules.",
    "1920 × 1080 @ 60Hz": "1920 × 1080 @ 60Hz",
    "4 FOLDER TERKUNCI": "4 LOCKED FOLDERS",
    "Proyek Game Orisinal Siklus ke-8 • scratch\\roughtale8": "Original Game Project Cycle 8 • scratch\\roughtale8",
    "KONAMI & Electronic Arts": "KONAMI & Electronic Arts",
    "Documents\\PROJECT CODING": "Documents\\PROJECT CODING",
    "Documents\\SYSTEM JF": "Documents\\SYSTEM JF",
    "(JARVIS, FAL, FIMY),": "(JARVIS, FAL, FIMY),",
    "Pictures\\Foto Pribadi & Wisuda": "Pictures\\Personal & Graduation Photos",
    ", Save Games (KONAMI, Electronic Arts, Spider-Man, CPY_SAVES, My Games, D:\\GAMES, C:\\Games), dokumen CV, dan folder tugas. Pembersihan": ", save games (KONAMI, Electronic Arts, Spider-Man, CPY_SAVES, My Games, D:\\GAMES, C:\\Games), CV documents, and school folders. Cleanup of",
    "%TEMP%": "%TEMP%",
    "< 15 MB RAM": "< 15 MB RAM",
    "px/s": "px/s",
    "ΔX: 0, ΔY: 0": "ΔX: 0, ΔY: 0",
    "kali": "clicks",
    "0 sampel": "0 samples",
    "Puncak: 0 tombol": "Peak: 0 keys",
    "Esc": "Esc",
    "Caps Lock": "Caps Lock",
    "Alt Gr": "Alt Gr",
    "Diagnostik Stick & Gamepad": "Controller & Gamepad Diagnostics",
    "X:": "X:",
    "| Y:": "| Y:",
    "LT:": "LT:",
    "| RT:": "| RT:",
    "A / ✕": "A / ✕",
    "B / ◯": "B / ◯",
    "X / ▢": "X / ▢",
    "Y / △": "Y / △",
    "LB / L1": "LB / L1",
    "RB / R1": "RB / R1",
    "L3 (Klik L)": "L3 (Click L)",
    "R3 (Klik R)": "R3 (Click R)",
    "-- MB": "-- MB",
    "(-- file)": "(-- files)",
    "Memindai file sampah dan cache tersembunyi di Windows...": "Scanning for junk files and hidden Windows cache...",
    "Pembersihan Selesai!": "Cleanup Complete!",
    "Pindai Ulang": "Scan Again",
    "Batal": "Cancel",
    "Bersihkan Kategori Terpilih": "Clean Selected Categories",
    "Pilih Kategori untuk Dibersihkan": "Choose Categories to Clean",
    "Pilih minimal satu kategori di atas sebelum membersihkan.": "Select at least one category above before cleaning.",
    "Tidak ada kategori yang perlu dibersihkan.": "There are no categories to clean.",
    "Tidak ada kategori file yang bisa dibersihkan. Jalankan Scan Again untuk memindai ulang.": "No file categories are available to clean. Select Scan Again to scan again.",
    "Tekan Scan Again untuk mencoba ulang.": "Select Scan Again to try again.",
    "Gagal memindai file sampah SSD.": "Failed to scan SSD junk files.",
    "Tidak ada file sampah yang terdeteksi. Sistem Anda dalam kondisi bersih!": "No junk files were detected. Your system is clean!",
    "-- GB Bebas": "-- GB Free",
    "-- / -- GB Terpakai": "-- / -- GB Used",
    "-- Cores": "-- Cores",
    "-- MHz": "-- MHz",
    "Mode Desktop / Tanpa Sensor Baterai": "Desktop Mode / No Battery Sensor",
    "Sensor baterai tidak terdeteksi pada perangkat ini.": "No battery sensor was detected on this device.",
    "Sensor frekuensi tidak tersedia": "Frequency sensor unavailable",
    "Data proses tidak tersedia.": "Process data unavailable.",
    "Tidak ada partisi disk lokal tetap yang terbaca.": "No fixed local disk partitions were found.",
    "Gagal memuat telemetri": "Failed to load telemetry",
    "Tersambung": "Connected",
    "Terputus": "Disconnected",
    "Aktif": "Active",
    "Standby": "Standby",
    "Fallback Lokal": "Local Fallback",
    "Gagal Memuat": "Failed to Load",
    "Hasil Pratinjau Smart Boost (Simulasi)": "Smart Boost Preview (Simulation)",
    "Hasil Eksekusi Smart Boost": "Smart Boost Results",
    "Pratinjau %TEMP% (>15 menit):": "Preview %TEMP% (>15 minutes):",
    "Pembersihan %TEMP% (>15 menit):": "%TEMP% Cleanup (>15 minutes):",
    "Peringatan": "Warning",
    "Memuat log aktivitas harian...": "Loading daily activity log...",
    "Tidak ada log untuk filter sumber yang dipilih.": "No logs match the selected source filter.",
    "Belum ada catatan aktivitas pada rentang waktu ini.": "No activity has been recorded in this time range.",
    "Tampilkan Semua Sumber & Waktu": "Show All Sources & Times",
    "Aktivitas": "Activity",
    "Memuat...": "Loading...",
    "Muat Ulang Log": "Reload Logs",
    "Ketik pesan untuk EV terlebih dahulu.": "Type a message for EV first.",
    "Mengirim...": "Sending...",
    "Standby Offline": "Offline Standby",
    "Kendala API": "API Issue",
    "Tidak ada respons.": "No response.",
    "Error": "Error",
    "Gagal memindai file sampah SSD.": "Failed to scan SSD junk files.",
    "Tidak ada file sampah yang terdeteksi. Sistem Anda dalam kondisi bersih!": "No junk files were found. Your system is clean!",
    "Pilih Kategori untuk Dibersihkan": "Choose Categories to Clean",
    "Sedang Membersihkan...": "Cleaning...",
    "Pembersihan SSD Selesai!": "SSD Cleanup Complete!",
    "Pilih minimal satu kategori untuk dibersihkan.": "Select at least one category to clean.",
    "Sambungkan gamepad terlebih dahulu untuk menguji getaran.": "Connect a gamepad before testing vibration.",
    "Mengirim getaran (rumble) ke gamepad!": "Sending vibration (rumble) to the gamepad!",
    "Gamepad ini tidak mendukung fitur vibrationActuator di browser.": "This gamepad does not support the browser vibrationActuator feature.",
    "Gamepad Terhubung": "Gamepad Connected",
    "Gamepad terdeteksi:": "Gamepad detected:",
    "Gamepad terputus.": "Gamepad disconnected.",
    "Drift: 0.00 (Sempurna / Normal)": "Drift: 0.00 (Perfect / Normal)",
    "Status OSD Overlay diperbarui.": "OSD overlay status updated.",
    "Matikan OSD Overlay": "Disable OSD Overlay",
    "Pembaruan terakhir:": "Last updated:",
    "Semua data EV Desk telah dimuat ulang.": "All EV Desk data has been refreshed.",
    "Memulai modul IdeaPad Slim 3...": "Starting IdeaPad Slim 3 modules...",
    "Menghubungkan telemetri & guardian daemon...": "Connecting telemetry and Guardian daemon...",
    "Menyiapkan antarmuka EV Desk...": "Preparing the EV Desk interface...",
    "Sistem siap. Selamat datang, Faari.": "System ready. Welcome, Faari.",
    "Mode Pratinjau": "Preview Mode",
    "Nyalakan OSD Overlay": "Enable OSD Overlay",
    "Sangat Halus": "Very Smooth",
    "Stabil": "Stable",
    "Jitter / Fluktuatif": "Jitter / Unstable",
    "NKRO Aktif (Tinggi)": "NKRO Active (High)",
    "Multi-Key Aktif": "Multi-Key Active",
    "Normal": "Normal",
    "Double Click Cepat": "Rapid Double-Click",
    "Reset Hitungan": "Reset Counters",
    "Drift Terdeteksi:": "Drift Detected:",
    "JARVIS HUD - EV Desk": "JARVIS HUD - EV Desk",
    "Token sesi server lokal tidak ditemukan. Buka JARVIS HUD melalui EV Desk atau Launch_EV_Desk.vbs.": "Local server session token not found. Open the JARVIS HUD through EV Desk or Launch_EV_Desk.vbs.",
    "Jeda Animasi": "Pause Animations",
    "Sir Faari: Siap mendengarkan perintah suara": "Sir Faari: Ready to listen for a voice command",
    "Aktifkan JARVIS Sekarang": "Enable JARVIS Now",
    "Perintah teks ke JARVIS": "Type a command to JARVIS",
    "JARVIS OFFLINE": "JARVIS OFFLINE",
    "JARVIS BRIDGE MENUNGGU": "JARVIS BRIDGE WAITING",
    "Mode Input:": "Input Mode:",
    "Suara: ON": "Voice: ON",
    "Ketik": "Type",
    "STATUS • OFFLINE": "STATUS • OFFLINE",
    "STATUS • LISTENING": "STATUS • LISTENING",
    "STATUS • EV DESK TERPUTUS": "STATUS • EV DESK DISCONNECTED",
    "STATUS • KALIBRASI MIKROFON": "STATUS • MICROPHONE CALIBRATING",
    "STATUS • PROCESSING": "STATUS • PROCESSING",
    "STATUS • SPEAKING": "STATUS • SPEAKING",
    "STATUS • STANDBY": "STATUS • STANDBY",
    "Sir Faari: Menunggu perintah suara...": "Sir Faari: Waiting for your voice command...",
    "Mesin suara JARVIS sedang tidak aktif": "JARVIS voice engine is not active",
    "Belum ada balasan suara dari JARVIS. Periksa status layanan dan Command Link.": "No voice response from JARVIS yet. Check the service and Command Link status.",
    "Koneksi ke layanan EV Desk terputus.": "Connection to the EV Desk service was lost.",
    "Mendengarkan suara Faari...": "Listening for your voice...",
    "Memproses perintah suara...": "Processing voice command...",
    "JARVIS Offline.": "JARVIS is offline.",
    "KONEKSI EV DESK TERPUTUS": "EV DESK CONNECTION LOST",
    "MIC MENDENGARKAN": "MICROPHONE LISTENING",
    "JARVIS AKTIF · STATUS MIC MENUNGGU": "JARVIS ACTIVE · MICROPHONE STANDBY",
    "EV DESK TERPUTUS": "EV DESK DISCONNECTED",
    "Sesi lokal tidak tersedia. Buka HUD melalui EV Desk untuk mengirim perintah.": "Local session unavailable. Open the HUD through EV Desk to send a command.",
    "Perintah sebelumnya masih dikirim. Tunggu sebentar ya.": "The previous command is still being sent. Please wait.",
    "Perintah gagal dikirim.": "Command failed to send.",
    "Ketik perintah terlebih dahulu.": "Type a command first.",
    "Scan": "Scan",
    "Briefing": "Briefing",
    "System default (English)": "System default (English)",
    "System default (Bahasa Indonesia)": "System default (Bahasa Indonesia)",
    "Bahasa": "Language",
    "Sesuai sistem": "System default",
    "Bahasa Indonesia": "Bahasa Indonesia",
    "English": "English"
  };

  const ID_BY_ENGLISH = new Map(Object.entries(ENGLISH).map(([id, en]) => [en, id]));
  const ATTRIBUTES = ["title", "aria-label", "placeholder", "alt"];
  const LANGUAGES = ["en", "id"];

  function normalize(value) {
    return String(value || "").replace(/\s+/g, " ").trim();
  }

  function detectSystemLanguage() {
    const locales = [navigator.language, ...(navigator.languages || [])]
      .filter(Boolean)
      .map((locale) => String(locale).toLowerCase());
    return locales.some((locale) => locale === "id" || locale.startsWith("id-")) ? "id" : "en";
  }

  function readMode() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      return saved === "en" || saved === "id" || saved === "system" ? saved : "system";
    } catch (_) {
      return "system";
    }
  }

  let mode = readMode();
  const systemLanguage = detectSystemLanguage();
  let language = mode === "system" ? systemLanguage : mode;
  const sourceForNode = new WeakMap();
  const sourceForAttribute = new WeakMap();
  const sourceForElement = new WeakMap();

  function translate(text) {
    const normalized = normalize(text);
    if (!normalized) return text;
    if (language === "id") return ID_BY_ENGLISH.get(normalized) || text;
    if (ENGLISH[normalized] !== undefined) return ENGLISH[normalized];

    const patterns = [
      [/^Gagal mengatur (.+?): (.+)$/, (_m, name, reason) => `Failed to control ${name}: ${reason}`],
      [/^Gagal mengatur ([A-Z]+): (.+)$/, (_m, name, reason) => `Failed to control ${name}: ${reason}`],
      [/^Gagal membaca status ekosistem: (.+)$/, (_m, reason) => `Failed to read ecosystem status: ${reason}`],
      [/^Gagal membuka Antigravity: (.+)$/, (_m, reason) => `Failed to open Antigravity: ${reason}`],
      [/^Gagal menyalakan JARVIS: (.+)$/, (_m, reason) => `Failed to start JARVIS: ${reason}`],
      [/^Error perintah: (.+)$/, (_m, reason) => `Command error: ${reason}`],
      [/^Perintah "(.+)" diteruskan\. Menunggu respons JARVIS…$/, (_m, command) => `Command "${command}" sent. Waiting for JARVIS…`],
      [/^Tidak dapat membaca status guardian: (.+)$/, (_m, reason) => `Could not read Guardian status: ${reason}`],
      [/^Gagal memuat log aktivitas: (.+)$/, (_m, reason) => `Failed to load activity log: ${reason}`],
      [/^Gagal mengubah power plan: (.+)$/, (_m, reason) => `Failed to change power plan: ${reason}`],
      [/^Gagal menjalankan Smart Boost: (.+)$/, (_m, reason) => `Failed to run Smart Boost: ${reason}`],
      [/^(.+) berhasil dijalankan\.$/, (_m, name) => `${name} started successfully.`],
      [/^(.+) sudah berjalan\.$/, (_m, name) => `${name} is already running.`],
      [/^(.+) dihentikan\.$/, (_m, name) => `${name} stopped.`],
      [/^Workspace (.+) aktif\.$/, (_m, name) => `Workspace ${name} is active.`],
      [/^Menerapkan Workspace (.+)\.\.\.$/, (_m, name) => `Applying ${name} workspace...`],
      [/^Gagal membersihkan RAM: (.+)$/, (_m, reason) => `Failed to clean RAM: ${reason}`],
      [/^Error eksekusi pembersihan SSD: (.+)$/, (_m, reason) => `SSD cleanup error: ${reason}`],
      [/^Gagal membersihkan: (.+)$/, (_m, reason) => `Cleanup failed: ${reason}`],
      [/^Kesehatan baterai: (.+)$/, (_m, value) => `Battery health: ${value}`],
      [/^Kode: (.+) \| KeyCode: (.+)$/, (_m, code, keyCode) => `Code: ${code} | KeyCode: ${keyCode}`],
      [/^Puncak: (.+) Hz$/, (_m, value) => `Peak: ${value} Hz`],
      [/^Puncak: (.+) tombol$/, (_m, value) => `Peak: ${value} keys`],
      [/^(.+) sampel$/, (_m, count) => `${count} samples`],
      [/^JARVIS berjalan\. HUD telah dibuka\.$/, () => "JARVIS is running. The HUD is open."],
      [/^PID aktif: (.+)$/, (_m, pid) => `Active PID: ${pid}`],
      [/^(.+) terhubung$/, (_m, count) => `${count} connected`],
      [/^Mencari Gamepad\.\.\.$/, () => "Searching for gamepad..."],
      [/^Gagal memuat telemetri \((.+)\)\. Pastikan server EV Desk berjalan\.$/, (_m, error) => `Failed to load telemetry (${error}). Make sure the EV Desk server is running.`],
      [/^Pembaruan terakhir: (.+)$/, (_m, time) => `Last updated: ${time}`],
      [/^Puncak: (.+) tombol$/, (_m, count) => `Peak: ${count} keys`],
      [/^(.+) entri$/, (_m, count) => `${count} entries`],
      [/^(\d+(?:\.\d+)?) GB Bebas$/, (_m, value) => `${value} GB Free`],
      [/^Baterai • (.+)$/, (_m, value) => `Battery • ${value}`],
      [/^(\d+(?:\.\d+)?) GB tersedia$/, (_m, value) => `${value} GB available`],
      [/^(\d+(?:\.\d+)?) \/ (\d+(?:\.\d+)?) GB terpakai$/, (_m, used, total) => `${used} / ${total} GB used`],
      [/^(\d+) Siklus$/, (_m, value) => `${value} cycles`]
    ];
    for (const [pattern, replacement] of patterns) {
      const match = normalized.match(pattern);
      if (match) return replacement(...match);
    }
    const partialTranslations = [
      [/\bGB Bebas\b/gi, "GB Free"],
      [/\bGB tersedia\b/gi, "GB available"],
      [/\bGB terpakai\b/gi, "GB used"],
      [/\bBaterai\b/gi, "Battery"],
      [/\bSiklus\b/gi, "Cycles"],
      [/\bterhubung\b/gi, "connected"],
      [/\bBersihkan\b/gi, "Clean"],
      [/\bMemori\b/gi, "Memory"]
    ];
    let partiallyTranslated = normalized;
    for (const [pattern, replacement] of partialTranslations) {
      partiallyTranslated = partiallyTranslated.replace(pattern, replacement);
    }
    if (partiallyTranslated !== normalized) return partiallyTranslated;
    return text;
  }

  function translateTextNode(node) {
    const parent = node.parentElement;
    if (!parent || parent.closest("script,style,textarea,pre,code")) return;
    let source = sourceForNode.get(node);
    if (!source || node.nodeValue !== source.rendered) {
      const current = node.nodeValue || "";
      const leading = current.match(/^\s*/)?.[0] || "";
      const trailing = current.match(/\s*$/)?.[0] || "";
      const inner = current.slice(leading.length, current.length - trailing.length || undefined);
      const normalized = normalize(inner);
      source = { idText: ID_BY_ENGLISH.get(normalized) || normalized, leading, trailing, rendered: current };
      sourceForNode.set(node, source);
    }
    const desired = language === "id" ? source.idText : translate(source.idText);
    const output = `${source.leading}${desired}${source.trailing}`;
    if (node.nodeValue !== output) {
      source.rendered = output;
      node.nodeValue = output;
    }
  }

  function translateAttribute(element, attribute) {
    const current = element.getAttribute(attribute);
    if (current === null) return;
    let saved = sourceForAttribute.get(element);
    if (!saved) {
      saved = new Map();
      sourceForAttribute.set(element, saved);
    }
    let source = saved.get(attribute);
    if (!source || current !== source.rendered) {
      const normalized = normalize(current);
      source = { idText: ID_BY_ENGLISH.get(normalized) || normalized, rendered: current };
      saved.set(attribute, source);
    }
    const desired = language === "id" ? source.idText : translate(source.idText);
    if (current !== desired) {
      source.rendered = desired;
      element.setAttribute(attribute, desired);
    }
  }

  function translateElement(element) {
    if (element.nodeType !== Node.ELEMENT_NODE) return;
    for (const attribute of ATTRIBUTES) translateAttribute(element, attribute);
    const explicitSource = sourceForElement.get(element);
    if (explicitSource !== undefined) {
      const desired = language === "id" ? explicitSource : translate(explicitSource);
      if (element.textContent !== desired) element.textContent = desired;
      return;
    }
    for (const child of element.childNodes) {
      if (child.nodeType === Node.TEXT_NODE) translateTextNode(child);
      else if (child.nodeType === Node.ELEMENT_NODE) translateElement(child);
    }
  }

  function applyLanguage() {
    language = mode === "system" ? systemLanguage : mode;
    document.documentElement.lang = language;
    document.title = language === "en" ? "EV Desk - Hardware & Assistant Console" : "EV Desk - Konsol Hardware & Asisten";
    const select = document.getElementById("language-select");
    const systemOption = select?.querySelector('option[value="system"]');
    if (systemOption) {
      systemOption.textContent = language === "id" ? "Sesuai sistem (Bahasa Indonesia)" : "System default (English)";
    }
    translateElement(document.documentElement);
    if (select) select.value = mode;
  }

  const select = document.getElementById("language-select");
  if (select) {
    select.value = mode;
    select.addEventListener("change", () => {
      const next = select.value;
      mode = next === "en" || next === "id" || next === "system" ? next : "system";
      try { localStorage.setItem(STORAGE_KEY, mode); } catch (_) {}
      applyLanguage();
    });
  }

  applyLanguage();
  const observer = new MutationObserver((records) => {
    for (const record of records) {
      if (record.type === "characterData") {
        translateTextNode(record.target);
      } else if (record.type === "attributes" && ATTRIBUTES.includes(record.attributeName)) {
        translateAttribute(record.target, record.attributeName);
      } else {
        for (const node of record.addedNodes) {
          if (node.nodeType === Node.TEXT_NODE) translateTextNode(node);
          else if (node.nodeType === Node.ELEMENT_NODE) translateElement(node);
        }
      }
    }
  });
  observer.observe(document.documentElement, {
    subtree: true,
    childList: true,
    characterData: true,
    attributes: true,
    attributeFilter: ATTRIBUTES
  });

  window.evDeskI18n = {
    get language() { return language; },
    get mode() { return mode; },
    t: translate,
    setText(element, sourceText) {
      if (!element) return;
      const source = normalize(sourceText);
      sourceForElement.set(element, source);
      element.textContent = language === "id" ? source : translate(source);
    },
    refresh() { translateElement(document.documentElement); },
    setLanguage(next) {
      mode = LANGUAGES.includes(next) ? next : "system";
      try { localStorage.setItem(STORAGE_KEY, mode); } catch (_) {}
      applyLanguage();
    }
  };
})();
