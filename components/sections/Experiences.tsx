"use client";

import { Photo } from "@/components/ui/Photo";
import { Reveal, SectionHead } from "@/components/ui/primitives";
import type { Experience } from "@/lib/types";

export function Experiences({ items }: { items: Experience[] }) {
  return (
    <section id="experiences" className="container-x scroll-mt-24 py-24 sm:py-32">
      <SectionHead eyebrow="Ways to travel" title={<>On foot, under canvas, <em className="text-muted">or over the passes.</em></>} />
      <div className="grid gap-6 md:grid-cols-3">
        {items.map((x, i) => (
          <Reveal key={x.slug} delay={i * 0.08}>
            <article className="group">
              <Photo photo={x.photo} className="aspect-[4/5] rounded-card" imgClassName="group-hover:scale-[1.04]" sizes="(min-width: 768px) 33vw, 100vw" />
              <h3 className="mt-5 font-serif text-3xl">{x.title}</h3>
              <p className="mt-2 max-w-sm text-sm leading-relaxed text-muted">{x.blurb}</p>
            </article>
          </Reveal>
        ))}
      </div>
    </section>
  );
}
