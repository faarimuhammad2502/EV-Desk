const { app, BrowserWindow, screen, ipcMain, Tray, Menu, globalShortcut, nativeImage } = require('electron');
const path = require('path');
const fs = require('fs');
const http = require('http');
const { spawn } = require('child_process');

// Set application identity for Windows AppUserModelId and MyDockFinder grouping
app.name = 'EV Desk';
app.setName('EV Desk');
if (process.platform === 'win32') {
  app.setAppUserModelId('EV Desk');
}

// Hardware rendering & GPU acceleration flags for smooth 60fps
app.commandLine.appendSwitch('autoplay-policy', 'no-user-gesture-required');
app.commandLine.appendSwitch('enable-gpu-rasterization');
app.commandLine.appendSwitch('enable-zero-copy');
app.commandLine.appendSwitch('ignore-gpu-blocklist');

let mainWindow = null;
let hudWindow = null;
let tray = null;
let isQuitting = false;
let targetUrl = process.argv[2] || '';
const BACKEND_REVISION = '2026-11-30-jarvis-i18n-1';

function isPidAlive(pid) {
  if (!pid || typeof pid !== 'number') return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch (_) {
    return false;
  }
}

function checkServerHealth(port, token, callback) {
  const req = http.request({
    hostname: '127.0.0.1',
    port: port || 19840,
    path: '/api/health',
    method: 'GET',
    headers: token ? { 'X-EV-Token': token } : {},
    timeout: 800
  }, (res) => {
    callback(res.statusCode === 200);
  });
  req.on('error', () => callback(false));
  req.on('timeout', () => { req.destroy(); callback(false); });
  req.end();
}

function isLocalHudUrl(value) {
  try {
    const parsed = new URL(value);
    return parsed.protocol === 'http:' && parsed.hostname === '127.0.0.1' &&
      /^\d+$/.test(parsed.port) && parsed.pathname === '/jarvis-hud';
  } catch (_) {
    return false;
  }
}

function resolveSessionTarget(dashboardUrl, requestedUrl) {
  try {
    const session = new URL(dashboardUrl);
    if (session.protocol !== 'http:' || session.hostname !== '127.0.0.1') return dashboardUrl;
    if (!isLocalHudUrl(requestedUrl)) return dashboardUrl;
    session.pathname = '/jarvis-hud';
    return session.toString();
  } catch (_) {
    return dashboardUrl;
  }
}

let focusLogBudget = 200;

function logFocus(win, tag) {
  if (focusLogBudget <= 0 || !win || win.isDestroyed()) return;
  focusLogBudget--;
  try {
    const line = `${new Date().toISOString()} [${tag}] visible=${win.isVisible()} focused=${win.isFocused()} minimized=${win.isMinimized()} alwaysOnTop=${win.isAlwaysOnTop()}\n`;
    fs.appendFileSync(path.join(__dirname, 'focus_debug.log'), line);
  } catch (_) {}
}

function bringWindowToFront(win) {
  if (!win || win.isDestroyed()) return;
  if (win.isMinimized()) win.restore();
  if (!win.isVisible()) win.show();

  const focusNow = () => {
    if (!win || win.isDestroyed()) return;
    if (typeof win.moveTop === 'function') win.moveTop();
    win.focus();
  };

  focusNow();
  logFocus(win, 'initial');

  if (process.platform !== 'win32') return;

  // Windows "foreground lock": when a third-party dock (MyDockFinder) launches
  // the app, Windows may refuse SetForegroundWindow and the window silently
  // appears *behind* the active app. Being always-on-top is allowed regardless
  // of foreground rights, so we hold it until the window really owns focus,
  // then drop the flag and raise it once more to keep the z-order it earned.
  try { win.setAlwaysOnTop(true, 'screen-saver'); } catch (_) {}

  let attempt = 0;
  const maxAttempts = 16; // ~4 seconds of retries
  const tick = () => {
    if (!win || win.isDestroyed()) return;
    attempt++;
    focusNow();
    logFocus(win, 'retry-' + attempt);
    if (win.isFocused() || attempt >= maxAttempts) {
      try { win.setAlwaysOnTop(false); } catch (_) {}
      focusNow();
      logFocus(win, 'release');
      return;
    }
    setTimeout(tick, 250);
  };
  setTimeout(tick, 120);
}

function showWhenReady(win, fallbackMaxDelay) {
  if (!win || win.isDestroyed()) return;
  let shown = false;
  const reveal = () => {
    if (shown || !win || win.isDestroyed()) return;
    shown = true;
    try { win.maximize(); } catch (_) {}
    bringWindowToFront(win);
  };
  win.once('ready-to-show', () => {
    if (!win.isVisible()) reveal();
  });
  // Safety net: never stay invisible because the local backend is slow to boot.
  setTimeout(() => {
    if (!shown && win && !win.isDestroyed() && !win.isVisible()) reveal();
  }, fallbackMaxDelay);
}

function ensureBackendAndLoad(win, fallbackUrl) {
  const sessionPath = path.join(__dirname, '.session.json');

  // Fast-path: if session exists and PID is alive, load immediately without network wait
  if (fs.existsSync(sessionPath)) {
    try {
      const data = JSON.parse(fs.readFileSync(sessionPath, 'utf8'));
      if (data.backend_revision === BACKEND_REVISION && data.dashboard_url && isPidAlive(data.pid)) {
        win.loadURL(resolveSessionTarget(data.dashboard_url, fallbackUrl || targetUrl));
        return;
      }
    } catch (_) {}
  }

  function startServerAndPoll() {
    // Clean dead stale session file
    try {
      if (fs.existsSync(sessionPath)) fs.unlinkSync(sessionPath);
    } catch (_) {}

    // Launch pythonw app.py in background
    const pythonw = 'C:\\Users\\Faari\\AppData\\Local\\Programs\\Python\\Python312\\pythonw.exe';
    const appPy = path.join(__dirname, 'app.py');
    try {
      const p = spawn(pythonw, [appPy, '--headless'], {
        cwd: __dirname,
        detached: true,
        stdio: 'ignore'
      });
      p.unref();
    } catch (_) {}

    let attempts = 0;
    const poll = setInterval(() => {
      attempts++;
      if (fs.existsSync(sessionPath)) {
        try {
          const data = JSON.parse(fs.readFileSync(sessionPath, 'utf8'));
          if (data.backend_revision === BACKEND_REVISION && data.dashboard_url && isPidAlive(data.pid)) {
            clearInterval(poll);
            win.loadURL(resolveSessionTarget(data.dashboard_url, fallbackUrl || targetUrl));
            return;
          }
        } catch (_) {}
      }
      if (attempts > 50) {
        clearInterval(poll);
        win.loadURL(isLocalHudUrl(fallbackUrl) ? fallbackUrl : (fallbackUrl || 'http://127.0.0.1:19840/'));
      }
    }, 80);
  }

  startServerAndPoll();
}

function openJarvisHudWindow(requestedUrl) {
  if (!isLocalHudUrl(requestedUrl)) return;
  if (hudWindow && !hudWindow.isDestroyed()) {
    ensureBackendAndLoad(hudWindow, requestedUrl);
    bringWindowToFront(hudWindow);
    return;
  }

  const workArea = screen.getPrimaryDisplay().workArea;
  hudWindow = new BrowserWindow({
    show: false,
    title: 'JARVIS HUD',
    x: workArea.x,
    y: workArea.y,
    width: workArea.width,
    height: workArea.height,
    frame: false,
    autoHideMenuBar: true,
    backgroundColor: '#050b12',
    webPreferences: {
      preload: path.join(__dirname, 'electron_preload.js'),
      nodeIntegration: false,
      contextIsolation: true
    }
  });
  hudWindow.setMenu(null);
  showWhenReady(hudWindow, 3000);
  hudWindow.webContents.on('did-fail-load', (_event, errorCode, _description, failedUrl) => {
    if (errorCode === -102 && hudWindow && !hudWindow.isDestroyed()) {
      setTimeout(() => ensureBackendAndLoad(hudWindow, isLocalHudUrl(failedUrl) ? failedUrl : requestedUrl), 800);
    }
  });
  hudWindow.on('closed', () => { hudWindow = null; });
  ensureBackendAndLoad(hudWindow, requestedUrl);
}

// Single instance lock
const gotTheLock = app.requestSingleInstanceLock();
if (!gotTheLock) {
  app.quit();
} else {
  app.on('second-instance', (_event, commandLine) => {
    const hudUrl = (commandLine || []).find(isLocalHudUrl);
    if (hudUrl) {
      openJarvisHudWindow(hudUrl);
      return;
    }
    bringWindowToFront(mainWindow);
  });

  app.whenReady().then(() => {
    const primaryDisplay = screen.getPrimaryDisplay();
    const workArea = primaryDisplay.workArea;

    mainWindow = new BrowserWindow({
      show: false, // Prevents blank/black flash during window creation
      title: 'EV Desk',
      x: workArea.x,
      y: workArea.y,
      width: workArea.width,
      height: workArea.height,
      frame: false, // 100% frameless: completely eliminates native Windows title bar and — ❐ ✕ buttons
      autoHideMenuBar: true,
      backgroundColor: '#121212',
      icon: path.join(__dirname, 'assets', 'ev-desk-luxury-v4.ico'),
      webPreferences: {
        preload: path.join(__dirname, 'electron_preload.js'),
        nodeIntegration: false,
        contextIsolation: true
      }
    });

    mainWindow.setMenu(null);

    // Activate the window immediately. Windows only grants "may take foreground"
    // rights to a freshly started process for a short moment; waiting for
    // ready-to-show (which depends on the local Python backend) burns that right
    // and the window ends up behind the app that launched it (a third-party dock).
    try { mainWindow.maximize(); } catch (_) {}
    bringWindowToFront(mainWindow);

    // Show seamlessly once Chromium has rendered the first paint
    showWhenReady(mainWindow, 3000);

    mainWindow.webContents.on('did-fail-load', (_event, errorCode, _errorDescription, validatedURL) => {
      if (errorCode === -102 /* ERR_CONNECTION_REFUSED */) {
        setTimeout(() => {
          if (mainWindow) ensureBackendAndLoad(mainWindow, validatedURL);
        }, 800);
      }
    });

    ensureBackendAndLoad(mainWindow, targetUrl);

    mainWindow.on('close', (e) => {
      if (!isQuitting) {
        e.preventDefault();
        mainWindow.hide();
      }
    });

    mainWindow.on('closed', () => {
      mainWindow = null;
    });

    const toggleMainWindow = () => {
      if (!mainWindow || mainWindow.isDestroyed()) return;
      if (mainWindow.isVisible() && mainWindow.isFocused()) {
        mainWindow.hide();
      } else {
        bringWindowToFront(mainWindow);
      }
    };

    // System Tray (Minimize to Tray)
    try {
      const iconPath = path.join(__dirname, 'assets', 'ev-desk-luxury-v4.ico');
      const trayIcon = nativeImage.createFromPath(iconPath);
      tray = new Tray(trayIcon);
      tray.setToolTip('EV Desk — Central Brain (Ctrl+Alt+E)');
      tray.on('click', toggleMainWindow);
      tray.setContextMenu(Menu.buildFromTemplate([
        { label: 'Buka / Sembunyikan EV Desk (Ctrl+Alt+E)', click: toggleMainWindow },
        { type: 'separator' },
        { label: 'Keluar EV Desk', click: () => { isQuitting = true; app.quit(); } }
      ]));
    } catch (_) {}

    // Global Quick-Toggle Shortcut
    try {
      globalShortcut.register('CommandOrControl+Alt+E', toggleMainWindow);
    } catch (_) {}
  });

  app.on('before-quit', () => { isQuitting = true; });
  app.on('will-quit', () => {
    try { globalShortcut.unregisterAll(); } catch (_) {}
  });

  ipcMain.on('window-close', () => {
    if (mainWindow) {
      mainWindow.close();
    }
  });

  ipcMain.on('window-minimize', () => {
    if (mainWindow) {
      mainWindow.minimize();
    }
  });

  ipcMain.on('window-maximize', () => {
    if (mainWindow) {
      if (mainWindow.isMaximized()) {
        mainWindow.unmaximize();
      } else {
        mainWindow.maximize();
      }
    }
  });

  ipcMain.handle('is-window-maximized', () => {
    return mainWindow ? mainWindow.isMaximized() : false;
  });

  app.on('window-all-closed', () => {
    app.quit();
  });
}
