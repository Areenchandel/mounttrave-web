import type { Departure } from "@/lib/types";
import { fmtDate } from "@/lib/api";

/** live: read from the database seconds ago. checking: first read pending. saved: API unreachable, bundled numbers. sample: no API configured. */
export type SeatStatus = "live" | "checking" | "saved" | "sample";

const NOTE: Record<SeatStatus, string> = { live: "Live", checking: "Checking seats", saved: "Reconnecting, last known", sample: "Sample data" };

export function SeatBadge({ status, departure, className = "" }: { status: SeatStatus; departure?: Departure; className?: string }) {
  const live = status === "live";
  return (
    <p role="status" className={`inline-flex min-h-8 flex-wrap items-center gap-x-2 rounded-full border border-line px-3 py-1 text-xs ${className}`}>
      <span className={`relative h-1.5 w-1.5 rounded-full ${live ? "bg-positive" : "bg-warning"}`}>
        {live && <span className="absolute inset-0 animate-ping rounded-full bg-positive opacity-60" />}
      </span>
      <span className="text-muted">{NOTE[status]}</span>
      <span className="font-medium">
        {departure ? `${departure.seats_left} of ${departure.seats_total} seats left for ${fmtDate(departure.date, { day: "numeric", month: "short" })}` : "All batches full"}
      </span>
    </p>
  );
}
