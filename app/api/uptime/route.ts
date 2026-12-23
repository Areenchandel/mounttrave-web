import { fetchUptime } from "@/lib/uptime-server";
import type { UptimeReport } from "@/lib/status";

/**
 * Uptime history for /status, read from UptimeRobot on the server so the API key never reaches the browser.
 * It lives on Vercel and not in the FastAPI service because it has to answer while that service is down.
 */
export const dynamic = "force-dynamic";

const FRESH_MS = 60_000;   // UptimeRobot free allows 10 requests a minute and only checks every 5
let last: { at: number; report: UptimeReport } | null = null;

export async function GET() {
  const key = process.env.UPTIMEROBOT_API_KEY?.trim();
  if (!key) return Response.json({ configured: false } satisfies UptimeReport, { headers: { "Cache-Control": "no-store" } });
  try {
    if (!last || Date.now() - last.at > FRESH_MS) last = { at: Date.now(), report: await fetchUptime(key) };
    return Response.json(last.report, { headers: { "Cache-Control": "public, max-age=0, s-maxage=60" } });
  } catch (e) {
    console.error("uptime: could not read UptimeRobot:", e instanceof Error ? e.message : e);
    return Response.json({ detail: "Uptime history is unavailable right now." }, { status: 502, headers: { "Cache-Control": "no-store" } });
  }
}
