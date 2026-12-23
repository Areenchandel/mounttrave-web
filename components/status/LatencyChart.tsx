"use client";

import { useEffect, useRef, useState } from "react";
import { clock, dateTime } from "@/lib/status";

const H = 220, PAD = { t: 16, r: 16, b: 28, l: 56 };

function niceMax(v: number) {
  const mag = 10 ** Math.floor(Math.log10(Math.max(v, 1)));
  return [1, 2, 4, 5, 10].map((k) => k * mag).find((x) => x >= v)!;
}

/** Response time over the last 24 h. One series, so the heading names it and there is no legend. */
export function LatencyChart({ points }: { points: { at: string; ms: number }[] }) {
  const box = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(0);
  const [hover, setHover] = useState<number | null>(null);

  useEffect(() => {
    if (!box.current) return;
    const ro = new ResizeObserver(([e]) => setW(e.contentRect.width));
    ro.observe(box.current);
    return () => ro.disconnect();
  }, []);

  const t = points.map((p) => Date.parse(p.at));
  const t0 = t[0], span = Math.max(1, t[t.length - 1] - t0);
  const max = niceMax(Math.max(...points.map((p) => p.ms)));
  const x = (i: number) => PAD.l + ((t[i] - t0) / span) * (w - PAD.l - PAD.r);
  const y = (ms: number) => PAD.t + (1 - ms / max) * (H - PAD.t - PAD.b);
  const line = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(p.ms).toFixed(1)}`).join("");
  const at = hover ?? points.length - 1;

  const move = (e: React.PointerEvent<SVGSVGElement>) => {
    const px = e.clientX - e.currentTarget.getBoundingClientRect().left;
    setHover(points.reduce((best, _, i) => (Math.abs(x(i) - px) < Math.abs(x(best) - px) ? i : best), 0));
  };

  return (
    <div>
      <p className="text-sm text-muted">
        <span className="font-medium tabular-nums text-ink">{points[at].ms.toLocaleString("en-IN")} ms</span> · {dateTime(points[at].at)}{hover === null && " (latest)"}
      </p>
      <div ref={box} className="mt-4" style={{ height: H }}>
        {w > 0 && (
          <svg width={w} height={H} className="block touch-pan-y" onPointerMove={move} onPointerLeave={() => setHover(null)}
            role="img" aria-label="API response time over the last 24 hours. The same values are in the table below.">
            {[0, max / 2, max].map((v) => (
              <g key={v}>
                <line x1={PAD.l} x2={w - PAD.r} y1={y(v)} y2={y(v)} className="stroke-line" />
                <text x={PAD.l - 10} y={y(v) + 4} textAnchor="end" className="fill-muted text-[11px] tabular-nums">{v.toLocaleString("en-IN")}</text>
              </g>
            ))}
            <text x={PAD.l} y={H - 6} className="fill-muted text-[11px]">{clock(points[0].at)}</text>
            <text x={w - PAD.r} y={H - 6} textAnchor="end" className="fill-muted text-[11px]">{clock(points[points.length - 1].at)}</text>
            {hover !== null && <line x1={x(at)} x2={x(at)} y1={PAD.t} y2={H - PAD.b} className="stroke-line-strong" />}
            <path d={line} fill="none" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" className="stroke-accent" />
            <circle cx={x(at)} cy={y(points[at].ms)} r="5" strokeWidth="2" className="fill-accent stroke-surface" />
          </svg>
        )}
      </div>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-muted hover:text-ink">Show as a table</summary>
        <div className="mt-3 max-h-64 overflow-y-auto">
          <table className="w-full max-w-sm tabular-nums">
            <thead><tr className="text-left text-xs text-muted"><th className="py-1 font-medium">Time</th><th className="py-1 text-right font-medium">Response (ms)</th></tr></thead>
            <tbody>{[...points].reverse().map((p) => (
              <tr key={p.at} className="border-t border-line"><td className="py-1.5">{dateTime(p.at)}</td><td className="py-1.5 text-right">{p.ms.toLocaleString("en-IN")}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </details>
    </div>
  );
}
