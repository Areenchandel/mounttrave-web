/** Types and browser calls for the /status page. */
import { request, USE_MOCK } from "./api";

/* ---------------- live health: GET {API}/status ---------------- */

export type Health = "ok" | "degraded" | "down" | "unknown";
export interface LiveStatus {
  status: "ok" | "degraded" | "down";
  checked_at: string;
  started_at: string;
  environment: string;
  commit: string | null;
  components: {
    api: { status: Health };
    database: { status: Health; latency_ms: number | null };
    queue: { status: Health; backend: "sqs" | "postgres"; waiting: number | null; dead: number | null; oldest_waiting_s: number | null };
    worker: { status: Health; state: "starting" | "polling" | "idle" | "failing" | "stopped" | "separate" };
  };
  requests: { count: number; errors: number; p50_ms: number | null; p95_ms: number | null };
  confirmation: { count: number; p50_s: number | null; p95_s: number | null } | null;
}

/** The free API sleeps when idle, so one slow or failed answer isn't an outage: keep trying.
 *  Wakes of over three minutes have been seen on Render's free plan. */
export async function getLiveStatus(onWaking: () => void, stopped: () => boolean): Promise<LiveStatus> {
  const deadline = Date.now() + 240_000;
  const slow = setTimeout(onWaking, 4000);
  try {
    for (;;) {
      try {
        return await request<LiveStatus>("/status", { timeoutMs: 25_000, fresh: true });
      } catch (e) {
        if (stopped() || Date.now() > deadline) throw e;
        onWaking();
        await new Promise((r) => setTimeout(r, 5000));
      }
    }
  } finally {
    clearTimeout(slow);
  }
}

/* ---------------- measured history: GET /api/uptime (this site, from UptimeRobot) ---------------- */

export interface DayUptime { date: string; uptime: number | null }
export interface Incident { started_at: string; duration_s: number; reason: string | null; ongoing: boolean }
export interface MonitorReport {
  kind: "api" | "site";
  name: string;
  status: "up" | "down" | "paused" | "pending";
  interval_s: number;
  monitored_since: string;
  observed_s: number;
  down_s: number | null;
  uptime: number | null;
  days: DayUptime[];
  incidents: Incident[];
  response_ms: { at: string; ms: number }[];
}
export type UptimeReport = { configured: false } | { configured: true; fetched_at: string; monitors: MonitorReport[] };

export async function getUptime(): Promise<UptimeReport> {
  const res = await fetch("/api/uptime/", { cache: "no-store" });
  if (res.status === 404) return { configured: false };   // static export: no server to ask
  if (!res.ok) throw new Error(`Uptime history unavailable (${res.status})`);
  return res.json();
}

/* ---------------- SLO ---------------- */

export const SLO = { target: 99.5, days: 30 };
/** Seconds of downtime the SLO allows in its window: 0.5 % of 30 days = 3 h 36 min. */
export const BUDGET_S = Math.round(SLO.days * 86_400 * (1 - SLO.target / 100));

export const duration = (s: number) => {
  const m = Math.round(s / 60);
  if (s < 60) return `${Math.round(s)} s`;
  if (m < 60) return `${m} min`;
  if (m < 1440) return `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}`;
  const h = Math.round(m / 60);
  const d = Math.floor(h / 24);
  return `${d} ${d === 1 ? "day" : "days"}${h % 24 ? ` ${h % 24} h` : ""}`;
};
/** Never rounds an imperfect record up to 100 %. */
export const percent = (n: number) => (n === 100 ? "100%" : `${(Math.floor(n * 100) / 100).toFixed(2)}%`);

const TZ = "Asia/Kolkata";
export const clock = (iso: string) => new Date(iso).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit", timeZone: TZ });
export const dateTime = (iso: string) =>
  `${new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit", timeZone: TZ })} IST`;

export { USE_MOCK };
