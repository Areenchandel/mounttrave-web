"use client";

import { Photo } from "@/components/ui/Photo";
import { Button, Reveal } from "@/components/ui/primitives";
import { PHOTOS } from "@/lib/mock-data";

export function Closing({ onBrowse }: { onBrowse: () => void }) {
  return (
    <section className="container-x pb-24 sm:pb-32">
      <Reveal>
        <div className="relative overflow-hidden rounded-card text-white">
          <Photo photo={PHOTOS.chadar} className="absolute inset-0 h-full w-full" sizes="100vw" />
          <div className="absolute inset-0 bg-[linear-gradient(90deg,rgb(0_0_0/.65),rgb(0_0_0/.15))]" />
          <div className="relative max-w-2xl px-8 py-20 sm:px-14 sm:py-28">
            <p className="text-sm text-white/70">Winter departures · January to March</p>
            <h2 className="mt-4 font-serif text-[clamp(2.4rem,5vw,4.25rem)] leading-[1.02]">Some routes only exist when the river freezes.</h2>
            <p className="mt-5 max-w-md text-white/80">The Chadar and Kedarkantha winter treks open for twelve weeks a year. Seats for January go first.</p>
            <Button variant="inverse" size="lg" className="mt-10" onClick={onBrowse}>See winter departures</Button>
          </div>
        </div>
      </Reveal>
    </section>
  );
}
