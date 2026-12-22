"use client";

import { ArrowUpRight } from "lucide-react";
import { Photo } from "@/components/ui/Photo";
import { Reveal, SectionHead } from "@/components/ui/primitives";
import { inr } from "@/lib/api";
import type { Destination } from "@/lib/types";

// Bento layout: Ladakh leads as the 2×2 tile; the others fill around it.
const LAYOUT: Record<string, string> = {
  "leh-ladakh": "md:col-span-2 md:row-span-2",
  shimla: "md:col-span-2",
  kasauli: "md:col-span-1",
  dehradun: "md:col-span-1",
};

export function DestinationBento({ destinations, onPick }: { destinations: Destination[]; onPick: (slug: string) => void }) {
  return (
    <section id="destinations" className="container-x scroll-mt-24 py-24 sm:py-32">
      <SectionHead
        eyebrow="Destinations"
        title={<>Four ranges, <em className="text-muted">each with its own season.</em></>}
        aside={<p className="max-w-xs text-sm leading-relaxed text-muted">From the cold desert of Ladakh to the pine ridges above Kasauli. Pick a range to see its departures.</p>}
      />
      <div className="grid auto-rows-[280px] gap-4 md:grid-cols-4 md:auto-rows-[300px]">
        {destinations.length === 0
          ? Array.from({ length: 4 }, (_, i) => <div key={i} className={`animate-pulse rounded-card bg-raised ${Object.values(LAYOUT)[i]}`} />)
          : destinations.map((d, i) => (
            <Reveal key={d.slug} delay={i * 0.06} className={LAYOUT[d.slug] ?? ""}>
              <button onClick={() => onPick(d.slug)} aria-label={`See ${d.name} journeys`}
                className="group relative block h-full w-full overflow-hidden rounded-card text-left text-white shadow-e1">
                <Photo photo={d.photo} className="absolute inset-0 h-full w-full" imgClassName="group-hover:scale-[1.05]"
                  sizes={d.slug === "leh-ladakh" ? "(min-width: 768px) 50vw, 100vw" : "(min-width: 768px) 25vw, 100vw"} />
                <div className="absolute inset-0 bg-[linear-gradient(180deg,transparent_40%,rgb(0_0_0/.7))]" />
                <div className="absolute inset-x-0 top-0 flex flex-wrap gap-2 p-5">
                  <span className="rounded-full bg-black/30 px-3 py-1 text-xs backdrop-blur-md">{d.max_altitude_m.toLocaleString("en-IN")} m high point</span>
                  <span className="rounded-full bg-black/30 px-3 py-1 text-xs backdrop-blur-md">Best {d.best_season}</span>
                </div>
                <div className="absolute inset-x-0 bottom-0 flex items-end justify-between gap-4 p-5 sm:p-6">
                  <div>
                    <p className="text-xs text-white/70">{d.region}</p>
                    <h3 className={`font-serif leading-none ${d.slug === "leh-ladakh" ? "text-5xl sm:text-6xl" : "text-4xl"}`}>{d.name}</h3>
                    <p className="mt-2 text-sm text-white/80">
                      {d.slug === "leh-ladakh" && <span className="mr-2 hidden sm:inline">{d.tagline} ·</span>}
                      From {inr(d.from_price)}
                    </p>
                  </div>
                  <span className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-white/90 text-[#15181b] transition duration-300 group-hover:rotate-45">
                    <ArrowUpRight className="h-5 w-5" />
                  </span>
                </div>
              </button>
            </Reveal>
          ))}
      </div>
    </section>
  );
}
