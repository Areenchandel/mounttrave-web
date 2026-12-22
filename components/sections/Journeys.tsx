"use client";

import { ArrowRight, Check, Heart, Plus, X } from "lucide-react";
import { MAX_COMPARE } from "@/components/trek/Compare";
import { FilterBar } from "@/components/trek/FilterBar";
import { Photo } from "@/components/ui/Photo";
import { SpotlightCard } from "@/components/ui/SpotlightCard";
import { Reveal, SectionHead } from "@/components/ui/primitives";
import { daysLabel, fmtDate, inr, metres, MONTHS, seatsLeft } from "@/lib/api";
import type { Filters } from "@/lib/filters";
import type { Destination, JourneySummary } from "@/lib/types";
import type { SearchValue } from "./TripSearch";

interface Picks { list: string[]; toggle: (slug: string) => void; full: boolean }

export function Journeys({ journeys, total, loading, waking, destinations, search, filters, bounds, saved, compare, onFilters, onSearch, onClear, onOpen }: {
  journeys: JourneySummary[]; // already filtered and sorted
  total: number;
  loading: boolean;
  waking: boolean; // showing the bundled catalogue until the API answers
  destinations: Destination[];
  search: SearchValue;
  filters: Filters;
  bounds: [number, number];
  saved: Picks;
  compare: Picks;
  onFilters: (f: Filters) => void;
  onSearch: (v: SearchValue) => void;
  onClear: () => void;
  onOpen: (slug: string) => void;
}) {
  // Choices made in the hero search or the destination tiles, shown as removable chips.
  const trip = [
    search.destination && { label: destinations.find((d) => d.slug === search.destination)?.name ?? search.destination, off: { destination: "" } },
    search.month && { label: `${MONTHS[search.month - 1]} departures`, off: { month: 0 } },
    search.guests > 2 && { label: `${search.guests} trekkers`, off: { guests: 2 } },
  ].filter((x) => !!x);
  const active = trip.length > 0 || !!(filters.q || filters.region || filters.difficulty || filters.season || filters.price || filters.savedOnly);

  return (
    <section id="journeys" className="scroll-mt-24 border-y border-line bg-surface/50 py-24 sm:py-32">
      <div className="container-x">
        <SectionHead eyebrow="2027 departures" title={<>Journeys with seats <em className="text-muted">still open.</em></>} />
        <FilterBar value={filters} bounds={bounds} savedCount={saved.list.length} onChange={onFilters} />

        <div className="mb-6 flex min-h-10 flex-wrap items-center gap-2 text-sm">
          <p role="status" className="mr-2 text-muted">{journeys.length} of {total} journeys{waking && " · updating live seat counts"}</p>
          {trip.map((t) => (
            <button key={t.label} onClick={() => onSearch({ ...search, ...t.off })} aria-label={`Remove filter: ${t.label}`}
              className="inline-flex h-9 items-center gap-1.5 rounded-full border border-line pl-3.5 pr-2.5 text-muted transition hover:border-line-strong hover:text-ink">
              {t.label} <X className="h-3.5 w-3.5" />
            </button>
          ))}
          {active && <button onClick={onClear} className="ml-auto h-9 px-2 text-muted underline-offset-4 hover:text-ink hover:underline">Clear all</button>}
        </div>

        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {loading
            ? Array.from({ length: 3 }, (_, i) => <div key={i} className="h-[460px] animate-pulse rounded-card bg-raised" />)
            : journeys.map((j, i) => {
              const isSaved = saved.list.includes(j.slug), picked = compare.list.includes(j.slug);
              return (
                <Reveal key={j.slug} delay={(i % 3) * 0.06}>
                  <SpotlightCard onClick={() => onOpen(j.slug)} label={`View details for ${j.name}`}>
                    <div className="relative">
                      <Photo photo={j.photo} className="aspect-[4/3]" imgClassName="group-hover:scale-[1.04]" sizes="(min-width: 1024px) 33vw, (min-width: 640px) 50vw, 100vw" />
                      <button onClick={() => saved.toggle(j.slug)} aria-pressed={isSaved} aria-label={`Save ${j.name}`}
                        className="absolute right-4 top-4 z-30 grid h-10 w-10 place-items-center rounded-full bg-black/30 text-white backdrop-blur-md transition hover:bg-black/50">
                        <Heart className={`h-[18px] w-[18px] ${isSaved ? "fill-current" : ""}`} />
                      </button>
                      <button onClick={() => compare.toggle(j.slug)} aria-pressed={picked} disabled={compare.full && !picked} aria-label={`Compare ${j.name}`}
                        title={compare.full && !picked ? `You can compare up to ${MAX_COMPARE} treks` : undefined}
                        className={`absolute bottom-4 left-4 z-30 inline-flex h-9 items-center gap-1.5 rounded-full px-3.5 text-xs font-medium backdrop-blur-md transition disabled:opacity-50 ${picked ? "bg-white text-[#15181b]" : "bg-black/30 text-white hover:bg-black/50"}`}>
                        {picked ? <Check className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />} Compare
                      </button>
                    </div>
                    <div className="flex flex-col gap-4 p-6">
                      <p className="text-xs text-muted">{j.destination_name} · {j.tagline} · {j.difficulty}</p>
                      <h3 className="font-serif text-[28px] leading-[1.05]">{j.name}</h3>
                      <p className="line-clamp-2 text-sm leading-relaxed text-muted">{j.summary}</p>
                      <dl className="grid grid-cols-3 border-y border-line py-4 text-sm">
                        <div><dt className="text-xs text-faint">Days</dt><dd className="mt-1">{daysLabel(j)}</dd></div>
                        <div className="border-l border-line pl-4"><dt className="text-xs text-faint">High point</dt><dd className="mt-1">{metres(j.max_altitude_m)} m</dd></div>
                        <div className="border-l border-line pl-4"><dt className="text-xs text-faint">Rating</dt><dd className="mt-1">{j.rating} <span className="text-faint">({j.reviews})</span></dd></div>
                      </dl>
                      <div className="flex items-end justify-between gap-4">
                        <div>
                          <p className="text-xl font-medium tabular-nums">{inr(j.price)}<span className="ml-1 text-xs font-normal text-muted">per trekker</span></p>
                          {j.next_departure && (
                            <p className="mt-1 text-xs text-muted">
                              Next {fmtDate(j.next_departure.date, { day: "numeric", month: "short" })} ·{" "}
                              <span className={j.next_departure.seats_left <= 4 ? "font-medium text-warning" : ""}>
                                {seatsLeft(j.next_departure.seats_left)}
                              </span>
                            </p>
                          )}
                        </div>
                        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full border border-line-strong transition group-hover:border-ink group-hover:bg-ink group-hover:text-canvas">
                          <ArrowRight className="h-4 w-4" />
                        </span>
                      </div>
                    </div>
                  </SpotlightCard>
                </Reveal>
              );
            })}
          {!loading && journeys.length === 0 && (
            <div className="col-span-full rounded-card border border-dashed border-line-strong p-12 text-center">
              <p className="font-serif text-3xl">{filters.savedOnly && saved.list.length === 0 ? "Nothing saved yet." : "No journeys match."}</p>
              <p className="mt-2 text-sm text-muted">{filters.savedOnly && saved.list.length === 0 ? "Tap the heart on a trek to keep it here." : "Try a wider price range, another season or fewer trekkers."}</p>
              <button onClick={onClear} className="mt-6 text-sm underline underline-offset-4">Clear filters</button>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
