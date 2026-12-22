"use client";

import { motion, useMotionValue, useSpring, useTransform } from "framer-motion";
import { useEffect } from "react";

const FAR = "M0 92 L70 70 L120 78 L190 40 L235 58 L290 22 L345 56 L400 44 L470 66 L530 30 L585 52 L650 38 L720 70 L780 54 L850 74 L920 48 L980 66 L1040 58 L1100 80 L1200 72";
const NEAR = "M0 110 L90 96 L150 102 L230 80 L300 94 L380 76 L450 98 L520 84 L600 100 L680 86 L760 104 L840 90 L930 102 L1010 88 L1090 100 L1200 94";

/** Hairline mountain silhouette used as a section divider; the two ridges drift apart with the cursor. */
export function RidgeLine({ className = "" }: { className?: string }) {
  const mx = useMotionValue(0);
  const sx = useSpring(mx, { stiffness: 60, damping: 20 });
  const farX = useTransform(sx, (v) => v * -14);
  const nearX = useTransform(sx, (v) => v * 22);

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const on = (e: PointerEvent) => mx.set(e.clientX / window.innerWidth - 0.5);
    window.addEventListener("pointermove", on, { passive: true });
    return () => window.removeEventListener("pointermove", on);
  }, [mx]);

  return (
    <svg viewBox="0 0 1200 120" preserveAspectRatio="none" className={`h-16 w-full text-line-strong sm:h-24 ${className}`} aria-hidden>
      <motion.path d={FAR} style={{ x: farX }} fill="none" stroke="currentColor" strokeWidth="1" vectorEffect="non-scaling-stroke" />
      <motion.path d={NEAR} style={{ x: nearX }} fill="none" stroke="currentColor" strokeWidth="1" strokeDasharray="2 5" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
