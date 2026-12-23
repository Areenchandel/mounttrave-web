"use client";

import { motion, useReducedMotion } from "framer-motion";
import { useId, useState } from "react";
import { BOOKING, type Part, type Route } from "@/lib/architecture";

const BOXES: Record<Part, { x: number; y: number; w: number; h: number; name: string; note?: string }> = {
  browser: { x: 130, y: 8, w: 200, h: 54, name: "Browser" },
  vercel: { x: 8, y: 128, w: 150, h: 56, name: "Vercel", note: "Next.js site" },
  redis: { x: 8, y: 196, w: 150, h: 56, name: "Redis", note: "cache and limits" },
  api: { x: 196, y: 166, w: 112, h: 70, name: "API", note: "FastAPI" },
  worker: { x: 326, y: 166, w: 112, h: 70, name: "Worker", note: "Python" },
  departures: { x: 22, y: 352, w: 132, h: 78, name: "departures", note: "seats left" },
  bookings: { x: 164, y: 352, w: 132, h: 78, name: "bookings", note: "status" },
  jobs: { x: 306, y: 352, w: 132, h: 78, name: "jobs", note: "the queue" },
};
const ROUTES: Record<Route, string> = {
  open: "M170 62 V95 H83 V122",
  call: "M240 62 V160",
  cache: "M196 224 H164",
  reply: "M264 166 V68",
  seats: "M216 236 V294 H88 V346",
  book: "M240 236 V346",
  enqueue: "M264 236 V294 H342 V346",
  claim: "M402 352 V242",
  confirm: "M366 236 V274 H278 V346",
};

function Diagram({ step }: { step: number }) {
  const id = useId();
  const reduce = useReducedMotion();
  const { parts, routes, booking, title } = BOOKING[step];
  return (
    <svg viewBox="0 0 460 480" className="block w-full font-sans" role="img" aria-label={`Step ${step + 1}, ${title}: ${parts.map((p) => BOXES[p].name).join(", ")}`}>
      <defs>
        {(["idle", "on"] as const).map((k) => (
          <marker key={k} id={`${id}${k}`} viewBox="0 0 8 8" refX="4" refY="4" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto">
            <path d="M0 0 8 4 0 8z" className={k === "on" ? "fill-accent" : "fill-faint"} />
          </marker>
        ))}
      </defs>

      <rect x="182" y="128" width="270" height="124" rx="14" className="fill-canvas stroke-line-strong" />
      <text x="438" y="152" fontSize="14" textAnchor="end" className="fill-muted">Render, one container</text>
      <rect x="8" y="336" width="444" height="134" rx="14" className="fill-canvas stroke-line-strong" />
      <text x="22" y="455" fontSize="14" className="fill-muted">Neon, PostgreSQL</text>

      {(Object.keys(ROUTES) as Route[]).filter((r) => !routes.includes(r)).map((r) => (
        <path key={r} d={ROUTES[r]} fill="none" className="stroke-line-strong" markerEnd={`url(#${id}idle)`} />
      ))}
      {routes.map((r) => (
        <motion.path key={`${step}${r}`} d={ROUTES[r]} fill="none" strokeWidth="2.5" className="stroke-accent" markerEnd={`url(#${id}on)`}
          initial={reduce ? false : { pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 0.6, ease: "easeOut" }} />
      ))}

      {(Object.keys(BOXES) as Part[]).map((p) => {
        const { x, y, w, h, name, note } = BOXES[p];
        const on = parts.includes(p);
        const line = p === "bookings" && booking ? booking : note;
        return (
          <g key={p} textAnchor="middle">
            <rect x={x} y={y} width={w} height={h} rx="10" className={`transition-colors duration-300 ${on ? "fill-accent stroke-accent" : "fill-surface stroke-line-strong"}`} />
            <text x={x + w / 2} y={y + h / 2 + (line ? -4 : 6)} fontSize="17" fontWeight="500" className={on ? "fill-accent-ink" : "fill-ink"}>{name}</text>
            {line && <text x={x + w / 2} y={y + h / 2 + 18} fontSize="14" className={on ? "fill-accent-ink" : "fill-muted"}>{line}</text>}
          </g>
        );
      })}
    </svg>
  );
}

/** The six steps of a booking. Picking a step lights up the parts it uses. */
export function BookingFlow() {
  const [step, setStep] = useState(0);
  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,500px)_1fr] lg:gap-20">
      <div className="rounded-card bg-surface p-4 shadow-e1 sm:p-7"><Diagram step={step} /></div>
      <ol>
        {BOOKING.map((s, i) => {
          const open = i === step;
          return (
            <li key={s.title} className="border-t border-line last:border-b">
              <button type="button" onClick={() => setStep(i)} aria-expanded={open}
                className={`flex w-full items-baseline gap-4 py-4 text-left font-serif text-2xl leading-tight transition-colors ${open ? "text-ink" : "text-muted hover:text-ink"}`}>
                <span className="w-5 shrink-0 font-sans text-sm tabular-nums">{i + 1}</span>{s.title}
              </button>
              {open && <p className="max-w-xl pb-6 pl-9 leading-relaxed text-muted">{s.text}</p>}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
