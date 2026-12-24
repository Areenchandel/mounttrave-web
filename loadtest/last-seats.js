// More buyers than seats, all at once, while other visitors keep reloading the (cached) list.
// Passes only if every seat is sold exactly once and the list shows the right number afterwards.
// The API's booking limit must be off (RATE_LIMIT_BOOKINGS_PER_MIN=0), because all 60 buyers share one address.
// It makes real bookings in the local database; README.md says how to undo them.
import http from "k6/http";
import { check } from "k6";
import { Counter } from "k6/metrics";
import exec from "k6/execution";
import { BASE } from "./guard.js";

const EXTRA = 20;   // buyers who must be told "sold out"
const sold = new Counter("bookings_accepted");
const refused = new Counter("bookings_refused_sold_out");
http.setResponseCallback(http.expectedStatuses(200, 201, 409));   // 409 = sold out, the right answer here

export const options = {
  scenarios: {
    buyers: { executor: "shared-iterations", exec: "buy", vus: 30, iterations: 60, maxDuration: "60s", startTime: "2s" },
    readers: { executor: "constant-arrival-rate", exec: "browse", rate: 20, timeUnit: "1s", duration: "10s", preAllocatedVUs: 40 },
  },
  thresholds: { checks: ["rate==1"], http_req_failed: ["rate==0"] },
};

const list = () => http.get(`${BASE}/journeys`);
const inList = (id) => list().json().items.flatMap((j) => j.departures).find((d) => d.id === id).seats_left;
const live = (slug, id) => http.get(`${BASE}/treks/${slug}/availability`).json().departures.find((d) => d.id === id).seats_left;

export function setup() {
  const options = list().json().items.flatMap((j) => j.departures.map((d) => ({ slug: j.slug, id: d.id })))
    .map((d) => ({ ...d, seats: live(d.slug, d.id) })).filter((d) => d.seats > 0 && d.seats <= 60 - EXTRA);
  if (!options.length) throw new Error("Every departure is sold out. Reset the demo data first (see the top of this file).");
  const account = { name: "Load Test", email: `k6-${Date.now()}@example.com`, password: `k6-${Math.random()}-only-for-this-run` };
  const res = http.post(`${BASE}/auth/register`, JSON.stringify(account), { headers: { "Content-Type": "application/json" } });
  if (res.status !== 201) throw new Error(`No test account: ${res.status} ${res.body}`);
  return { ...options.sort((a, b) => b.seats - a.seats)[0], token: res.json().access_token };
}

export function buy(dep) {
  const key = `k6-${Date.now()}-${exec.scenario.iterationInTest}-${Math.random()}`;
  const res = http.post(`${BASE}/bookings`, JSON.stringify({
    journey_slug: dep.slug, departure_id: dep.id, guests: 1, lead_name: "Load Test", email: "k6@example.com", phone: "+91 98765 43210",
  }), { headers: { "Content-Type": "application/json", "Idempotency-Key": key, Authorization: `Bearer ${dep.token}` } });
  check(res, { "booked, or told it is sold out": (r) => r.status === 201 || r.status === 409 });
  (res.status === 201 ? sold : refused).add(1);
}

export function browse() {
  check(list(), { "list loads": (r) => r.status === 200 });
}

export function teardown(dep) {
  console.log(`${dep.id}: ${dep.seats} seats, 60 buyers`);
  check(null, {
    "no seats left, straight from Postgres": () => live(dep.slug, dep.id) === 0,
    "the cached list also says 0": () => inList(dep.id) === 0,
  });
}

export function handleSummary(data) {
  const n = (m) => data.metrics[m]?.values.count || 0;
  const [ok, total] = [data.metrics.checks.values.passes, data.metrics.checks.values.passes + data.metrics.checks.values.fails];
  return { stdout: `\nAccepted ${n("bookings_accepted")} bookings, refused ${n("bookings_refused_sold_out")} as sold out. Checks passed: ${ok}/${total}\n` };
}
