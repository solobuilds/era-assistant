import React from "react";

/**
 * StatusPill
 * ----------
 * Compact neon indicator pill for statuses like:
 * - Connected / Disconnected
 * - Listening / Muted
 * - Browser: Ready / Busy / Error
 *
 * Props:
 * - label: string
 * - value?: string | ReactNode
 * - variant?: "cyan" | "green" | "purple" | "red" | "gray" | "yellow"
 * - dot?: boolean (default true)
 * - pulse?: boolean (default false)
 * - size?: "sm" | "md" (default "sm")
 * - title?: string (tooltip)
 * - className?: string
 */
export default function StatusPill({
  label,
  value,
  variant = "cyan",
  dot = true,
  pulse = false,
  size = "sm",
  title,
  className = "",
}) {
  const variantMap = {
    cyan: {
      dot: "bg-cyan-400",
      glow: "shadow-[0_0_14px_rgba(34,211,238,0.55)]",
      border: "border-cyan-400/20",
      bg: "bg-cyan-500/10",
      text: "text-cyan-100/90",
      subtext: "text-cyan-100/60",
    },
    green: {
      dot: "bg-emerald-400",
      glow: "shadow-[0_0_14px_rgba(52,211,153,0.50)]",
      border: "border-emerald-400/20",
      bg: "bg-emerald-500/10",
      text: "text-emerald-100/90",
      subtext: "text-emerald-100/60",
    },
    purple: {
      dot: "bg-fuchsia-400",
      glow: "shadow-[0_0_14px_rgba(232,121,249,0.50)]",
      border: "border-fuchsia-400/20",
      bg: "bg-fuchsia-500/10",
      text: "text-fuchsia-100/90",
      subtext: "text-fuchsia-100/60",
    },
    red: {
      dot: "bg-rose-400",
      glow: "shadow-[0_0_14px_rgba(244,63,94,0.45)]",
      border: "border-rose-400/20",
      bg: "bg-rose-500/10",
      text: "text-rose-100/90",
      subtext: "text-rose-100/60",
    },
    yellow: {
      dot: "bg-amber-300",
      glow: "shadow-[0_0_14px_rgba(252,211,77,0.35)]",
      border: "border-amber-300/20",
      bg: "bg-amber-500/10",
      text: "text-amber-100/90",
      subtext: "text-amber-100/60",
    },
    gray: {
      dot: "bg-white/50",
      glow: "shadow-none",
      border: "border-white/10",
      bg: "bg-white/5",
      text: "text-white/80",
      subtext: "text-white/55",
    },
  };

  const sizeMap = {
    sm: {
      wrap: "h-7 px-2.5 gap-2 text-[11px]",
      dot: "h-1.5 w-1.5",
      label: "tracking-[0.22em]",
      value: "text-[11px]",
    },
    md: {
      wrap: "h-8 px-3 gap-2.5 text-xs",
      dot: "h-2 w-2",
      label: "tracking-[0.22em]",
      value: "text-xs",
    },
  };

  const v = variantMap[variant] || variantMap.cyan;
  const s = sizeMap[size] || sizeMap.sm;

  return (
    <div
      title={title}
      className={[
        "inline-flex items-center rounded-full border",
        "backdrop-blur-md",
        v.border,
        v.bg,
        s.wrap,
        className,
      ].join(" ")}
    >
      {dot && (
        <span
          className={[
            "rounded-full",
            s.dot,
            v.dot,
            v.glow,
            pulse ? "animate-pulse" : "",
          ].join(" ")}
        />
      )}

      <span className={["uppercase font-semibold", v.text, s.label].join(" ")}>
        {label}
      </span>

      {value !== undefined && value !== null && (
        <span className={[v.subtext, "truncate", s.value].join(" ")}>
          {value}
        </span>
      )}
    </div>
  );
}
