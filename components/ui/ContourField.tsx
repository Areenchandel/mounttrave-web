"use client";

import { useEffect, useRef } from "react";

interface Props {
  className?: string;
  /** Ring centres as fractions of width/height. */
  peaks?: { x: number; y: number; rings: number }[];
  /** Stroke colour; defaults to the theme's contour token. */
  stroke?: string;
  /** Radius of the cursor's influence, in px. */
  reach?: number;
  seed?: number;
}

const N = 120; // points per ring
const DEFAULT_PEAKS = [{ x: 0.78, y: 0.32, rings: 16 }, { x: 0.12, y: 0.9, rings: 10 }];

/**
 * Topographic contour lines that bend gently away from the cursor, like a lens over a map.
 * Pure SVG + requestAnimationFrame; idles when the pointer is still or the field is off-screen.
 */
export function ContourField({
  className = "",
  peaks = DEFAULT_PEAKS,
  stroke = "var(--contour)",
  reach = 220,
  seed = 3,
}: Props) {
  const svg = useRef<SVGSVGElement>(null);

  useEffect(() => {
    const el = svg.current;
    if (!el) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const paths = Array.from(el.querySelectorAll<SVGPathElement>("path"));
    let w = 0, h = 0, raf = 0, visible = true;
    const target = { x: -9999, y: -9999 }, cur = { x: -9999, y: -9999 };

    // Seeded smooth wobble so rings nest like real terrain.
    let s = seed;
    const rnd = () => ((s = (Math.imul(s, 1664525) + 1013904223) >>> 0) / 4294967296);
    const harmonics = peaks.map(() => Array.from({ length: 4 }, (_, k) => ({ f: k + 2, a: 0.16 / (k + 1), p: rnd() * Math.PI * 2 })));
    const base: [number, number][][] = [];

    const build = () => {
      base.length = 0;
      const unit = Math.max(w, h) / 34;
      peaks.forEach((pk, pi) => {
        for (let r = 0; r < pk.rings; r++) {
          const pts: [number, number][] = [];
          for (let i = 0; i < N; i++) {
            const t = (i / N) * Math.PI * 2;
            let m = 1;
            for (const hm of harmonics[pi]) m += hm.a * Math.sin(hm.f * t + hm.p + r * 0.09 * hm.f);
            const rad = (r + 1) * unit * m * (1 + r * 0.035);
            pts.push([pk.x * w + Math.cos(t) * rad * 1.25, pk.y * h + Math.sin(t) * rad * 0.85]);
          }
          base.push(pts);
        }
      });
    };

    const draw = () => {
      base.forEach((pts, idx) => {
        const p = pts.map(([x, y]) => {
          const dx = x - cur.x, dy = y - cur.y, d = Math.hypot(dx, dy);
          if (d > reach || d === 0) return [x, y];
          const f = (1 - d / reach) ** 2 * 26;
          return [x + (dx / d) * f, y + (dy / d) * f];
        });
        // Closed Catmull-Rom spline -> cubic Béziers.
        let dStr = `M${p[0][0].toFixed(1)} ${p[0][1].toFixed(1)}`;
        for (let i = 0; i < N; i++) {
          const p0 = p[(i - 1 + N) % N], p1 = p[i], p2 = p[(i + 1) % N], p3 = p[(i + 2) % N];
          dStr += `C${(p1[0] + (p2[0] - p0[0]) / 6).toFixed(1)} ${(p1[1] + (p2[1] - p0[1]) / 6).toFixed(1)} ${(p2[0] - (p3[0] - p1[0]) / 6).toFixed(1)} ${(p2[1] - (p3[1] - p1[1]) / 6).toFixed(1)} ${p2[0].toFixed(1)} ${p2[1].toFixed(1)}`;
        }
        paths[idx]?.setAttribute("d", dStr + "Z");
      });
    };

    const tick = () => {
      raf = 0;
      cur.x += (target.x - cur.x) * 0.12;
      cur.y += (target.y - cur.y) * 0.12;
      draw();
      if (Math.abs(target.x - cur.x) + Math.abs(target.y - cur.y) > 0.5) raf = requestAnimationFrame(tick);
    };
    const kick = () => { if (!raf && visible) raf = requestAnimationFrame(tick); };

    const resize = () => {
      const r = el.getBoundingClientRect();
      w = r.width; h = r.height;
      el.setAttribute("viewBox", `0 0 ${w} ${h}`);
      build(); draw();
    };
    const onMove = (e: PointerEvent) => {
      const r = el.getBoundingClientRect();
      const x = e.clientX - r.left, y = e.clientY - r.top;
      const inside = x > -reach && y > -reach && x < w + reach && y < h + reach;
      target.x = inside ? x : -9999; target.y = inside ? y : -9999;
      if (cur.x < -9000 && inside) { cur.x = x; cur.y = y + reach; }
      kick();
    };

    const ro = new ResizeObserver(resize);
    ro.observe(el);
    const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; });
    io.observe(el);
    if (!reduced) window.addEventListener("pointermove", onMove, { passive: true });
    return () => { ro.disconnect(); io.disconnect(); window.removeEventListener("pointermove", onMove); cancelAnimationFrame(raf); };
  }, [peaks, reach, seed]);

  let k = 0;
  return (
    <svg ref={svg} className={`pointer-events-none ${className}`} aria-hidden preserveAspectRatio="none">
      {peaks.flatMap((pk) =>
        Array.from({ length: pk.rings }, (_, r) => (
          // Every fifth line is an "index contour", drawn heavier as on survey maps.
          <path key={k++} fill="none" stroke={stroke} strokeWidth={r % 5 === 4 ? 1.4 : 0.8} vectorEffect="non-scaling-stroke" />
        )),
      )}
    </svg>
  );
}
