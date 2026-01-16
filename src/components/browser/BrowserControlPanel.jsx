import React, { useEffect, useMemo, useRef, useState } from "react";
import Panel from "../ui/Panel";
import NeonButton from "../ui/NeonButton";
import StatusPill from "../ui/StatusPill";
import {
  Globe,
  Link as LinkIcon,
  Clipboard,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  Send,
  RotateCcw,
  ArrowLeft,
  ArrowRight,
  RefreshCw,
  MousePointerClick,
  ChevronsDown,
  ChevronsUp,
  Search,
} from "lucide-react";

/**
 * BrowserControlPanel (Cyber Neon Glass)
 * -------------------------------------
 * A drop-in replacement for the legacy "WEB_AGENT_VIEW" window.
 *
 * What it does:
 * - Shows current browser state (URL, last action, copied text status)
 * - Shows confirmation banner for payment/deletion actions (Confirm / Cancel)
 * - Provides quick command buttons for common actions (scroll, back/forward/refresh)
 * - Provides a command input that emits a socket event to backend
 * - Displays browser logs in a neon terminal-like view
 *
 * Integration expectations (frontend):
 * - You already receive backend stream via `socket.on('browser_frame', data)`
 *   where data: { image?: base64, log?: string }
 * - Optionally receive richer structured state via `socket.on('browser_state', state)`
 *   If you don't have it yet, the panel still works using logs + local optimistic state.
 *
 * Integration expectations (backend/socket events):
 * - This component emits:
 *   - `browser_control_command` with payload: { command: string, confirmed?: boolean }
 *   - `prompt_web_agent` fallback (optional compatibility) if you still use it
 *
 * Props:
 * - socket: socket.io client
 * - logs: string[] (latest logs)
 * - imageSrc?: string (optional screenshot base64)
 * - onClose?: () => void
 * - state?: object (optional structured browser state)
 *   {
 *     status?: "idle"|"busy"|"error"|"ready",
 *     url?: string,
 *     title?: string,
 *     last_action?: string,
 *     last_copied_text?: string|null,
 *     needs_confirmation?: boolean,
 *     confirmation_message?: string,
 *   }
 */
export default function BrowserControlPanel({
  socket,
  logs = [],
  imageSrc,
  onClose,
  state,
}) {
  const [input, setInput] = useState("");
  const [localStatus, setLocalStatus] = useState("ready");
  const [localUrl, setLocalUrl] = useState("");
  const [localLastAction, setLocalLastAction] = useState("");
  const [needsConfirmation, setNeedsConfirmation] = useState(false);
  const [confirmationMessage, setConfirmationMessage] = useState("");
  const [lastCopiedPresent, setLastCopiedPresent] = useState(false);
  const logsEndRef = useRef(null);

  // Auto-scroll logs
  useEffect(() => {
    if (logsEndRef.current) {
      logsEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [logs]);

  // Best-effort derive state from props + logs
  useEffect(() => {
    if (state && typeof state === "object") {
      if (state.status) setLocalStatus(state.status);
      if (state.url) setLocalUrl(state.url);
      if (state.last_action) setLocalLastAction(state.last_action);
      if (typeof state.needs_confirmation === "boolean") {
        setNeedsConfirmation(state.needs_confirmation);
      }
      if (state.confirmation_message) {
        setConfirmationMessage(state.confirmation_message);
      }
      if (
        typeof state.last_copied_text === "string" &&
        state.last_copied_text.trim()
      ) {
        setLastCopiedPresent(true);
      }
    }
  }, [state]);

  // Parse logs for common patterns (works even without structured state)
  useEffect(() => {
    const tail = (logs || []).slice(-8).join("\n").toLowerCase();

    if (tail.includes("browser control error") || tail.includes("error:")) {
      setLocalStatus((prev) => (prev === "busy" ? "error" : prev));
    }

    if (
      tail.includes("awaiting confirmation") ||
      tail.includes("confirmation required")
    ) {
      setNeedsConfirmation(true);
      setConfirmationMessage(
        "Sensitive action detected (payment/delete). Confirm (haan) or Cancel (nahi).",
      );
    }

    if (
      tail.includes("copied_text") ||
      tail.includes("copied text") ||
      tail.includes("copy_text")
    ) {
      setLastCopiedPresent(true);
    }

    // If we see a URL in logs, keep it
    const urlMatch = tail.match(/https?:\/\/[^\s]+/);
    if (urlMatch && urlMatch[0]) setLocalUrl(urlMatch[0]);
  }, [logs]);

  const statusPill = useMemo(() => {
    const s = (localStatus || "").toLowerCase();
    if (s === "busy")
      return {
        variant: "yellow",
        label: "BROWSER",
        value: "BUSY",
        pulse: true,
      };
    if (s === "error")
      return { variant: "red", label: "BROWSER", value: "ERROR", pulse: false };
    if (s === "idle")
      return { variant: "gray", label: "BROWSER", value: "IDLE", pulse: false };
    return { variant: "green", label: "BROWSER", value: "READY", pulse: false };
  }, [localStatus]);

  const sendCommand = (command, opts = {}) => {
    const cmd = (command || "").trim();
    if (!cmd) return;

    setLocalStatus("busy");
    setLocalLastAction(cmd);

    // Preferred: new dedicated event for browser control (you can wire server-side)
    if (socket?.emit) {
      socket.emit("browser_control_command", {
        command: cmd,
        confirmed: !!opts.confirmed,
      });

      // Backward compatibility: if your backend still listens on this
      // (safe to keep; server can ignore)
      socket.emit("prompt_web_agent", { prompt: cmd });
    }

    setInput("");
    // keep busy briefly; backend logs/state should correct it
    setTimeout(() => setLocalStatus("ready"), 1200);
  };

  const handleConfirm = () => {
    setNeedsConfirmation(false);
    setConfirmationMessage("");
    sendCommand("confirm", { confirmed: true });
  };

  const handleCancel = () => {
    setNeedsConfirmation(false);
    setConfirmationMessage("");
    sendCommand("cancel", { confirmed: false });
  };

  const quick = {
    openYoutube: () => sendCommand("youtube kholo"),
    googleSearch: () => sendCommand("google pe search karo"),
    scrollDown: () => sendCommand("neeche scroll karo"),
    scrollUp: () => sendCommand("upar scroll karo"),
    back: () => sendCommand("back"),
    forward: () => sendCommand("forward"),
    refresh: () => sendCommand("refresh"),
    playFirstVideo: () => sendCommand("pehla video play karo"),
  };

  return (
    <Panel
      title="BROWSER CONTROL"
      subtitle="Cyber Neon Glass • Chrome automation (NL → actions)"
      glow="cyan"
      padded={false}
      draggableHandle={true}
      right={
        <div className="flex items-center gap-2">
          <StatusPill
            label={statusPill.label}
            value={statusPill.value}
            variant={statusPill.variant}
            pulse={statusPill.pulse}
          />
          {typeof onClose === "function" && (
            <NeonButton
              variant="red"
              size="sm"
              tone="ghost"
              onClick={onClose}
              rightIcon={<XCircle size={14} />}
              title="Close"
            >
              CLOSE
            </NeonButton>
          )}
        </div>
      }
      className="w-full h-full"
      bodyClassName="p-4"
    >
      {/* Top summary strip */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <div className="rounded-xl border border-white/10 bg-white/[0.03] backdrop-blur p-3">
          <div className="flex items-center gap-2 text-cyan-200/80 text-[11px] tracking-[0.22em] uppercase">
            <Globe size={14} className="text-cyan-300/70" />
            Current URL
          </div>
          <div className="mt-2 flex items-start gap-2">
            <LinkIcon size={14} className="text-cyan-400/70 mt-[2px]" />
            <div className="text-xs text-white/80 break-all leading-snug">
              {localUrl || "—"}
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-white/10 bg-white/[0.03] backdrop-blur p-3">
          <div className="flex items-center gap-2 text-cyan-200/80 text-[11px] tracking-[0.22em] uppercase">
            <MousePointerClick size={14} className="text-cyan-300/70" />
            Last Action
          </div>
          <div className="mt-2 text-xs text-white/80 break-words">
            {localLastAction || state?.last_action || "—"}
          </div>
        </div>

        <div className="rounded-xl border border-white/10 bg-white/[0.03] backdrop-blur p-3">
          <div className="flex items-center gap-2 text-cyan-200/80 text-[11px] tracking-[0.22em] uppercase">
            <Clipboard size={14} className="text-cyan-300/70" />
            Clipboard Memory
          </div>
          <div className="mt-2 flex items-center gap-2">
            {lastCopiedPresent ? (
              <>
                <CheckCircle2 size={14} className="text-emerald-400" />
                <div className="text-xs text-emerald-100/80">
                  Ready to paste (“jo abhi copy kiya tha…”)
                </div>
              </>
            ) : (
              <>
                <XCircle size={14} className="text-white/40" />
                <div className="text-xs text-white/55">Nothing copied yet</div>
              </>
            )}
          </div>
        </div>
      </div>

      {/* Confirmation banner */}
      {needsConfirmation && (
        <div className="mt-4 rounded-2xl border border-rose-400/25 bg-rose-500/10 backdrop-blur p-4">
          <div className="flex items-start gap-3">
            <div className="mt-0.5">
              <AlertTriangle size={18} className="text-rose-300" />
            </div>
            <div className="min-w-0">
              <div className="text-[11px] tracking-[0.22em] uppercase text-rose-200/90 font-semibold">
                Confirmation Required
              </div>
              <div className="mt-1 text-sm text-rose-100/80">
                {confirmationMessage ||
                  "Payment/Delete action detected. Confirm to proceed or Cancel."}
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                <NeonButton
                  variant="green"
                  size="sm"
                  tone="solid"
                  onClick={handleConfirm}
                  leftIcon={<CheckCircle2 size={14} />}
                >
                  CONFIRM (HAAN)
                </NeonButton>
                <NeonButton
                  variant="red"
                  size="sm"
                  tone="glass"
                  onClick={handleCancel}
                  leftIcon={<XCircle size={14} />}
                >
                  CANCEL (NAHI)
                </NeonButton>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Quick actions */}
      <div className="mt-4 grid grid-cols-2 md:grid-cols-4 gap-2">
        <NeonButton
          variant="cyan"
          size="sm"
          tone="glass"
          onClick={quick.openYoutube}
          leftIcon={<Globe size={14} />}
          title="Open YouTube"
        >
          YOUTUBE
        </NeonButton>

        <NeonButton
          variant="cyan"
          size="sm"
          tone="glass"
          onClick={quick.googleSearch}
          leftIcon={<Search size={14} />}
          title="Open Google Search"
        >
          GOOGLE
        </NeonButton>

        <NeonButton
          variant="cyan"
          size="sm"
          tone="glass"
          onClick={quick.scrollDown}
          leftIcon={<ChevronsDown size={14} />}
          title="Scroll down"
        >
          SCROLL ↓
        </NeonButton>

        <NeonButton
          variant="cyan"
          size="sm"
          tone="glass"
          onClick={quick.scrollUp}
          leftIcon={<ChevronsUp size={14} />}
          title="Scroll up"
        >
          SCROLL ↑
        </NeonButton>

        <NeonButton
          variant="gray"
          size="sm"
          tone="glass"
          onClick={quick.back}
          leftIcon={<ArrowLeft size={14} />}
          title="Back"
        >
          BACK
        </NeonButton>

        <NeonButton
          variant="gray"
          size="sm"
          tone="glass"
          onClick={quick.forward}
          leftIcon={<ArrowRight size={14} />}
          title="Forward"
        >
          FORWARD
        </NeonButton>

        <NeonButton
          variant="gray"
          size="sm"
          tone="glass"
          onClick={quick.refresh}
          leftIcon={<RefreshCw size={14} />}
          title="Refresh"
        >
          REFRESH
        </NeonButton>

        <NeonButton
          variant="purple"
          size="sm"
          tone="glass"
          onClick={quick.playFirstVideo}
          leftIcon={<RotateCcw size={14} />}
          title="Play first visible video (YouTube)"
        >
          PLAY 1st
        </NeonButton>
      </div>

      {/* Optional screenshot area */}
      <div className="mt-4 grid grid-cols-1 lg:grid-cols-5 gap-3">
        <div className="lg:col-span-3 rounded-2xl border border-white/10 bg-black/30 backdrop-blur p-3">
          <div className="flex items-center justify-between gap-3">
            <div className="text-[11px] tracking-[0.22em] uppercase text-cyan-200/80 font-semibold">
              Live Preview
            </div>
            <div className="text-[11px] text-white/45">
              {imageSrc ? "Streaming" : "No screenshot (optional)"}
            </div>
          </div>

          <div className="mt-3 aspect-video rounded-xl overflow-hidden border border-white/10 bg-black flex items-center justify-center">
            {imageSrc ? (
              <img
                src={`data:image/png;base64,${imageSrc}`}
                alt="Browser preview"
                className="w-full h-full object-contain"
              />
            ) : (
              <div className="text-xs text-white/40">
                Waiting for browser frames…
              </div>
            )}
          </div>
        </div>

        {/* Command + logs */}
        <div className="lg:col-span-2 rounded-2xl border border-white/10 bg-black/30 backdrop-blur p-3 flex flex-col min-h-[340px]">
          <div className="flex items-center justify-between gap-3">
            <div className="text-[11px] tracking-[0.22em] uppercase text-cyan-200/80 font-semibold">
              Command Console
            </div>
            <StatusPill
              label="MODE"
              value="NL"
              variant="purple"
              dot={true}
              pulse={false}
              title="Natural language commands"
            />
          </div>

          <div className="mt-3 flex gap-2">
            <div className="flex-1 relative">
              <div className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-cyan-400/60">
                <Send size={14} />
              </div>
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") sendCommand(input);
                }}
                placeholder="Type: 'youtube pe flyingdarkdev play karo' / 'neeche scroll karo' / 'copy karo…'"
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
            <NeonButton
              variant="cyan"
              size="md"
              tone="solid"
              onClick={() => sendCommand(input)}
              disabled={!input.trim()}
              rightIcon={<Send size={14} />}
              title="Send command"
            >
              SEND
            </NeonButton>
          </div>

          <div className="mt-3 flex-1 rounded-xl border border-white/10 bg-black/50 overflow-hidden">
            <div className="px-3 py-2 border-b border-white/10 text-[11px] tracking-[0.22em] uppercase text-white/50">
              Logs
            </div>
            <div className="p-3 font-mono text-[11px] leading-relaxed overflow-y-auto max-h-[240px] text-emerald-300/80">
              {(logs || []).slice(-120).map((l, i) => (
                <div key={i} className="mb-1 break-words">
                  <span className="text-white/25 mr-2">
                    [{new Date().toLocaleTimeString().split(" ")[0]}]
                  </span>
                  <span>{l}</span>
                </div>
              ))}
              <div ref={logsEndRef} />
            </div>
          </div>
        </div>
      </div>
    </Panel>
  );
}
