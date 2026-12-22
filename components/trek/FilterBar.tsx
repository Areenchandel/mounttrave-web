"use client";

import { ArrowUpDown, Heart, Search, SlidersHorizontal, X } from "lucide-react";
import { useState } from "react";
import { inr } from "@/lib/api";
import { LEVELS, PRICE_STEP, REGIONS, SEASONS, SORTS, type Filters, type SortId } from "@/lib/filters";

const chip = (on: boolean) =>
  `h-10 rounded-full border px-4 text-sm transition ${on ? "border-ink bg-ink text-canvas" : "border-line text-muted hover:border-line-strong hover:text-ink"}`;

function ChipGroup<T extends string>({ label, all, options, value, onChange }: {
  label: string; all: string; options: readonly T[]; value: T | ""; onChange: (v: T | "") => void;
}) {
  return (
    <div role="group" aria-label={label}>
      <p className="mb-3 text-xs font-medium">{label}</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" aria-pressed={!value} onClick={() => onChange("")} className={chip(!value)}>{all}</button>
        {options.map((o) => (
          <button type="button" key={o} aria-pressed={value === o} onClick={() => onChange(value === o ? "" : o)} className={chip(value === o)}>{o}</button>
        ))}
      </div>
    </div>
  );
}

function PriceRange({ bounds, value, onChange }: { bounds: [number, number]; value: [number, number] | null; onChange: (v: [number, number] | null) => void }) {
  const [min, max] = bounds;
  const [lo, hi] = value ?? bounds;
  const pct = (n: number) => ((n - min) / Math.max(1, max - min)) * 100;
  const set = (a: number, b: number) => onChange(a <= min && b >= max ? null : [a, b]);
  const common = { type: "range", min, max, step: PRICE_STEP } as const;
  return (
    <div role="group" aria-label="Price range">
      <p className="mb-3 flex justify-between gap-4 text-xs"><span className="font-medium">Price per trekker</span><span className="tabular-nums text-muted">{inr(lo)} to {inr(hi)}</span></p>
      <div className="range-dual relative mt-5 h-6">
        <span className="absolute inset-x-0 top-[11px] h-0.5 rounded-full bg-line-strong" />
        <span className="absolute top-[11px] h-0.5 rounded-full bg-ink" style={{ left: `${pct(lo)}%`, right: `${100 - pct(hi)}%` }} />
        {/* When both thumbs sit at the top end, the lower one goes on top so it can be dragged back. */}
        <input {...common} aria-label="Lowest price" aria-valuetext={inr(lo)} value={lo} style={{ zIndex: lo > (min + max) / 2 ? 2 : 1 }}
          onChange={(e) => set(Math.min(Number(e.target.value), hi), hi)} />
        <input {...common} aria-label="Highest price" aria-valuetext={inr(hi)} value={hi} style={{ zIndex: 1 }}
          onChange={(e) => set(lo, Math.max(Number(e.target.value), lo))} />
      </div>
    </div>
  );
}

export function FilterBar({ value, bounds, savedCount, onChange }: {
  value: Filters; bounds: [number, number]; savedCount: number; onChange: (v: Filters) => void;
}) {
  const [open, setOpen] = useState(false); // only matters on small screens
  const set = (p: Partial<Filters>) => onChange({ ...value, ...p });
  const count = [value.region, value.difficulty, value.season, value.price].filter(Boolean).length;

  return (
    <div className="mb-8 rounded-card bg-surface p-4 shadow-e1 sm:p-6">
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative min-w-full flex-1 sm:min-w-[260px]">
          <Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-faint" />
          <label htmlFor="trek-search" className="sr-only">Search treks</label>
          <input id="trek-search" type="text" value={value.q} onChange={(e) => set({ q: e.target.value })} autoComplete="off"
            placeholder="Search by trek, place or feature"
            className="h-12 w-full rounded-full border border-line bg-canvas pl-11 pr-11 text-base text-ink transition placeholder:text-faint focus:border-ink focus:outline-none sm:text-sm" />
          {value.q && (
            <button type="button" aria-label="Clear search" onClick={() => set({ q: "" })}
              className="absolute right-2 top-1/2 grid h-8 w-8 -translate-y-1/2 place-items-center rounded-full text-muted hover:text-ink"><X className="h-4 w-4" /></button>
          )}
        </div>
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} aria-controls="trek-filters"
          className="inline-flex h-12 flex-1 items-center justify-center gap-2 rounded-full border border-line px-4 text-sm sm:flex-none lg:hidden">
          <SlidersHorizontal className="h-4 w-4" /> Filters{count ? ` (${count})` : ""}
        </button>
        <div className="relative order-last min-w-full sm:order-none sm:min-w-0">
          <ArrowUpDown className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-faint" />
          <label htmlFor="trek-sort" className="sr-only">Sort by</label>
          <select id="trek-sort" value={value.sort} onChange={(e) => set({ sort: e.target.value as SortId })}
            className="h-12 w-full appearance-none rounded-full border border-line bg-surface pl-11 pr-5 text-sm text-ink transition hover:border-line-strong">
            {SORTS.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
          </select>
        </div>
        <button type="button" aria-pressed={value.savedOnly} onClick={() => set({ savedOnly: !value.savedOnly })}
          className={`inline-flex h-12 flex-1 items-center justify-center gap-2 rounded-full border px-4 sm:flex-none text-sm transition ${value.savedOnly ? "border-ink bg-ink text-canvas" : "border-line hover:border-line-strong"}`}>
          <Heart className={`h-4 w-4 ${value.savedOnly ? "fill-current" : ""}`} /> Saved <span className="tabular-nums">{savedCount}</span>
        </button>
      </div>
      <div id="trek-filters" className={`${open ? "grid" : "hidden"} mt-6 gap-x-10 gap-y-6 border-t border-line pt-6 lg:grid lg:grid-cols-2`}>
        <ChipGroup label="Region" all="All regions" options={REGIONS} value={value.region} onChange={(region) => set({ region })} />
        <ChipGroup label="Difficulty" all="Any level" options={LEVELS} value={value.difficulty} onChange={(difficulty) => set({ difficulty })} />
        <ChipGroup label="Season" all="Any season" options={SEASONS} value={value.season} onChange={(season) => set({ season })} />
        <PriceRange bounds={bounds} value={value.price} onChange={(price) => set({ price })} />
      </div>
    </div>
  );
}
