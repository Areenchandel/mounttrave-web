// People browsing: a fixed number of catalogue requests per second, whatever the API's speed ("open model").
// A fixed number of users would wait politely for a slow API and hide the problem.
//   RATE=20 (requests per second)  DURATION=30s  BASE=http://api:8000
import http from "k6/http";
import { check } from "k6";
import { Counter } from "k6/metrics";
import { BASE } from "./guard.js";

const RATE = Number(__ENV.RATE || 20);
const hits = new Counter("cache_hits");
const reads = new Counter("cacheable_reads");

export const options = {
  scenarios: {
    browse: {
      executor: "constant-arrival-rate", rate: RATE, timeUnit: "1s", duration: __ENV.DURATION || "30s",
      preAllocatedVUs: Math.max(20, RATE * 2), maxVUs: Math.max(50, RATE * 4),
    },
  },
  thresholds: {   // "keeps up" = all three hold
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<500"],
    dropped_iterations: ["count<1"],
  },
  summaryTrendStats: ["med", "p(95)", "p(99)", "max"],
};

export function setup() {
  const { items } = http.get(`${BASE}/journeys`).json();
  return items.map((j) => j.slug);
}

const pick = (list) => list[Math.floor(Math.random() * list.length)];

export default function (slugs) {
  const n = Math.random() * 100;
  let path, name;
  if (n < 40) path = name = "/journeys";                                         // home page list
  else if (n < 50) path = name = "/destinations";
  else if (n < 55) path = name = "/experiences";
  else if (n < 60) path = name = "/addons";
  else if (n < 70) [path, name] = [`/treks?region=${pick(["Himachal", "Uttarakhand", "Ladakh"])}&sort=${pick(["rating", "price_asc"])}`, "/treks?filter"];
  else if (n < 90) [path, name] = [`/journeys/${pick(slugs)}`, "/journeys/{slug}"];
  else [path, name] = [`/treks/${pick(slugs)}/availability`, "availability (never cached)"];

  const res = http.get(BASE + path, { tags: { name }, timeout: "10s" });
  check(res, { "status 200": (r) => r.status === 200 });
  if (n < 90) reads.add(1);
  if (res.headers["X-Cache"] === "HIT") hits.add(1);
}
