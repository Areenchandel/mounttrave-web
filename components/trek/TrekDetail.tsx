"use client";

import { Check, ChevronDown, X } from "lucide-react";
import { useId, useState } from "react";
import { Photo } from "@/components/ui/Photo";
import { Button } from "@/components/ui/primitives";
import { daysLabel, feet, fmtDate, inr, metres } from "@/lib/api";
import type { Effort, JourneyDetail } from "@/lib/types";
import { useStoredList } from "@/lib/use-stored-list";
import { SeatBadge, type SeatStatus } from "./SeatBadge";

/** Thin-line altitude profile drawn as SVG; the high point is marked. */
function AltitudeProfile({ days }: { days: JourneyDetail["itinerary"] }) {
  const W = 400, H = 96, pad = 8;
  const max = Math.max(...days.map((d) => d.alt)), min = Math.min(...days.map((d) => d.alt)) - 400;
  const pts = days.map((d, i) => [pad + (i / Math.max(1, days.length - 1)) * (W - pad * 2), H - pad - ((d.alt - min) / (max - min)) * (H - pad * 2 - 14)]);
  const top = days.findIndex((d) => d.alt === max);
  const line = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(" ");
  const anchor = top === 0 ? "start" : top === days.length - 1 ? "end" : "middle";
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-24 w-full" role="img" aria-label={`Altitude profile peaking at ${max} metres on day ${top + 1}`}>
      <path d={`${line} L${W - pad} ${H} L${pad} ${H}Z`} fill="var(--accent)" opacity="0.08" />
      <path d={line} fill="none" stroke="var(--ink)" strokeWidth="1.25" vectorEffect="non-scaling-stroke" />
      {pts.map((p, i) => <circle key={i} cx={p[0]} cy={p[1]} r={i === top ? 3.5 : 2} fill={i === top ? "var(--accent)" : "var(--ink)"} />)}
      <text x={pts[top][0]} y={pts[top][1] - 8} textAnchor={anchor} fontSize="11" fill="var(--ink)">{metres(max)} m</text>
    </svg>
  );
}

function Itinerary({ days }: { days: JourneyDetail["itinerary"] }) {
  const id = useId();
  const [open, setOpen] = useState<number[]>([1]);
  const all = open.length === days.length;
  return (
    <section className="mt-8 border-t border-line px-6 pt-6">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-medium">Day by day</h3>
        <button type="button" onClick={() => setOpen(all ? [] : days.map((d) => d.day))} className="text-xs text-muted underline-offset-4 hover:text-ink hover:underline">{all ? "Collapse all" : "Expand all"}</button>
      </div>
      <ol className="mt-3 divide-y divide-line border-y border-line">
        {days.map((d) => {
          const on = open.includes(d.day);
          return (
            <li key={d.day}>
              <button type="button" aria-expanded={on} aria-controls={`${id}-${d.day}`} onClick={() => setOpen(on ? open.filter((x) => x !== d.day) : [...open, d.day])}
                className="grid w-full grid-cols-[48px_1fr_auto_16px] items-center gap-2 py-3.5 text-left text-sm">
                <span className="text-faint">Day {d.day}</span><span>{d.title}</span>
                <span className="tabular-nums text-muted">{metres(d.alt)} m</span>
                <ChevronDown className={`h-4 w-4 text-faint transition-transform ${on ? "rotate-180" : ""}`} />
              </button>
              <div id={`${id}-${d.day}`} hidden={!on} className="pb-4 pl-14 pr-6 text-sm leading-relaxed text-muted">{d.detail}</div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

const EFFORT: { key: Exclude<keyof Effort, "note">; label: string }[] = [
  { key: "fitness", label: "Fitness" }, { key: "terrain", label: "Terrain" }, { key: "altitude", label: "Altitude" }, { key: "cold", label: "Cold" },
];

function Breakdown({ journey: j }: { journey: JourneyDetail }) {
  const alts = j.itinerary.map((d) => d.alt);
  const climb = Math.max(0, ...alts.slice(1).map((a, i) => a - alts[i]));
  const facts = [
    { k: "Highest point", v: `${metres(j.max_altitude_m)} m`, s: `${feet(j.max_altitude_m)} ft` },
    { k: "Lowest point", v: `${metres(Math.min(...alts))} m`, s: `${feet(Math.min(...alts))} ft` },
    { k: "Biggest rise", v: climb ? `${metres(climb)} m` : "Day 1", s: climb ? "between two days" : "climb to camp" },
    ...(j.distance_km ? [{ k: "Distance", v: `${j.distance_km} km`, s: j.kind === "Road journey" ? "by road" : "on foot" }] : []),
  ];
  return (
    <section className="mt-8 border-t border-line px-6 pt-6">
      <h3 className="text-sm font-medium">Elevation and difficulty</h3>
      <AltitudeProfile days={j.itinerary} />
      <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-4">
        {facts.map((f) => <div key={f.k}><dt className="text-xs text-faint">{f.k}</dt><dd className="mt-1 text-sm">{f.v}<span className="block text-xs text-muted">{f.s}</span></dd></div>)}
      </dl>
      {j.effort && (
        <div className="mt-6 rounded-xl border border-line p-4">
          <p className="text-sm font-medium">{j.difficulty}</p>
          <p className="mt-1 text-sm leading-relaxed text-muted">{j.effort.note}</p>
          <dl className="mt-4 grid gap-x-8 gap-y-3 sm:grid-cols-2">
            {EFFORT.map(({ key, label }) => (
              <div key={key} className="flex items-center justify-between gap-4 text-sm">
                <dt className="text-muted">{label}</dt>
                <dd className="flex gap-1" role="img" aria-label={`${j.effort![key]} out of 5`}>
                  {[1, 2, 3, 4, 5].map((n) => <span key={n} className={`h-1.5 w-5 rounded-full ${n <= j.effort![key] ? "bg-accent" : "bg-line-strong opacity-50"}`} />)}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      )}
    </section>
  );
}

function Packing({ journey }: { journey: JourneyDetail }) {
  const { list, toggle } = useStoredList(`mt-packing:${journey.slug}`);
  const total = journey.packing.reduce((n, g) => n + g.items.length, 0);
  const done = journey.packing.reduce((n, g) => n + g.items.filter((i) => list.includes(i)).length, 0);
  return (
    <section className="mt-8 border-t border-line px-6 pt-6">
      <h3 className="flex justify-between text-sm font-medium">Packing checklist <span className="font-normal tabular-nums text-muted">{done} of {total} packed</span></h3>
      <div className="mt-4 grid gap-6 sm:grid-cols-2">
        {journey.packing.map((g) => (
          <fieldset key={g.group}>
            <legend className="mb-2 text-xs text-faint">{g.group}</legend>
            {g.items.map((i) => (
              <label key={i} className="flex cursor-pointer items-start gap-3 py-1.5 text-sm">
                <input type="checkbox" checked={list.includes(i)} onChange={() => toggle(i)} className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--accent)]" />
                <span className={list.includes(i) ? "text-faint line-through" : ""}>{i}</span>
              </label>
            ))}
          </fieldset>
        ))}
      </div>
    </section>
  );
}

export function TrekDetail({ journey: j, seats, titleId, onBook }: { journey: JourneyDetail; seats: SeatStatus; titleId: string; onBook: () => void }) {
  const next = j.departures.find((d) => d.seats_left > 0);
  return (
    <>
      <Photo photo={j.photo} className="mx-6 mt-6 aspect-[16/9] rounded-card" sizes="560px" />
      <div className="px-6 pt-6">
        <p className="text-xs text-muted">{j.destination_name}, {j.region} · {j.tagline}</p>
        <h2 id={titleId} className="mt-2 font-serif text-4xl leading-[1.05]">{j.name}</h2>
        <SeatBadge status={seats} departure={next} className="mt-4" />
        <p className="mt-4 text-sm leading-relaxed text-muted">{j.summary}</p>
        <dl className="mt-6 grid grid-cols-3 border-y border-line py-4 text-sm">
          <div><dt className="text-xs text-faint">Duration</dt><dd className="mt-1">{daysLabel(j)} days</dd></div>
          <div className="border-l border-line pl-4"><dt className="text-xs text-faint">Difficulty</dt><dd className="mt-1">{j.difficulty}</dd></div>
          <div className="border-l border-line pl-4"><dt className="text-xs text-faint">Best season</dt><dd className="mt-1">{j.best_season}</dd></div>
        </dl>
        <ul className="mt-5 space-y-2 text-sm">
          {j.highlights.map((h) => <li key={h} className="flex gap-3"><span className="mt-[7px] h-1.5 w-1.5 shrink-0 rotate-45 bg-accent" />{h}</li>)}
        </ul>
      </div>

      <Itinerary key={j.slug} days={j.itinerary} />
      <Breakdown journey={j} />

      <section className="mt-8 grid gap-6 border-t border-line px-6 pt-6 sm:grid-cols-2">
        <div>
          <h3 className="text-sm font-medium">Included</h3>
          <ul className="mt-3 space-y-2 text-sm">{j.includes.map((x) => <li key={x} className="flex gap-3"><Check className="mt-0.5 h-4 w-4 shrink-0 text-positive" />{x}</li>)}</ul>
        </div>
        <div>
          <h3 className="text-sm font-medium">Not included</h3>
          <ul className="mt-3 space-y-2 text-sm text-muted">{j.excludes.map((x) => <li key={x} className="flex gap-3"><X className="mt-0.5 h-4 w-4 shrink-0 text-faint" />{x}</li>)}</ul>
        </div>
      </section>

      <Packing journey={j} />

      <div className="sticky bottom-0 mt-8 flex items-center justify-between gap-4 border-t border-line bg-surface/95 px-6 py-4 backdrop-blur">
        <p className="text-xl font-medium tabular-nums">{inr(j.price)}<span className="ml-1 text-xs font-normal text-muted">per trekker</span>
          {next && <span className="block text-xs font-normal text-muted">Next batch {fmtDate(next.date, { day: "numeric", month: "short", year: "numeric" })}</span>}</p>
        <Button size="lg" onClick={onBook} disabled={!next}>{next ? "Choose dates" : "Sold out"}</Button>
      </div>
    </>
  );
}
