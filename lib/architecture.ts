/** Content of the /architecture page. Add a row here when a part is added; the page needs no change.
 *  Only list what is built, and only numbers that were measured. */

export const REPO = "https://github.com/Areenchandel/mounttrave-web";
export const source = (path: string) => `${REPO}/blob/main/${path}`;

/* ---------------- a booking ---------------- */

export type Part = "browser" | "vercel" | "redis" | "api" | "worker" | "departures" | "bookings" | "jobs";
export type Route = "open" | "call" | "cache" | "reply" | "seats" | "book" | "enqueue" | "claim" | "confirm";

export interface BookingStep { title: string; text: string; parts: Part[]; routes: Route[]; booking?: "PENDING" | "CONFIRMED" }

export const BOOKING: BookingStep[] = [
  {
    title: "The page opens", parts: ["browser", "vercel", "api", "redis"], routes: ["open", "call", "cache"],
    text: "Vercel serves the site with a copy of the trek catalogue inside it, so the page never waits for the API. The live catalogue then replaces it. The API takes that from Redis, and asks PostgreSQL only when Redis has no copy.",
  },
  {
    title: "The booking is sent", parts: ["browser", "api"], routes: ["call"],
    text: "The browser sends the trip, the date and the number of guests, plus a unique Idempotency-Key. It doesn't decide the price: the API works that out from the database.",
  },
  {
    title: "Three writes, saved together", parts: ["api", "departures", "bookings", "jobs"], routes: ["seats", "book", "enqueue"], booking: "PENDING",
    text: "The API locks the departure, checks the seats and takes them. It saves the booking as PENDING and adds a job to the queue in the same transaction, so there is never a booking without its job.",
  },
  {
    title: "The guest gets an answer", parts: ["browser", "api", "redis"], routes: ["cache", "reply"], booking: "PENDING",
    text: "The API clears the cached trek lists, so the new seat count shows, and replies without waiting for the slow work. The browser then asks for the booking's status every 1.5 seconds.",
  },
  {
    title: "The worker takes the job", parts: ["worker", "jobs"], routes: ["claim"], booking: "PENDING",
    text: "Saving the job wakes the worker. It claims the job with FOR UPDATE SKIP LOCKED, so two workers could never take the same one. A two-second pause stands in for sending the itinerary.",
  },
  {
    title: "The booking is confirmed", parts: ["worker", "bookings"], routes: ["confirm"], booking: "CONFIRMED",
    text: "The worker marks the booking CONFIRMED and deletes the job. The next time the browser asks, the guest sees it.",
  },
];

export const FAILURES = [
  { when: "Two people want the last seat", then: "The first request locks the departure row. The second waits, then reads zero seats and gets a clear “sold out”. In a load test, not on the live site, 60 buyers went for 15 seats: 15 got them and 45 were told “sold out”." },
  { when: "The same booking is sent twice", then: "Both requests carry the same Idempotency-Key, so the second one gets the first booking back. Nobody is booked twice." },
  { when: "The worker crashes halfway", then: "Its claim on the job runs out after 30 seconds and the job is picked up again. A job that fails five times is set aside for a person to look at." },
  { when: "The API is asleep", then: "The site still shows its catalogue. A booking is retried for about 50 seconds with the same key. One wake-up took over three minutes, which is longer than that, so a check every 5 minutes now keeps the API awake." },
];

/* ---------------- a release ---------------- */

export const PIPELINE = [
  { title: "Pull request", time: null, text: "The main branch accepts changes only this way." },
  { title: "Four checks at once", time: "42 s", text: "Types and build. API tests on a real PostgreSQL and Redis. Trivy and Checkov scans. Terraform tests." },
  { title: "Docker images", time: "3 min 35 s", text: "Both images are built, started and scanned. The API image has to take a booking all the way to CONFIRMED." },
  { title: "“CI passed”", time: "4 min 28 s in all", text: "One check stands for everything above. If it isn't green, GitHub refuses the merge." },
  { title: "Live", time: null, text: "The same pipeline runs again on main. Vercel and Render are set to wait for its result before they deploy." },
];

/* ---------------- the canary lab ---------------- */

export const RELEASES = [
  { name: "Healthy version", seconds: 154, end: "Live for everyone", good: true, text: "It got 20% of the traffic, then 50%, then all of it. Each step had to hold for a minute." },
  { name: "Broken version", seconds: 67, end: "Rolled back", good: false, text: "It never got past 20% of the traffic. Its success rate had fallen to 57% when the release was stopped, and no one had to step in." },
];

/* ---------------- the cache: loadtest/README.md, 0.1 CPU rows ---------------- */

/** Highest steady rate with p95 under 500 ms. `upTo` is the top of a range, for a result that varied between runs. */
export const CAPACITY = [
  { name: "Without Redis", from: 5, upTo: 5, label: "about 5", text: "At 6 requests a second, the slowest 5% took at least 2.4 seconds." },
  { name: "With Redis", from: 8, upTo: 10, label: "8 to 10", text: "At 6 requests a second, the slowest 5% took at least 0.27 seconds." },
];

export const CACHE_NOTES = [
  { what: "A booking never trusts the cache", why: "Redis is only for showing treks. Bookings and the seat counts on the booking screen go straight to PostgreSQL." },
  { what: "If Redis stops, the site doesn't", why: "Every request goes to PostgreSQL instead, only slower. Tests cover this, and the case where clearing the cache fails." },
  { what: "What one visitor notices", why: "Very little. On the live site most of the wait is network distance. The gain is how many visitors the small server can handle at once." },
];

/* ---------------- Terraform: infra/terraform/README.md ---------------- */

export const TERRAFORM = [
  { what: "What it creates", why: "The booking queue on SQS, a second queue for jobs that failed five times, and separate permissions for the API and the worker." },
  { what: "How it is tested", why: "On every change, the pipeline creates the queues on LocalStack, a stand-in for AWS, and sends a booking through them until it is CONFIRMED." },
  { what: "What it doesn't prove", why: "It has never run on real AWS, and the live site was set up by hand. The free LocalStack creates the permissions but doesn't enforce them." },
];

/* ---------------- what runs where ---------------- */

export const PLACES = ["Production", "Docker Compose", "Kubernetes lab"] as const;
export const WHERE: { part: string; in: [string, string, string] }[] = [
  { part: "Purpose", in: ["The live site", "Daily development", "Practising releases"] },
  { part: "API", in: ["One container on Render", "One container", "Two pods behind Traefik"] },
  { part: "Worker", in: ["Inside the API container", "Its own container", "Its own pod"] },
  { part: "Queue", in: ["Jobs table in PostgreSQL", "SQS, on LocalStack", "Jobs table in PostgreSQL"] },
  { part: "Cache", in: ["Redis on Upstash", "Redis container", "None"] },
  { part: "Database", in: ["Neon", "PostgreSQL container", "PostgreSQL pod"] },
  { part: "Releases", in: ["Vercel and Render, after CI", "Started by hand", "ArgoCD and Argo Rollouts"] },
  { part: "Monitoring", in: ["UptimeRobot and the status page", "Logs", "Prometheus and Grafana"] },
];

/* ---------------- cost ---------------- */

export const COSTS = [
  { name: "Vercel", job: "Website", limit: "Hobby plan, for personal projects", fit: "The pages are pre-built, and photos come straight from Unsplash." },
  { name: "Render", job: "API and worker", limit: "750 hours a month", fit: "One service running non-stop needs 744 at most. That is why the worker shares the API's container." },
  { name: "Neon", job: "PostgreSQL", limit: "100 compute hours a month", fit: "After two quiet minutes the worker stops asking for jobs, so the database can sleep." },
  { name: "Upstash", job: "Redis cache", limit: "500,000 commands a month", fit: "A page answered from the cache needs one command. Over the limit, the API goes back to PostgreSQL." },
  { name: "GitHub", job: "Pipeline and images", limit: "Free for public repositories", fit: "The code and both images are public." },
  { name: "UptimeRobot", job: "Outside checks", limit: "One check every 5 minutes", fit: "The same checks keep the API from falling asleep." },
];

export const LIMITS = [
  { what: "No canary in production", why: "Render moves all traffic to a new version at once. The step-by-step release runs only in the lab, on a laptop." },
  { what: "No email is sent", why: "The worker pauses for two seconds where the itinerary email would go. Treks, prices and dates are sample data, and nothing is charged." },
  { what: "One region, one container", why: "The API runs once, in Singapore. If that container stops, bookings stop until it is back, and the status page records it." },
];
