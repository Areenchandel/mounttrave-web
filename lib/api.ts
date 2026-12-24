/**
 * Centralised MountTrave API client. Every network call in the app goes through `request()`.
 *
 *   NEXT_PUBLIC_API_URL   base URL of the FastAPI service, e.g. https://api.mounttrave.example/api/v1
 *   NEXT_PUBLIC_USE_MOCK  "true" to serve bundled sample data (default when no API URL is set)
 *
 * Paths and payloads follow API_CONTRACT.md. Errors use FastAPI's { "detail": ... } shape.
 */
import type {
  Addon, Availability, Booking, BookingRequest, Departure, Destination, Experience, JourneyDetail, JourneySummary, Login, Paginated, User,
} from "./types";
import { getToken, logout, saveSession } from "./auth";
import * as mock from "./mock-data";
import { quote } from "./pricing";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");
export const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK === "true" || !API_URL;

export class ApiError extends Error {
  constructor(public status: number, message: string, public detail?: unknown) {
    super(message);
    this.name = "ApiError";
  }
}

type Query = Record<string, string | number | undefined | null>;
interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  query?: Query;
  idempotencyKey?: string;
  timeoutMs?: number;
  /** Skip the browser cache (catalogue reads are cacheable for 30 s). */
  fresh?: boolean;
}

const toQuery = (q?: Query) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(q ?? {})) if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
};

export async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (opts.idempotencyKey) headers["Idempotency-Key"] = opts.idempotencyKey;

  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), opts.timeoutMs ?? 10_000);
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}${toQuery(opts.query)}`, {
      method: opts.method ?? "GET",
      headers,
      body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
      signal: ctrl.signal,
      cache: opts.fresh ? "reload" : "default",
    });
  } catch {
    throw new ApiError(0, "We couldn't reach MountTrave. Check your connection and try again.");
  } finally {
    clearTimeout(timer);
  }

  const data = res.status === 204 ? null : await res.json().catch(() => null);
  if (res.status === 401 && token && token === getToken()) logout(); // the session has ended
  if (!res.ok) {
    const d = (data as { detail?: unknown } | null)?.detail;
    const msg = Array.isArray(d) ? d.map((x: { msg?: string }) => x.msg).join(", ") : typeof d === "string" ? d : `Request failed (${res.status})`;
    throw new ApiError(res.status, msg, d);
  }
  return data as T;
}

export const newIdempotencyKey = () =>
  typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`;

/* ---------------- mock transport (same shapes as the real API) ---------------- */

const wait = <T,>(v: T, ms = 300) => new Promise<T>((r) => setTimeout(() => r(structuredClone(v)), ms));
const mockBookings = new Map<string, Booking & { _created: number }>();
const mockIdem = new Map<string, string>();

const mockApi = {
  journey(slug: string): JourneyDetail {
    const j = mock.journeys.find((x) => x.slug === slug);
    if (!j) throw new ApiError(404, "Journey not found");
    return j;
  },
  createBooking({ addons: slugs = [], ...body }: BookingRequest, key: string): Booking {
    const prev = mockIdem.get(key);
    if (prev && mockBookings.has(prev)) return mockApi.booking(prev);
    const j = mock.journeys.find((x) => x.slug === body.journey_slug);
    const d = j?.departures.find((x) => x.id === body.departure_id);
    if (!j || !d) throw new ApiError(404, "Departure not found");
    if (d.seats_left < body.guests) throw new ApiError(409, `Only ${d.seats_left} seats left on this departure`);
    d.seats_left -= body.guests;
    const { extras, subtotal, tax, total } = quote(j, body.guests, mock.addons.filter((a) => slugs.includes(a.slug)));
    const b = {
      ...body, addons: extras, id: "MT-" + Math.random().toString(36).slice(2, 8).toUpperCase(), journey_name: j.name,
      departure_date: d.date, subtotal, tax, total, currency: "INR" as const,
      status: "PENDING" as const, created_at: new Date().toISOString(), _created: Date.now(),
    };
    mockBookings.set(b.id, b);
    mockIdem.set(key, b.id);
    return mockApi.booking(b.id);
  },
  // Simulates the SQS confirmation worker: PENDING becomes CONFIRMED after ~4 s.
  booking(id: string): Booking {
    const b = mockBookings.get(id);
    if (!b) throw new ApiError(404, "Booking not found");
    if (b.status === "PENDING" && Date.now() - b._created > 4000) b.status = "CONFIRMED";
    const { _created, ...out } = b;
    return out;
  },
};

/* ---------------- accounts ---------------- */
// Public demo accounts for the Quick Fill buttons. The API limits what they can do: backend/app/demo.py.
const DEMO_PASSWORD = "mounttrave-demo";
export const DEMO = {
  user: { email: "demo.user@example.com", password: DEMO_PASSWORD },
  admin: { email: "demo.admin@example.com", password: DEMO_PASSWORD },
};

/** Logs in, or creates an account and logs in. The first step waits for a sleeping server, so the POST is sent only once. */
async function enter(path: "login" | "register", body: { name?: string; email: string; password: string }): Promise<User>;
async function enter(path: "google", body: { credential: string }): Promise<User>;
async function enter(path: string, body: { name?: string; email?: string; password?: string; credential?: string }): Promise<User> {
  let user: User, token = "sample";
  if (USE_MOCK) {
    // Sample data has no accounts: every login works, and the demo admin's address gets the admin role.
    const admin = body.email === DEMO.admin.email;
    user = await wait({ id: body.email, name: body.name ?? (admin ? "Demo Admin" : "Demo User"), email: body.email, role: admin ? "ADMIN" : "USER", is_demo: !body.name } as User, 600);
  } else {
    await read("/healthz", true);
    ({ access_token: token, user } = await request<Login>(`/auth/${path}`, { method: "POST", body, timeoutMs: 30_000 }));
  }
  saveSession({ token, user });
  return user;
}

/* ---------------- cold-start resilience ---------------- */
// The free-tier API sleeps when idle and can take ~30-60 s to wake. The site never waits on it:
//  * a warm-up ping goes out as soon as the page loads;
//  * the page renders the bundled catalogue (`bundled`) at once, then swaps in live data when it arrives;
//  * catalogue reads keep retrying in the background for about a minute;
//  * booking POSTs are retried with the SAME Idempotency-Key, which the API dedupes, so a retry can
//    never create a second booking.

const isTransient = (e: unknown) => e instanceof ApiError && (e.status === 0 || e.status === 502 || e.status === 503 || e.status === 504);
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function retrying<T>(fn: () => Promise<T>, delays: number[]): Promise<T> {
  for (let i = 0; ; i++) {
    try {
      return await fn();
    } catch (e) {
      if (!isTransient(e) || i >= delays.length) throw e;
      await sleep(delays[i]);
    }
  }
}

let warmed = false;
/** Fire-and-forget request that starts waking a sleeping backend. Safe to call many times. */
export function warmUp() {
  if (warmed || USE_MOCK || typeof window === "undefined") return;
  warmed = true;
  fetch(`${API_URL}/healthz`, { method: "GET", cache: "no-store" }).catch(() => {});
}
warmUp();

/* ---------------- public API ---------------- */

/** Catalogue shipped with the site, for the first paint and for when the API is asleep. */
export const bundled = {
  destinations: mock.destinations,
  experiences: mock.experiences,
  journeys: mock.journeys as JourneySummary[],
  addons: mock.addons,
  journey: (slug: string): JourneyDetail | null => mock.journeys.find((j) => j.slug === slug) ?? null,
};

const WAKE = [2000, 4000, 8000, 15000, 20000]; // ~50 s of waiting: covers a Render cold start
const read = <T,>(path: string, fresh = false) => retrying(() => request<T>(path, { timeoutMs: 20_000, fresh }), WAKE);

export const api = {
  // Catalog service
  getDestinations: () => (USE_MOCK ? wait(mock.destinations, 0) : read<Destination[]>("/destinations")),
  getExperiences: () => (USE_MOCK ? wait(mock.experiences, 0) : read<Experience[]>("/experiences")),
  getJourneys: (fresh = false) => (USE_MOCK ? wait({ items: mock.journeys as JourneySummary[], total: mock.journeys.length }, 0)
    : read<Paginated<JourneySummary>>("/journeys", fresh)),
  getJourney: async (slug: string) => (USE_MOCK ? wait(mockApi.journey(slug), 0)
    : read<JourneyDetail>(`/journeys/${encodeURIComponent(slug)}`)),
  getAddons: () => (USE_MOCK ? wait(mock.addons, 0) : read<Addon[]>("/addons")),
  /** Current seat counts, never cached. No retries: the caller polls. */
  getAvailability: async (slug: string): Promise<Availability> => (USE_MOCK
    ? wait({ slug, departures: mockApi.journey(slug).departures, checked_at: new Date().toISOString() }, 200)
    : request<Availability>(`/treks/${encodeURIComponent(slug)}/availability`)),

  // Booking service
  createBooking: async (body: BookingRequest, idempotencyKey = newIdempotencyKey()) =>
    USE_MOCK ? wait(mockApi.createBooking(body, idempotencyKey), 700)
      : retrying(() => request<Booking>("/bookings", { method: "POST", body, idempotencyKey, timeoutMs: 20_000 }), WAKE),
  getBooking: async (id: string) =>
    USE_MOCK ? wait(mockApi.booking(id)) : request<Booking>(`/bookings/${encodeURIComponent(id)}`),
  /** The logged-in user's own bookings, newest first. */
  getMyBookings: () => (USE_MOCK ? wait({ items: [...mockBookings.keys()].reverse().map(mockApi.booking), total: mockBookings.size })
    : read<Paginated<Booking>>("/bookings?limit=100")),

  // Accounts
  login: (email: string, password: string) => enter("login", { email, password }),
  register: (name: string, email: string, password: string) => enter("register", { name, email, password }),
  loginWithGoogle: (credential: string) => enter("google", { credential }),

  // Admin only. The API checks the role; hiding a button is not protection.
  setPrice: async (slug: string, price: number): Promise<JourneySummary> => {
    if (!USE_MOCK) return request<JourneySummary>(`/admin/treks/${slug}`, { method: "PATCH", body: { price }, timeoutMs: 20_000 });
    return wait(Object.assign(mockApi.journey(slug), { price }));
  },
  setSeats: async (d: Departure, seats_total: number): Promise<Departure> => {
    if (!USE_MOCK) return request<Departure>(`/admin/departures/${d.id}`, { method: "PATCH", body: { seats_total }, timeoutMs: 20_000 });
    const saved = mock.journeys.flatMap((j) => j.departures).find((x) => x.id === d.id) ?? d;
    return wait(Object.assign(saved, { seats_total, seats_left: seats_total - (saved.seats_total - saved.seats_left) }));
  },
};

export const inr = (n: number) => "₹" + Math.round(n).toLocaleString("en-IN");
export const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const fmtDate = (iso: string, opts: Intl.DateTimeFormatOptions = { day: "numeric", month: "short", year: "numeric" }) => {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-IN", opts);
};
/** Metres to feet, rounded to the nearest 50 like trek listings do. */
export const feet = (m: number) => (Math.round((m * 3.28084) / 50) * 50).toLocaleString("en-IN");
export const metres = (m: number) => m.toLocaleString("en-IN");
export const daysLabel = (j: { days: number; duration_label: string | null }) => j.duration_label ?? String(j.days);
export const seatsLeft = (n: number) => `${n} ${n === 1 ? "seat" : "seats"} left`;
