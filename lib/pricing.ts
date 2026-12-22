import type { Addon, JourneySummary } from "./types";

export const TAX_RATE = 0.05; // matches tax_rate_bp in backend/app/config.py

export const addonAmount = (a: Addon, guests: number, days: number) => a.price * guests * (a.unit === "guest_day" ? days : 1);

/**
 * Instant estimate for the calculator. Same formula as backend/app/services/bookings.py; the server
 * works the price out again from its own data, so this number is never trusted.
 */
export function quote(journey: Pick<JourneySummary, "price" | "days">, guests: number, addons: Addon[]) {
  const trek = journey.price * guests;
  const extras = addons.map((a) => ({ slug: a.slug, name: a.name, amount: addonAmount(a, guests, journey.days) }));
  const subtotal = trek + extras.reduce((sum, x) => sum + x.amount, 0);
  const tax = Math.round(subtotal * TAX_RATE);
  return { trek, extras, subtotal, tax, total: subtotal + tax };
}
