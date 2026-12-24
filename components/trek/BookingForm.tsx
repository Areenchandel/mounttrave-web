"use client";

import { Loader2, Minus, Plus } from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/primitives";
import { api, ApiError, daysLabel, fmtDate, inr, newIdempotencyKey } from "@/lib/api";
import { useUser } from "@/lib/auth";
import { addonAmount, quote, TAX_RATE } from "@/lib/pricing";
import type { Addon, Booking, BookingRequest, JourneyDetail } from "@/lib/types";
import { SeatBadge, type SeatStatus } from "./SeatBadge";

const MAX_GUESTS = 8; // the API's limit per booking
const input = "h-12 w-full rounded-xl border border-line bg-canvas px-4 text-base text-ink placeholder:text-faint transition focus:border-ink focus:outline-none";

export function BookingForm({ journey, addons, seats, initialGuests, titleId, onBooked, onSeatsChanged }: {
  journey: JourneyDetail; addons: Addon[]; seats: SeatStatus; initialGuests: number; titleId: string;
  onBooked: (b: Booking) => void; onSeatsChanged: () => void;
}) {
  const open = journey.departures.filter((d) => d.seats_left > 0);
  const [departure, setDeparture] = useState(() => (open.find((d) => d.seats_left >= initialGuests) ?? open[0])?.id ?? "");
  const [wanted, setWanted] = useState(initialGuests);
  const [picked, setPicked] = useState<string[]>([]);
  const user = useUser();
  const [typed, setTyped] = useState<{ lead_name?: string; email?: string; phone?: string }>({});
  // The account fills in what it knows. The shared demo accounts always book with sample details (backend/app/demo.py).
  const form = user?.is_demo ? { lead_name: "Demo Trekker", email: "demo.user@example.com", phone: "+91 90000 00000" }
    : { lead_name: user?.name ?? "", email: user?.email ?? "", phone: "", ...typed };
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string>();
  // One key per distinct request: retrying the same booking reuses it, changing anything starts a new one.
  const attempt = useRef({ body: "", key: "" });

  const dep = journey.departures.find((d) => d.id === departure);
  const maxGuests = Math.min(MAX_GUESTS, dep?.seats_left || 1);
  const guests = Math.min(wanted, maxGuests); // live seat counts can drop while the form is open
  const price = quote(journey, guests, addons.filter((a) => picked.includes(a.slug)));
  const valid = form.lead_name.trim().length > 1 && /^\S+@\S+\.\S+$/.test(form.email.trim()) && /^[+\d][\d\s-]{7,}$/.test(form.phone.trim())
    && !!dep && dep.seats_left >= guests;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!dep || !valid || submitting) return;
    const body: BookingRequest = {
      journey_slug: journey.slug, departure_id: dep.id, guests,
      lead_name: form.lead_name.trim(), email: form.email.trim(), phone: form.phone.trim(),
      ...(picked.length ? { addons: [...picked].sort() } : {}),
    };
    const json = JSON.stringify(body);
    if (attempt.current.body !== json) attempt.current = { body: json, key: newIdempotencyKey() };
    setSubmitting(true); setError(undefined);
    try {
      onBooked(await api.createBooking(body, attempt.current.key));
    } catch (err) {
      setError((err as ApiError).message);
      if ((err as ApiError).status === 409) { attempt.current = { body: "", key: "" }; onSeatsChanged(); }
    } finally {
      setSubmitting(false);
    }
  };

  const step = "grid h-9 w-9 place-items-center rounded-full border border-line-strong disabled:opacity-30";
  return (
    <form onSubmit={submit} noValidate>
      <div className="px-6 pt-6">
        <p className="text-xs text-muted">{daysLabel(journey)} days · {journey.difficulty}</p>
        <h2 id={titleId} className="mt-2 font-serif text-4xl leading-[1.05]">{journey.name}</h2>
        <SeatBadge status={seats} departure={dep} className="mt-4" />
      </div>

      <fieldset disabled={submitting} className="contents">
        <section className="mt-8 border-t border-line px-6 pt-6">
          <h3 className="text-sm font-medium">Batch date</h3>
          <div className="mt-3 grid gap-2" role="radiogroup" aria-label="Batch date">
            {journey.departures.map((d) => (
              <button type="button" role="radio" aria-checked={departure === d.id} key={d.id} disabled={d.seats_left === 0} onClick={() => setDeparture(d.id)}
                className={`flex h-14 items-center justify-between rounded-xl border px-4 text-left text-sm transition disabled:opacity-40 ${departure === d.id ? "border-ink ring-1 ring-ink" : "border-line hover:border-line-strong"}`}>
                <span>{fmtDate(d.date, { weekday: "short", day: "numeric", month: "long", year: "numeric" })}</span>
                <span className={d.seats_left <= 4 ? "text-warning" : "text-muted"}>{d.seats_left ? `${d.seats_left} of ${d.seats_total} left` : "Full"}</span>
              </button>
            ))}
          </div>
          <div className="mt-4 flex items-center justify-between rounded-xl border border-line px-4 py-3">
            <span className="text-sm">Trekkers{guests >= maxGuests && <span className="block text-xs text-muted">{maxGuests === MAX_GUESTS ? `Up to ${MAX_GUESTS} per booking` : "All seats left on this batch"}</span>}</span>
            <div className="flex items-center gap-4">
              <button type="button" aria-label="Fewer trekkers" disabled={guests <= 1} onClick={() => setWanted(guests - 1)} className={step}><Minus className="h-4 w-4" /></button>
              <span className="w-4 text-center tabular-nums" aria-live="polite">{guests}</span>
              <button type="button" aria-label="More trekkers" disabled={guests >= maxGuests} onClick={() => setWanted(guests + 1)} className={step}><Plus className="h-4 w-4" /></button>
            </div>
          </div>
        </section>

        {addons.length > 0 && (
          <section className="mt-6 border-t border-line px-6 pt-6">
            <h3 className="text-sm font-medium">Add-ons <span className="font-normal text-muted">(optional)</span></h3>
            <div className="mt-3 grid gap-2">
              {addons.map((a) => {
                const on = picked.includes(a.slug);
                return (
                  <label key={a.slug} className={`flex cursor-pointer items-start gap-3 rounded-xl border p-4 text-sm transition ${on ? "border-ink ring-1 ring-ink" : "border-line hover:border-line-strong"}`}>
                    <input type="checkbox" checked={on} onChange={() => setPicked(on ? picked.filter((s) => s !== a.slug) : [...picked, a.slug])} className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--accent)]" />
                    <span className="flex-1">{a.name}<span className="mt-0.5 block text-xs leading-relaxed text-muted">{a.blurb}</span></span>
                    <span className="text-right tabular-nums">{inr(addonAmount(a, guests, journey.days))}<span className="block text-xs text-muted">{inr(a.price)} each{a.unit === "guest_day" ? " per day" : ""}</span></span>
                  </label>
                );
              })}
            </div>
          </section>
        )}

        {user && <section className="mt-6 border-t border-line px-6 pt-6">
          <h3 className="text-sm font-medium">Lead trekker</h3>
          {user.is_demo ? <p className="mt-3 text-sm leading-relaxed text-muted">This is a shared demo account, so the booking is made with sample contact details.</p> : <div className="mt-3 grid gap-3">
            <label className="sr-only" htmlFor="b-name">Full name</label>
            <input id="b-name" className={input} placeholder="Full name" autoComplete="name" value={form.lead_name} onChange={(e) => setTyped({ ...typed, lead_name: e.target.value })} />
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="sr-only" htmlFor="b-email">Email</label>
              <input id="b-email" className={input} type="email" placeholder="Email" autoComplete="email" value={form.email} onChange={(e) => setTyped({ ...typed, email: e.target.value })} />
              <label className="sr-only" htmlFor="b-phone">Phone</label>
              <input id="b-phone" className={input} type="tel" placeholder="Phone" autoComplete="tel" value={form.phone} onChange={(e) => setTyped({ ...typed, phone: e.target.value })} />
            </div>
          </div>}
        </section>}
      </fieldset>

      <section className="mt-6 border-t border-line px-6 pb-6 pt-6" aria-label="Price breakdown">
        <h3 className="text-sm font-medium">Your trip cost</h3>
        <dl className="mt-3 grid grid-cols-[1fr_auto] gap-x-4 gap-y-2 text-sm tabular-nums">
          <dt className="text-muted">{inr(journey.price)} × {guests} {guests === 1 ? "trekker" : "trekkers"}</dt><dd className="text-right">{inr(price.trek)}</dd>
          {price.extras.map((x) => [<dt key={`${x.slug}-t`} className="text-muted">{x.name}</dt>, <dd key={`${x.slug}-d`} className="text-right">{inr(x.amount)}</dd>])}
          <dt className="text-muted">GST {TAX_RATE * 100}%</dt><dd className="text-right">{inr(price.tax)}</dd>
        </dl>
      </section>

      <div className="sticky bottom-0 border-t border-line bg-surface/95 px-6 py-4 backdrop-blur">
        {error && <p role="alert" className="mb-3 text-sm text-warning">{error}</p>}
        <div className="mb-3 flex items-baseline justify-between text-sm">
          <span className="text-muted">Total with GST</span>
          <span className="text-xl font-medium tabular-nums" aria-live="polite">{inr(price.total)}</span>
        </div>
        {user ? (
          <Button type="submit" size="lg" className="w-full" disabled={!valid || submitting}>
            {submitting ? <><Loader2 className="h-4 w-4 animate-spin" /> Reserving</> : "Reserve seats"}
          </Button>
        ) : (
          <Link href={`/login/?next=${encodeURIComponent(`/?book=${journey.slug}`)}`}
            className="flex h-14 w-full items-center justify-center rounded-full bg-accent text-[15px] font-medium text-accent-ink transition hover:brightness-110">Log in to reserve</Link>
        )}
        <p className="mt-2 text-center text-xs text-faint">No payment now. Free cancellation up to 21 days before departure.</p>
      </div>
    </form>
  );
}
