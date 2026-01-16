import React from "react";

/**
 * NeonButton
 * ----------
 * Cyber-neon glassmorphism button with optional glow variants.
 *
 * Props:
 * - children: ReactNode
 * - onClick?: () => void
 * - disabled?: boolean
 * - className?: string
 * - variant?: "cyan" | "purple" | "green" | "red" | "gray"
 * - size?: "sm" | "md" | "lg"
 * - tone?: "solid" | "ghost" | "glass"   (default "glass")
 * - leftIcon?: ReactNode
 * - rightIcon?: ReactNode
 * - title?: string (native tooltip)
 * - type?: "button" | "submit" | "reset"
 */
export default function NeonButton({
  children,
  onClick,
  disabled = false,
  className = "",
  variant = "cyan",
  size = "md",
  tone = "glass",
  leftIcon,
  rightIcon,
  title,
  type = "button",
}) {
  const variantMap = {
    cyan: {
      ring: "ring-cyan-400/30",
      border: "border-cyan-400/25",
      glow: "shadow-[0_0_18px_rgba(34,211,238,0.22)]",
      text: "text-cyan-100",
      hoverText: "hover:text-cyan-50",
      hoverBorder: "hover:border-cyan-400/45",
      hoverBg: "hover:bg-cyan-400/10",
      activeBg: "active:bg-cyan-400/15",
      solidBg: "bg-cyan-500/20 hover:bg-cyan-400/25",
    },
    purple: {
      ring: "ring-fuchsia-400/30",
      border: "border-fuchsia-400/25",
      glow: "shadow-[0_0_18px_rgba(232,121,249,0.20)]",
      text: "text-fuchsia-100",
      hoverText: "hover:text-fuchsia-50",
      hoverBorder: "hover:border-fuchsia-400/45",
      hoverBg: "hover:bg-fuchsia-400/10",
      activeBg: "active:bg-fuchsia-400/15",
      solidBg: "bg-fuchsia-500/20 hover:bg-fuchsia-400/25",
    },
    green: {
      ring: "ring-emerald-400/30",
      border: "border-emerald-400/25",
      glow: "shadow-[0_0_18px_rgba(52,211,153,0.20)]",
      text: "text-emerald-100",
      hoverText: "hover:text-emerald-50",
      hoverBorder: "hover:border-emerald-400/45",
      hoverBg: "hover:bg-emerald-400/10",
      activeBg: "active:bg-emerald-400/15",
      solidBg: "bg-emerald-500/20 hover:bg-emerald-400/25",
    },
    red: {
      ring: "ring-rose-400/30",
      border: "border-rose-400/25",
      glow: "shadow-[0_0_18px_rgba(244,63,94,0.18)]",
      text: "text-rose-100",
      hoverText: "hover:text-rose-50",
      hoverBorder: "hover:border-rose-400/45",
      hoverBg: "hover:bg-rose-400/10",
      activeBg: "active:bg-rose-400/15",
      solidBg: "bg-rose-500/20 hover:bg-rose-400/25",
    },
    gray: {
      ring: "ring-white/10",
      border: "border-white/10",
      glow: "shadow-[0_0_0_rgba(0,0,0,0)]",
      text: "text-white/80",
      hoverText: "hover:text-white/90",
      hoverBorder: "hover:border-white/15",
      hoverBg: "hover:bg-white/5",
      activeBg: "active:bg-white/8",
      solidBg: "bg-white/10 hover:bg-white/12",
    },
  };

  const sizeMap = {
    sm: "h-8 px-3 text-[11px]",
    md: "h-9 px-4 text-xs",
    lg: "h-10 px-5 text-[13px]",
  };

  const v = variantMap[variant] || variantMap.cyan;
  const s = sizeMap[size] || sizeMap.md;

  const toneClasses =
    tone === "solid"
      ? `${v.solidBg} ${v.border} ${v.glow}`
      : tone === "ghost"
        ? `bg-transparent ${v.border} ${v.hoverBorder}`
        : // glass (default)
          `bg-white/[0.04] backdrop-blur ${v.border} ${v.glow} ${v.hoverBg} ${v.activeBg} ${v.hoverBorder}`;

  return (
    <button
      type={type}
      title={title}
      onClick={onClick}
      disabled={disabled}
      className={[
        "relative inline-flex items-center justify-center gap-2",
        "rounded-xl border",
        "outline-none ring-1",
        v.ring,
        v.text,
        v.hoverText,
        "transition-all duration-150",
        "select-none",
        s,
        toneClasses,
        disabled
          ? "opacity-50 cursor-not-allowed shadow-none hover:bg-transparent hover:border-white/10"
          : "hover:translate-y-[-0.5px] active:translate-y-[0.5px]",
        className,
      ].join(" ")}
    >
      {/* subtle inner sheen */}
      <span className="pointer-events-none absolute inset-0 rounded-xl bg-gradient-to-b from-white/8 via-transparent to-transparent" />
      <span className="relative z-10 inline-flex items-center gap-2">
        {leftIcon ? <span className="shrink-0">{leftIcon}</span> : null}
        <span className="truncate">{children}</span>
        {rightIcon ? <span className="shrink-0">{rightIcon}</span> : null}
      </span>
    </button>
  );
}
