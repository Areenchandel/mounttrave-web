"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Footer } from "@/components/layout/Footer";
import { Navbar } from "@/components/layout/Navbar";
import { Approach } from "@/components/sections/Approach";
import { BookingDrawer } from "@/components/sections/BookingDrawer";
import { Closing } from "@/components/sections/Closing";
import { DestinationBento } from "@/components/sections/DestinationBento";
import { Experiences } from "@/components/sections/Experiences";
import { Hero } from "@/components/sections/Hero";
import { Journeys } from "@/components/sections/Journeys";
import { TripSearch, type SearchValue } from "@/components/sections/TripSearch";
import { CompareDialog, CompareTray, MAX_COMPARE } from "@/components/trek/Compare";
import { RidgeLine } from "@/components/ui/RidgeLine";
import { api, bundled, USE_MOCK } from "@/lib/api";
import { applyFilters, NO_FILTERS, priceBounds, type Filters } from "@/lib/filters";
import { useLiveSeats, withLiveSeats } from "@/lib/live";
import type { Addon, Destination, Experience, JourneySummary } from "@/lib/types";
import { useStoredList } from "@/lib/use-stored-list";

const EMPTY: SearchValue = { destination: "", month: 0, guests: 2 };

export function Landing() {
  const [destinations, setDestinations] = useState<Destination[]>([]);
  const [experiences, setExperiences] = useState<Experience[]>([]);
  const [journeys, setJourneys] = useState<JourneySummary[]>([]);
  const [addons, setAddons] = useState<Addon[]>([]);
  const [waking, setWaking] = useState(!USE_MOCK);
  const [draft, setDraft] = useState<SearchValue>(EMPTY);   // what's in the hero search bar
  const [search, setSearch] = useState<SearchValue>(EMPTY); // what's applied to the list
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [open, setOpen] = useState<string | null>(null);
  const [comparing, setComparing] = useState(false);
  const [bookNow, setBookNow] = useState(false); // back from /login: skip the details and open the booking form
  const saved = useStoredList("mt-saved");
  const compare = useStoredList("mt-compare", MAX_COMPARE);

  const loadJourneys = useCallback((fresh = false) => api.getJourneys(fresh).then((r) => { setJourneys(r.items.map(withLiveSeats)); setWaking(false); }).catch(() => {}), []);

  // Seat counts on the cards follow every booking, whoever makes it.
  useLiveSeats(
    useCallback(() => setJourneys((js) => js.map(withLiveSeats)), []),
    useCallback(() => void loadJourneys(true), [loadJourneys]),
  );

  // The bundled catalogue renders at once; live data replaces it when the API answers (a cold start takes up to a minute).
  useEffect(() => {
    setDestinations(bundled.destinations); setExperiences(bundled.experiences);
    setJourneys(bundled.journeys); setAddons(bundled.addons);
    void loadJourneys();
    api.getDestinations().then(setDestinations).catch(() => {});
    api.getExperiences().then(setExperiences).catch(() => {});
    api.getAddons().then(setAddons).catch(() => {});
  }, [loadJourneys]);

  useEffect(() => {
    const slug = new URLSearchParams(window.location.search).get("book");
    if (!slug) return;
    window.history.replaceState(null, "", "/");
    setBookNow(true); setOpen(slug);
  }, []);

  const shown = useMemo(() => applyFilters(journeys, filters, search, saved.list), [journeys, filters, search, saved.list]);
  const bounds = useMemo(() => priceBounds(journeys), [journeys]);
  const compared = useMemo(() => compare.list.flatMap((s) => journeys.find((j) => j.slug === s) ?? []), [compare.list, journeys]);

  const toJourneys = () => document.getElementById("journeys")?.scrollIntoView({ behavior: "smooth" });
  const setTrip = (v: SearchValue) => { setSearch(v); setDraft(v); };
  // Searching from the hero or a destination tile starts fresh, so an old filter can't hide the results.
  const apply = (v: SearchValue) => { setTrip(v); setFilters((f) => ({ ...NO_FILTERS, sort: f.sort })); setTimeout(toJourneys, 50); };
  const close = useCallback(() => { setOpen(null); setBookNow(false); }, []);
  const closeCompare = useCallback(() => setComparing(false), []);

  return (
    <>
      <Navbar onPlan={() => apply(draft)} />
      <main>
        <Hero>
          <TripSearch value={draft} destinations={destinations} onChange={setDraft} onSearch={() => apply(draft)} />
        </Hero>
        <DestinationBento destinations={destinations} onPick={(slug) => apply({ ...search, destination: slug })} />
        <div className="container-x"><RidgeLine /></div>
        <Approach />
        <Journeys
          journeys={shown} total={journeys.length} loading={journeys.length === 0} waking={waking} destinations={destinations}
          search={search} filters={filters} bounds={bounds} saved={saved} compare={compare}
          onFilters={setFilters} onSearch={setTrip} onClear={() => { setTrip(EMPTY); setFilters(NO_FILTERS); }} onOpen={setOpen}
        />
        <Experiences items={experiences} />
        <Closing onBrowse={() => apply({ ...EMPTY, month: 1 })} />
      </main>
      <Footer />
      {!open && !comparing && <CompareTray items={compared} onRemove={compare.toggle} onClear={compare.clear} onOpen={() => setComparing(true)} />}
      <CompareDialog open={comparing} items={compared} onClose={closeCompare} onView={(slug) => { setComparing(false); setOpen(slug); }} />
      <BookingDrawer slug={open} bookNow={bookNow} guests={search.guests} addons={addons} onClose={close} onBooked={() => void loadJourneys(true)} />
    </>
  );
}
