"use client";

import { AlertTriangle, ArrowLeft, Check, CircleDashed, RefreshCw, X } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Footer } from "@/components/layout/Footer";
import { Wordmark } from "@/components/layout/Navbar";
import { Button, SectionHead } from "@/components/ui/primitives";
import { ThemeSwitcher } from "@/components/ui/ThemeSwitcher";
import {
  clock, dateTime, duration, getLiveStatus, getUptime, SLO, USE_MOCK, type Health, type LiveStatus, type UptimeReport,
} from "@/lib/status";
import { LatencyChart } from "./LatencyChart";
import { UptimePanel } from "./UptimePanel";

type Phase = "checking" | "waking" | "live" | "unreachable";

const HEADLINE: Record<LiveStatus["status"], string> = {
  ok: "Everything is running.", degraded: "Running, with a problem.", down: "Part of the system is down.",
};
const STATE: Record<Health, { text: string; Icon: typeof Check; tone: string }> = {
  ok: { text: "Working", Icon: Check, tone: "text-positive" },
  degraded: { text: "Degraded", Icon: AlertTriangle, tone: "text-warning" },
  down: { text: "Down", Icon: X, tone: "text-warning" },
  unknown: { text: "Not checked", Icon: CircleDashed, tone: "text-muted" },
};
const WORKER: Record<LiveStatus["components"]["worker"]["state"], string> = {
  starting: "Starting up", polling: "Watching the queue", idle: "Asleep until the next booking, so the database can rest too",
  failing: "Hitting errors and retrying", stopped: "Not running", separate: "Runs as its own process, which the API can't see",
};

const ms = (n: number | null) => (n === null ? "–" : `${n < 10 ? n : Math.round(n).toLocaleString("en-IN")} ms`);
const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`;

function Component({ name, what, health, detail }: { name: string; what: string; health: Health; detail: string }) {
  const { text, Icon, tone } = STATE[health];
  return (
    <li className="grid gap-x-8 gap-y-1 border-t border-line py-6 first:border-t-0 sm:grid-cols-[1fr_1.4fr_auto] sm:items-center">
      <div><h3 className="font-serif text-2xl leading-tight">{name}</h3><p className="text-sm text-muted">{what}</p></div>
      <p className="text-sm tabular-nums text-muted">{detail}</p>
      <p className="flex items-center gap-2 text-sm font-medium sm:w-28 sm:justify-end"><Icon className={`h-4 w-4 ${tone}`} aria-hidden />{text}</p>
    </li>
  );
}

function Stat({ value, label, note }: { value: string; label: string; note: string }) {
  return (
    <div className="border-t border-line-strong pt-5">
      <p className="text-sm font-medium">{label}</p>
      <p className="mt-2 font-serif text-4xl leading-none">{value}</p>
      <p className="mt-3 text-sm leading-relaxed text-muted">{note}</p>
    </div>
  );
}

const Notice = ({ children }: { children: ReactNode }) => <p className="rounded-card bg-surface p-7 text-muted shadow-e1 sm:p-8">{children}</p>;

export function StatusPage() {
  const [phase, setPhase] = useState<Phase>("checking");
  const [live, setLive] = useState<LiveStatus | null>(null);
  const [uptime, setUptime] = useState<UptimeReport | "error" | null>(null);
  const run = useRef(0);

  // Checked on load and on request, never on a timer: each check wakes the database, and a forgotten
  // open tab would use up its free monthly hours.
  const check = useCallback(() => {
    const id = ++run.current;
    const current = () => run.current === id;
    getUptime().then((u) => current() && setUptime(u)).catch(() => current() && setUptime("error"));
    if (USE_MOCK) return;
    setPhase("checking");
    getLiveStatus(() => current() && setPhase("waking"), () => !current())
      .then((s) => { if (current()) { setLive(s); setPhase("live"); } })
      .catch(() => { if (current()) { setLive(null); setPhase("unreachable"); } });
  }, []);
  useEffect(() => { check(); return () => { run.current++; }; }, [check]);

  const busy = !USE_MOCK && (phase === "checking" || phase === "waking");
  const [title, sub] = USE_MOCK
    ? ["No backend connected.", "This copy of the site uses sample data, so there is nothing to measure."]
    : phase === "checking" ? ["Checking now.", "Asking the API for its current health."]
    : phase === "waking" ? ["Waking the API.", "The free server sleeps when nobody is using it. It usually takes about a minute, sometimes a few."]
    : phase === "unreachable" || !live ? ["The API isn't answering.", "We kept trying for four minutes. Bookings can't be made right now, but the site still shows its saved catalogue."]
    : [HEADLINE[live.status], `Checked ${dateTime(live.checked_at)}.`];

  const history = uptime && uptime !== "error" && uptime.configured ? uptime.monitors : [];
  const api = history.find((m) => m.kind === "api"), site = history.find((m) => m.kind === "site");
  const incidents = history.flatMap((m) => m.incidents.map((i) => ({ ...i, part: m.kind === "api" ? "Booking API" : "Website" })))
    .sort((a, b) => b.started_at.localeCompare(a.started_at));
  const downtime = history.reduce((n, m) => n + (m.down_s ?? 0), 0);
  const c = live?.components;

  return (
    <>
      <header className="container-x flex h-20 items-center justify-between gap-4">
        <Link href="/" aria-label="MountTrave home"><Wordmark /></Link>
        <div className="flex items-center gap-4">
          <Link href="/" className="hidden items-center gap-2 text-sm text-muted transition hover:text-ink sm:flex"><ArrowLeft className="h-4 w-4" />Back to the site</Link>
          <ThemeSwitcher />
        </div>
      </header>

      <main className="container-x">
        <section className="flex flex-wrap items-end justify-between gap-8 pb-14 pt-16 sm:pb-20 sm:pt-24">
          <div aria-live="polite">
            <h1 className="max-w-3xl font-serif text-[clamp(2.8rem,7vw,5.5rem)] leading-[1] tracking-[-0.01em]">{title}</h1>
            <p className="mt-6 max-w-xl text-muted">{sub}</p>
          </div>
          {!USE_MOCK && (
            <Button variant="secondary" onClick={check} disabled={busy}>
              <RefreshCw className={`h-4 w-4 ${busy ? "animate-spin" : ""}`} />{busy ? "Checking" : "Check again"}
            </Button>
          )}
        </section>

        {c && live && (
          <section aria-label="Components" className={`pb-24 transition-opacity sm:pb-32 ${busy ? "opacity-50" : ""}`}>
            <ul className="rounded-card bg-surface px-7 py-2 shadow-e1 sm:px-8">
              <Component name="Booking API" what={live.environment === "production" ? "FastAPI on Render" : "FastAPI"} health={c.api.status}
                detail={`Running since ${dateTime(live.started_at)}${live.commit ? ` · version ${live.commit}` : ""}`} />
              <Component name="Database" what="PostgreSQL" health={c.database.status}
                detail={c.database.latency_ms === null ? "Not answering" : `Answered a query in ${ms(c.database.latency_ms)}`} />
              <Component name="Queue" what={c.queue.backend === "sqs" ? "SQS" : "Jobs table in PostgreSQL"} health={c.queue.status}
                detail={c.queue.waiting === null ? "Not answering"
                  : `${plural(c.queue.waiting, "booking")} waiting${c.queue.dead === null ? "" : ` · ${c.queue.dead} failed for good`}`} />
              <Component name="Worker" what="Confirms bookings" health={c.worker.status} detail={WORKER[c.worker.state]} />
            </ul>
          </section>
        )}

        <section className="pb-24 sm:pb-32">
          <SectionHead eyebrow={`Service level objective: ${SLO.target}% over ${SLO.days} days`} title="Uptime and error budget" />
          {api ? <UptimePanel api={api} site={site} />
            : <Notice>{uptime === null ? "Loading uptime history."
              : uptime === "error" ? "Uptime history couldn't be loaded. Try again in a minute."
              : "Uptime monitoring isn't connected to this copy of the site, so there is no history to show."}</Notice>}
        </section>

        {(live || api) && (
          <section className="pb-24 sm:pb-32">
            <SectionHead eyebrow="Latency" title="How fast it answers" />
            {api && (
              <div className="mb-12 rounded-card bg-surface p-7 shadow-e1 sm:p-8">
                <h3 className="font-medium">API response time from outside, last 24 hours</h3>
                <div className="mt-2">
                  {api.response_ms.length > 1 ? <LatencyChart points={api.response_ms} />
                    : <p className="text-sm text-muted">The chart appears after the monitor&apos;s first few checks.</p>}
                </div>
              </div>
            )}
            {live && (
              <div className="grid gap-10 md:grid-cols-3">
                <Stat label="Typical request (p50)" value={ms(live.requests.p50_ms)}
                  note={live.requests.count ? `Half of the last ${plural(live.requests.count, "request")} were faster. Measured inside the API since it last started.` : "No requests since the API last started."} />
                <Stat label="Slow request (p95)" value={ms(live.requests.p95_ms)}
                  note={live.requests.count ? `95% were faster. ${plural(live.requests.errors, "server error")} in the same requests.` : "No requests since the API last started."} />
                <Stat label="Booking confirmed in (p95)" value={live.confirmation?.p95_s == null ? "–" : `${live.confirmation.p95_s} s`}
                  note={live.confirmation?.count ? `From ${plural(live.confirmation.count, "booking")} in the last 30 days, from request to worker confirmation.` : "No confirmed bookings in the last 30 days."} />
              </div>
            )}
          </section>
        )}

        {api && (
          <section className="pb-24 sm:pb-32">
            <SectionHead eyebrow="Incidents" title="What went wrong" />
            {incidents.length ? (
              <ul>{incidents.map((i) => (
                <li key={i.part + i.started_at} className="grid gap-1 border-t border-line py-5 sm:grid-cols-[1fr_1fr_auto] sm:items-baseline sm:gap-8">
                  <span className="font-medium">{i.part} unavailable</span>
                  <span className="text-sm text-muted">{dateTime(i.started_at)}{i.reason ? ` · ${i.reason}` : ""}</span>
                  <span className="text-sm tabular-nums">{i.ongoing ? "Ongoing, " : ""}{duration(i.duration_s)}</span>
                </li>
              ))}</ul>
            ) : <Notice>{downtime ? `${duration(downtime)} of downtime was recorded, but the monitor no longer keeps the details.`
              : `No downtime recorded since monitoring began on ${dateTime(api.monitored_since)}.`}</Notice>}
          </section>
        )}

        <section className="pb-24 sm:pb-32">
          <SectionHead eyebrow="Method" title="Where these numbers come from" />
          <dl className="grid gap-10 md:grid-cols-3">
            {[
              ["Uptime comes from outside", `UptimeRobot calls the API and the website every ${api ? Math.round(api.interval_s / 60) : 5} minutes. A service can't report its own outage, so this history isn't kept by the API. Outages shorter than the interval can be missed.`],
              ["Health is checked when you ask", "The four checks run when you open this page, at most once every 30 seconds. There is no background polling, because the free database has a monthly limit and needs to sleep."],
              ["Nothing is filled in", "Days before monitoring began stay blank. Request timings live in memory and start again when the API restarts. The confirmation time includes a two-second stand-in for sending the itinerary."],
            ].map(([h, p]) => <div key={h}><dt className="font-medium">{h}</dt><dd className="mt-3 text-sm leading-relaxed text-muted">{p}</dd></div>)}
          </dl>
          {uptime && uptime !== "error" && uptime.configured && <p className="mt-10 text-xs text-muted">Uptime history last read at {clock(uptime.fetched_at)} IST.</p>}
        </section>
      </main>
      <Footer />
    </>
  );
}
