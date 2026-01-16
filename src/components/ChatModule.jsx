import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  MessageSquare,
  Send,
  TerminalSquare,
  X,
  CornerDownLeft,
} from "lucide-react";

/**
 * ChatModule (Cyber Neon Glass)
 * -----------------------------
 * Redesign goals:
 * - Cyber-neon glass panel (consistent with other new UI)
 * - Right-side dock friendly
 * - Invisible scrollbar + soft mask gradient for scroll area
 * - Clean message bubbles with role + timestamp
 *
 * NOTE:
 * This component DOES NOT reposition itself. You should place it on the right
 * from App.jsx by passing `position` (x,y).
 *
 * Anchor:
 * - We use `transform: translate(0, -50%)` so position.x/y is the TOP-RIGHT anchor's center-line.
 * - Recommended in App.jsx:
 *    position.chat = { x: window.innerWidth - 24, y: window.innerHeight / 2 }
 *    and set `dock="right"`
 *
 * Props (kept compatible):
 * - messages: [{ sender, text, time }]
 * - inputValue, setInputValue, handleSend (keyDown handler from App)
 * - position: { x, y }
 * - width, height optional
 * - isModularMode, activeDragElement, onMouseDown for drag behavior
 *
 * Optional props:
 * - dock: "right" | "center" (default "right")
 * - title: string (default "COMMAND CONSOLE")
 */
export default function ChatModule({
  messages = [],
  inputValue,
  setInputValue,
  handleSend,
  isModularMode,
  activeDragElement,
  position,
  width = 540,
  height = 320,
  onMouseDown,
  dock = "right",
  title = "COMMAND CONSOLE",
}) {
  const messagesEndRef = useRef(null);
  const [isFocused, setIsFocused] = useState(false);

  const visibleMessages = useMemo(() => {
    // Keep more messages now that we have a proper scroll area
    return (messages || []).slice(-50);
  }, [messages]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [visibleMessages]);

  const ringClass = useMemo(() => {
    if (!isModularMode) return "";
    return activeDragElement === "chat"
      ? "ring-2 ring-emerald-400/60"
      : "ring-1 ring-yellow-500/20";
  }, [isModularMode, activeDragElement]);

  const anchorTransform =
    dock === "right"
      ? "translate(-100%, -50%)" // right-docked: x is the right edge
      : "translate(-50%, -50%)"; // center anchor

  return (
    <div
      id="chat"
      onMouseDown={onMouseDown}
      className={[
        "absolute pointer-events-auto select-none",
        "rounded-2xl overflow-hidden",
        "border border-white/10",
        "bg-white/[0.04] backdrop-blur-2xl",
        "shadow-[0_24px_90px_rgba(0,0,0,0.60)]",
        ringClass,
      ].join(" ")}
      style={{
        left: position?.x ?? window.innerWidth - 24,
        top: position?.y ?? window.innerHeight / 2,
        transform: anchorTransform,
        width,
        height: Math.max(height || 0, 630),
      }}
    >
      {/* ambient glow */}
      <div className="pointer-events-none absolute -top-20 -left-20 h-64 w-64 rounded-full blur-3xl bg-gradient-to-br from-cyan-500/25 via-cyan-500/5 to-transparent" />
      <div className="pointer-events-none absolute inset-0 bg-[url('https://grainy-gradients.vercel.app/noise.svg')] opacity-[0.10] mix-blend-overlay" />
      <div className="pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r from-transparent via-cyan-400/45 to-transparent" />

      {/* header */}
      <div
        data-drag-handle
        className={[
          "relative z-10 flex items-center justify-between",
          "px-4 py-3",
          "border-b border-white/10",
          "bg-black/25",
          "cursor-grab active:cursor-grabbing",
        ].join(" ")}
      >
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <div className="h-2 w-2 rounded-full bg-cyan-400 shadow-[0_0_12px_rgba(34,211,238,0.65)]" />
            <div className="truncate text-xs tracking-[0.22em] font-semibold text-cyan-200/90">
              {title}
            </div>
          </div>
          <div className="mt-1 flex items-center gap-2 text-[11px] text-cyan-100/50">
            <TerminalSquare size={14} className="text-cyan-300/60" />
            <span className="truncate">
              Natural language → tools • confirmations for payment/delete only
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <div
            className={[
              "inline-flex items-center gap-2 rounded-full border",
              "border-white/10 bg-white/[0.03] px-2.5 h-7",
            ].join(" ")}
            title="Console status"
          >
            <span
              className={[
                "h-1.5 w-1.5 rounded-full",
                isFocused
                  ? "bg-emerald-400 shadow-[0_0_12px_rgba(52,211,153,0.5)]"
                  : "bg-cyan-400 shadow-[0_0_12px_rgba(34,211,238,0.5)]",
              ].join(" ")}
            />
            <span className="text-[11px] tracking-[0.22em] uppercase text-white/70">
              {isFocused ? "typing" : "ready"}
            </span>
          </div>

          {/* placeholder close (App controls visibility) */}
          <button
            type="button"
            className="opacity-60 hover:opacity-100 transition-opacity text-white/70 hover:text-white"
            title="Close (handled by parent)"
            onClick={(e) => e.preventDefault()}
          >
            <X size={16} />
          </button>
        </div>
      </div>

      {/* content */}
      <div className="relative z-10 flex flex-col h-[calc(100%-56px)]">
        {/* message list */}
        <div
          className={[
            "flex-1 overflow-y-auto px-4 py-3",
            "scrollbar-hide",
            "mask-image-gradient",
          ].join(" ")}
        >
          {visibleMessages.length === 0 ? (
            <div className="h-full flex items-center justify-center">
              <div className="text-xs text-white/40 flex items-center gap-2">
                <MessageSquare size={16} className="text-cyan-300/50" />
                <span>
                  Say:{" "}
                  <span className="text-white/70">
                    "youtube pe flyingdarkdev play karo"
                  </span>
                </span>
              </div>
            </div>
          ) : (
            <div className="space-y-2">
              {visibleMessages.map((msg, i) => {
                const sender = (msg?.sender || "System").toString();
                const text = (msg?.text || "").toString();
                const time = msg?.time || "";

                const isYou =
                  sender.toLowerCase() === "you" ||
                  sender.toLowerCase() === "user";

                return (
                  <div
                    key={i}
                    className={[
                      "flex",
                      isYou ? "justify-end" : "justify-start",
                    ].join(" ")}
                  >
                    <div
                      className={[
                        "max-w-[90%] rounded-2xl border",
                        "px-3 py-2",
                        "backdrop-blur",
                        isYou
                          ? "border-cyan-400/25 bg-cyan-500/10 shadow-[0_0_18px_rgba(34,211,238,0.12)]"
                          : "border-white/10 bg-white/[0.03]",
                      ].join(" ")}
                    >
                      <div className="flex items-center justify-between gap-3">
                        <div
                          className={[
                            "text-[11px] tracking-[0.20em] uppercase font-semibold",
                            isYou ? "text-cyan-200/90" : "text-white/70",
                          ].join(" ")}
                        >
                          {sender}
                        </div>
                        <div className="text-[10px] text-white/35 font-mono">
                          {time ? `[${time}]` : ""}
                        </div>
                      </div>
                      <div className="mt-1 text-[13px] leading-relaxed text-white/80 whitespace-pre-wrap break-words">
                        {text}
                      </div>
                    </div>
                  </div>
                );
              })}
              <div ref={messagesEndRef} />
            </div>
          )}
        </div>

        {/* input bar */}
        <div className="border-t border-white/10 bg-black/20 px-4 py-3">
          <div className="flex items-center gap-2">
            <div className="pointer-events-none text-cyan-400/70">
              <Send size={16} />
            </div>
            <input
              type="text"
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              onKeyDown={handleSend}
              onFocus={() => setIsFocused(true)}
              onBlur={() => setIsFocused(false)}
              placeholder="Type a command… (Enter)"
              className={[
                "flex-1 h-10 rounded-xl px-3",
                "bg-white/[0.04] backdrop-blur",
                "border border-white/10",
                "text-sm text-white/85 placeholder-white/35",
                "outline-none",
                "focus:border-cyan-400/30 focus:ring-1 focus:ring-cyan-400/20",
              ].join(" ")}
            />
            <div
              className="hidden sm:flex items-center gap-1 text-[11px] text-white/35"
              title="Press Enter to send"
            >
              <CornerDownLeft size={14} className="text-white/30" />
              <span className="tracking-[0.18em] uppercase">Enter</span>
            </div>
          </div>
        </div>
      </div>

      {/* modular mode label */}
      {isModularMode ? (
        <div
          className={[
            "absolute -top-6 left-0 text-xs font-bold tracking-widest",
            activeDragElement === "chat"
              ? "text-emerald-400"
              : "text-yellow-500/40",
          ].join(" ")}
        >
          CHAT MODULE
        </div>
      ) : null}
    </div>
  );
}
