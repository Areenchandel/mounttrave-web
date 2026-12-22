"use client";

import { AnimatePresence, motion } from "framer-motion";
import { X } from "lucide-react";
import { useId, useRef, type ReactNode } from "react";
import { Photo } from "@/components/ui/Photo";
import { Button } from "@/components/ui/primitives";
import { daysLabel, feet, fmtDate, inr, metres, seatsLeft } from "@/lib/api";
import type { JourneySummary } from "@/lib/types";
import { useDialog } from "@/lib/use-dialog";

export const MAX_COMPARE = 3;

/** Bar that floats at the bottom of the page while treks are picked for comparison. */
export function CompareTray({ items, onRemove, onClear, onOpen }: {
  items: JourneySummary[]; onRemove: (slug: string) => void; onClear: () => void; onOpen: () => void;
}) {
  return (
    <AnimatePresence>
      {items.length > 0 && (
        <motion.div initial={{ y: 96, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 96, opacity: 0 }} transition={{ type: "spring", stiffness: 320, damping: 34 }}
          role="region" aria-label="Treks to compare"
          className="fixed inset-x-3 bottom-3 z-40 mx-auto flex max-w-4xl items-center gap-2 rounded-full border border-line bg-surface/95 p-2 text-ink shadow-e3 backdrop-blur-xl sm:bottom-5 sm:p-3">
          <p className="flex-1 pl-4 text-sm md:hidden">{items.length} of {MAX_COMPARE} picked</p>
          <ul className="hidden min-w-0 flex-1 gap-2 md:flex">
            {items.map((j) => (
              <li key={j.slug} className="flex h-10 max-w-full items-center gap-1 rounded-full border border-line pl-4 pr-1 text-sm">
                <span className="max-w-[150px] truncate">{j.name}</span>
                <button aria-label={`Remove ${j.name} from comparison`} onClick={() => onRemove(j.slug)} className="grid h-8 w-8 shrink-0 place-items-center rounded-full text-muted hover:text-ink"><X className="h-3.5 w-3.5" /></button>
              </li>
            ))}
          </ul>
          <button onClick={onClear} className="h-10 px-3 text-sm text-muted hover:text-ink">Clear</button>
          <Button onClick={onOpen} disabled={items.length < 2} className="shrink-0">{items.length < 2 ? "Pick one more" : `Compare ${items.length}`}</Button>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

const ROWS: { label: string; cell: (j: JourneySummary) => ReactNode }[] = [
  { label: "Highest altitude", cell: (j) => <>{metres(j.max_altitude_m)} m <span className="text-muted">({feet(j.max_altitude_m)} ft)</span></> },
  { label: "Difficulty", cell: (j) => j.difficulty },
  { label: "Duration", cell: (j) => `${daysLabel(j)} days` },
  { label: "Price per trekker", cell: (j) => <span className="font-medium tabular-nums">{inr(j.price)}</span> },
  { label: "Best season", cell: (j) => j.best_season },
  { label: "Region", cell: (j) => j.region },
  { label: "Next departure", cell: (j) => j.next_departure
    ? <>{fmtDate(j.next_departure.date)} <span className={`block text-xs ${j.next_departure.seats_left <= 4 ? "text-warning" : "text-muted"}`}>{seatsLeft(j.next_departure.seats_left)}</span></>
    : "Sold out" },
];

export function CompareDialog({ open, items, onClose, onView }: {
  open: boolean; items: JourneySummary[]; onClose: () => void; onView: (slug: string) => void;
}) {
  const id = useId();
  const panel = useRef<HTMLDivElement>(null);
  useDialog(open, panel, onClose);
  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 grid place-items-center p-3 sm:p-6">
          <motion.div className="absolute inset-0 bg-black/40 backdrop-blur-[2px]" onClick={onClose} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} />
          <motion.div ref={panel} role="dialog" aria-modal="true" aria-labelledby={id}
            initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 24 }} transition={{ duration: 0.25 }}
            className="relative flex max-h-full w-full max-w-5xl flex-col overflow-hidden rounded-card bg-surface text-ink shadow-e3">
            <div className="flex items-center justify-between border-b border-line px-6 py-4">
              <h2 id={id} className="font-serif text-3xl">Compare treks</h2>
              <button onClick={onClose} aria-label="Close comparison" className="grid h-10 w-10 place-items-center rounded-full hover:bg-canvas"><X className="h-5 w-5" /></button>
            </div>
            <div className="overflow-auto overscroll-contain">
              <table className="w-full table-fixed text-left text-sm" style={{ minWidth: 120 + items.length * 190 }}>
                <colgroup><col className="w-[120px] sm:w-[170px]" />{items.map((j) => <col key={j.slug} />)}</colgroup>
                <thead>
                  <tr className="align-top">
                    <td className="sticky left-0 z-10 bg-surface" />
                    {items.map((j) => (
                      <th key={j.slug} scope="col" className="p-4 font-normal">
                        <Photo photo={j.photo} className="aspect-[4/3] rounded-xl" sizes="280px" />
                        <span className="mt-4 block font-serif text-2xl leading-[1.1]">{j.name}</span>
                        <span className="mt-1 block text-xs text-muted">{j.tagline}</span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {ROWS.map((r) => (
                    <tr key={r.label} className="border-t border-line align-top">
                      <th scope="row" className="sticky left-0 z-10 bg-surface py-4 pl-6 pr-2 text-xs font-normal text-muted">{r.label}</th>
                      {items.map((j) => <td key={j.slug} className="p-4">{r.cell(j)}</td>)}
                    </tr>
                  ))}
                  <tr className="border-t border-line">
                    <td className="sticky left-0 z-10 bg-surface" />
                    {items.map((j) => <td key={j.slug} className="p-4"><Button variant="secondary" className="w-full" onClick={() => onView(j.slug)} aria-label={`View ${j.name}`}>View trek</Button></td>)}
                  </tr>
                </tbody>
              </table>
            </div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
