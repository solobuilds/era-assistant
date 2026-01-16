import React from "react";
import {
  Mic,
  MicOff,
  Settings,
  Power,
  Video,
  VideoOff,
  Hand,
  Lightbulb,
  Printer,
  Globe,
  Box,
  Monitor,
} from "lucide-react";

const ToolsModule = ({
  isConnected,
  isMuted,
  isVideoOn,
  isHandTrackingEnabled,
  showSettings,
  onTogglePower,
  onToggleMute,
  onToggleVideo,
  onToggleSettings,

  onToggleHand,
  onToggleKasa,
  showKasaWindow,
  onTogglePrinter,
  showPrinterWindow,
  onToggleCad,
  showCadWindow,
  onToggleBrowser,
  showBrowserWindow,

  onToggleSystem,
  showSystemWindow,

  activeDragElement,

  position,
  onMouseDown,
}) => {
  const IconButton = ({
    onClick,
    disabled,
    active,
    activeClass,
    inactiveClass,
    title,
    children,
  }) => (
    <button
      onClick={onClick}
      disabled={disabled}
      title={title}
      className={[
        "group relative p-3 rounded-full border transition-all duration-200",
        "backdrop-blur-xl bg-black/30",
        active ? activeClass : inactiveClass,
        disabled
          ? "opacity-40 cursor-not-allowed"
          : "hover:scale-[1.03] active:scale-[0.98]",
      ].join(" ")}
    >
      {/* inner sheen */}
      <span className="pointer-events-none absolute inset-0 rounded-full bg-gradient-to-b from-white/10 via-transparent to-transparent opacity-70" />
      {/* subtle ring */}
      <span className="pointer-events-none absolute inset-0 rounded-full ring-1 ring-white/10" />
      <span className="relative z-10">{children}</span>
    </button>
  );

  return (
    <div
      id="tools"
      onMouseDown={onMouseDown}
      className={[
        "absolute z-40",
        "px-3 py-4",
        "rounded-[28px]",
        "border border-white/10",
        "bg-white/[0.04] backdrop-blur-2xl",
        "shadow-[0_24px_80px_rgba(0,0,0,0.55)]",
      ].join(" ")}
      style={{
        left: position.x,
        top: position.y,
        transform: "translate(-50%, -50%)",
        pointerEvents: "auto",
      }}
    >
      {/* Neon edge + noise */}
      <div className="pointer-events-none absolute inset-0 rounded-[28px] bg-[url('https://grainy-gradients.vercel.app/noise.svg')] opacity-[0.10] mix-blend-overlay" />
      <div className="pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r from-transparent via-cyan-400/45 to-transparent" />
      <div className="pointer-events-none absolute inset-y-0 left-0 w-[2px] bg-gradient-to-b from-transparent via-cyan-400/25 to-transparent" />

      {/* Vertical dock */}
      <div className="relative z-10 flex flex-col items-center gap-3">
        <IconButton
          onClick={onTogglePower}
          active={isConnected}
          title="Power"
          activeClass="border-emerald-400/40 text-emerald-300 shadow-[0_0_18px_rgba(52,211,153,0.22)] bg-emerald-500/10"
          inactiveClass="border-white/10 text-white/60 hover:text-white/85 hover:border-white/15"
        >
          <Power size={22} />
        </IconButton>

        <IconButton
          onClick={onToggleMute}
          disabled={!isConnected}
          active={isConnected && isMuted}
          title={isMuted ? "Muted" : "Listening"}
          activeClass="border-rose-400/45 text-rose-300 shadow-[0_0_18px_rgba(244,63,94,0.18)] bg-rose-500/10"
          inactiveClass={
            isConnected
              ? "border-cyan-400/35 text-cyan-200 shadow-[0_0_18px_rgba(34,211,238,0.18)] bg-cyan-500/10 hover:bg-cyan-500/15"
              : "border-white/10 text-white/30"
          }
        >
          {isMuted ? <MicOff size={22} /> : <Mic size={22} />}
        </IconButton>

        <div className="w-10 h-px bg-white/10 my-1" />

        <IconButton
          onClick={onToggleVideo}
          active={isVideoOn}
          title="Camera"
          activeClass="border-fuchsia-400/40 text-fuchsia-200 shadow-[0_0_18px_rgba(232,121,249,0.18)] bg-fuchsia-500/10"
          inactiveClass="border-white/10 text-white/60 hover:text-white/85 hover:border-white/15"
        >
          {isVideoOn ? <Video size={22} /> : <VideoOff size={22} />}
        </IconButton>

        <IconButton
          onClick={onToggleHand}
          active={isHandTrackingEnabled}
          title="Hand Tracking"
          activeClass="border-amber-300/40 text-amber-200 shadow-[0_0_18px_rgba(252,211,77,0.14)] bg-amber-500/10"
          inactiveClass="border-white/10 text-white/60 hover:text-white/85 hover:border-white/15"
        >
          <Hand size={22} />
        </IconButton>

        <div className="w-10 h-px bg-white/10 my-1" />

        <IconButton
          onClick={onToggleSettings}
          active={showSettings}
          title="Settings"
          activeClass="border-cyan-300/40 text-cyan-200 shadow-[0_0_18px_rgba(34,211,238,0.20)] bg-cyan-500/10"
          inactiveClass="border-white/10 text-white/60 hover:text-white/85 hover:border-white/15"
        >
          <Settings size={22} />
        </IconButton>

        <IconButton
          onClick={onToggleKasa}
          active={showKasaWindow}
          title="Smart Devices"
          activeClass="border-amber-300/35 text-amber-200 shadow-[0_0_18px_rgba(252,211,77,0.14)] bg-amber-500/10"
          inactiveClass="border-white/10 text-white/60 hover:text-white/85 hover:border-white/15"
        >
          <Lightbulb size={22} />
        </IconButton>

        <IconButton
          onClick={onTogglePrinter}
          active={showPrinterWindow}
          title="3D Printer"
          activeClass="border-emerald-300/35 text-emerald-200 shadow-[0_0_18px_rgba(52,211,153,0.14)] bg-emerald-500/10"
          inactiveClass="border-white/10 text-white/60 hover:text-white/85 hover:border-white/15"
        >
          <Printer size={22} />
        </IconButton>

        <IconButton
          onClick={onToggleCad}
          active={showCadWindow}
          title="CAD"
          activeClass="border-cyan-300/35 text-cyan-200 shadow-[0_0_18px_rgba(34,211,238,0.18)] bg-cyan-500/10"
          inactiveClass="border-white/10 text-white/60 hover:text-white/85 hover:border-white/15"
        >
          <Box size={22} />
        </IconButton>

        <IconButton
          onClick={onToggleBrowser}
          active={showBrowserWindow}
          title="Browser Control"
          activeClass="border-cyan-300/35 text-cyan-200 shadow-[0_0_18px_rgba(34,211,238,0.18)] bg-cyan-500/10"
          inactiveClass="border-white/10 text-white/60 hover:text-white/85 hover:border-white/15"
        >
          <Globe size={22} />
        </IconButton>

        <IconButton
          onClick={onToggleSystem}
          active={showSystemWindow}
          title="System Tools"
          activeClass="border-cyan-300/35 text-cyan-200 shadow-[0_0_18px_rgba(34,211,238,0.18)] bg-cyan-500/10"
          inactiveClass="border-white/10 text-white/60 hover:text-white/85 hover:border-white/15"
        >
          <Monitor size={22} />
        </IconButton>
      </div>
    </div>
  );
};

export default ToolsModule;
