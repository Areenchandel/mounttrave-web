/**
 * Bundled catalogue: shown straight away while the free-tier API wakes up, and always when
 * NEXT_PUBLIC_USE_MOCK=true. catalog.json is a copy of backend/app/seed_data.json; after editing
 * that file run `cp backend/app/seed_data.json lib/catalog.json` (a backend test checks they match).
 * Photos are hot-linked from Unsplash (free licence). Replace `unsplash(...)` with your
 * S3/CloudFront URLs when you have your own photography.
 */
import catalog from "./catalog.json";
import type { Addon, Departure, Destination, Experience, JourneyDetail } from "./types";

export const unsplash = (id: string, w = 1600) =>
  `https://images.unsplash.com/photo-${id}?auto=format&fit=crop&w=${w}&q=80`;

export const PHOTOS = {
  login: { src: unsplash("1454496522488-7a8e488e8606", 2400), alt: "Ama Dablam, a snow peak in the Himalaya" },
  hero: { src: unsplash("1506905925346-21bda4d32df4", 2400), alt: "Snow peaks rising above a sea of cloud at sunrise" },
  chadar: { src: unsplash("1519681393784-d120267933ba", 1200), alt: "Snowy mountains under a starry night sky" },
} as const;

/** Same rule as backend/app/seed.py: dates that have passed move forward by whole years. */
function rollForward(iso: string): string {
  const today = new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD, local time
  let out = iso;
  while (out < today) out = `${Number(out.slice(0, 4)) + 1}${out.slice(4)}`;
  return out;
}

const regionOf = new Map(catalog.destinations.map((d) => [d.slug, d]));

export const journeys = catalog.journeys.map((j) => {
  const departures: Departure[] = j.departures
    .map((d) => { const date = rollForward(d.date); return { ...d, date, id: `${j.slug}-${date}` }; })
    .sort((a, b) => a.date.localeCompare(b.date));
  const dest = regionOf.get(j.destination)!;
  return { ...j, destination_name: dest.name, region: dest.region, departures, next_departure: departures.find((d) => d.seats_left > 0) ?? null };
}) as JourneyDetail[];

export const destinations: Destination[] = catalog.destinations.filter((d) => d.featured).map(({ featured: _, ...d }) => {
  const own = journeys.filter((j) => j.destination === d.slug);
  return { ...d, from_price: Math.min(...own.map((j) => j.price)), journey_count: own.length };
});

export const experiences: Experience[] = catalog.experiences;
export const addons = catalog.addons as Addon[];
