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
    title: "The booking is sent", parts: ["browser", "api", "redis"], routes: ["call", "cache"],
    text: "The browser sends the trip, the date and the number of guests, plus a unique Idempotency-Key. The API checks in Redis that this visitor hasn't sent more than 20 in the last minute, and works out the price itself.",
  },
  {
    title: "Three writes, saved together", parts: ["api", "departures", "bookings", "jobs"], routes: ["seats", "book", "enqueue"], booking: "PENDING",
    text: "The API locks the departure, checks the seats and takes them. It saves the booking as PENDING and adds a job to the queue in the same transaction, so there is never a booking without its job.",
  },
  {
    title: "The guest gets an answer", parts: ["browser", "api", "redis"], routes: ["cache", "reply"], booking: "PENDING",
    text: "The API replies without waiting for the slow work. It also clears the cached trek lists and sends the new seat count to every open page, over a WebSocket.",
  },
  {
    title: "The worker takes the job", parts: ["worker", "jobs"], routes: ["claim"], booking: "PENDING",
    text: "Saving the job wakes the worker. It claims the job with FOR UPDATE SKIP LOCKED, so two workers could never take the same one. A two-second pause stands in for sending the itinerary.",
  },
  {
    title: "The booking is confirmed", parts: ["worker", "bookings", "api", "browser"], routes: ["confirm", "reply"], booking: "CONFIRMED",
    text: "The worker marks the booking CONFIRMED and deletes the job. The news goes out over the same open connection, so the guest's page changes by itself.",
  },
];

/** One check with two browsers on the live site, 23 Dec 2026. */
export const LIVE_CHECK = "Live updates also go through Redis Pub/Sub, so they would reach visitors connected to a second API container. In one check on the live site with two browsers, the second one showed the new seat count 1.2 seconds after the click. The booking was confirmed after 3.5 seconds.";

export const FAILURES = [
  { when: "Two people want the last seat", then: "The first request locks the departure row. The second waits, then reads zero seats and gets a clear “sold out”. In a load test, not on the live site, 60 buyers went for 15 seats: 15 got them and 45 were told “sold out”." },
  { when: "The same booking is sent twice", then: "Both requests carry the same Idempotency-Key, so the second one gets the first booking back. Nobody is booked twice." },
  { when: "The worker crashes halfway", then: "Its claim on the job runs out after 30 seconds and the job is picked up again. A job that fails five times is set aside for a person to look at." },
  { when: "The API is asleep", then: "The site still shows its catalogue. A booking is retried for about 50 seconds with the same key. One wake-up took over three minutes, which is longer than that, so a check every 5 minutes now keeps the API awake." },
  { when: "The live connection drops", then: "The page goes back to asking: every 1.5 seconds for a booking's status and every 15 for seats. It reconnects by itself and loads the lists again, in case it missed something." },
  { when: "Two seat updates arrive in the wrong order", then: "Every seat change raises a version number while the departure is locked. The page ignores an update older than the one it already has." },
];

/* ---------------- a release ---------------- */

export const PIPELINE = [
  { title: "Pull request", time: null, text: "The main branch accepts changes only this way." },
  { title: "Four checks at once", time: "1 min 6 s", text: "Types and build. API tests on a real PostgreSQL and Redis. Trivy and Checkov scans. Terraform tests." },
  { title: "Docker images", time: "3 min 53 s", text: "Both images are built, started and scanned. The API image has to confirm a real booking and block too many sign-ins." },
  { title: "“CI passed”", time: "5 min 8 s in all", text: "One check stands for everything above. If it isn't green, GitHub refuses the merge." },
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
  { what: "A booking never trusts the cache", why: "The cached lists are only for showing treks. Bookings and the seat counts on the booking screen go straight to PostgreSQL." },
  { what: "If Redis stops, the site doesn't", why: "Lists come from PostgreSQL, only slower. The API counts rate limits in its own memory and still sends live updates itself." },
  { what: "What one visitor notices", why: "Very little. On the live site most of the wait is network distance. The gain is how many visitors the small server can handle at once." },
];

/* ---------------- accounts and limits: backend/README.md ---------------- */

export const ACCOUNTS = [
  { what: "Passwords", why: "Stored only as bcrypt hashes, which are slow to guess on purpose. Two at a time are checked, so a rush of logins can't hold up the small server." },
  { what: "Sessions", why: "Logging in returns a signed token (JWT) that lasts one day. The browser sends it with every request, and the API checks the signature. No session is kept on the server." },
  { what: "Roles", why: "Booking needs an account, and a user sees only their own bookings. An admin can add treks and dates and change seats. The role is read from the database each time, so removing it works at once." },
  { what: "Rate limits", why: "Each visitor gets 5 account requests and 20 booking requests in any 60 seconds. After that the API answers 429 and says how long to wait." },
  { what: "Demo accounts", why: "Anyone can try both roles with one click on the login page. The demo admin can change seats but always leaves 1 to 20 free. Only the newest 3 bookings of a demo account stay active." },
  { what: "Weak spot", why: "People who share one internet address, such as a college network, also share its limits." },
];

/* ---------------- indexes: docs/indexing.md ---------------- */

export const INDEXES =
  "A new index lets PostgreSQL jump straight to one user's bookings instead of reading all of them. With 500,000 made-up bookings on a test machine, that list went from 75 ms to 0.3 ms. The live site is far too small to notice. Filtering by season alone got no faster: half of all treks match, so reading the whole table is the right choice.";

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
  { name: "Upstash", job: "Redis: cache, limits, live updates", limit: "500,000 commands a month", fit: "A page answered from the cache needs one command. Over the limit, the API carries on without Redis." },
  { name: "GitHub", job: "Pipeline and images", limit: "Free for public repositories", fit: "The code and both images are public." },
  { name: "UptimeRobot", job: "Outside checks", limit: "One check every 5 minutes", fit: "The same checks keep the API from falling asleep." },
];

export const LIMITS = [
  { what: "No canary in production", why: "Render moves all traffic to a new version at once. The step-by-step release runs only in the lab, on a laptop." },
  { what: "No email is sent", why: "The worker pauses for two seconds where the itinerary email would go. Treks, prices and dates are sample data, and nothing is charged." },
  { what: "One region, one container", why: "The API runs once, in Singapore. If that container stops, bookings stop until it is back, and the status page records it." },
];
