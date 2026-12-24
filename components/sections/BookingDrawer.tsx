"use client";

import { AnimatePresence, motion } from "framer-motion";
import { ArrowLeft, Check, Loader2, X } from "lucide-react";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { BookingForm } from "@/components/trek/BookingForm";
import type { SeatStatus } from "@/components/trek/SeatBadge";
import { TrekDetail } from "@/components/trek/TrekDetail";
import { Button } from "@/components/ui/primitives";
import { api, ApiError, bundled, fmtDate, inr, USE_MOCK } from "@/lib/api";
import { liveDepartures, useLiveConnected, useLiveSeats, watchBooking, withLiveSeats } from "@/lib/live";
import type { Addon, Booking, JourneyDetail } from "@/lib/types";
import { useDialog } from "@/lib/use-dialog";

// How often to ask over HTTP: without the live connection, and with it (then only as a safety net).
const SEAT_POLL_MS = { offline: 15_000, live: 60_000 };
const BOOKING_POLL_MS = { offline: 1_500, live: 5_000 };

function Reservation({ booking, journey, titleId, onClose }: { booking: Booking; journey: JourneyDetail; titleId: string; onClose: () => void }) {
  const done = booking.status === "CONFIRMED";
  return (
    <div className="flex flex-col items-center px-8 py-16 text-center">
      <span className={`grid h-14 w-14 place-items-center rounded-full ${done ? "bg-positive text-white" : "border border-line-strong"}`}>
        {done ? <Check className="h-6 w-6" /> : <Loader2 className="h-6 w-6 animate-spin text-muted" />}
      </span>
      <h2 id={titleId} className="mt-6 font-serif text-4xl">{done ? "You're going." : "Holding your seats…"}</h2>
      <p className="mt-3 max-w-sm text-sm leading-relaxed text-muted">
        {done
          ? `${journey.name}, ${fmtDate(booking.departure_date, { day: "numeric", month: "long", year: "numeric" })}. Your itinerary and packing list are on their way to ${booking.email}.`
          : "Seats are locked for you while we confirm the departure. This usually takes a few seconds."}
      </p>
      <dl className="mt-10 grid w-full max-w-sm grid-cols-[1fr_auto] gap-y-3 border-t border-line pt-6 text-left text-sm">
        <dt className="text-muted">Reference</dt><dd className="text-right font-medium">{booking.id}</dd>
        <dt className="text-muted">Trekkers</dt><dd className="text-right">{booking.guests}</dd>
        {booking.addons?.map((a) => [<dt key={`${a.slug}-t`} className="text-muted">{a.name}</dt>, <dd key={`${a.slug}-d`} className="text-right tabular-nums">{inr(a.amount)}</dd>])}
        <dt className="text-muted">Total with GST</dt><dd className="text-right tabular-nums">{inr(booking.total)}</dd>
        <dt className="text-muted">Status</dt><dd className="text-right">{done ? "Confirmed" : "Pending"}</dd>
      </dl>
      <Button variant="secondary" className="mt-10" onClick={onClose}>Back to journeys</Button>
    </div>
  );
}

/** Slide-over with three steps: trek detail, trip cost and booking, reservation status. */
export function BookingDrawer({ slug, bookNow, guests, addons, onClose, onBooked }: {
  slug: string | null; bookNow: boolean; guests: number; addons: Addon[]; onClose: () => void; onBooked: () => void;
}) {
  const titleId = useId();
  const panel = useRef<HTMLDivElement>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const [journey, setJourney] = useState<JourneyDetail | null>(null);
  const [seats, setSeats] = useState<SeatStatus>("checking");
  const [error, setError] = useState<string>();
  const [step, setStep] = useState<"detail" | "book">("detail");
  const [booking, setBooking] = useState<Booking | null>(null);
  const connected = useLiveConnected();
  const pace = connected ? "live" : "offline";
  useDialog(!!slug, panel, onClose);
  useLiveSeats(useCallback(() => setJourney((j) => j && withLiveSeats(j)), []));

  const refreshSeats = useCallback(async (s: string, alive: () => boolean = () => true) => {
    try {
      const a = await api.getAvailability(s);
      if (!alive()) return;
      setJourney((j) => (j?.slug === s ? { ...j, departures: liveDepartures(a.departures) } : j));
      setSeats(USE_MOCK ? "sample" : "live");
    } catch {
      if (alive()) setSeats("saved");
    }
  }, []);

  // Show the bundled copy at once, then replace it with the live one.
  useEffect(() => {
    if (!slug) return;
    let live = true;
    const copy = bundled.journey(slug);
    setJourney(copy && withLiveSeats(copy)); setSeats("checking"); setError(undefined); setBooking(null); setStep(bookNow ? "book" : "detail");
    api.getJourney(slug)
      .then((j) => { if (live) { setJourney(withLiveSeats(j)); setSeats(USE_MOCK ? "sample" : "live"); } })
      .catch((e: ApiError) => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [slug, bookNow]);

  // Keep seat counts current while the drawer is open and the tab is visible.
  useEffect(() => {
    if (!slug || booking) return;
    let live = true;
    const tick = () => { if (!document.hidden) void refreshSeats(slug, () => live); };
    tick();
    const t = setInterval(tick, SEAT_POLL_MS[pace]);
    return () => { live = false; clearInterval(t); };
  }, [slug, booking, refreshSeats, pace]);

  useEffect(() => { scroller.current?.scrollTo(0, 0); }, [step, slug, booking?.id]);

  // The live connection reports the confirmation at once.
  const pendingId = booking?.status === "PENDING" ? booking.id : null;
  useEffect(() => {
    if (!pendingId) return;
    return watchBooking(pendingId, (status) => setBooking((b) => (b?.id === pendingId && b.status === "PENDING" ? { ...b, status } : b)));
  }, [pendingId]);

  // Also poll while the booking is PENDING (the backend's worker confirms it). A failed poll schedules the next one too.
  const [polls, setPolls] = useState(0);
  useEffect(() => {
    if (booking?.status !== "PENDING") return;
    let live = true;
    const t = setTimeout(() => {
      api.getBooking(booking.id).then((b) => live && setBooking(b)).catch(() => {}).finally(() => live && setPolls((n) => n + 1));
    }, BOOKING_POLL_MS[pace]);
    return () => { live = false; clearTimeout(t); };
  }, [booking, polls, pace]);

  return (
    <AnimatePresence>
      {slug && (
        <div className="fixed inset-0 z-50">
          <motion.div className="absolute inset-0 bg-black/40 backdrop-blur-[2px]" onClick={onClose}
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} />
          <motion.div
            ref={panel} role="dialog" aria-modal="true" aria-labelledby={titleId}
            initial={{ x: "100%" }} animate={{ x: 0 }} exit={{ x: "100%" }} transition={{ type: "spring", stiffness: 320, damping: 36 }}
            className="absolute inset-y-0 right-0 flex w-full max-w-xl flex-col overflow-clip bg-surface text-ink shadow-e3 sm:inset-y-3 sm:right-3 sm:rounded-card"
          >
            <div className="flex h-[73px] shrink-0 items-center justify-between border-b border-line px-6">
              {step === "book" && !booking
                ? <button onClick={() => setStep("detail")} className="-ml-2 inline-flex h-10 items-center gap-2 rounded-full px-2 text-sm text-muted hover:text-ink"><ArrowLeft className="h-4 w-4" /> Trek details</button>
                : <p className="text-sm text-muted">{booking ? "Reservation" : "Trek details"}</p>}
              <button onClick={onClose} aria-label="Close" className="grid h-10 w-10 place-items-center rounded-full hover:bg-canvas"><X className="h-5 w-5" /></button>
            </div>

            <div ref={scroller} className="relative flex-1 overflow-y-auto overscroll-contain">
              {!journey && !error && <div className="space-y-4 p-6"><div className="aspect-[16/9] animate-pulse rounded-card bg-raised" /><div className="h-8 w-2/3 animate-pulse rounded bg-raised" /></div>}
              {!journey && error && <p className="p-6 text-sm text-muted">{error}</p>}
              {journey && (booking
                ? <Reservation booking={booking} journey={journey} titleId={titleId} onClose={onClose} />
                : step === "detail"
                  ? <TrekDetail journey={journey} seats={seats} titleId={titleId} onBook={() => setStep("book")} />
                  : <BookingForm journey={journey} addons={addons} seats={seats} initialGuests={guests} titleId={titleId}
                      onBooked={(b) => { setBooking(b); onBooked(); }} onSeatsChanged={() => void refreshSeats(journey.slug)} />)}
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
