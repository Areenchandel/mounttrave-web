"use client";

import { useState } from "react";
import { fmtDate } from "@/lib/api";
import { BUDGET_S, duration, percent, SLO, type DayUptime, type MonitorReport } from "@/lib/status";

const tone = (u: number | null) => (u === null ? "bg-line" : u >= 100 ? "bg-positive" : "bg-warning");
const label = (u: number | null) => (u === null ? "Not monitored yet" : `${percent(u)} up`);

function DayBars({ days }: { days: DayUptime[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const shown = hover === null ? null : days[hover];
  return (
    <div>
      <div className="flex h-10 items-stretch" onPointerLeave={() => setHover(null)} aria-hidden>
        {days.map((d, i) => (
          <div key={d.date} className="flex-1 px-px" onPointerEnter={() => setHover(i)} onPointerDown={() => setHover(i)}>
            <div className={`h-full rounded-[3px] transition-opacity ${tone(d.uptime)} ${hover !== null && hover !== i ? "opacity-50" : ""}`} />
          </div>
        ))}
      </div>
      <div className="mt-3 flex min-h-5 flex-wrap justify-between gap-x-4 text-xs text-muted">
        {shown
          ? <span><span className="font-medium text-ink">{label(shown.uptime)}</span> · {fmtDate(shown.date)}</span>
          : <><span>{SLO.days} days ago</span><span>Today</span></>}
      </div>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-muted hover:text-ink">Show as a table</summary>
        <table className="mt-3 w-full max-w-sm tabular-nums">
          <thead><tr className="text-left text-xs text-muted"><th className="py-1 font-medium">Day (IST)</th><th className="py-1 text-right font-medium">Uptime</th></tr></thead>
          <tbody>
            {days.filter((d) => d.uptime !== null).reverse().map((d) => (
              <tr key={d.date} className="border-t border-line"><td className="py-1.5">{fmtDate(d.date)}</td><td className="py-1.5 text-right">{percent(d.uptime!)}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}

const Key = ({ tone: t, children }: { tone: string; children: string }) => (
  <span className="inline-flex items-center gap-2"><span className={`h-2.5 w-2.5 rounded-[3px] ${t}`} />{children}</span>
);

export function UptimePanel({ api, site }: { api: MonitorReport; site?: MonitorReport }) {
  const short = api.observed_s < SLO.days * 86_400;
  const left = api.down_s === null ? null : BUDGET_S - api.down_s;
  const leftPct = left === null ? 0 : Math.max(0, (left / BUDGET_S) * 100);
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_1.6fr]">
      <div className="flex flex-col rounded-card bg-surface p-7 shadow-e1 sm:p-8">
        <p className="eyebrow">API uptime</p>
        <p className="mt-3 font-serif text-[clamp(3rem,6vw,4.5rem)] leading-none">{api.uptime === null ? "–" : percent(api.uptime)}</p>
        <p className="mt-3 text-sm text-muted">
          {short ? `Over the ${duration(api.observed_s)} monitored so far.` : `Over the last ${SLO.days} days.`} Target: {SLO.target}%.
        </p>
        <div className="mt-auto pt-10">
          <div className="flex items-baseline justify-between gap-4 text-sm">
            <span className="font-medium">Error budget left</span>
            <span className="tabular-nums">{left === null ? "–" : left >= 0 ? duration(left) : `Overspent by ${duration(-left)}`}</span>
          </div>
          <div className="mt-3 h-2 overflow-hidden rounded-full bg-line" role="img" aria-label={`${Math.round(leftPct)}% of the error budget is left`}>
            <div className={`h-full rounded-full ${leftPct > 25 ? "bg-positive" : "bg-warning"}`} style={{ width: `${leftPct}%` }} />
          </div>
          <p className="mt-3 text-sm leading-relaxed text-muted">
            {SLO.target}% over {SLO.days} days allows {duration(BUDGET_S)} of downtime.
            {api.down_s !== null && ` ${api.down_s ? duration(api.down_s) : "None"} used.`}
          </p>
        </div>
      </div>
      <div className="space-y-10 rounded-card bg-surface p-7 shadow-e1 sm:p-8">
        {[api, site].map((m) => m && (
          <div key={m.kind}>
            <div className="mb-4 flex items-baseline justify-between gap-4">
              <h3 className="text-sm font-medium">{m.kind === "api" ? "Booking API" : "Website"}</h3>
              <span className="text-sm tabular-nums text-muted">{m.uptime === null ? "Waiting for the first check" : percent(m.uptime)}</span>
            </div>
            <DayBars days={m.days} />
          </div>
        ))}
        <div className="flex flex-wrap gap-x-6 gap-y-2 border-t border-line pt-5 text-xs text-muted">
          <Key tone="bg-positive">No downtime</Key><Key tone="bg-warning">Some downtime</Key><Key tone="bg-line">Not monitored yet</Key>
        </div>
      </div>
    </div>
  );
}
