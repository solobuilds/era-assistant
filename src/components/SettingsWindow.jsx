import React, { useEffect, useMemo, useState } from "react";
import {
  X,
  Shield,
  Mic,
  Volume2,
  Video,
  Hand,
  SlidersHorizontal,
  KeyRound,
  Upload,
  Search,
} from "lucide-react";

import Panel from "./ui/Panel";
import NeonButton from "./ui/NeonButton";
import StatusPill from "./ui/StatusPill";

const INVISIBLE_SCROLLBAR_CLASS =
  "scrollbar-hide [-ms-overflow-style:none] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden";

/**
 * SettingsWindow (Cyber Neon Glass)
 * --------------------------------
 * Redesign goals:
 * - Glassmorphism panel with neon accents
 * - Consistent UI components (Panel, NeonButton, StatusPill)
 * - Clean sections: Security, Audio/Video devices, Gesture controls, Tool confirmations, Memory upload
 *
 * Notes:
 * - Tool confirmations: in your backend, permissions[x] == true means "confirmation required".
 * - We keep the same socket events:
 *    - get_settings
 *    - update_settings { tool_permissions, face_auth_enabled, camera_flipped }
 */

const TOOLS = [
  { id: "generate_cad", label: "Generate CAD", group: "Create" },
  // run_web_agent is effectively disabled in backend, keep hidden to avoid confusion:
  // { id: 'run_web_agent', label: 'Web Agent', group: 'Browser' },
  { id: "browser_control_command", label: "Browser Control", group: "Browser" },
  { id: "create_directory", label: "Create Folder", group: "Files" },
  { id: "write_file", label: "Write File", group: "Files" },
  { id: "read_directory", label: "Read Directory", group: "Files" },
  { id: "read_file", label: "Read File", group: "Files" },
  { id: "create_project", label: "Create Project", group: "Projects" },
  { id: "switch_project", label: "Switch Project", group: "Projects" },
  { id: "list_projects", label: "List Projects", group: "Projects" },
  { id: "list_smart_devices", label: "List Devices", group: "Smart Home" },
  { id: "control_light", label: "Control Light", group: "Smart Home" },
  { id: "discover_printers", label: "Discover Printers", group: "3D Print" },
  { id: "print_stl", label: "Print 3D Model", group: "3D Print" },
  { id: "iterate_cad", label: "Iterate CAD", group: "Create" },
];

function Toggle({ checked, onChange, label, description, variant = "cyan" }) {
  const v = variant;
  return (
    <div className="flex items-start justify-between gap-3 rounded-xl border border-white/10 bg-white/[0.03] backdrop-blur px-3 py-2">
      <div className="min-w-0">
        <div className="text-[12px] text-white/85 font-medium truncate">
          {label}
        </div>
        {description ? (
          <div className="mt-0.5 text-[11px] text-white/45 leading-snug">
            {description}
          </div>
        ) : null}
      </div>

      <button
        type="button"
        onClick={onChange}
        className={[
          "relative shrink-0 mt-0.5 w-10 h-5 rounded-full border transition-all duration-150",
          checked
            ? v === "green"
              ? "bg-emerald-500/25 border-emerald-400/35"
              : v === "purple"
                ? "bg-fuchsia-500/25 border-fuchsia-400/35"
                : v === "red"
                  ? "bg-rose-500/25 border-rose-400/35"
                  : "bg-cyan-500/25 border-cyan-400/35"
            : "bg-white/5 border-white/10",
          "outline-none ring-1",
          checked
            ? v === "green"
              ? "ring-emerald-400/25 shadow-[0_0_18px_rgba(52,211,153,0.20)]"
              : v === "purple"
                ? "ring-fuchsia-400/25 shadow-[0_0_18px_rgba(232,121,249,0.18)]"
                : v === "red"
                  ? "ring-rose-400/25 shadow-[0_0_18px_rgba(244,63,94,0.16)]"
                  : "ring-cyan-400/25 shadow-[0_0_18px_rgba(34,211,238,0.18)]"
            : "ring-white/10",
        ].join(" ")}
        aria-pressed={checked}
        title={checked ? "Enabled" : "Disabled"}
      >
        <span
          className={[
            "absolute top-1/2 -translate-y-1/2 h-3.5 w-3.5 rounded-full transition-all duration-150",
            checked ? "left-[22px]" : "left-1",
            checked
              ? v === "green"
                ? "bg-emerald-200 shadow-[0_0_12px_rgba(52,211,153,0.35)]"
                : v === "purple"
                  ? "bg-fuchsia-200 shadow-[0_0_12px_rgba(232,121,249,0.28)]"
                  : v === "red"
                    ? "bg-rose-200 shadow-[0_0_12px_rgba(244,63,94,0.22)]"
                    : "bg-cyan-200 shadow-[0_0_12px_rgba(34,211,238,0.28)]"
              : "bg-white/50",
          ].join(" ")}
          aria-hidden="true"
        />
      </button>
    </div>
  );
}

function SelectField({ icon, label, value, onChange, options }) {
  return (
    <div className="rounded-xl border border-white/10 bg-white/[0.03] backdrop-blur p-3">
      <div className="flex items-center gap-2 text-cyan-200/80 text-[11px] tracking-[0.22em] uppercase">
        {icon}
        {label}
      </div>
      <select
        value={value || ""}
        onChange={onChange}
        className={[
          "mt-2 w-full h-10 rounded-xl px-3",
          "bg-white/[0.04] backdrop-blur",
          "border border-white/10",
          "text-sm text-white/85",
          "outline-none",
          "focus:border-cyan-400/30 focus:ring-1 focus:ring-cyan-400/20",
        ].join(" ")}
      >
        {options}
      </select>
    </div>
  );
}

export default function SettingsWindow({
  socket,
  micDevices,
  speakerDevices,
  webcamDevices,
  selectedMicId,
  setSelectedMicId,
  selectedSpeakerId,
  setSelectedSpeakerId,
  selectedWebcamId,
  setSelectedWebcamId,
  cursorSensitivity,
  setCursorSensitivity,
  isCameraFlipped,
  setIsCameraFlipped,
  handleFileUpload,
  onClose,
}) {
  const [permissions, setPermissions] = useState({});
  const [faceAuthEnabled, setFaceAuthEnabled] = useState(false);
  const [toolSearch, setToolSearch] = useState("");

  useEffect(() => {
    if (!socket) return;

    socket.emit("get_settings");

    const handleSettings = (settings) => {
      if (!settings) return;
      if (settings.tool_permissions) setPermissions(settings.tool_permissions);
      if (typeof settings.face_auth_enabled !== "undefined") {
        setFaceAuthEnabled(settings.face_auth_enabled);
        localStorage.setItem("face_auth_enabled", settings.face_auth_enabled);
      }
      if (typeof settings.camera_flipped !== "undefined") {
        // keep local UI consistent if backend sends it
        setIsCameraFlipped(settings.camera_flipped);
      }
    };

    socket.on("settings", handleSettings);

    return () => {
      socket.off("settings", handleSettings);
    };
  }, [socket, setIsCameraFlipped]);

  const togglePermission = (toolId) => {
    if (!socket) return;
    const currentVal = permissions[toolId] !== false; // Default True (confirmation required)
    const nextVal = !currentVal;
    socket.emit("update_settings", { tool_permissions: { [toolId]: nextVal } });
  };

  const toggleFaceAuth = () => {
    if (!socket) return;
    const newVal = !faceAuthEnabled;
    setFaceAuthEnabled(newVal);
    localStorage.setItem("face_auth_enabled", newVal);
    socket.emit("update_settings", { face_auth_enabled: newVal });
  };

  const toggleCameraFlip = () => {
    if (!socket) return;
    const newVal = !isCameraFlipped;
    setIsCameraFlipped(newVal);
    socket.emit("update_settings", { camera_flipped: newVal });
  };

  const filteredTools = useMemo(() => {
    const q = (toolSearch || "").trim().toLowerCase();
    const tools = TOOLS.filter((t) => t.id !== "run_web_agent"); // hide legacy
    if (!q) return tools;
    return tools.filter(
      (t) =>
        t.label.toLowerCase().includes(q) ||
        t.id.toLowerCase().includes(q) ||
        (t.group || "").toLowerCase().includes(q),
    );
  }, [toolSearch]);

  const groupedTools = useMemo(() => {
    const map = new Map();
    for (const t of filteredTools) {
      const g = t.group || "Other";
      if (!map.has(g)) map.set(g, []);
      map.get(g).push(t);
    }
    return Array.from(map.entries()).sort((a, b) => a[0].localeCompare(b[0]));
  }, [filteredTools]);

  const sliderValue =
    typeof cursorSensitivity === "number" ? cursorSensitivity : 2.0;

  return (
    <div className="fixed inset-0 z-[80] flex items-center justify-center p-6">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/60 backdrop-blur-[2px]"
        onClick={onClose}
      />

      <div className="relative w-full max-w-3xl max-h-[92vh]">
        <Panel
          title="SETTINGS"
          subtitle="Cyber Neon Glass • Devices • Security • Confirmations"
          glow="purple"
          padded={false}
          className="w-full max-h-[92vh]"
          right={
            <div className="flex items-center gap-2">
              <StatusPill
                label="AUTH"
                value={faceAuthEnabled ? "FACE ON" : "FACE OFF"}
                variant={faceAuthEnabled ? "green" : "gray"}
              />
              <NeonButton
                variant="red"
                size="sm"
                tone="ghost"
                onClick={onClose}
                rightIcon={<X size={14} />}
                title="Close"
              >
                CLOSE
              </NeonButton>
            </div>
          }
        >
          <div
            className={`p-5 overflow-y-auto max-h-[calc(92vh-56px)] ${INVISIBLE_SCROLLBAR_CLASS}`}
          >
            {/* Top status row */}
            <div className="flex flex-wrap items-center gap-2">
              <StatusPill
                label="MIC"
                value={micDevices?.length ? `${micDevices.length} DEV` : "—"}
                variant={micDevices?.length ? "cyan" : "gray"}
              />
              <StatusPill
                label="SPK"
                value={
                  speakerDevices?.length ? `${speakerDevices.length} DEV` : "—"
                }
                variant={speakerDevices?.length ? "cyan" : "gray"}
              />
              <StatusPill
                label="CAM"
                value={
                  webcamDevices?.length ? `${webcamDevices.length} DEV` : "—"
                }
                variant={webcamDevices?.length ? "cyan" : "gray"}
              />
              <StatusPill
                label="GESTURE"
                value={isCameraFlipped ? "FLIPPED" : "NORMAL"}
                variant={isCameraFlipped ? "purple" : "gray"}
              />
            </div>

            {/* Sections grid */}
            <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-4">
              {/* Security */}
              <div className="md:col-span-1">
                <Panel
                  title="SECURITY"
                  subtitle="Local protections"
                  glow="cyan"
                  padded={true}
                  className="h-full"
                >
                  <div className="flex items-center gap-2 text-cyan-200/80 text-[11px] tracking-[0.22em] uppercase">
                    <Shield size={14} className="text-cyan-300/70" />
                    Face Authentication
                  </div>

                  <div className="mt-3">
                    <Toggle
                      checked={!!faceAuthEnabled}
                      onChange={toggleFaceAuth}
                      label="Face Authentication"
                      description="Lock screen on launch. Uses face verification for access."
                      variant="cyan"
                    />
                  </div>

                  <div className="mt-3 rounded-xl border border-white/10 bg-black/30 p-3 text-[11px] text-white/55 leading-snug">
                    Tip: Face auth status is saved locally. If enabled, you’ll
                    see the lock screen on start.
                  </div>
                </Panel>
              </div>

              {/* Gesture */}
              <div className="md:col-span-1">
                <Panel
                  title="GESTURE"
                  subtitle="Camera & cursor"
                  glow="purple"
                  padded={true}
                  className="h-full"
                >
                  <div className="flex items-center gap-2 text-cyan-200/80 text-[11px] tracking-[0.22em] uppercase">
                    <Hand size={14} className="text-cyan-300/70" />
                    Gesture Controls
                  </div>

                  <div className="mt-3">
                    <Toggle
                      checked={!!isCameraFlipped}
                      onChange={toggleCameraFlip}
                      label="Flip Camera Horizontal"
                      description="Mirrors the camera feed for more natural hand control."
                      variant="purple"
                    />
                  </div>

                  <div className="mt-4 rounded-xl border border-white/10 bg-white/[0.03] backdrop-blur p-3">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2 text-cyan-200/80 text-[11px] tracking-[0.22em] uppercase">
                        <SlidersHorizontal
                          size={14}
                          className="text-cyan-300/70"
                        />
                        Cursor Sensitivity
                      </div>
                      <div className="text-[11px] text-white/55">
                        {sliderValue.toFixed(1)}x
                      </div>
                    </div>

                    <input
                      type="range"
                      min="1.0"
                      max="5.0"
                      step="0.1"
                      value={sliderValue}
                      onChange={(e) =>
                        setCursorSensitivity(parseFloat(e.target.value))
                      }
                      className="mt-3 w-full accent-cyan-400 cursor-pointer h-1 bg-white/10 rounded-lg appearance-none"
                    />

                    <div className="mt-2 text-[11px] text-white/45">
                      Higher = faster cursor movement from the same hand motion.
                    </div>
                  </div>
                </Panel>
              </div>

              {/* Devices */}
              <div className="md:col-span-2">
                <Panel
                  title="DEVICES"
                  subtitle="Audio & video inputs/outputs"
                  glow="cyan"
                  padded={true}
                  className="h-full"
                >
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    <SelectField
                      icon={<Mic size={14} className="text-cyan-300/70" />}
                      label="Microphone"
                      value={selectedMicId}
                      onChange={(e) => setSelectedMicId(e.target.value)}
                      options={(micDevices || []).map((d, i) => (
                        <option key={d.deviceId} value={d.deviceId}>
                          {d.label || `Microphone ${i + 1}`}
                        </option>
                      ))}
                    />

                    <SelectField
                      icon={<Volume2 size={14} className="text-cyan-300/70" />}
                      label="Speaker"
                      value={selectedSpeakerId}
                      onChange={(e) => setSelectedSpeakerId(e.target.value)}
                      options={(speakerDevices || []).map((d, i) => (
                        <option key={d.deviceId} value={d.deviceId}>
                          {d.label || `Speaker ${i + 1}`}
                        </option>
                      ))}
                    />

                    <SelectField
                      icon={<Video size={14} className="text-cyan-300/70" />}
                      label="Webcam"
                      value={selectedWebcamId}
                      onChange={(e) => setSelectedWebcamId(e.target.value)}
                      options={(webcamDevices || []).map((d, i) => (
                        <option key={d.deviceId} value={d.deviceId}>
                          {d.label || `Camera ${i + 1}`}
                        </option>
                      ))}
                    />
                  </div>

                  <div className="mt-3 rounded-xl border border-white/10 bg-black/30 p-3 text-[11px] text-white/55 leading-snug">
                    Device selection is stored locally and used when connecting
                    to the model.
                  </div>
                </Panel>
              </div>

              {/* Tool Confirmations */}
              <div className="md:col-span-2">
                <Panel
                  title="TOOL CONFIRMATIONS"
                  subtitle="Choose which tools require confirmation"
                  glow="green"
                  padded={true}
                >
                  <div className="flex flex-col md:flex-row md:items-center gap-3 justify-between">
                    <div className="flex items-center gap-2 text-cyan-200/80 text-[11px] tracking-[0.22em] uppercase">
                      <KeyRound size={14} className="text-cyan-300/70" />
                      Permissions
                    </div>

                    <div className="relative w-full md:w-72">
                      <div className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-cyan-400/60">
                        <Search size={14} />
                      </div>
                      <input
                        value={toolSearch}
                        onChange={(e) => setToolSearch(e.target.value)}
                        placeholder="Search tools…"
                        className={[
                          "w-full h-10 rounded-xl",
                          "pl-9 pr-3",
                          "bg-white/[0.04] backdrop-blur",
                          "border border-white/10",
                          "text-sm text-white/85 placeholder-white/35",
                          "outline-none",
                          "focus:border-cyan-400/30 focus:ring-1 focus:ring-cyan-400/20",
                        ].join(" ")}
                      />
                    </div>
                  </div>

                  <div className="mt-3 grid grid-cols-1 md:grid-cols-2 gap-3">
                    {groupedTools.map(([group, items]) => (
                      <div
                        key={group}
                        className="rounded-2xl border border-white/10 bg-black/25 backdrop-blur p-3"
                      >
                        <div className="text-[11px] tracking-[0.22em] uppercase text-white/55">
                          {group}
                        </div>
                        <div
                          className={`mt-2 space-y-2 max-h-56 overflow-y-auto pr-1 ${INVISIBLE_SCROLLBAR_CLASS}`}
                        >
                          {items.map((tool) => {
                            const isRequired = permissions[tool.id] !== false; // default true
                            return (
                              <Toggle
                                key={tool.id}
                                checked={isRequired}
                                onChange={() => togglePermission(tool.id)}
                                label={tool.label}
                                description={
                                  tool.id === "browser_control_command"
                                    ? "Browser tool has its own safety layer (payments/deletions)."
                                    : "If ON, ERA will ask confirmation before using this tool."
                                }
                                variant={
                                  tool.id === "browser_control_command"
                                    ? "purple"
                                    : "green"
                                }
                              />
                            );
                          })}
                        </div>
                      </div>
                    ))}
                  </div>

                  <div className="mt-3 rounded-xl border border-emerald-400/20 bg-emerald-500/10 p-3 text-[11px] text-emerald-100/80 leading-snug">
                    Note: Browser Control internally asks confirmation only for
                    payments and deletions.
                  </div>
                </Panel>
              </div>

              {/* Memory upload */}
              <div className="md:col-span-2">
                <Panel
                  title="MEMORY"
                  subtitle="Upload memory text file"
                  glow="cyan"
                  padded={true}
                >
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2 text-cyan-200/80 text-[11px] tracking-[0.22em] uppercase">
                      <Upload size={14} className="text-cyan-300/70" />
                      Upload Memory
                    </div>

                    <NeonButton
                      variant="gray"
                      size="sm"
                      tone="glass"
                      onClick={() => {
                        // hint to user; file input is below
                      }}
                      leftIcon={<Upload size={14} />}
                      title="Use the file picker below"
                    >
                      TXT ONLY
                    </NeonButton>
                  </div>

                  <div className="mt-3 rounded-xl border border-white/10 bg-white/[0.03] backdrop-blur p-3">
                    <div className="text-[11px] text-white/55">
                      Upload a <span className="text-white/80">.txt</span> file.
                      Content will be sent to backend and stored in the current
                      project memory.
                    </div>

                    <div className="mt-3">
                      <input
                        type="file"
                        accept=".txt"
                        onChange={handleFileUpload}
                        className={[
                          "w-full text-sm text-white/75",
                          "bg-white/[0.04] backdrop-blur",
                          "border border-white/10 rounded-xl p-2.5",
                          "file:mr-3 file:py-2 file:px-4",
                          "file:rounded-xl file:border-0",
                          "file:text-[11px] file:tracking-[0.22em] file:uppercase file:font-semibold",
                          "file:bg-cyan-500/15 file:text-cyan-200",
                          "hover:file:bg-cyan-500/20",
                          "cursor-pointer",
                        ].join(" ")}
                      />
                    </div>
                  </div>

                  <div className="mt-3 flex items-center justify-end gap-2">
                    <NeonButton
                      variant="cyan"
                      size="sm"
                      tone="glass"
                      onClick={onClose}
                      rightIcon={<X size={14} />}
                    >
                      DONE
                    </NeonButton>
                  </div>
                </Panel>
              </div>
            </div>
          </div>
        </Panel>
      </div>
    </div>
  );
}
