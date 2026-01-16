import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  Camera,
  Folder,
  Globe,
  Mail,
  MessageCircle,
  Monitor,
  Newspaper,
  Play,
  Search,
  Settings,
  Signal,
  Square,
  Volume2,
  VolumeX,
  Zap,
} from "lucide-react";

/**
 * SystemWindow
 * -----------
 * End-to-end UI for system automation features implemented in backend tool layer.
 *
 * This component intentionally uses Socket.IO events (not Gemini tools directly).
 * You should add matching Socket.IO handlers in backend/server.py (or route through user_input).
 *
 * Props:
 *  - socket: Socket.IO client instance
 *  - visible: boolean
 *  - position: {x,y} used by parent for draggable placement (center anchored recommended)
 *  - onMouseDown: drag handler from parent
 *  - onClose: optional close callback
 *  - getZIndex: optional function like (id)=>number
 *  - bringToFront: optional function like (id)=>void
 *  - windowId: optional string id used for z-index (default "system")
 */
const SystemWindow = ({
  socket,
  visible,
  position,
  onMouseDown,
  onClose,
  getZIndex,
  bringToFront,
  windowId = "system",
}) => {
  const [activeTab, setActiveTab] = useState("monitoring");

  // Monitoring
  const [monitoring, setMonitoring] = useState(null);
  const [monitoringError, setMonitoringError] = useState(null);
  const monitoringTimerRef = useRef(null);
  const [monitoringIntervalMs, setMonitoringIntervalMs] = useState(1500);
  const [monitoringEnabled, setMonitoringEnabled] = useState(true);

  // Screenshot
  const [screenshotName, setScreenshotName] = useState("");
  const [screenshotMonitorIndex, setScreenshotMonitorIndex] = useState(1);
  const [screenshotResult, setScreenshotResult] = useState(null);
  const [screenshotError, setScreenshotError] = useState(null);

  // Recording
  const [recordingState, setRecordingState] = useState(null);
  const [recordingError, setRecordingError] = useState(null);
  const [recordFilename, setRecordFilename] = useState("");
  const [recordWithMic, setRecordWithMic] = useState(true);
  const [recordFps, setRecordFps] = useState(30);
  const [micDevices, setMicDevices] = useState([]);
  const [selectedMicDevice, setSelectedMicDevice] = useState("");
  const [recordLog, setRecordLog] = useState([]);

  // Speed test
  const [speedResult, setSpeedResult] = useState(null);
  const [speedError, setSpeedError] = useState(null);
  const [speedRunning, setSpeedRunning] = useState(false);

  // News
  const [newsQuery, setNewsQuery] = useState("latest");
  const [newsCountry, setNewsCountry] = useState("in");
  const [newsEndpoint, setNewsEndpoint] = useState("top-headlines");
  const [newsLimit, setNewsLimit] = useState(10);
  const [newsResult, setNewsResult] = useState(null);
  const [newsError, setNewsError] = useState(null);

  // Gmail
  const [gmailTo, setGmailTo] = useState("");
  const [gmailSubject, setGmailSubject] = useState("");
  const [gmailBody, setGmailBody] = useState("");
  const [gmailStatus, setGmailStatus] = useState(null);
  const [gmailError, setGmailError] = useState(null);

  // WhatsApp
  const [waChat, setWaChat] = useState("");
  const [waMessage, setWaMessage] = useState("");
  const [waStatus, setWaStatus] = useState(null);
  const [waError, setWaError] = useState(null);

  // Volume
  const [volumeState, setVolumeState] = useState(null);
  const [volumeError, setVolumeError] = useState(null);
  const [volumePercent, setVolumePercent] = useState(50);

  // Quick settings
  const [qsAction, setQsAction] = useState("quick_settings");
  const [qsStatus, setQsStatus] = useState(null);
  const [qsError, setQsError] = useState(null);

  // File manager (restricted to project dir on backend)
  const [fmPath, setFmPath] = useState(".");
  const [fmPattern, setFmPattern] = useState("");
  const [fmRecursive, setFmRecursive] = useState(false);
  const [fmResult, setFmResult] = useState(null);
  const [fmError, setFmError] = useState(null);

  const zIndex = getZIndex ? getZIndex(windowId) : 120;

  const isConnected = useMemo(() => {
    try {
      return !!socket && socket.connected;
    } catch {
      return false;
    }
  }, [socket]);

  const emitWithAck = (event, payload) =>
    new Promise((resolve, reject) => {
      if (!socket) return reject(new Error("Socket not available"));
      try {
        socket.emit(event, payload, (ack) => resolve(ack));
      } catch (e) {
        reject(e);
      }
    });

  // -----------------------------
  // Backend event listeners (optional)
  // -----------------------------
  useEffect(() => {
    if (!socket) return;

    const onSystemMonitoring = (data) => {
      setMonitoring(data);
      setMonitoringError(null);
    };
    const onSystemRecordingState = (data) => {
      setRecordingState(data);
    };
    const onSystemMicDevices = (data) => {
      if (data && Array.isArray(data.devices)) setMicDevices(data.devices);
    };
    const onSystemLog = (data) => {
      // { scope, message, ts }
      setRecordLog((prev) => {
        const next = [...prev, data];
        return next.slice(-200);
      });
    };

    socket.on("system_monitoring", onSystemMonitoring);
    socket.on("system_recording_state", onSystemRecordingState);
    socket.on("system_mic_devices", onSystemMicDevices);
    socket.on("system_log", onSystemLog);

    return () => {
      socket.off("system_monitoring", onSystemMonitoring);
      socket.off("system_recording_state", onSystemRecordingState);
      socket.off("system_mic_devices", onSystemMicDevices);
      socket.off("system_log", onSystemLog);
    };
  }, [socket]);

  // -----------------------------
  // Polling: monitoring + recorder state
  // -----------------------------
  useEffect(() => {
    if (!visible) return;

    // Monitoring poll (only when tab visible and enabled)
    const clearMonitoring = () => {
      if (monitoringTimerRef.current) {
        clearInterval(monitoringTimerRef.current);
        monitoringTimerRef.current = null;
      }
    };

    clearMonitoring();

    if (monitoringEnabled && activeTab === "monitoring" && isConnected) {
      monitoringTimerRef.current = setInterval(async () => {
        try {
          // Prefer dedicated event if backend implements it; otherwise the UI will show an error.
          const ack = await emitWithAck("system_get_monitoring", {
            cpu_sample_seconds: 0,
            per_nic: false,
            top_processes: 12,
            process_sort_by: "cpu",
          });
          if (ack && ack.ok) {
            setMonitoring(ack.result || ack.data || ack.payload || ack);
            setMonitoringError(null);
          } else if (ack && ack.result) {
            // Some backends might return the payload directly as `result`
            if (typeof ack.result === "object") {
              setMonitoring(ack.result);
              setMonitoringError(null);
            }
          }
        } catch (e) {
          setMonitoringError(String(e?.message || e));
        }
      }, Math.max(500, Number(monitoringIntervalMs) || 1500));
    }

    return () => {
      clearMonitoring();
    };
  }, [visible, activeTab, monitoringEnabled, monitoringIntervalMs, isConnected]);

  useEffect(() => {
    if (!visible || !isConnected) return;

    // Light polling for recording state while in recording tab
    let t = null;
    if (activeTab === "recording") {
      t = setInterval(async () => {
        try {
          const ack = await emitWithAck("system_recording", { action: "state" });
          if (ack && (ack.ok || ack.result)) {
            setRecordingState(ack.result || ack);
          }
        } catch {
          // ignore
        }
      }, 1200);
    }
    return () => {
      if (t) clearInterval(t);
    };
  }, [visible, isConnected, activeTab]);

  // -----------------------------
  // Helpers
  // -----------------------------
  const formatBytes = (n) => {
    if (n == null || Number.isNaN(Number(n))) return "-";
    const v = Number(n);
    const units = ["B", "KB", "MB", "GB", "TB"];
    let idx = 0;
    let val = v;
    while (val >= 1024 && idx < units.length - 1) {
      val /= 1024;
      idx++;
    }
    return `${val.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
  };

  const formatPct = (n) => {
    if (n == null || Number.isNaN(Number(n))) return "-";
    return `${Number(n).toFixed(0)}%`;
  };

  const cardClass =
    "bg-black/30 border border-white/10 rounded-2xl p-4 shadow-[0_0_30px_rgba(0,0,0,0.25)]";

  const buttonClass =
    "px-3 py-2 rounded-xl border border-white/10 bg-black/40 hover:bg-black/60 transition text-sm";

  const primaryButtonClass =
    "px-3 py-2 rounded-xl border border-cyan-500/30 bg-cyan-900/20 text-cyan-300 hover:bg-cyan-900/30 hover:border-cyan-400 transition text-sm";

  const dangerButtonClass =
    "px-3 py-2 rounded-xl border border-red-500/30 bg-red-900/10 text-red-300 hover:bg-red-900/20 hover:border-red-400 transition text-sm";

  // -----------------------------
  // Actions: Monitoring
  // -----------------------------
  const refreshMonitoringOnce = async () => {
    setMonitoringError(null);
    try {
      const ack = await emitWithAck("system_get_monitoring", {
        cpu_sample_seconds: 0,
        per_nic: false,
        top_processes: 12,
        process_sort_by: "cpu",
      });
      if (ack?.ok && ack.result) setMonitoring(ack.result);
      else if (typeof ack?.result === "object") setMonitoring(ack.result);
      else if (typeof ack === "object") setMonitoring(ack);
    } catch (e) {
      setMonitoringError(String(e?.message || e));
    }
  };

  // -----------------------------
  // Actions: Screenshot
  // -----------------------------
  const takeScreenshot = async () => {
    setScreenshotError(null);
    setScreenshotResult(null);
    try {
      const ack = await emitWithAck("system_take_screenshot", {
        filename: screenshotName || undefined,
        monitor_index: Number(screenshotMonitorIndex) || 1,
      });
      const result = ack?.result || ack;
      setScreenshotResult(result);
    } catch (e) {
      setScreenshotError(String(e?.message || e));
    }
  };

  // -----------------------------
  // Actions: Recording
  // -----------------------------
  const listMics = async () => {
    setRecordingError(null);
    try {
      const ack = await emitWithAck("system_recording", { action: "list_mics" });
      const result = ack?.result || ack;
      if (result?.devices && Array.isArray(result.devices)) {
        setMicDevices(result.devices);
        if (!selectedMicDevice && result.devices.length > 0) {
          setSelectedMicDevice(result.devices[0]);
        }
      }
    } catch (e) {
      setRecordingError(String(e?.message || e));
    }
  };

  const startScreenRecording = async () => {
    setRecordingError(null);
    try {
      const ack = await emitWithAck("system_recording", {
        action: "start_screen",
        filename: recordFilename || undefined,
        fps: Number(recordFps) || 30,
        with_mic: !!recordWithMic,
        mic_device_name: selectedMicDevice || undefined,
      });
      setRecordingState(ack?.result || ack);
    } catch (e) {
      setRecordingError(String(e?.message || e));
    }
  };

  const startVoiceRecording = async () => {
    setRecordingError(null);
    try {
      const ack = await emitWithAck("system_recording", {
        action: "start_audio",
        filename: recordFilename || undefined,
        mic_device_name: selectedMicDevice || undefined,
      });
      setRecordingState(ack?.result || ack);
    } catch (e) {
      setRecordingError(String(e?.message || e));
    }
  };

  const stopRecording = async () => {
    setRecordingError(null);
    try {
      const ack = await emitWithAck("system_recording", { action: "stop" });
      setRecordingState(ack?.result || ack);
    } catch (e) {
      setRecordingError(String(e?.message || e));
    }
  };

  // -----------------------------
  // Actions: Speed
  // -----------------------------
  const runSpeedTest = async () => {
    setSpeedError(null);
    setSpeedResult(null);
    setSpeedRunning(true);
    try {
      const ack = await emitWithAck("system_speed_test", {
        timeout_s: 20,
        secure: true,
      });
      setSpeedResult(ack?.result || ack);
    } catch (e) {
      setSpeedError(String(e?.message || e));
    } finally {
      setSpeedRunning(false);
    }
  };

  // -----------------------------
  // Actions: News
  // -----------------------------
  const fetchNews = async () => {
    setNewsError(null);
    setNewsResult(null);
    try {
      const ack = await emitWithAck("system_get_latest_news", {
        query: newsQuery || undefined,
        country: newsCountry || undefined,
        endpoint: newsEndpoint || "top-headlines",
        limit: Number(newsLimit) || 10,
      });
      setNewsResult(ack?.result || ack);
    } catch (e) {
      setNewsError(String(e?.message || e));
    }
  };

  // -----------------------------
  // Actions: Gmail / WhatsApp
  // -----------------------------
  const sendGmail = async () => {
    setGmailError(null);
    setGmailStatus(null);
    try {
      // NOTE: Backend will still show confirmation unless bypass triggers AND user included send/bhej do explicitly.
      const ack = await emitWithAck("system_send_gmail", {
        to_email: gmailTo,
        subject: gmailSubject,
        body: gmailBody,
        headless: false,
      });
      setGmailStatus(ack?.result || ack || { ok: true, message: "Started" });
    } catch (e) {
      setGmailError(String(e?.message || e));
    }
  };

  const sendWhatsApp = async () => {
    setWaError(null);
    setWaStatus(null);
    try {
      const ack = await emitWithAck("system_send_whatsapp", {
        chat: waChat,
        message: waMessage,
        ensure_running: true,
        timeout_s: 30,
      });
      setWaStatus(ack?.result || ack);
    } catch (e) {
      setWaError(String(e?.message || e));
    }
  };

  // -----------------------------
  // Actions: Volume
  // -----------------------------
  const getVolume = async () => {
    setVolumeError(null);
    try {
      const ack = await emitWithAck("system_volume_control", { action: "get" });
      const result = ack?.result || ack;
      setVolumeState(result);
      if (result?.volume_percent != null) setVolumePercent(result.volume_percent);
    } catch (e) {
      setVolumeError(String(e?.message || e));
    }
  };

  const setVolume = async () => {
    setVolumeError(null);
    try {
      const ack = await emitWithAck("system_volume_control", {
        action: "set_percent",
        percent: Number(volumePercent) || 50,
      });
      setVolumeState(ack?.result || ack);
    } catch (e) {
      setVolumeError(String(e?.message || e));
    }
  };

  const volUp = async () => {
    setVolumeError(null);
    try {
      const ack = await emitWithAck("system_volume_control", { action: "up", steps: 4 });
      setVolumeState(ack?.result || ack);
    } catch (e) {
      setVolumeError(String(e?.message || e));
    }
  };

  const volDown = async () => {
    setVolumeError(null);
    try {
      const ack = await emitWithAck("system_volume_control", { action: "down", steps: 4 });
      setVolumeState(ack?.result || ack);
    } catch (e) {
      setVolumeError(String(e?.message || e));
    }
  };

  const toggleMute = async () => {
    setVolumeError(null);
    try {
      const ack = await emitWithAck("system_volume_control", { action: "toggle_mute" });
      setVolumeState(ack?.result || ack);
    } catch (e) {
      setVolumeError(String(e?.message || e));
    }
  };

  // -----------------------------
  // Actions: Quick settings
  // -----------------------------
  const runQuickSetting = async () => {
    setQsError(null);
    setQsStatus(null);
    try {
      const ack = await emitWithAck("system_quick_settings", { action: qsAction });
      setQsStatus(ack?.result || ack);
    } catch (e) {
      setQsError(String(e?.message || e));
    }
  };

  // -----------------------------
  // Actions: File manager
  // -----------------------------
  const listFiles = async () => {
    setFmError(null);
    setFmResult(null);
    try {
      const ack = await emitWithAck("system_file_manager", {
        action: "list",
        path: fmPath || ".",
        pattern: fmPattern || undefined,
        recursive: !!fmRecursive,
        limit: 500,
      });
      setFmResult(ack?.result || ack);
    } catch (e) {
      setFmError(String(e?.message || e));
    }
  };

  const openInExplorer = async (path) => {
    setFmError(null);
    try {
      await emitWithAck("system_file_manager", { action: "open", path });
    } catch (e) {
      setFmError(String(e?.message || e));
    }
  };

  // -----------------------------
  // Render tabs
  // -----------------------------
  const tabs = [
    { id: "monitoring", label: "Monitoring", icon: <Activity size={16} /> },
    { id: "screenshot", label: "Screenshot", icon: <Camera size={16} /> },
    { id: "recording", label: "Recording", icon: <Monitor size={16} /> },
    { id: "speed", label: "Speed", icon: <Signal size={16} /> },
    { id: "news", label: "News", icon: <Newspaper size={16} /> },
    { id: "gmail", label: "Gmail", icon: <Mail size={16} /> },
    { id: "whatsapp", label: "WhatsApp", icon: <MessageCircle size={16} /> },
    { id: "volume", label: "Volume", icon: <Volume2 size={16} /> },
    { id: "quick", label: "Quick", icon: <Zap size={16} /> },
    { id: "files", label: "Files", icon: <Folder size={16} /> },
  ];

  const header = (
    <div className="flex items-center justify-between mb-3">
      <div className="flex items-center gap-3">
        <div className="p-2 rounded-xl bg-cyan-900/20 border border-cyan-500/30 text-cyan-300">
          <Settings size={18} />
        </div>
        <div>
          <div className="text-white font-semibold tracking-wide">System</div>
          <div className="text-xs text-white/50">
            {isConnected ? "Connected" : "Disconnected"} • Windows tools
          </div>
        </div>
      </div>

      <div className="flex items-center gap-2">
        <button
          onClick={() => {
            if (bringToFront) bringToFront(windowId);
            if (onClose) onClose();
          }}
          className={dangerButtonClass}
        >
          Close
        </button>
      </div>
    </div>
  );

  const tabBar = (
    <div className="flex flex-wrap gap-2 mb-4">
      {tabs.map((t) => (
        <button
          key={t.id}
          onClick={() => setActiveTab(t.id)}
          className={
            t.id === activeTab
              ? "px-3 py-2 rounded-xl border border-cyan-500/30 bg-cyan-900/20 text-cyan-300 text-sm flex items-center gap-2"
              : "px-3 py-2 rounded-xl border border-white/10 bg-black/30 text-white/70 hover:bg-black/50 text-sm flex items-center gap-2"
          }
        >
          {t.icon}
          {t.label}
        </button>
      ))}
    </div>
  );

  const renderMonitoring = () => {
    const overview = monitoring?.overview;
    const cpu = monitoring?.cpu;
    const mem = monitoring?.memory;
    const disks = monitoring?.disks || [];
    const procs = monitoring?.top_processes || [];

    return (
      <div className="space-y-4">
        <div className="flex items-center gap-2">
          <button onClick={refreshMonitoringOnce} className={primaryButtonClass}>
            Refresh
          </button>

          <button
            onClick={() => setMonitoringEnabled((v) => !v)}
            className={buttonClass}
            title="Toggle auto-refresh"
          >
            {monitoringEnabled ? "Auto: ON" : "Auto: OFF"}
          </button>

          <div className="flex items-center gap-2 ml-auto">
            <span className="text-xs text-white/60">Interval</span>
            <select
              value={monitoringIntervalMs}
              onChange={(e) => setMonitoringIntervalMs(Number(e.target.value))}
              className="bg-black/50 border border-white/10 rounded-xl px-2 py-2 text-sm text-white/80"
            >
              <option value={800}>0.8s</option>
              <option value={1500}>1.5s</option>
              <option value={2500}>2.5s</option>
              <option value={4000}>4s</option>
            </select>
          </div>
        </div>

        {monitoringError && (
          <div className="text-red-300 text-sm border border-red-500/20 bg-red-900/10 rounded-xl p-3">
            Monitoring error: {monitoringError}
            <div className="text-xs text-white/50 mt-1">
              Backend must implement Socket.IO event <code>system_get_monitoring</code> (or emit{" "}
              <code>system_monitoring</code>).
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div className={cardClass}>
            <div className="text-white/60 text-xs mb-2">System</div>
            <div className="text-white text-sm">
              {overview?.hostname || "-"} • {overview?.os || "-"} {overview?.os_release || ""}
            </div>
            <div className="text-white/50 text-xs mt-1">CPU: {formatPct(cpu?.percent_total)}</div>
            <div className="text-white/50 text-xs">
              RAM: {formatBytes(mem?.used_bytes)} / {formatBytes(mem?.total_bytes)} ({formatPct(mem?.percent)})
            </div>
          </div>

          <div className={cardClass}>
            <div className="text-white/60 text-xs mb-2">CPU</div>
            <div className="text-white text-sm">
              {cpu?.logical_cores || "-"} logical • {cpu?.physical_cores || "-"} physical
            </div>
            <div className="text-white/50 text-xs mt-1">
              Freq: {cpu?.freq_mhz_current ? `${cpu.freq_mhz_current.toFixed(0)} MHz` : "-"}
            </div>
            <div className="text-white/50 text-xs mt-1">
              Per-core: {Array.isArray(cpu?.percent_per_core) ? cpu.percent_per_core.map((x) => `${Number(x).toFixed(0)}%`).join(" • ") : "-"}
            </div>
          </div>

          <div className={cardClass}>
            <div className="text-white/60 text-xs mb-2">Disks</div>
            <div className="space-y-1">
              {disks.slice(0, 3).map((d, idx) => (
                <div key={idx} className="text-xs text-white/70 flex justify-between">
                  <span>{d.mountpoint}</span>
                  <span>{formatPct(d.percent)}</span>
                </div>
              ))}
              {disks.length === 0 && <div className="text-xs text-white/50">No disk data</div>}
            </div>
          </div>
        </div>

        <div className={cardClass}>
          <div className="flex items-center justify-between mb-2">
            <div className="text-white/60 text-xs">Top processes</div>
            <div className="text-white/40 text-xs">{procs.length} shown</div>
          </div>
          <div className="overflow-auto max-h-60">
            <table className="w-full text-xs text-white/80">
              <thead className="text-white/50">
                <tr>
                  <th className="text-left py-1">Name</th>
                  <th className="text-right py-1">CPU</th>
                  <th className="text-right py-1">RSS</th>
                  <th className="text-right py-1">PID</th>
                </tr>
              </thead>
              <tbody>
                {procs.map((p) => (
                  <tr key={p.pid} className="border-t border-white/5">
                    <td className="py-1 pr-2">{p.name}</td>
                    <td className="py-1 text-right">{p.cpu_percent != null ? `${Number(p.cpu_percent).toFixed(0)}%` : "-"}</td>
                    <td className="py-1 text-right">{formatBytes(p.memory_rss_bytes)}</td>
                    <td className="py-1 text-right">{p.pid}</td>
                  </tr>
                ))}
                {procs.length === 0 && (
                  <tr>
                    <td className="py-2 text-white/50" colSpan={4}>
                      No process data.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    );
  };

  const renderScreenshot = () => (
    <div className="space-y-4">
      <div className={cardClass}>
        <div className="flex items-center gap-2 mb-3">
          <Camera size={18} className="text-cyan-300" />
          <div className="text-white font-medium">Take screenshot</div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div>
            <div className="text-xs text-white/60 mb-1">Filename (optional)</div>
            <input
              value={screenshotName}
              onChange={(e) => setScreenshotName(e.target.value)}
              placeholder="my_capture.png"
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
            />
            <div className="text-xs text-white/40 mt-1">
              Saved under <code>projects/&lt;Project&gt;/recordings/captures/</code>
            </div>
          </div>

          <div>
            <div className="text-xs text-white/60 mb-1">Monitor</div>
            <select
              value={screenshotMonitorIndex}
              onChange={(e) => setScreenshotMonitorIndex(Number(e.target.value))}
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
            >
              <option value={1}>1 (Primary)</option>
              <option value={2}>2</option>
              <option value={3}>3</option>
              <option value={0}>0 (All / Virtual desktop)</option>
            </select>
          </div>

          <div className="flex items-end">
            <button disabled={!isConnected} onClick={takeScreenshot} className={primaryButtonClass}>
              Capture
            </button>
          </div>
        </div>

        {screenshotError && <div className="mt-3 text-red-300 text-sm">Error: {screenshotError}</div>}
        {screenshotResult && (
          <div className="mt-3 text-white/80 text-sm">
            Saved: <span className="text-cyan-300">{screenshotResult.file_path || JSON.stringify(screenshotResult)}</span>
          </div>
        )}
      </div>
    </div>
  );

  const renderRecording = () => (
    <div className="space-y-4">
      <div className={cardClass}>
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <Monitor size={18} className="text-cyan-300" />
            <div className="text-white font-medium">Recording</div>
          </div>
          <button onClick={listMics} className={buttonClass} disabled={!isConnected}>
            List mics
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div>
            <div className="text-xs text-white/60 mb-1">Filename (optional)</div>
            <input
              value={recordFilename}
              onChange={(e) => setRecordFilename(e.target.value)}
              placeholder="demo_recording"
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
            />
            <div className="text-xs text-white/40 mt-1">
              Screen: <code>recordings/screen/</code> • Voice: <code>recordings/voice/</code>
            </div>
          </div>

          <div>
            <div className="text-xs text-white/60 mb-1">Mic device</div>
            <select
              value={selectedMicDevice}
              onChange={(e) => setSelectedMicDevice(e.target.value)}
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
            >
              <option value="">(default)</option>
              {micDevices.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </div>

          <div>
            <div className="text-xs text-white/60 mb-1">FPS (screen)</div>
            <input
              type="number"
              value={recordFps}
              onChange={(e) => setRecordFps(Number(e.target.value))}
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
              min={5}
              max={120}
            />
            <label className="flex items-center gap-2 mt-2 text-xs text-white/70">
              <input
                type="checkbox"
                checked={recordWithMic}
                onChange={(e) => setRecordWithMic(e.target.checked)}
              />
              Include mic audio
            </label>
          </div>

          <div className="flex flex-col justify-end gap-2">
            <button onClick={startScreenRecording} className={primaryButtonClass} disabled={!isConnected}>
              <span className="inline-flex items-center gap-2">
                <Play size={16} />
                Start screen
              </span>
            </button>
            <button onClick={startVoiceRecording} className={buttonClass} disabled={!isConnected}>
              <span className="inline-flex items-center gap-2">
                <Play size={16} />
                Start voice
              </span>
            </button>
            <button onClick={stopRecording} className={dangerButtonClass} disabled={!isConnected}>
              <span className="inline-flex items-center gap-2">
                <Square size={16} />
                Stop
              </span>
            </button>
          </div>
        </div>

        {recordingError && <div className="mt-3 text-red-300 text-sm">Error: {recordingError}</div>}

        <div className="mt-3 grid grid-cols-1 md:grid-cols-2 gap-3">
          <div className={cardClass}>
            <div className="text-white/60 text-xs mb-2">Recorder state</div>
            <pre className="text-xs text-white/80 whitespace-pre-wrap">
              {recordingState ? JSON.stringify(recordingState, null, 2) : "No state yet."}
            </pre>
          </div>
          <div className={cardClass}>
            <div className="text-white/60 text-xs mb-2">Log</div>
            <div className="max-h-48 overflow-auto text-xs text-white/70 space-y-1">
              {recordLog.slice(-50).map((l, idx) => (
                <div key={idx} className="border-b border-white/5 pb-1">
                  <span className="text-white/40">{l?.ts || ""}</span>{" "}
                  <span className="text-cyan-300">{l?.scope || "system"}</span>: {l?.message || JSON.stringify(l)}
                </div>
              ))}
              {recordLog.length === 0 && <div className="text-white/40">No logs.</div>}
            </div>
          </div>
        </div>
      </div>
    </div>
  );

  const renderSpeed = () => (
    <div className="space-y-4">
      <div className={cardClass}>
        <div className="flex items-center gap-2 mb-3">
          <Signal size={18} className="text-cyan-300" />
          <div className="text-white font-medium">Internet speed</div>
        </div>

        <button onClick={runSpeedTest} className={primaryButtonClass} disabled={!isConnected || speedRunning}>
          {speedRunning ? "Running..." : "Run speed test"}
        </button>

        {speedError && <div className="mt-3 text-red-300 text-sm">Error: {speedError}</div>}
        {speedResult && (
          <div className="mt-3 grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className={cardClass}>
              <div className="text-white/60 text-xs">Ping</div>
              <div className="text-white text-xl">{speedResult.ping_ms != null ? `${Number(speedResult.ping_ms).toFixed(1)} ms` : "-"}</div>
            </div>
            <div className={cardClass}>
              <div className="text-white/60 text-xs">Download</div>
              <div className="text-white text-xl">{speedResult.download_mbps != null ? `${Number(speedResult.download_mbps).toFixed(2)} Mbps` : "-"}</div>
            </div>
            <div className={cardClass}>
              <div className="text-white/60 text-xs">Upload</div>
              <div className="text-white text-xl">{speedResult.upload_mbps != null ? `${Number(speedResult.upload_mbps).toFixed(2)} Mbps` : "-"}</div>
            </div>
          </div>
        )}
      </div>
    </div>
  );

  const renderNews = () => (
    <div className="space-y-4">
      <div className={cardClass}>
        <div className="flex items-center gap-2 mb-3">
          <Newspaper size={18} className="text-cyan-300" />
          <div className="text-white font-medium">News (NewsAPI.org)</div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
          <div className="md:col-span-2">
            <div className="text-xs text-white/60 mb-1">Query</div>
            <div className="flex items-center gap-2">
              <input
                value={newsQuery}
                onChange={(e) => setNewsQuery(e.target.value)}
                placeholder="AI, technology, India..."
                className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
              />
              <button onClick={fetchNews} className={primaryButtonClass} disabled={!isConnected}>
                <span className="inline-flex items-center gap-2">
                  <Search size={16} />
                  Fetch
                </span>
              </button>
            </div>
            <div className="text-xs text-white/40 mt-1">
              Requires env <code>NEWSAPI_KEY</code>
            </div>
          </div>

          <div>
            <div className="text-xs text-white/60 mb-1">Endpoint</div>
            <select
              value={newsEndpoint}
              onChange={(e) => setNewsEndpoint(e.target.value)}
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
            >
              <option value="top-headlines">top-headlines</option>
              <option value="everything">everything</option>
            </select>
          </div>

          <div>
            <div className="text-xs text-white/60 mb-1">Country (top-headlines)</div>
            <input
              value={newsCountry}
              onChange={(e) => setNewsCountry(e.target.value)}
              placeholder="in"
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
            />
          </div>

          <div>
            <div className="text-xs text-white/60 mb-1">Limit</div>
            <input
              type="number"
              value={newsLimit}
              onChange={(e) => setNewsLimit(Number(e.target.value))}
              min={1}
              max={100}
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
            />
          </div>
        </div>

        {newsError && <div className="mt-3 text-red-300 text-sm">Error: {newsError}</div>}

        {newsResult && (
          <div className="mt-4 space-y-3">
            <div className="text-white/60 text-xs">
              Total: {newsResult.total_results ?? newsResult.totalResults ?? "-"} • Endpoint:{" "}
              {newsResult.endpoint || "-"}
            </div>
            <div className="grid grid-cols-1 gap-3">
              {(newsResult.articles || []).map((a, idx) => (
                <div key={idx} className={cardClass}>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="text-white font-medium">{a.title}</div>
                      <div className="text-white/60 text-xs mt-1">
                        {a.source ? `${a.source} • ` : ""}
                        {a.published_at || ""}
                      </div>
                      {a.description && <div className="text-white/70 text-sm mt-2">{a.description}</div>}
                    </div>
                    <button
                      className={buttonClass}
                      onClick={() => {
                        if (!socket) return;
                        socket.emit("system_open_url", { url: a.url });
                      }}
                      disabled={!isConnected}
                      title="Open in browser"
                    >
                      <span className="inline-flex items-center gap-2">
                        <Globe size={16} />
                        Open
                      </span>
                    </button>
                  </div>
                </div>
              ))}
              {(newsResult.articles || []).length === 0 && (
                <div className="text-white/50 text-sm">No articles.</div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );

  const renderGmail = () => (
    <div className="space-y-4">
      <div className={cardClass}>
        <div className="flex items-center gap-2 mb-3">
          <Mail size={18} className="text-cyan-300" />
          <div className="text-white font-medium">Send Gmail (Chrome automation)</div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div>
            <div className="text-xs text-white/60 mb-1">To</div>
            <input
              value={gmailTo}
              onChange={(e) => setGmailTo(e.target.value)}
              placeholder="someone@example.com"
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
            />
          </div>
          <div className="md:col-span-2">
            <div className="text-xs text-white/60 mb-1">Subject</div>
            <input
              value={gmailSubject}
              onChange={(e) => setGmailSubject(e.target.value)}
              placeholder="Subject"
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
            />
          </div>
          <div className="md:col-span-3">
            <div className="text-xs text-white/60 mb-1">Body</div>
            <textarea
              value={gmailBody}
              onChange={(e) => setGmailBody(e.target.value)}
              rows={6}
              placeholder="Write your email..."
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
            />
          </div>
        </div>

        <div className="flex items-center gap-2 mt-3">
          <button onClick={sendGmail} className={primaryButtonClass} disabled={!isConnected}>
            Send (may require confirmation)
          </button>
          <div className="text-xs text-white/50">
            Tip: If you want bypass, include “send / bhej do” clearly in your message and keep recipient + body explicit.
          </div>
        </div>

        {gmailError && <div className="mt-3 text-red-300 text-sm">Error: {gmailError}</div>}
        {gmailStatus && (
          <pre className="mt-3 text-xs text-white/80 whitespace-pre-wrap">{JSON.stringify(gmailStatus, null, 2)}</pre>
        )}
      </div>
    </div>
  );

  const renderWhatsApp = () => (
    <div className="space-y-4">
      <div className={cardClass}>
        <div className="flex items-center gap-2 mb-3">
          <MessageCircle size={18} className="text-cyan-300" />
          <div className="text-white font-medium">Send WhatsApp (Desktop app)</div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div>
            <div className="text-xs text-white/60 mb-1">Chat (contact/group name)</div>
            <input
              value={waChat}
              onChange={(e) => setWaChat(e.target.value)}
              placeholder="Family Group"
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
            />
          </div>
          <div className="md:col-span-2">
            <div className="text-xs text-white/60 mb-1">Message</div>
            <input
              value={waMessage}
              onChange={(e) => setWaMessage(e.target.value)}
              placeholder="Type message..."
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
            />
          </div>
        </div>

        <div className="flex items-center gap-2 mt-3">
          <button onClick={sendWhatsApp} className={primaryButtonClass} disabled={!isConnected}>
            Send (may require confirmation)
          </button>
          <div className="text-xs text-white/50">
            Tip: For bypass, include “send / bhej do” clearly + chat + message explicit.
          </div>
        </div>

        {waError && <div className="mt-3 text-red-300 text-sm">Error: {waError}</div>}
        {waStatus && (
          <pre className="mt-3 text-xs text-white/80 whitespace-pre-wrap">{JSON.stringify(waStatus, null, 2)}</pre>
        )}
      </div>
    </div>
  );

  const renderVolume = () => (
    <div className="space-y-4">
      <div className={cardClass}>
        <div className="flex items-center gap-2 mb-3">
          <Volume2 size={18} className="text-cyan-300" />
          <div className="text-white font-medium">Volume</div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button onClick={getVolume} className={buttonClass} disabled={!isConnected}>
            Refresh
          </button>
          <button onClick={volDown} className={buttonClass} disabled={!isConnected}>
            -
          </button>
          <button onClick={volUp} className={buttonClass} disabled={!isConnected}>
            +
          </button>
          <button onClick={toggleMute} className={buttonClass} disabled={!isConnected}>
            {volumeState?.muted ? <VolumeX size={16} /> : <Volume2 size={16} />}
          </button>

          <div className="flex items-center gap-2 ml-auto">
            <input
              type="range"
              min={0}
              max={100}
              value={volumePercent}
              onChange={(e) => setVolumePercent(Number(e.target.value))}
              className="w-48"
            />
            <button onClick={setVolume} className={primaryButtonClass} disabled={!isConnected}>
              Set {volumePercent}%
            </button>
          </div>
        </div>

        {volumeError && <div className="mt-3 text-red-300 text-sm">Error: {volumeError}</div>}
        {volumeState && (
          <div className="mt-3 text-white/70 text-sm">
            Volume: <span className="text-cyan-300">{volumeState.volume_percent ?? "-"}</span>% • Muted:{" "}
            <span className="text-cyan-300">{String(volumeState.muted ?? "-")}</span>
          </div>
        )}
      </div>
    </div>
  );

  const renderQuick = () => (
    <div className="space-y-4">
      <div className={cardClass}>
        <div className="flex items-center gap-2 mb-3">
          <Zap size={18} className="text-cyan-300" />
          <div className="text-white font-medium">Windows quick actions</div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={qsAction}
            onChange={(e) => setQsAction(e.target.value)}
            className="bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
          >
            <option value="quick_settings">Quick Settings (Win+A)</option>
            <option value="notification_center">Notification Center (Win+N)</option>
            <option value="settings">Settings (Win+I)</option>
            <option value="connect">Connect/Cast (Win+K)</option>
            <option value="clipboard">Clipboard (Win+V)</option>
            <option value="emoji">Emoji (Win+.)</option>
            <option value="snip">Snipping overlay (Win+Shift+S)</option>
            <option value="tray">System tray focus (Win+B)</option>
            <option value="night_light">Night light (best-effort)</option>
          </select>

          <button onClick={runQuickSetting} className={primaryButtonClass} disabled={!isConnected}>
            Run
          </button>
        </div>

        {qsError && <div className="mt-3 text-red-300 text-sm">Error: {qsError}</div>}
        {qsStatus && (
          <pre className="mt-3 text-xs text-white/80 whitespace-pre-wrap">{JSON.stringify(qsStatus, null, 2)}</pre>
        )}
      </div>
    </div>
  );

  const renderFiles = () => (
    <div className="space-y-4">
      <div className={cardClass}>
        <div className="flex items-center gap-2 mb-3">
          <Folder size={18} className="text-cyan-300" />
          <div className="text-white font-medium">File manager (project only)</div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
          <div className="md:col-span-2">
            <div className="text-xs text-white/60 mb-1">Path</div>
            <input
              value={fmPath}
              onChange={(e) => setFmPath(e.target.value)}
              placeholder="."
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
            />
          </div>

          <div>
            <div className="text-xs text-white/60 mb-1">Pattern</div>
            <input
              value={fmPattern}
              onChange={(e) => setFmPattern(e.target.value)}
              placeholder="*.png"
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white/80"
            />
            <label className="flex items-center gap-2 mt-2 text-xs text-white/70">
              <input type="checkbox" checked={fmRecursive} onChange={(e) => setFmRecursive(e.target.checked)} />
              Recursive
            </label>
          </div>

          <div className="flex items-end">
            <button onClick={listFiles} className={primaryButtonClass} disabled={!isConnected}>
              List
            </button>
          </div>
        </div>

        {fmError && <div className="mt-3 text-red-300 text-sm">Error: {fmError}</div>}

        {fmResult?.entries && (
          <div className="mt-4 overflow-auto max-h-80">
            <table className="w-full text-xs text-white/80">
              <thead className="text-white/50">
                <tr>
                  <th className="text-left py-1">Name</th>
                  <th className="text-right py-1">Size</th>
                  <th className="text-right py-1">Type</th>
                  <th className="text-right py-1">Action</th>
                </tr>
              </thead>
              <tbody>
                {fmResult.entries.map((e) => (
                  <tr key={e.path} className="border-t border-white/5">
                    <td className="py-1 pr-2">{e.name}</td>
                    <td className="py-1 text-right">{e.is_file ? formatBytes(e.size_bytes) : "-"}</td>
                    <td className="py-1 text-right">{e.is_dir ? "dir" : e.is_file ? "file" : "-"}</td>
                    <td className="py-1 text-right">
                      <button className={buttonClass} onClick={() => openInExplorer(e.path)} disabled={!isConnected}>
                        Open
                      </button>
                    </td>
                  </tr>
                ))}
                {fmResult.entries.length === 0 && (
                  <tr>
                    <td className="py-2 text-white/50" colSpan={4}>
                      No entries.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}

        {fmResult && !fmResult.entries && (
          <pre className="mt-3 text-xs text-white/80 whitespace-pre-wrap">{JSON.stringify(fmResult, null, 2)}</pre>
        )}
      </div>

      <div className="text-xs text-white/40">
        Delete is protected by confirmation in your backend policy.
      </div>
    </div>
  );

  const body = () => {
    if (!socket) {
      return (
        <div className="text-white/60 text-sm">
          Socket not provided to <code>SystemWindow</code>.
        </div>
      );
    }

    if (!isConnected) {
      return (
        <div className="text-white/60 text-sm">
          Backend socket disconnected. Start the backend and connect.
        </div>
      );
    }

    switch (activeTab) {
      case "monitoring":
        return renderMonitoring();
      case "screenshot":
        return renderScreenshot();
      case "recording":
        return renderRecording();
      case "speed":
        return renderSpeed();
      case "news":
        return renderNews();
      case "gmail":
        return renderGmail();
      case "whatsapp":
        return renderWhatsApp();
      case "volume":
        return renderVolume();
      case "quick":
        return renderQuick();
      case "files":
        return renderFiles();
      default:
        return renderMonitoring();
    }
  };

  if (!visible) return null;

  return (
    <div
      id="system"
      onMouseDown={(e) => {
        if (bringToFront) bringToFront(windowId);
        if (onMouseDown) onMouseDown(e);
      }}
      className="absolute transition-all duration-200 backdrop-blur-xl bg-black/40 border border-white/10 shadow-2xl rounded-3xl"
      style={{
        left: position?.x ?? 200,
        top: position?.y ?? 200,
        transform: "translate(-50%, -50%)",
        width: 900,
        maxWidth: "92vw",
        height: 640,
        maxHeight: "84vh",
        zIndex,
        pointerEvents: "auto",
      }}
    >
      <div className="absolute inset-0 bg-[url('https://grainy-gradients.vercel.app/noise.svg')] opacity-5 pointer-events-none mix-blend-overlay rounded-3xl"></div>

      <div className="p-5 h-full flex flex-col">
        {header}
        {tabBar}

        <div className="flex-1 overflow-auto pr-1">
          {body()}
        </div>

        <div className="mt-4 text-xs text-white/40">
          Note: Many actions require confirmation. Power/Delete confirmations are mandatory by policy.
        </div>
      </div>
    </div>
  );
};

export default SystemWindow;
