const {
  app,
  BrowserWindow,
  ipcMain,
  Tray,
  Menu,
  nativeImage,
  screen,
} = require("electron");
const path = require("path");
const fs = require("fs");
const { PythonShell } = require("python-shell");

let lastAiAudio = new Array(64).fill(0);
let lastAiVAD = 0;
let lastAiTs = 0;

// Use ANGLE D3D11 backend - more stable on Windows while keeping WebGL working
// This fixes "GPU state invalid after WaitForGetOffsetInRange" error
app.commandLine.appendSwitch("use-angle", "d3d11");
app.commandLine.appendSwitch("enable-features", "Vulkan");
app.commandLine.appendSwitch("ignore-gpu-blocklist");

let mainWindow = null;
let miniWindow = null;
let tray = null;

let windowWasShown = false;
let isQuitting = false;

// -----------------------------
// Window creation (Main + Mini)
// -----------------------------
function createMainWindow() {
  mainWindow = new BrowserWindow({
    width: 1920,
    height: 1080,
    webPreferences: {
      nodeIntegration: true,
      contextIsolation: false, // For simple IPC/Socket.IO usage
    },
    backgroundColor: "#000000",
    frame: false, // Frameless for custom UI
    titleBarStyle: "hidden",
    show: false, // On launch: keep hidden (mini bubble shows instead)
  });

  // In dev, load Vite server. In prod, load index.html
  const isDev = process.env.NODE_ENV !== "production";

  const loadFrontend = (retries = 3) => {
    const url = isDev ? "http://localhost:5173" : null;
    const loadPromise = isDev
      ? mainWindow.loadURL(url)
      : mainWindow.loadFile(path.join(__dirname, "../dist/index.html"));

    loadPromise
      .then(() => {
        console.log("Frontend loaded successfully!");
        // Do NOT show on launch. The mini controller controls visibility.
        // mainWindow.show(); // intentionally not called
        if (isDev) mainWindow.webContents.openDevTools({ mode: "detach" });
      })
      .catch((err) => {
        console.error(`Failed to load frontend: ${err.message}`);
        if (retries > 0) {
          console.log(`Retrying in 1 second... (${retries} retries left)`);
          setTimeout(() => loadFrontend(retries - 1), 1000);
        } else {
          console.error("Failed to load frontend after all retries.");
          // Keep app alive; mini window still works as controller.
        }
      });
  };

  loadFrontend();

  // Hide to tray instead of quitting
  mainWindow.on("minimize", (e) => {
    e.preventDefault();
    hideMainShowMini();
  });

  mainWindow.on("close", (e) => {
    if (!isQuitting) {
      e.preventDefault();
      hideMainShowMini();
    }
  });

  mainWindow.on("closed", () => {
    mainWindow = null;
  });

  mainWindow.on("show", () => {
    windowWasShown = true;
  });
}

function createMiniWindow() {
  const primary = screen.getPrimaryDisplay();
  const workArea = primary.workArea;
  const size = 132;

  // Default position: bottom-right with margin
  const x = Math.floor(workArea.x + workArea.width - size - 24);
  const y = Math.floor(workArea.y + workArea.height - size - 96);

  miniWindow = new BrowserWindow({
    width: size,
    height: size,
    x,
    y,
    frame: false,
    transparent: true,
    resizable: false,
    movable: true,
    minimizable: false,
    maximizable: false,
    closable: false,
    alwaysOnTop: true,
    skipTaskbar: true,
    focusable: true,
    hasShadow: false,
    show: false,
    webPreferences: {
      nodeIntegration: true,
      contextIsolation: false,
    },
  });

  // Keep it above full-screen apps where possible (Windows)
  miniWindow.setAlwaysOnTop(true, "screen-saver");
  miniWindow.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });

  // Use a data URL so the image loads reliably in dev + production packaging
  const logoFilePath = path.join(__dirname, "../public/flotting_logo.png");
  let logoDataUrl = "";
  try {
    const buf = fs.readFileSync(logoFilePath);
    const b64 = buf.toString("base64");
    logoDataUrl = `data:image/png;base64,${b64}`;
  } catch (e) {
    console.error("Failed to read mini logo:", logoFilePath, e);
    logoDataUrl = "";
  }

  // Load a tiny inline HTML (no extra file needed)
  const html = `
<!doctype html>
<html>
  <head>
    <meta charset="utf-8" />
    <meta http-equiv="Content-Security-Policy" content="default-src 'self' 'unsafe-inline' data:;" />
    <style>
      html, body {
        width: 100%;
        height: 100%;
        margin: 0;
        background: transparent;
        overflow: hidden;
        -webkit-user-select: none;
        user-select: none;
      }
      .wrap {
        width: 100%;
        height: 100%;
        display: grid;
        place-items: center;
        background: transparent;
      }
      .bubble {
        width: 92px;
        height: 92px;
        border-radius: 999px;
        position: relative;
        display: grid;
        place-items: center;
        cursor: pointer;
        -webkit-app-region: no-drag;
        transform: translateZ(0);
      }
      .bubble::before {
        content: "";
        position: absolute;
        inset: -7px;
        border-radius: 999px;
        background: radial-gradient(circle at 30% 30%, rgba(0,255,255,0.40), rgba(0,255,255,0.12) 40%, rgba(0,0,0,0) 70%);
        filter: blur(2px);
        opacity: 0.9;
        animation: pulse 2.4s ease-in-out infinite;
        pointer-events: none;
      }
      .bubble::after {
        content: "";
        position: absolute;
        inset: 0;
        border-radius: 999px;
        background: rgba(10, 14, 18, 0.72);
        box-shadow:
          0 0 0 1px rgba(0, 255, 255, 0.22),
          0 0 18px rgba(0, 255, 255, 0.22),
          inset 0 0 24px rgba(0, 255, 255, 0.12);
        pointer-events: none;
      }

      /* Heartbeat wave overlay */
      canvas {
        position: absolute;
        inset: 0;
        width: 100%;
        height: 100%;
        border-radius: 999px;
        pointer-events: none;
        z-index: 2;
        filter: drop-shadow(0 0 10px rgba(0,255,255,0.25));
      }

      img {
        width: 62px;
        height: 62px;
        object-fit: contain;
        filter: drop-shadow(0 0 10px rgba(0,255,255,0.35));
        z-index: 3;
        pointer-events: none;
      }

      .drag-handle {
        position: absolute;
        inset: 0;
        border-radius: 999px;
        -webkit-app-region: drag; /* draggable bubble */
        z-index: 4;
      }

      @keyframes pulse {
        0%   { transform: scale(0.96); opacity: 0.65; }
        50%  { transform: scale(1.06); opacity: 1.0; }
        100% { transform: scale(0.96); opacity: 0.65; }
      }
    </style>
  </head>
  <body>
    <div class="wrap">
      <div class="bubble" id="bubble" title="ERA">
        <canvas id="vad"></canvas>
        <div class="drag-handle"></div>
        <img src="${logoDataUrl}" alt="ERA" />
      </div>
    </div>

    <script>
      const { ipcRenderer } = require("electron");

      const bubble = document.getElementById("bubble");
      const canvas = document.getElementById("vad");
      const ctx = canvas.getContext("2d");

      // Click opens the full window
      bubble.addEventListener("click", () => {
        ipcRenderer.send("era:toggle-main");
      });

      // Sync position to main process (best-effort; useful to restore later)
      let posTimer = null;
      const sendPos = () => {
        ipcRenderer.send("era:mini-moved");
      };

      window.addEventListener("mouseup", () => {
        clearTimeout(posTimer);
        posTimer = setTimeout(sendPos, 60);
      });

      window.addEventListener("blur", () => {
        clearTimeout(posTimer);
        posTimer = setTimeout(sendPos, 60);
      });

      // --- Heartbeat-style voice activity visualizer ---
      // Driven by backend audio_data forwarded from main process -> mini window via IPC.
      let energy = 0;         // smoothed 0..1
      let target = 0;         // instantaneous 0..1
      let lastPacketTs = 0;   // ms
      let phase = 0;          // waveform phase
      let lastT = performance.now();

      const clamp01 = (v) => Math.max(0, Math.min(1, v));

      function computeEnergyFromAudio(arr) {
        if (!arr || !arr.length) return 0;
        // Expect 0..1 floats or 0..255 ints. Normalize robustly.
        let sum = 0;
        let n = arr.length;
        for (let i = 0; i < n; i++) {
          let v = arr[i];
          if (typeof v !== "number") continue;
          // normalize
          if (v > 1.5) v = v / 255;
          sum += v * v;
        }
        const rms = Math.sqrt(sum / n);
        // boost a bit for visibility
        return clamp01(rms * 1.8);
      }

      function resizeCanvasToCssPixels() {
        const dpr = window.devicePixelRatio || 1;
        const rect = canvas.getBoundingClientRect();
        const w = Math.max(1, Math.floor(rect.width * dpr));
        const h = Math.max(1, Math.floor(rect.height * dpr));
        if (canvas.width !== w || canvas.height !== h) {
          canvas.width = w;
          canvas.height = h;
        }
      }

      function drawHeartbeatWave(t) {
        resizeCanvasToCssPixels();

        const w = canvas.width;
        const h = canvas.height;
        const cx = w / 2;
        const cy = h / 2;

        ctx.clearRect(0, 0, w, h);

        // idle decay if no packets for a while
        const now = Date.now();
        const silence = (now - lastPacketTs) > 220;
        const idleTarget = silence ? 0 : target;

        // smoothing: fast attack, slow release
        const attack = 0.22;
        const release = 0.08;
        const k = idleTarget > energy ? attack : release;
        energy = energy + (idleTarget - energy) * k;

        // advance phase proportional to "speaking"
        const speed = 6 + energy * 14; // heartbeat speed
        const dt = Math.min(0.05, (t - lastT) / 1000);
        lastT = t;
        phase += dt * speed;

        // visuals
        const ringPad = w * 0.12;
        const x0 = ringPad;
        const x1 = w - ringPad;
        const mid = (x0 + x1) / 2;
        const baseAmp = h * 0.06;
        const amp = baseAmp + energy * (h * 0.14);

        // draw a soft inner glow line
        ctx.lineCap = "round";
        ctx.lineJoin = "round";

        // baseline faint
        ctx.beginPath();
        ctx.strokeStyle = "rgba(0,255,255,0.10)";
        ctx.lineWidth = Math.max(1, w * 0.008);
        ctx.moveTo(x0, cy);
        ctx.lineTo(x1, cy);
        ctx.stroke();

        // ECG-like heartbeat pulse once per cycle
        // We create a pulse "kernel" centered at mid using phase mod 1
        const p = phase % 1;
        const pulseCenter = mid + (p - 0.5) * (x1 - x0) * 0.55;

        function ecgAt(x) {
          // distance from moving pulse center
          const d = (x - pulseCenter) / ((x1 - x0) * 0.06);
          // a sharp QRS-like peak: combination of gaussians
          const q = -Math.exp(-Math.pow(d + 1.0, 2) * 6.0) * 0.35;
          const r =  Math.exp(-Math.pow(d, 2) * 10.0) * 1.0;
          const s = -Math.exp(-Math.pow(d - 1.0, 2) * 6.0) * 0.55;
          const tWave = Math.exp(-Math.pow(d - 2.8, 2) * 1.6) * 0.25;
          return (q + r + s + tWave);
        }

        // main wave
        const step = Math.max(2, Math.floor(w / 120));
        ctx.beginPath();
        for (let x = x0; x <= x1; x += step) {
          const ecg = ecgAt(x);
          // add subtle shimmer
          const shimmer = Math.sin((x / w) * Math.PI * 6 + phase * 8) * 0.08;
          const y = cy - (ecg + shimmer) * amp;
          if (x === x0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }

        const glowA = 0.18 + energy * 0.35;
        ctx.strokeStyle = "rgba(34,211,238," + glowA + ")";
        ctx.lineWidth = Math.max(2, w * 0.012);
        ctx.shadowBlur = Math.max(6, w * 0.06);
        ctx.shadowColor = "rgba(34,211,238,0.55)";
        ctx.stroke();
        ctx.shadowBlur = 0;

        // outer rim activity indicator (subtle)
        if (energy > 0.02) {
          ctx.beginPath();
          ctx.arc(cx, cy, (w * 0.5) - (w * 0.10), 0, Math.PI * 2);
          ctx.strokeStyle = "rgba(0,255,255," + (0.06 + energy * 0.12) + ")";
          ctx.lineWidth = Math.max(1, w * 0.006);
          ctx.stroke();
        }

        requestAnimationFrame(drawHeartbeatWave);
      }

      // Receive audio energy from main process
      ipcRenderer.on("era:ai-audio", (_evt, payload) => {
        lastPacketTs = Date.now();
        if (!payload) return;
        if (typeof payload.vad === "number") {
          target = clamp01(payload.vad);
          return;
        }
        if (payload.audio && Array.isArray(payload.audio)) {
          target = computeEnergyFromAudio(payload.audio);
        }
      });

      // Start animation
      requestAnimationFrame(drawHeartbeatWave);
    </script>
  </body>
</html>
  `.trim();

  miniWindow.loadURL(
    "data:text/html;charset=utf-8," + encodeURIComponent(html),
  );

  // Keep mini always visible unless main is visible
  miniWindow.on("close", (e) => {
    // Prevent accidental close; mini is the controller
    e.preventDefault();
  });

  miniWindow.on("closed", () => {
    miniWindow = null;
  });
}

// -----------------------------
// Tray
// -----------------------------
function createTray() {
  const iconPath = path.join(__dirname, "../public/icon.ico");
  const img = nativeImage.createFromPath(iconPath);
  tray = new Tray(img.isEmpty() ? undefined : img);

  tray.setToolTip("ERA");

  const contextMenu = Menu.buildFromTemplate([
    {
      label: "Open ERA",
      click: () => showMainHideMini(),
    },
    {
      label: "Show/Hide Mini AI",
      click: () => toggleMini(),
    },
    { type: "separator" },
    {
      label: "Restart",
      click: () => {
        isQuitting = true;
        app.relaunch();
        app.exit(0);
      },
    },
    {
      label: "Exit",
      click: () => {
        isQuitting = true;
        app.quit();
      },
    },
  ]);

  tray.setContextMenu(contextMenu);

  // Left click opens full window
  tray.on("click", () => {
    showMainHideMini();
  });
}

// -----------------------------
// Show/Hide orchestration
// -----------------------------
function showMainHideMini() {
  if (!mainWindow) return;

  if (miniWindow && !miniWindow.isDestroyed()) {
    miniWindow.hide();
  }

  // Ensure it's visible and focused
  mainWindow.show();
  mainWindow.focus();
}

function hideMainShowMini() {
  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.hide();
  }
  if (miniWindow && !miniWindow.isDestroyed()) {
    miniWindow.showInactive(); // do not steal focus
  }
}

function toggleMainFromMiniOrTray() {
  if (!mainWindow) return;

  if (mainWindow.isVisible()) {
    hideMainShowMini();
  } else {
    showMainHideMini();
  }
}

function toggleMini() {
  if (!miniWindow || miniWindow.isDestroyed()) return;

  if (miniWindow.isVisible()) {
    miniWindow.hide();
  } else {
    // Only show mini when main isn't visible, otherwise it clashes
    if (!mainWindow || !mainWindow.isVisible()) {
      miniWindow.showInactive();
    }
  }
}

// -----------------------------
// Python backend (kept from existing app)
// -----------------------------
function startPythonBackend() {
  const isDev = process.env.NODE_ENV !== "production";
  let scriptPath;
  let options;

  if (isDev) {
    scriptPath = path.join(__dirname, "../backend/server.py");
    options = {
      pythonPath: "python", // Assumes Python is in PATH
      cwd: path.join(__dirname, "../backend"),
    };
  } else {
    scriptPath = path.join(process.resourcesPath, "server.exe");
    options = {
      cwd: process.resourcesPath, // Use resources directory
    };
  }

  console.log(`Starting Python backend: ${scriptPath}`);

  const pyshell = new PythonShell(scriptPath, options);

  pyshell.on("message", (message) => {
    console.log(`[Python]: ${message}`);
  });

  pyshell.on("error", (error) => {
    console.error(`[Python Error]: ${error}`);
  });

  pyshell.on("close", (code) => {
    console.log(`Python exited with code ${code}`);
  });

  global.pythonShell = pyshell;
}

function checkBackendPort(port) {
  return new Promise((resolve) => {
    const net = require("net");
    const server = net.createServer();
    server.once("error", (err) => {
      if (err.code === "EADDRINUSE") resolve(true);
      else resolve(false);
    });
    server.once("listening", () => {
      server.close();
      resolve(false);
    });
    server.listen(port);
  });
}

function waitForBackend() {
  return new Promise((resolve) => {
    const check = () => {
      const http = require("http");
      http
        .get("http://127.0.0.1:8000/status", (res) => {
          if (res.statusCode === 200) {
            console.log("Backend is ready!");
            resolve();
          } else {
            console.log("Backend not ready, retrying...");
            setTimeout(check, 1000);
          }
        })
        .on("error", () => {
          console.log("Waiting for backend...");
          setTimeout(check, 1000);
        });
    };
    check();
  });
}

// -----------------------------
// App lifecycle
// -----------------------------
app.whenReady().then(() => {
  // IPC for window controls (main UI)
  ipcMain.on("window-minimize", () => {
    if (mainWindow) {
      hideMainShowMini();
    }
  });

  ipcMain.on("window-maximize", () => {
    if (!mainWindow) return;
    if (mainWindow.isMaximized()) mainWindow.unmaximize();
    else mainWindow.maximize();
  });

  ipcMain.on("window-close", () => {
    if (mainWindow) {
      hideMainShowMini();
    }
  });

  // IPC for mini controller
  ipcMain.on("era:toggle-main", () => {
    toggleMainFromMiniOrTray();
  });

  ipcMain.on("era:mini-moved", () => {
    // Best-effort: expose current position to renderer or for future persistence
    if (!miniWindow || miniWindow.isDestroyed()) return;
    const [x, y] = miniWindow.getPosition();
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.webContents.send("era:mini-position", { x, y });
    }
  });

  // Forward backend AI audio visualization stream into the mini window so it can render
  // a heartbeat-style wave while the AI is speaking.
  ipcMain.on("era:ai-audio", (_evt, payload) => {
    // Allow renderer to explicitly feed mini, but we also push from socket below (best-effort)
    if (!miniWindow || miniWindow.isDestroyed()) return;
    miniWindow.webContents.send("era:ai-audio", payload);
  });

  createTray();
  createMiniWindow();

  // Start backend + create main window
  checkBackendPort(8000).then((isTaken) => {
    if (isTaken) {
      console.log(
        "Port 8000 is taken. Assuming backend is already running manually.",
      );
      waitForBackend().then(() => {
        createMainWindow();
        // On launch: main hidden, mini visible
        if (miniWindow) miniWindow.showInactive();
      });
    } else {
      startPythonBackend();
      setTimeout(() => {
        waitForBackend().then(() => {
          createMainWindow();
          if (miniWindow) miniWindow.showInactive();
        });
      }, 1000);
    }
  });

  // If the main UI is running and receiving backend "audio_data" already,
  // it can forward that to main process via ipcMain "era:ai-audio".
  // For now, we also listen for an optional global hook from the renderer:
  // mainWindow.webContents.send("era:request-audio-forward") can be added later.

  app.on("activate", () => {
    // macOS behavior, but safe everywhere
    if (!mainWindow) createMainWindow();
    showMainHideMini();
  });
});

// IMPORTANT: Do NOT quit when all windows are closed.
// We want background tray + mini bubble to keep running.
app.on("window-all-closed", (e) => {
  e.preventDefault();
});

app.on("before-quit", () => {
  isQuitting = true;
});

app.on("will-quit", () => {
  console.log("App closing... Killing Python backend.");
  if (global.pythonShell) {
    global.pythonShell.kill();
  }
});
