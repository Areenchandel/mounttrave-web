/** Server only: UptimeRobot getMonitors -> the shape /status needs. */
import type { DayUptime, Incident, MonitorReport, UptimeReport } from "./status";

const ENDPOINT = "https://api.uptimerobot.com/v2/getMonitors";
const DAY = 86_400;
const IST = 19_800;        // days on the page are Indian calendar days
export const HISTORY_DAYS = 30;
const PREFIX = "mounttrave"; // the key can read every monitor in the account; publish only this project's

interface RawMonitor {
  friendly_name: string;
  status: number;            // 0 paused, 1 not checked yet, 2 up, 8 seems down, 9 down
  interval: number;
  create_datetime: number;
  custom_uptime_ranges?: string;
  custom_down_durations?: string;
  logs?: { type: number; datetime: number; duration: number; reason?: { detail?: string } }[];
  response_times?: { datetime: number; value: number }[];
}

/** Start of each of the last `n` IST days (unix seconds), oldest first; the last one is today. */
export function dayStarts(now: number, n = HISTORY_DAYS): number[] {
  const today = Math.floor((now + IST) / DAY) * DAY - IST;
  return Array.from({ length: n }, (_, i) => today - (n - 1 - i) * DAY);
}

const iso = (s: number) => new Date(s * 1000).toISOString();
const numbers = (s?: string) => (s ? s.split("-").map(Number) : []);
const STATUS: Record<number, MonitorReport["status"]> = { 0: "paused", 1: "pending", 2: "up", 8: "down", 9: "down" };

export function toReport(m: RawMonitor, now: number, starts: number[]): MonitorReport {
  // Seen in real responses: log times are UTC, but create_datetime is shifted by the account's timezone (IST).
  const created = Math.min(m.create_datetime - IST, ...(m.logs ?? []).map((l) => l.datetime));
  const ratios = numbers(m.custom_uptime_ranges);
  const days: DayUptime[] = starts.map((s, i) => {
    const end = Math.min(s + DAY, now), monitored = end - Math.max(s, created);
    // UptimeRobot counts time before the monitor existed as up, so rescale the first day to the time monitored.
    const down = ((100 - ratios[i]) / 100) * (end - s);
    const known = monitored > 0 && Number.isFinite(down) && m.status !== 1;
    return { date: new Date((s + IST) * 1000).toISOString().slice(0, 10), uptime: known ? Math.max(0, 100 * (1 - down / monitored)) : null };
  });

  // Uptime is worked out over the time really monitored, so a new monitor can't claim 30 good days.
  const down = numbers(m.custom_down_durations)[0];
  const observed = Math.min(HISTORY_DAYS * DAY, Math.max(0, now - created));
  const known = Number.isFinite(down) && observed > 0 && m.status !== 1;

  const incidents: Incident[] = (m.logs ?? []).filter((l) => l.type === 1).map((l, i) => ({
    started_at: iso(l.datetime), duration_s: l.duration, reason: l.reason?.detail ?? null,
    ongoing: i === 0 && m.logs?.[0] === l && (m.status === 8 || m.status === 9),
  }));

  return {
    kind: /\bapi\b/i.test(m.friendly_name) ? "api" : "site",
    name: m.friendly_name,
    status: STATUS[m.status] ?? "pending",
    interval_s: m.interval,
    monitored_since: iso(created),
    observed_s: observed,
    down_s: known ? down : null,
    uptime: known ? Math.max(0, 100 * (1 - down / observed)) : null,
    days,
    incidents,
    response_ms: (m.response_times ?? []).map((r) => ({ at: iso(r.datetime), ms: Math.round(r.value) }))
      .sort((a, b) => a.at.localeCompare(b.at)),
  };
}

export async function fetchUptime(apiKey: string): Promise<UptimeReport> {
  const now = Math.floor(Date.now() / 1000);
  const starts = dayStarts(now);
  const res = await fetch(ENDPOINT, {
    method: "POST",   // keeps the key out of URLs and access logs
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      api_key: apiKey, format: "json",
      custom_uptime_ranges: starts.map((s) => `${s}_${Math.min(s + DAY, now)}`).join("-"),
      custom_uptime_ratios: String(HISTORY_DAYS), custom_down_durations: "1",
      logs: "1", logs_limit: "50", response_times: "1",
    }),
    cache: "no-store",
    signal: AbortSignal.timeout(8000),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const data = (await res.json()) as { stat: string; error?: { message?: string }; monitors?: RawMonitor[] };
  if (data.stat !== "ok") throw new Error(data.error?.message ?? "request refused");
  return {
    configured: true,
    fetched_at: new Date().toISOString(),
    monitors: (data.monitors ?? []).filter((m) => m.friendly_name.toLowerCase().startsWith(PREFIX))
      .map((m) => toReport(m, now, starts)),
  };
}
