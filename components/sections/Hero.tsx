"use client";

import { motion, useReducedMotion, useScroll, useTransform } from "framer-motion";
import { useRef, type ReactNode } from "react";
import { ContourField } from "@/components/ui/ContourField";
import { Photo } from "@/components/ui/Photo";
import { PHOTOS } from "@/lib/mock-data";

const HERO_PEAKS = [{ x: 0.82, y: 0.18, rings: 18 }];

export function Hero({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLElement>(null);
  const reduce = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start start", "end start"] });
  const scale = useTransform(scrollYProgress, [0, 1], [1.02, 1.12]);
  const y = useTransform(scrollYProgress, [0, 1], [0, 80]);

  return (
    <section ref={ref} id="top" className="relative flex min-h-[680px] h-[100svh] items-end overflow-hidden text-white">
      <motion.div style={reduce ? undefined : { scale }} className="absolute inset-0">
        <Photo photo={PHOTOS.hero} priority sizes="100vw" className="h-full w-full" />
      </motion.div>
      {/* Scrims: a vertical fade for the nav and a corner fade for the headline. Neutral black, no colour cast. */}
      <div className="absolute inset-0 bg-[linear-gradient(180deg,rgb(0_0_0/.35)_0%,transparent_30%,transparent_45%,rgb(0_0_0/.65)_100%)]" />
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_70%_60%_at_0%_100%,rgb(0_0_0/.45),transparent)]" />
      <ContourField className="absolute inset-0 h-full w-full" peaks={HERO_PEAKS} stroke="rgb(255 255 255 / 0.13)" reach={260} />

      <motion.div style={reduce ? undefined : { y }} className="container-x relative z-10 pb-12 sm:pb-16">
        <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.2, duration: 0.8 }}
          className="mb-6 text-sm text-white/75">Guided journeys in the Indian Himalaya · 2027 season</motion.p>
        <motion.h1
          initial={reduce ? false : { opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.3, duration: 1, ease: [0.22, 1, 0.36, 1] }}
          className="max-w-4xl font-serif text-[clamp(3rem,8.4vw,7.25rem)] leading-[0.95] tracking-[-0.02em]"
        >
          The high Himalaya, <em className="text-white/85">in small company.</em>
        </motion.h1>
        <motion.p initial={reduce ? false : { opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.55, duration: 0.9 }}
          className="mt-6 max-w-lg text-base leading-relaxed text-white/80 sm:text-lg">
          Treks, high camps and road journeys across Ladakh, Himachal and Uttarakhand. Twelve guests at most, led by people who grew up there.
        </motion.p>
        <motion.div initial={reduce ? false : { opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.75, duration: 0.9 }} className="mt-10 text-ink">
          {children}
        </motion.div>
      </motion.div>
    </section>
  );
}
