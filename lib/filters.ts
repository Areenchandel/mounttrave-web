import type { JourneySummary, Region, Season } from "./types";

export const REGIONS: Region[] = ["Himachal", "Uttarakhand", "Ladakh"];
export const LEVELS = ["Easy", "Moderate", "Challenging"] as const;
export const SEASONS: Season[] = ["Winter", "Summer", "Monsoon"];
export const SORTS = [
  { id: "recommended", label: "Recommended" },
  { id: "price_asc", label: "Price, low to high" },
  { id: "price_desc", label: "Price, high to low" },
  { id: "altitude", label: "Highest altitude" },
  { id: "altitude_asc", label: "Lowest altitude" },
  { id: "days", label: "Shortest first" },
  { id: "days_desc", label: "Longest first" },
] as const;
export type SortId = (typeof SORTS)[number]["id"];

export interface Filters {
  q: string;
  region: Region | "";
  difficulty: (typeof LEVELS)[number] | "";
  season: Season | "";
  price: [number, number] | null; // null = any
  sort: SortId;
  savedOnly: boolean;
}

export const NO_FILTERS: Filters = { q: "", region: "", difficulty: "", season: "", price: null, sort: "recommended", savedOnly: false };

/** Trip details from the hero search bar. */
export interface Trip { destination: string; month: number; guests: number }

const PRICE_STEP = 500;
export function priceBounds(items: JourneySummary[]): [number, number] {
  if (!items.length) return [0, 35000];
  const p = items.map((j) => j.price);
  return [Math.floor(Math.min(...p) / PRICE_STEP) * PRICE_STEP, Math.ceil(Math.max(...p) / PRICE_STEP) * PRICE_STEP];
}
export { PRICE_STEP };

const by: Record<SortId, (a: JourneySummary, b: JourneySummary) => number> = {
  recommended: (a, b) => b.rating - a.rating || b.reviews - a.reviews,
  price_asc: (a, b) => a.price - b.price,
  price_desc: (a, b) => b.price - a.price,
  altitude: (a, b) => b.max_altitude_m - a.max_altitude_m,
  altitude_asc: (a, b) => a.max_altitude_m - b.max_altitude_m,
  days: (a, b) => a.days - b.days,
  days_desc: (a, b) => b.days - a.days,
};

/** Filtering runs in the browser on the loaded catalogue, so results change on every keystroke. GET /treks takes the same filters. */
export function applyFilters(items: JourneySummary[], f: Filters, trip: Trip, saved: string[]) {
  const words = f.q.toLowerCase().split(/\s+/).filter(Boolean);
  return items
    .filter((j) => {
      const text = `${j.name} ${j.summary} ${j.tagline} ${j.destination_name} ${j.region}`.toLowerCase();
      return words.every((w) => text.includes(w))
        && (!f.region || j.region.startsWith(f.region))
        && (!f.difficulty || j.difficulty.includes(f.difficulty)) // "Easy" also finds "Easy–Moderate"
        && (!f.season || j.seasons.includes(f.season))
        && (!f.price || (j.price >= f.price[0] && j.price <= f.price[1]))
        && (!f.savedOnly || saved.includes(j.slug))
        && (!trip.destination || j.destination === trip.destination)
        // One departure has to match both the month and the group size.
        && j.departures.some((d) => (!trip.month || Number(d.date.slice(5, 7)) === trip.month) && d.seats_left >= trip.guests);
    })
    .sort(by[f.sort]);
}
