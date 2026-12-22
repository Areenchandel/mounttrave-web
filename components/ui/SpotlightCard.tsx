"use client";

import { motion, useMotionValue, useSpring, useTransform } from "framer-motion";
import { useRef, type ReactNode } from "react";

/**
 * Card with a soft cursor spotlight and a restrained 3D tilt (max 3°).
 * Tilt only runs on fine pointers; keyboard and touch get the static card.
 */
export function SpotlightCard({ children, className = "", onClick, label }: {
  children: ReactNode; className?: string; onClick?: () => void; label?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const px = useMotionValue(0.5), py = useMotionValue(0.5);
  const sx = useSpring(px, { stiffness: 200, damping: 22 }), sy = useSpring(py, { stiffness: 200, damping: 22 });
  const rotateY = useTransform(sx, [0, 1], [-3, 3]);
  const rotateX = useTransform(sy, [0, 1], [3, -3]);

  const move = (e: React.PointerEvent) => {
    if (e.pointerType !== "mouse" || !ref.current) return;
    const r = ref.current.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
    px.set(x); py.set(y);
    ref.current.style.setProperty("--mx", `${x * 100}%`);
    ref.current.style.setProperty("--my", `${y * 100}%`);
  };

  return (
    <div style={{ perspective: 1200 }} className="h-full">
      <motion.div
        ref={ref}
        onPointerMove={move}
        onPointerLeave={() => { px.set(0.5); py.set(0.5); }}
        style={{ rotateX, rotateY }}
        className={`group relative h-full overflow-hidden rounded-card bg-surface shadow-e1 transition-shadow duration-300 hover:shadow-e2 ${className}`}
      >
        <div
          className="pointer-events-none absolute inset-0 z-10 rounded-card opacity-0 transition-opacity duration-300 group-hover:opacity-100"
          style={{ background: "radial-gradient(420px circle at var(--mx,50%) var(--my,50%), color-mix(in srgb, var(--accent) 10%, transparent), transparent 60%)" }}
        />
        {onClick && (
          <button onClick={onClick} className="absolute inset-0 z-20 rounded-card" aria-label={label}>
            <span className="sr-only">{label}</span>
          </button>
        )}
        {children}
      </motion.div>
    </div>
  );
}
