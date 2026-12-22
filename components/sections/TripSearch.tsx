"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Minus, Plus, Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { MONTHS } from "@/lib/api";
import type { Destination } from "@/lib/types";

export interface SearchValue {
  destination: string;
  month: number; // 0 = flexible
  guests: number;
}

type Field = "where" | "when" | "guests" | null;

const PANEL_POS = {
  where: "sm:right-auto sm:w-[380px]",
  when: "sm:left-1/2 sm:right-auto sm:w-[380px] sm:-translate-x-1/2",
  guests: "sm:left-auto sm:w-[340px]",
} as const;

/** Multi-field search pill: each segment opens its own panel; Esc or outside click closes it. */
export function TripSearch({ value, destinations, onChange, onSearch }: {
  value: SearchValue; destinations: Destination[]; onChange: (v: SearchValue) => void; onSearch: () => void;
}) {
  const [open, setOpen] = useState<Field>(null);
  const root = useRef<HTMLDivElement>(null);
  const set = (p: Partial<SearchValue>) => onChange({ ...value, ...p });

  useEffect(() => {
    const click = (e: MouseEvent) => { if (!root.current?.contains(e.target as Node)) setOpen(null); };
    const key = (e: KeyboardEvent) => e.key === "Escape" && setOpen(null);
    document.addEventListener("mousedown", click);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("mousedown", click); document.removeEventListener("keydown", key); };
  }, []);

  const destName = destinations.find((d) => d.slug === value.destination)?.name ?? "Anywhere";
  const seg = (f: Exclude<Field, null>) =>
    `flex min-w-0 flex-1 flex-col items-start justify-center rounded-full px-6 py-3 text-left transition ${open === f ? "bg-surface shadow-e2" : "hover:bg-[color-mix(in_srgb,var(--ink)_5%,transparent)]"}`;

  return (
    <div ref={root} className="relative w-full max-w-3xl">
      <div className={`flex flex-col gap-1 rounded-[28px] border border-line bg-surface/95 p-2 shadow-e3 backdrop-blur-xl sm:flex-row sm:items-center sm:rounded-full ${open ? "sm:bg-canvas/95" : ""}`}>
        <button type="button" className={seg("where")} onClick={() => setOpen(open === "where" ? null : "where")} aria-expanded={open === "where"}>
          <span className="text-xs font-medium text-ink">Where</span>
          <span className="truncate text-sm text-muted">{destName}</span>
        </button>
        <span className="hidden h-8 w-px bg-line sm:block" />
        <button type="button" className={seg("when")} onClick={() => setOpen(open === "when" ? null : "when")} aria-expanded={open === "when"}>
          <span className="text-xs font-medium text-ink">When</span>
          <span className="text-sm text-muted">{value.month ? `${MONTHS[value.month - 1]} 2027` : "Flexible"}</span>
        </button>
        <span className="hidden h-8 w-px bg-line sm:block" />
        <button type="button" className={seg("guests")} onClick={() => setOpen(open === "guests" ? null : "guests")} aria-expanded={open === "guests"}>
          <span className="text-xs font-medium text-ink">Guests</span>
          <span className="text-sm text-muted">{value.guests} {value.guests === 1 ? "guest" : "guests"}</span>
        </button>
        <button type="button" onClick={() => { setOpen(null); onSearch(); }}
          className="flex h-12 shrink-0 items-center justify-center gap-2 rounded-full bg-accent px-6 text-sm font-medium text-accent-ink transition hover:brightness-110 sm:h-14 sm:w-14 sm:px-0 md:w-auto md:px-6">
          <Search className="h-4 w-4" /> <span className="sm:hidden md:inline">Search</span>
        </button>
      </div>

      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: 8, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 8, scale: 0.98 }}
            transition={{ duration: 0.18 }}
            className={`absolute bottom-full left-0 right-0 z-30 mb-3 rounded-3xl border border-line bg-surface p-3 text-ink shadow-e3 ${PANEL_POS[open]}`}
          >
            {open === "where" && (
              <ul className="grid gap-1" role="listbox" aria-label="Destination">
                {[{ slug: "", name: "Anywhere", region: "All four regions" }, ...destinations].map((d) => (
                  <li key={d.slug}>
                    <button role="option" aria-selected={value.destination === d.slug}
                      onClick={() => { set({ destination: d.slug }); setOpen("when"); }}
                      className={`flex w-full items-center justify-between rounded-2xl px-4 py-3 text-left transition hover:bg-canvas ${value.destination === d.slug ? "bg-canvas" : ""}`}>
                      <span><span className="block text-sm font-medium">{d.name}</span><span className="text-xs text-muted">{d.region}</span></span>
                      {"best_season" in d && <span className="text-xs text-faint">Best {d.best_season}</span>}
                    </button>
                  </li>
                ))}
              </ul>
            )}
            {open === "when" && (
              <div>
                <p className="px-2 pb-3 pt-1 text-xs text-muted">Departures in 2027</p>
                <div className="grid grid-cols-4 gap-1">
                  {["Any", ...MONTHS].map((m, i) => (
                    <button key={m} onClick={() => { set({ month: i }); setOpen("guests"); }}
                      className={`h-11 rounded-xl text-sm transition ${value.month === i ? "bg-accent text-accent-ink" : "hover:bg-canvas"}`}>{m}</button>
                  ))}
                </div>
              </div>
            )}
            {open === "guests" && (
              <div className="flex items-center justify-between px-3 py-2">
                <div><p className="text-sm font-medium">Guests</p><p className="text-xs text-muted">Groups are capped at 12–15</p></div>
                <div className="flex items-center gap-4">
                  <button aria-label="Fewer guests" disabled={value.guests <= 1} onClick={() => set({ guests: value.guests - 1 })}
                    className="grid h-10 w-10 place-items-center rounded-full border border-line-strong disabled:opacity-30"><Minus className="h-4 w-4" /></button>
                  <span className="w-5 text-center tabular-nums">{value.guests}</span>
                  <button aria-label="More guests" disabled={value.guests >= 8} onClick={() => set({ guests: value.guests + 1 })}
                    className="grid h-10 w-10 place-items-center rounded-full border border-line-strong disabled:opacity-30"><Plus className="h-4 w-4" /></button>
                </div>
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
