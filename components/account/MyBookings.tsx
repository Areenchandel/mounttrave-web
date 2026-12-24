"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Button, Chip } from "@/components/ui/primitives";
import { api, ApiError, fmtDate, inr } from "@/lib/api";
import type { Booking } from "@/lib/types";
import { AccountPage } from "./AccountPage";

const STATUS = {
  CONFIRMED: { label: "Confirmed", color: "text-positive" },
  PENDING: { label: "Confirming", color: "text-warning" },
  CANCELLED: { label: "Cancelled", color: "text-muted" },
};

function List({ demo }: { demo: boolean }) {
  const [bookings, setBookings] = useState<Booking[]>();
  const [error, setError] = useState<string>();
  const load = useCallback(() => {
    setError(undefined);
    api.getMyBookings().then((r) => setBookings(r.items)).catch((e: ApiError) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  // A new booking is confirmed within seconds: look again until it is.
  useEffect(() => {
    if (!bookings?.some((b) => b.status === "PENDING")) return;
    const t = setTimeout(load, 3000);
    return () => clearTimeout(t);
  }, [bookings, load]);

  if (!bookings) return error
    ? <div role="alert"><p className="mb-4 text-sm text-warning">{error}</p><Button variant="secondary" onClick={load}>Try again</Button></div>
    : <div className="grid gap-3" aria-label="Loading">{[0, 1].map((i) => <div key={i} className="h-28 animate-pulse rounded-card bg-raised" />)}</div>;

  return (
    <>
      {demo && <p className="mb-6 text-sm text-muted">Everyone who tries the demo shares this list. Only the newest 3 bookings stay active.</p>}
      {bookings.length === 0 && (
        <div className="rounded-card bg-surface p-8 shadow-e1">
          <p className="font-serif text-2xl">No trips yet.</p>
          <Link href="/#journeys" className="mt-3 inline-block text-sm font-medium underline decoration-line-strong underline-offset-4 hover:decoration-current">Find a trek</Link>
        </div>
      )}
      <ul className="grid gap-3">
        {bookings.map((b) => (
          <li key={b.id} className="flex flex-wrap items-center justify-between gap-x-8 gap-y-4 rounded-card bg-surface p-6 shadow-e1">
            <div>
              <h2 className="font-serif text-2xl leading-tight">{b.journey_name}</h2>
              <p className="mt-2 text-sm text-muted">{fmtDate(b.departure_date, { day: "numeric", month: "long", year: "numeric" })} · {b.guests} {b.guests === 1 ? "trekker" : "trekkers"} · {b.id}</p>
            </div>
            <div className="flex items-center gap-5">
              <span className="font-medium tabular-nums">{inr(b.total)}</span>
              <Chip className={STATUS[b.status].color}>{STATUS[b.status].label}</Chip>
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}

export const MyBookings = () => (
  <AccountPage title="My Bookings" sub="Every trip you have booked, newest first.">{(user) => <List key={user.id} demo={user.is_demo} />}</AccountPage>
);
