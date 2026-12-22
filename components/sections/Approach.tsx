"use client";

import { ContourField } from "@/components/ui/ContourField";
import { Reveal } from "@/components/ui/primitives";

const POINTS = [
  { t: "Acclimatisation first", d: "Every route above 3,000 m gains height slowly, with a rest day built in before the first pass." },
  { t: "Small, fixed groups", d: "Twelve to fifteen guests per departure, with seat counts shown live so you never book into a crowd." },
  { t: "Local leaders", d: "Trek leaders from Leh, Sankri and Shimla, certified in wilderness first aid and paid year-round." },
];

const MAP_PEAKS = [{ x: 0.62, y: 0.42, rings: 15 }, { x: 0.18, y: 0.78, rings: 8 }];

export function Approach() {
  return (
    <section id="approach" className="container-x scroll-mt-24 py-24 sm:py-32">
      <div className="grid gap-12 lg:grid-cols-[1fr_1.1fr] lg:gap-20">
        <Reveal>
          <p className="eyebrow mb-4">Our approach</p>
          <h2 className="font-serif text-[clamp(2.4rem,5vw,4rem)] leading-[1.02] tracking-[-0.01em]">
            Planned like an expedition, <em className="text-muted">paced like a holiday.</em>
          </h2>
          <dl className="mt-12 divide-y divide-line border-y border-line">
            {POINTS.map((p) => (
              <div key={p.t} className="grid gap-2 py-6 sm:grid-cols-[200px_1fr] sm:gap-8">
                <dt className="font-medium">{p.t}</dt>
                <dd className="text-sm leading-relaxed text-muted">{p.d}</dd>
              </div>
            ))}
          </dl>
        </Reveal>

        <Reveal delay={0.1}>
          <figure className="relative aspect-[4/3.4] overflow-hidden rounded-card bg-surface shadow-e1 lg:aspect-auto lg:h-full">
            <ContourField className="absolute inset-0 h-full w-full" peaks={MAP_PEAKS} reach={200} seed={11} />
            {/* Map annotations, set like a survey sheet. */}
            <div className="absolute left-[62%] top-[42%] -translate-x-1/2 -translate-y-1/2">
              <span className="block h-2.5 w-2.5 rotate-45 bg-accent" />
            </div>
            <div className="absolute left-[62%] top-[42%] ml-4 mt-3 text-xs">
              <p className="font-medium">Kongmaru La</p>
              <p className="text-muted">5,260 m · Day 7, Markha Valley</p>
            </div>
            <figcaption className="absolute inset-x-0 bottom-0 flex items-center justify-between border-t border-line bg-surface/80 px-5 py-3 text-xs text-muted backdrop-blur">
              <span>Contour interval 100 m</span>
              <span>Move your cursor across the map</span>
            </figcaption>
          </figure>
        </Reveal>
      </div>
    </section>
  );
}
