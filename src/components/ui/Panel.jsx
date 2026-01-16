import React from "react";

/**
 * Panel
 * -----
 * Reusable cyber-neon glassmorphism container.
 *
 * Usage:
 *   <Panel title="BROWSER CONTROL" subtitle="Chrome • Live" right={<MyButtons/>}>
 *     ...
 *   </Panel>
 *
 * Props:
 * - title?: string | ReactNode
 * - subtitle?: string | ReactNode
 * - right?: ReactNode  (right side header content)
 * - children: ReactNode
 * - className?: string (outer wrapper)
 * - bodyClassName?: string (body area)
 * - glow?: "cyan" | "purple" | "green" | "none"
 * - padded?: boolean (default true)
 * - draggableHandle?: boolean (adds data-drag-handle on header)
 */
export default function Panel({
  title,
  subtitle,
  right,
  children,
  className = "",
  bodyClassName = "",
  glow = "cyan",
  padded = true,
  draggableHandle = false,
}) {
  const glowMap = {
    cyan: "from-cyan-500/30 via-cyan-500/5 to-transparent",
    purple: "from-fuchsia-500/30 via-fuchsia-500/5 to-transparent",
    green: "from-emerald-500/30 via-emerald-500/5 to-transparent",
    none: "from-transparent via-transparent to-transparent",
  };

  const glowGradient = glowMap[glow] || glowMap.cyan;

  return (
    <div
      className={[
        "relative rounded-2xl overflow-hidden",
        "border border-white/10",
        "bg-white/[0.04] backdrop-blur-xl",
        "shadow-[0_20px_80px_rgba(0,0,0,0.55)]",
        className,
      ].join(" ")}
    >
      {/* Ambient glow */}
      <div
        className={[
          "pointer-events-none absolute -top-24 -left-24 h-72 w-72 rounded-full blur-3xl",
          "bg-gradient-to-br",
          glowGradient,
        ].join(" ")}
      />
      <div className="pointer-events-none absolute inset-0 bg-[url('https://grainy-gradients.vercel.app/noise.svg')] opacity-[0.10] mix-blend-overlay" />

      {/* Top neon edge */}
      <div className="pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r from-transparent via-cyan-400/50 to-transparent" />

      {/* Header */}
      {(title || subtitle || right) && (
        <div
          {...(draggableHandle ? { "data-drag-handle": true } : {})}
          className={[
            "relative z-10 flex items-center justify-between",
            "px-4 py-3",
            "border-b border-white/10",
            "bg-black/20",
            draggableHandle ? "cursor-grab active:cursor-grabbing" : "",
          ].join(" ")}
        >
          <div className="min-w-0">
            {title && (
              <div className="flex items-center gap-2">
                <div className="h-2 w-2 rounded-full bg-cyan-400 shadow-[0_0_12px_rgba(34,211,238,0.65)]" />
                <div className="truncate text-xs tracking-[0.22em] font-semibold text-cyan-200/90">
                  {title}
                </div>
              </div>
            )}
            {subtitle && (
              <div className="mt-1 truncate text-[11px] tracking-wide text-cyan-100/50">
                {subtitle}
              </div>
            )}
          </div>

          {right && <div className="shrink-0 pl-3">{right}</div>}
        </div>
      )}

      {/* Body */}
      <div
        className={[
          "relative z-10",
          padded ? "p-4" : "",
          bodyClassName,
        ].join(" ")}
      >
        {children}
      </div>

      {/* Bottom neon edge */}
      <div className="pointer-events-none absolute inset-x-0 bottom-0 h-[1px] bg-gradient-to-r from-transparent via-white/10 to-transparent" />
    </div>
  );
}
