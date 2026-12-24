// Shapes returned by the MountTrave FastAPI backend (see API_CONTRACT.md).

export type Difficulty = "Easy" | "Easy–Moderate" | "Moderate" | "Moderate–Challenging" | "Challenging";
export type Season = "Winter" | "Summer" | "Monsoon";
export type Region = "Himachal" | "Uttarakhand" | "Ladakh";

export interface Photo {
  /** Full image URL (Unsplash now, S3/CloudFront later). */
  src: string;
  alt: string;
  credit?: string;
}

export interface Destination {
  slug: string;
  name: string;
  region: string;
  tagline: string;
  summary: string;
  best_season: string;
  peak_months: number[];
  base_altitude_m: number;
  max_altitude_m: number;
  from_price: number;
  journey_count: number;
  photo: Photo;
}

export interface Departure {
  id: string;
  date: string; // YYYY-MM-DD
  seats_total: number;
  seats_left: number;
  /** Goes up with every seat change. Missing in the bundled catalogue, which is older than anything live. */
  seats_version?: number;
}

export interface ItineraryDay {
  day: number;
  title: string;
  alt: number;
  detail: string;
}

/** Difficulty breakdown, each scored 1 (gentle) to 5 (severe). */
export interface Effort {
  fitness: number;
  terrain: number;
  altitude: number;
  cold: number;
  note: string;
}

export interface PackingGroup {
  group: string;
  items: string[];
}

export interface Addon {
  slug: string;
  name: string;
  blurb: string;
  price: number;
  /** What the price is multiplied by: trekkers, or trekkers x days. */
  unit: "guest" | "guest_day";
}

export interface Availability {
  slug: string;
  departures: Departure[];
  checked_at: string;
}

export interface JourneySummary {
  slug: string;
  name: string;
  destination: string;
  destination_name: string;
  region: string;
  kind: "Trek" | "Expedition" | "Road journey" | "Retreat";
  difficulty: Difficulty;
  days: number;
  max_altitude_m: number;
  price: number;
  currency: "INR";
  rating: number;
  reviews: number;
  summary: string;
  photo: Photo;
  tagline: string;
  duration_label: string | null;
  best_season: string;
  seasons: Season[];
  departures: Departure[];
  next_departure: Departure | null;
}

export interface JourneyDetail extends JourneySummary {
  group_size: number;
  highlights: string[];
  includes: string[];
  excludes: string[];
  packing: PackingGroup[];
  effort: Effort | null;
  distance_km: number | null;
  itinerary: ItineraryDay[];
}

export interface Experience {
  slug: string;
  title: string;
  blurb: string;
  photo: Photo;
}

export interface Paginated<T> {
  items: T[];
  total: number;
}

export type BookingStatus = "PENDING" | "CONFIRMED" | "CANCELLED";

export interface BookingRequest {
  journey_slug: string;
  departure_id: string;
  guests: number;
  lead_name: string;
  email: string;
  phone: string;
  addons?: string[];
}

export interface Booking extends Omit<BookingRequest, "addons"> {
  id: string;
  journey_name: string;
  departure_date: string;
  addons?: { slug: string; name: string; amount: number }[];
  subtotal: number;
  tax: number;
  total: number;
  currency: "INR";
  status: BookingStatus;
  created_at: string;
}

export interface User {
  id: string;
  name: string;
  email: string;
  role: "USER" | "ADMIN";
  /** One of the two shared demo accounts. */
  is_demo: boolean;
}

export interface Login {
  access_token: string;
  user: User;
}
