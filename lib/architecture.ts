/** Content of the /architecture page. Add a row here when a part is added; the page needs no change.
 *  Only list what is built, and only numbers that were measured. */

export const REPO = "https://github.com/Areenchandel/mounttrave-web";
export const source = (path: string) => `${REPO}/blob/main/${path}`;

/* ---------------- a booking ---------------- */

export type Part = "browser" | "vercel" | "api" | "worker" | "departures" | "bookings" | "jobs";
export type Route = "open" | "post" | "reply" | "seats" | "book" | "enqueue" | "claim" | "confirm";

export interface BookingStep { title: string; text: string; parts: Part[]; routes: Route[]; booking?: "PENDING" | "CONFIRMED" }

export const BOOKING: BookingStep[] = [
  {
    title: "The page opens", parts: ["browser", "vercel"], routes: ["open"],
    text: "Vercel serves the site with a copy of the trek catalogue inside it, so the page never waits for the API. Live seats and prices replace that copy when they arrive.",
  },
  {
    title: "The booking is sent", parts: ["browser", "api"], routes: ["post"],
    text: "The browser sends the trip, the date and the number of guests, plus a unique Idempotency-Key. It doesn't decide the price: the API works that out from the database.",
  },
  {
    title: "Three writes, saved together", parts: ["api", "departures", "bookings", "jobs"], routes: ["seats", "book", "enqueue"], booking: "PENDING",
    text: "The API locks the departure, checks the seats and takes them. It saves the booking as PENDING and adds a job to the queue in the same transaction, so there is never a booking without its job.",
  },
  {
    title: "The guest gets an answer", parts: ["browser", "api"], routes: ["reply"], booking: "PENDING",
    text: "The API replies without waiting for the slow work. The browser then asks for the booking's status every 1.5 seconds.",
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
  { when: "Two people want the last seat", then: "The first request locks the departure row. The second waits, then reads zero seats and gets a clear “sold out”. A database constraint backs this up." },
  { when: "The same booking is sent twice", then: "Both requests carry the same Idempotency-Key, so the second one gets the first booking back. Nobody is booked twice." },
  { when: "The worker crashes halfway", then: "Its claim on the job runs out after 30 seconds and the job is picked up again. A job that fails five times is set aside for a person to look at." },
  { when: "The API is asleep", then: "The site still shows its catalogue. A booking is retried for about 50 seconds with the same key while the server wakes." },
];

/* ---------------- a release ---------------- */

export const PIPELINE = [
  { title: "Pull request", time: null, text: "The main branch accepts changes only this way." },
  { title: "Three checks at once", time: "36 s", text: "Types and build. Lint and API tests on a real PostgreSQL. Trivy and Checkov scans of the code." },
  { title: "Docker images", time: "1 min 53 s", text: "Both images are built, started and scanned. The API image has to take a booking all the way to CONFIRMED." },
  { title: "“CI passed”", time: "2 min 41 s in all", text: "One check stands for everything above. If it isn't green, GitHub refuses the merge." },
  { title: "Live", time: null, text: "The same pipeline runs again on main. Vercel and Render are set to wait for its result before they deploy." },
];

/* ---------------- the canary lab ---------------- */

export const RELEASES = [
  { name: "Healthy version", seconds: 154, end: "Live for everyone", good: true, text: "It got 20% of the traffic, then 50%, then all of it. Each step had to hold for a minute." },
  { name: "Broken version", seconds: 67, end: "Rolled back", good: false, text: "It never got past 20% of the traffic. Its success rate had fallen to 57% when the release was stopped, and no one had to step in." },
];

/* ---------------- what runs where ---------------- */

export const PLACES = ["Production", "Docker Compose", "Kubernetes lab"] as const;
export const WHERE: { part: string; in: [string, string, string] }[] = [
  { part: "Purpose", in: ["The live site", "Daily development", "Practising releases"] },
  { part: "API", in: ["One container on Render", "One container", "Two pods behind Traefik"] },
  { part: "Worker", in: ["Inside the API container", "Its own container", "Its own pod"] },
  { part: "Queue", in: ["Jobs table in PostgreSQL", "SQS, on LocalStack", "Jobs table in PostgreSQL"] },
  { part: "Database", in: ["Neon", "PostgreSQL container", "PostgreSQL pod"] },
  { part: "Releases", in: ["Vercel and Render, after CI", "Started by hand", "ArgoCD and Argo Rollouts"] },
  { part: "Monitoring", in: ["UptimeRobot and the status page", "Logs", "Prometheus and Grafana"] },
];

/* ---------------- cost ---------------- */

export const COSTS = [
  { name: "Vercel", job: "Website", limit: "Hobby plan, for personal projects", fit: "The pages are pre-built, and photos come straight from Unsplash." },
  { name: "Render", job: "API and worker", limit: "750 hours a month", fit: "One service running non-stop needs 744 at most. That is why the worker shares the API's container." },
  { name: "Neon", job: "PostgreSQL", limit: "100 compute hours a month", fit: "After two quiet minutes the worker stops asking for jobs, so the database can sleep." },
  { name: "GitHub", job: "Pipeline and images", limit: "Free for public repositories", fit: "The code and both images are public." },
  { name: "UptimeRobot", job: "Outside checks", limit: "One check every 5 minutes", fit: "The same checks keep the API from falling asleep." },
];

export const LIMITS = [
  { what: "No canary in production", why: "Render moves all traffic to a new version at once. The step-by-step release runs only in the lab, on a laptop." },
  { what: "No email is sent", why: "The worker pauses for two seconds where the itinerary email would go. Treks, prices and dates are sample data, and nothing is charged." },
  { what: "One region, one container", why: "The API runs once, in Singapore. If that container stops, bookings stop until it is back, and the status page records it." },
];
